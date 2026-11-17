"""Private conditional JSON; authorization dependencies run before this helper."""
from hashlib import sha256
from fastapi.responses import Response
from fastapi.encoders import jsonable_encoder
import json


def conditional_model(request, data):
    body = data if isinstance(data,bytes) else (data.model_dump_json(by_alias=True,exclude_unset=True) if hasattr(data,'model_dump_json') else json.dumps(jsonable_encoder(data),ensure_ascii=False,separators=(',',':'),allow_nan=False)).encode()
    etag = 'W/"' + sha256(body).hexdigest() + '"'
    headers = {'Cache-Control': 'private, no-cache', 'ETag': etag}
    validators = [value.strip().removeprefix('W/') for value in request.headers.get('if-none-match', '').split(',')]
    if '*' in validators or etag.removeprefix('W/') in validators:
        return Response(status_code=304, headers=headers)
    return Response(body, media_type='application/json', headers=headers)
