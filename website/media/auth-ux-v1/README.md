# LUCH OAuth consent UI (auth-ux-v1)

This directory provides the owner-facing Supabase OAuth 2.1 authorization page at `/media/auth-ux-v1/consent.html`.

## Flow

1. Supabase Auth redirects here with `authorization_id`.
2. The page reuses an existing LUCH Supabase browser session or asks the owner to sign in.
3. The page retrieves the actual client name, registered redirect URI and requested scopes from Supabase Auth.
4. The owner explicitly approves or denies. The page calls the Supabase OAuth SDK methods and redirects only when the returned destination matches the registered callback scheme, host and path.

The page does not create accounts. Email magic-link sign-in sets `shouldCreateUser: false`. No service-role key, client secret, access token or authorization code is embedded in source.

## Runtime dependencies

- Supabase project: `axeudbiyabdqtdvjjhns`
- Browser SDK: same-origin `./supabase.js`, served by the existing MCP `/oauth/supabase.js` route from the installed `@supabase/supabase-js@2.116.0` UMD bundle. No third-party CDN or external SRI fetch is required.
- Only the project's publishable key is present in the browser bundle. It is not a secret.

## Verification

Run from this directory:

```sh
node consent.test.mjs
node --check consent.js
```

The test is a static contract check; it does not claim a live OAuth approval. A real approval test must be initiated by the owner from Codex and completed in the browser.

## Deployment boundary

Copy this directory into the existing public site root at `media/auth-ux-v1/`. The AWS front-door Caddy route for `/media/auth-ux-v1/*` must proxy to the existing site origin. Do not modify the MCP endpoint, Supabase database schema, device pairing or payment services as part of this page repair.
