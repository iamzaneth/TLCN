"""Small bounded cache for explicitly pinned immutable published timelines.

Latest selection always re-resolves through Gold. Never cache failures, demo or
unpublished data; Live notifications have no connection to this cache.
"""
from collections import OrderedDict
from threading import Lock

_cache = OrderedDict()
_lock = Lock()


def read_published(service, query):
    # Service identity prevents cross-configuration reuse in embedded apps/tests.
    key = (service, query.timeline_id, query.compatibility_id, query.source,
           query.start, query.end, query.resolution, 'qcvn05-table1-v1')
    if query.timeline_id:
        with _lock:
            if key in _cache:
                _cache.move_to_end(key)
                return _cache[key]
    data = service.get_dashboard(query)
    if query.timeline_id and data.metadata and data.metadata.published_timeline_id == query.timeline_id:
        with _lock:
            _cache[key] = data
            _cache.move_to_end(key)
            while len(_cache) > 8:
                _cache.popitem(last=False)
    return data
