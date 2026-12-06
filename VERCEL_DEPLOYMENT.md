# Deploying on Vercel

The project is configured for Vercel's native Django support. Vercel detects Django from the project and runs the build script in `pyproject.toml`; a `vercel.json` rewrite or `api/` wrapper is not required.

## Before the first deployment

1. Import this Git repository as a Vercel project and choose Python/Django if Vercel asks for a framework.
2. Attach a PostgreSQL database and set `DATABASE_URL` for Production. Use a separate database or database branch for Preview deployments so preview migrations cannot affect production data.
3. Set these environment variables in Vercel:

   - `DJANGO_SECRET_KEY`: a newly generated, long random secret.
   - `DJANGO_DEBUG`: `False`.
   - `DATABASE_URL`: the PostgreSQL connection string.
   - `DJANGO_ALLOWED_HOSTS`: the production `*.vercel.app` host and any custom host, comma separated. Vercel hosts are also accepted automatically when its `VERCEL` and `VERCEL_URL` variables are available.
   - `CSRF_TRUSTED_ORIGINS`: full HTTPS origins for the production Vercel URL and custom domain, comma separated. Vercel's deployment URL is added automatically when available.
   - `SECURE_SSL_REDIRECT`: `True`.
   - `MPESA_ENV`, `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_SHORTCODE`, `MPESA_PASSKEY`, `MPESA_TRANSACTION_TYPE`, and `MPESA_CALLBACK_URL` when enabling STK Push. The callback must be the public HTTPS URL ending in `/payments/mpesa/callback/`.

4. For the first production deploy only, set `PORTAL_ADMIN_USERNAME`, `PORTAL_ADMIN_PASSWORD`, and optionally `PORTAL_ADMIN_EMAIL`. The build creates that superuser after database migrations if the username does not exist. Remove the username and password variables after the first successful deploy; future builds will leave the account unchanged.
5. Deploy. The Vercel build runs `collectstatic` and applies Django migrations when `DATABASE_URL` is set. Then sign in at `/login/`; superusers can open the custom online portal at `/manager/`.

## Existing Render data

To keep existing rentals, point `DATABASE_URL` at the same reachable PostgreSQL database used by Render. If Render used SQLite or its database is unavailable, export the data from Render and import it into PostgreSQL before switching traffic. The local `db.sqlite3` file is not a persistent production database and is not copied into Vercel's writable filesystem.

## Runtime notes

Vercel invokes the Django app for incoming requests and can scale instances down while idle. Business data must remain in PostgreSQL; do not rely on local files or process memory for durable state. Vercel's Python functions have a read-only filesystem except for temporary scratch space, so uploads need an external object-storage service before enabling photo/document uploads in production. This workflow records held documents by name and does not upload them.

Preview builds run the migration script whenever they have a `DATABASE_URL`, so give Preview deployments an isolated database/branch or leave that variable unset there.
