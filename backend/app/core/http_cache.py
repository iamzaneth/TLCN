"""Private conditional JSON; authorization dependencies run before this helper."""
from hashlib import sha256
from gzip import compress
from fastapi.responses import Response
from fastapi.encoders import jsonable_encoder
from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.gzip import GZipMiddleware
import json
from app.core.result_cache import ResultCache


def accepts_gzip(headers):
    for encoding in headers.get('accept-encoding', '').lower().split(','):
        name, *parameters = encoding.strip().split(';')
        if name.strip() != 'gzip':
            continue
        try:
            return all(float(value.split('=', 1)[1]) > 0 for value in parameters if value.strip().startswith('q='))
        except ValueError:
            return False
    return False


class NegotiatedGZipMiddleware(GZipMiddleware):
    """Respect gzip quality values before Starlette's substring check."""

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'http':
            headers = Headers(scope=scope)
            if 'accept-encoding' in headers:
                scope = dict(scope, headers=list(scope['headers']))
                MutableHeaders(scope=scope)['accept-encoding'] = 'gzip' if accepts_gzip(headers) else 'identity'
        await super().__call__(scope, receive, send)


class ConditionalJSON:
    """Keep the validator and compressed representation of a dashboard body."""
    def __init__(self):
        self.validators = ResultCache(max_entries=24, max_bytes=24_000_000)
        self.compressed = ResultCache(max_entries=16, max_bytes=24_000_000)

    def response(self, request, body):
        # The key retains the bytes, so include it in the cache's byte budget.
        validator = self.validators.get(body, lambda: 'W/"' + sha256(body).hexdigest() + '"',
                                        size_of=lambda _: len(body), copy_result=False)
        headers = {'Cache-Control': 'private, no-cache', 'ETag': validator, 'Vary': 'Accept-Encoding'}
        if _matches(request, validator):
            return Response(status_code=304, headers=headers)
        if len(body) >= 1000 and accepts_gzip(request.headers):
            size = len(body)
            body = self.compressed.get(body, lambda: compress(body, compresslevel=4, mtime=0),
                                       size_of=lambda encoded: size + len(encoded), copy_result=False)
            headers['Content-Encoding'] = 'gzip'
        return Response(body, media_type='application/json', headers=headers)


def _matches(request, etag):
    validators = [value.strip().removeprefix('W/') for value in request.headers.get('if-none-match', '').split(',')]
    return '*' in validators or etag.removeprefix('W/') in validators


def conditional_model(request, data):
    body = data if isinstance(data,bytes) else (data.model_dump_json(by_alias=True,exclude_unset=True) if hasattr(data,'model_dump_json') else json.dumps(jsonable_encoder(data),ensure_ascii=False,separators=(',',':'),allow_nan=False)).encode()
    etag = 'W/"' + sha256(body).hexdigest() + '"'
    headers = {'Cache-Control': 'private, no-cache', 'ETag': etag}
    if _matches(request, etag):
        return Response(status_code=304, headers=headers)
    return Response(body, media_type='application/json', headers=headers)
