"""One authenticated Supabase socket per API worker; public minimal SSE hints.

Only the fixed notification table is subscribed. No credentials, operational rows,
raw payloads, or client-controlled topics are forwarded. This permits a browser
without a Supabase public key to use the existing authorized backend boundary.
"""
import asyncio
import contextlib
import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit
from uuid import UUID
from websockets.asyncio.client import connect
from app.repositories.live import connection_options

LOGGER = logging.getLogger(__name__)
TOPIC = 'realtime:tlcn-api-live-notifications'


def public_change(payload, schema="public"):
    """Decode only an allowlisted physical-table row; ignore all other messages."""
    data = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(data, dict) or data.get('schema') != schema or data.get('table') != 'live_location_events':
        return None
    row = data.get('record')
    if not isinstance(row, dict) or row.get('source') not in {'waqi', 'api_ninjas'}:
        return None
    try:
        location = str(UUID(str(row['location_id'])))
        version = str(row['version'])
        if not re.fullmatch(r'[0-9]{1,30}', version):
            return None
    except (KeyError, ValueError, TypeError):
        return None
    return dict(source=row['source'], location_id=location, version=version)


class LiveRealtimeHub:
    def __init__(self, settings, on_change=None):
        self.settings = settings
        self.on_change = on_change
        self.clients = set()
        self.task = None
        self.state = 'connecting'
        self.last_event_utc = None
        self.lock = asyncio.Lock()

    def _publish(self, event, data):
        item = (event, data)
        for queue in list(self.clients):
            if queue.full():
                # A slow client reconciles authoritative state after an overflow.
                while not queue.empty():
                    queue.get_nowait()
                queue.put_nowait(('connection', dict(state='connected', reconcile=True)))
            if not queue.full():
                queue.put_nowait(item)

    def _status(self, state):
        self.state = state
        self._publish('connection', dict(state=state))

    async def subscribe(self):
        async with self.lock:
            queue = asyncio.Queue(maxsize=128)
            self.clients.add(queue)
            queue.put_nowait(('connection', dict(state=self.state)))
            if self.task is None or self.task.done():
                self.task = asyncio.create_task(self._run())
            return queue

    async def unsubscribe(self, queue):
        async with self.lock:
            self.clients.discard(queue)
            if not self.clients and self.task:
                self.task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self.task
                self.task = None
                self.state = 'connecting'

    def _url(self):
        base = self.settings.live_supabase_url
        if not base:
            user = connection_options(self.settings.live_database_url, self.settings.live_timeout_seconds)['user']
            if user.startswith('postgres.'):
                base = 'https://' + user.removeprefix('postgres.') + '.supabase.co'
        parsed = urlsplit(base)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or not self.settings.live_service_key:
            raise ValueError('Realtime relay configuration missing')
        return 'wss://' + parsed.netloc + '/realtime/v1/websocket?apikey=' + quote(self.settings.live_service_key, safe='') + '&vsn=2.0.0'

    async def _run(self):
        delay = 1
        while True:
            try:
                self._status('connecting' if delay == 1 else 'reconnecting')
                # Do not log this URL or websocket exception strings: the URL
                # authenticates the server and is never sent to SSE clients.
                async with connect(self._url(), open_timeout=10, close_timeout=3, max_size=131072, max_queue=128) as socket:
                    await socket.send(json.dumps(['1', '1', TOPIC, 'phx_join', {
                        'config': {'broadcast': {'ack': False, 'self': False}, 'presence': {'enabled': False},
                                   'postgres_changes': [{'event': '*', 'schema': self.settings.live_schema, 'table': 'live_location_events'}], 'private': False},
                        'access_token': self.settings.live_service_key}]))
                    joined = False
                    heartbeat = 1
                    while True:
                        try:
                            raw = await asyncio.wait_for(socket.recv(), timeout=15)
                        except TimeoutError:
                            if not joined:
                                raise ConnectionError('Realtime subscription timed out') from None
                            heartbeat += 1
                            await socket.send(json.dumps([None, str(heartbeat), 'phoenix', 'heartbeat', {}]))
                            continue
                        if not isinstance(raw, str):
                            continue
                        frame = json.loads(raw)
                        if not isinstance(frame, list) or len(frame) != 5:
                            continue
                        _, ref, topic, event, payload = frame
                        if topic == TOPIC and event == 'phx_reply' and ref == '1':
                            if payload.get('status') != 'ok' or not payload.get('response', {}).get('postgres_changes'):
                                raise ConnectionError('Realtime subscription rejected')
                            joined = True
                            delay = 1
                            self._status('connected')
                        elif topic == TOPIC and event in {'phx_error', 'phx_close'}:
                            raise ConnectionError('Realtime channel closed')
                        elif topic == TOPIC and event == 'system' and payload.get('status') == 'error':
                            raise ConnectionError('Realtime replication unavailable')
                        elif joined and topic == TOPIC and event == 'postgres_changes':
                            change = public_change(payload, self.settings.live_schema)
                            if change:
                                self.last_event_utc = datetime.now(timezone.utc).isoformat()
                                if self.on_change:
                                    self.on_change(change)
                                self._publish('change', change)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                LOGGER.warning('Live Realtime relay disconnected: %s', type(exc).__name__)
                self._status('reconnecting')
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)
