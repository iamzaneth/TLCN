"""Authorization checks without external Supabase or production data."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from app.api.auth import current_profile, require_admin, require_expert


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.credentials = HTTPAuthorizationCredentials(scheme='Bearer', credentials='token')
        self.request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(auth_settings=SimpleNamespace(
            auth_supabase_url='https://test.supabase.co', auth_supabase_publishable_key='public'))))

    def profile(self, role='user', active=True):
        with patch('app.api.auth._read', side_effect=[{'id': '123'}, [{'id': '123', 'role': role, 'is_active': active}]]):
            return current_profile(self.request, self.credentials)

    def test_missing_and_invalid_token(self):
        with self.assertRaises(HTTPException) as missing:
            current_profile(self.request, None)
        self.assertEqual(missing.exception.status_code, 401)
        with patch('app.api.auth._read', side_effect=HTTPException(401, 'Invalid')):
            with self.assertRaises(HTTPException) as invalid:
                current_profile(self.request, self.credentials)
        self.assertEqual(invalid.exception.status_code, 401)

    def test_roles(self):
        user, expert, admin = (self.profile(role) for role in ('user', 'expert', 'admin'))
        for profile in (user, expert):
            with self.assertRaises(HTTPException) as forbidden:
                require_admin(profile)
            self.assertEqual(forbidden.exception.status_code, 403)
        with self.assertRaises(HTTPException):
            require_expert(user)
        self.assertEqual(require_expert(expert), expert)
        self.assertEqual(require_expert(admin), admin)
        self.assertEqual(require_admin(admin), admin)

    def test_inactive_and_missing_profile(self):
        with self.assertRaises(HTTPException) as inactive:
            self.profile(active=False)
        self.assertEqual(inactive.exception.status_code, 403)
        with patch('app.api.auth._read', side_effect=[{'id': '123'}, []]):
            with self.assertRaises(HTTPException) as missing:
                current_profile(self.request, self.credentials)
        self.assertEqual(missing.exception.status_code, 403)

    def test_admin_routes_are_protected(self):
        from app.api.routes import dashboard, emissions, live, exceedances, gold
        paths = ['/api/admin/dashboard', '/api/admin/emissions/catalog', '/api/admin/live/summary',
                 '/api/admin/exceedances/quality', '/api/admin/emissions/overview', '/api/admin/emissions/sources']
        routes = {'/api' + r.path: r for router in (dashboard.router, emissions.router, live.router, exceedances.router, gold.router) for r in router.routes}
        for path in paths:
            with self.subTest(path=path):
                self.assertTrue(any(d.call is require_admin for d in routes[path].dependant.dependencies))

if __name__ == '__main__':
    unittest.main()
