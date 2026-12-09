#!/usr/bin/env bash
# exit on error
set -o errexit

pip install -r requirements.txt

python manage.py collectstatic --no-input
python manage.py migrate

# Render's free plan has no shell, so allow the first manager account to be
# created during deploy when its credentials are explicitly configured.
if [ -n "$PORTAL_ADMIN_USERNAME" ] && [ -n "$PORTAL_ADMIN_PASSWORD" ]; then
    python manage.py bootstrap_portal_admin
fi
