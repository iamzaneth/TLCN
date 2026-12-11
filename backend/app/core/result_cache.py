"""Bounded, process-local results with one producer per key and no cached errors."""
from collections import OrderedDict
from concurrent.futures import Future
from copy import deepcopy
from threading import Lock
from time import monotonic
import json


class ResultCache:
    def __init__(self, max_entries=32, max_bytes=32_000_000, clock=monotonic):
        self.max_entries, self.max_bytes, self.clock = max_entries, max_bytes, clock
        self.entries, self.pending = OrderedDict(), {}
        self.lock = Lock()
        self.bytes = self.hits = self.misses = self.coalesced = self.epoch = 0

    def get(self, key, load, ttl=3600, copy_result=True, size_of=None):
        with self.lock:
            entry = self.entries.get(key)
            if entry and entry[0] > self.clock():
                self.entries.move_to_end(key)
                self.hits += 1
                value = entry[1]
                owner = False
                future = None
            else:
                if entry:
                    self.bytes -= self.entries.pop(key)[2]
                future = self.pending.get(key)
                owner = future is None
                if owner:
                    future = self.pending[key] = Future()
                    self.misses += 1
                else:
                    self.coalesced += 1
                epoch = self.epoch
        if future is None:
            return deepcopy(value) if copy_result else value
        if not owner:
            value=future.result()
            return deepcopy(value) if copy_result else value
        try:
            value = load()
            # A conservative serialized byte budget, plus an entry cap, bounds
            # large row sets. Do not spend time sizing in-flight-only results.
            if ttl > 0:
                if size_of is not None:
                    size = size_of(value)
                else:
                    encoded = value if isinstance(value,bytes) else (value.model_dump_json() if hasattr(value, 'model_dump_json') else json.dumps(value, default=str, separators=(',', ':'))).encode()
                    size = len(encoded) * 2
                with self.lock:
                    if epoch == self.epoch and size <= self.max_bytes:
                        self.entries[key] = (self.clock() + ttl, value, size)
                        self.bytes += size
                        while len(self.entries) > self.max_entries or self.bytes > self.max_bytes:
                            self.bytes -= self.entries.popitem(last=False)[1][2]
            future.set_result(value)
        except BaseException as exc:
            future.set_exception(exc)
            raise
        finally:
            with self.lock:
                if self.pending.get(key) is future:
                    del self.pending[key]
        # Consumers may enrich rows or DTOs; never mutate another reader's cache.
        return deepcopy(value) if copy_result else value

    def clear(self):
        with self.lock:
            self.epoch += 1
            self.entries.clear()
            self.bytes = 0

    def peek(self, key):
        """Read an immutable cached value without creating a new producer."""
        with self.lock:
            entry = self.entries.get(key)
            if entry and entry[0] > self.clock():
                self.entries.move_to_end(key)
                self.hits += 1
                return entry[1]
        return None

    def diagnostics(self):
        with self.lock:
            return dict(entries=len(self.entries), bytes=self.bytes, hits=self.hits,
                        misses=self.misses, coalesced=self.coalesced, pending=len(self.pending))
