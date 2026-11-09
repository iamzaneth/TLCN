# Session restoration without a profile round trip on every reload

## Behavior

Supabase already persists the authentication session. Previously, `AuthProvider` queried the caller's `profiles` row on every `INITIAL_SESSION`/`SIGNED_IN` callback, including F5 and full-page navigation. The new flow restores the existing Supabase session, then reuses a short-lived UI profile snapshot when it matches the session.

- Supabase owns access/refresh token storage and refresh rotation (`persistSession` and `autoRefreshToken` explicitly enabled).
- `sessionStorage` contains only the minimal UI profile, user ID, SHA-256 access-token fingerprint, verification time and expiration. It contains no raw access/refresh token or password.
- The cache is scoped by Supabase project and the exact user/access token. Its lifetime is at most **5 minutes**, bounded by the access token's expiration. F5/full navigation in the same tab within that interval does not repeat the `profiles` query.
- A new access token, different account, expired/malformed cache or failed storage access triggers a fresh profile lookup. With Web Crypto unavailable, login works but persistent profile reuse is disabled.
- Concurrent initial/auth callbacks share one in-flight profile request. Late requests cannot repopulate the cache after logout or account replacement.
- While a mounted dashboard is revalidated, it stays mounted until the current profile is resolved. A periodic TTL check, returning to a visible tab, or an API 403 can revalidate the profile. Role revocation then updates the route guard. No loading permission interstitial is needed for a valid cached profile; initial local session recovery uses a small accessible skeleton.
- Logout/invalid session clears the UI snapshot. A tab cannot retain the authenticated UI after its access-token expiration when refresh is unavailable.

## API requests

`authenticatedFetch` gets the current Supabase access token. On HTTP 401 it retries at most once after getting an already-renewed token or sharing one explicit refresh with concurrent requests. Request clones preserve the method, body and other fetch settings. A failed refresh/final 401 invalidates the UI session and requires sign-in. A 403 is not retried; it requests background profile revalidation.

## Security boundary

The browser snapshot is an unsigned **UI optimization**, not proof of authorization. It can be edited by the browser owner. It must never be used by the backend to authorize a request. FastAPI still validates credentials and reads the authoritative current profile for every privileged endpoint. Changing the cached role cannot grant API permissions. There is no backend role cache or authorization grace period added here.

Existing Supabase browser-token storage is retained; this change does not introduce a new cookie, claim HttpOnly protection or copy refresh tokens into another store. A cookie/BFF architecture would be a separate change.

## Verification

- Unit tests: profile reuse across reconstructed cache instances, TTL expiration, token/account changes, explicit refresh, concurrent callbacks, malformed storage, disabled profiles, logout races and storage/Web Crypto fallback.
- Browser tests: F5/full navigation without a second profile request; expired snapshots and revoked roles; logout; concurrent 401 recovery with POST bodies preserved; 403 revalidation; periodic TTL revalidation; invalid refresh token rejection.
- Existing visibility, Public routing and Expert tests cover compatible navigation and role guards.
- Backend authorization tests confirm server-side enforcement remains independent of client state.

These tests use isolated fixtures rather than production identities. The unrelated general frontend Live unit-suite limitation is documented in `EXPERT_WORKSPACE.md`; the entire frontend suite is not claimed as passing.

## Compact account control and initial loading

Account actions now live in an avatar disclosure in each existing page header, with a single shared control in the Expert shell. The separate global account row has been removed. Full name/email, role, area navigation and logout are visible only inside the dropdown. Escape/outside click close it, and the mobile dropdown is constrained to the viewport.

Session restoration, lazy page loading and first dataset reads use a centered status/spinner. Subsequent filter changes retain their inline loading states. The page loader respects reduced-motion preferences. Browser layout checks cover the loading center, header position, keyboard/outside dismissal, mobile bounds and a single visible account control.
