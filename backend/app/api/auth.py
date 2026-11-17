"""Authorization via Supabase Auth and the caller's RLS-protected profile."""
import httpx
from hashlib import sha256

from fastapi import Depends, HTTPException, Request as FastAPIRequest
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)


def _read(client, url: str, key: str, token: str):
    try:
        response = client.get(url,headers={'apikey':key,'Authorization':f'Bearer {token}','Accept':'application/json','Cookie':''})
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403) or (exc.response.status_code == 400 and '/auth/v1/user' in url):
            raise HTTPException(401, 'Invalid or expired session', headers={'WWW-Authenticate': 'Bearer'}) from None
        raise HTTPException(503, 'Authentication service unavailable') from None
    except (httpx.RequestError, ValueError, OSError):
        raise HTTPException(503, 'Authentication service unavailable') from None


def current_profile(request: FastAPIRequest, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not credentials or credentials.scheme.lower() != 'bearer':
        raise HTTPException(401, 'Authentication required', headers={'WWW-Authenticate': 'Bearer'})
    settings = request.app.state.auth_settings
    url = settings.auth_supabase_url.rstrip('/')
    key = settings.auth_supabase_publishable_key
    if not url.startswith('https://') or not key:
        raise HTTPException(503, 'Authentication service not configured')
    token = credentials.credentials
    return request.app.state.auth_flights.get(sha256(token.encode()).digest(),
        lambda:_verified_profile(request.app.state.auth_http,url,key,token),ttl=0)


def _verified_profile(client,url,key,token):
    # GoTrue validates the token against the configured project, including signature and expiry.
    user = _read(client,f'{url}/auth/v1/user', key, token)
    user_id = user.get('id') if isinstance(user, dict) else None
    if not user_id:
        raise HTTPException(401, 'Invalid session')
    # No privileged key: RLS restricts this query to the verified caller's own row.
    profiles = _read(client,f'{url}/rest/v1/profiles?select=id,role,is_active', key, token)
    if not isinstance(profiles, list) or len(profiles) != 1:
        raise HTTPException(403, 'Profile unavailable')
    profile = profiles[0]
    if not isinstance(profile, dict) or profile.get('id') != user_id or profile.get('is_active') is not True or profile.get('role') not in ('user', 'expert', 'admin'):
        raise HTTPException(403, 'Account unavailable')
    return profile


def require_roles(*roles: str):
    def check(profile=Depends(current_profile)):
        if profile['role'] not in roles:
            raise HTTPException(403, 'Insufficient permissions')
        return profile
    return check


require_admin = require_roles('admin')
require_expert = require_roles('expert', 'admin')
