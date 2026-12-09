FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./requirements.txt
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

# Static collection needs a secret key at settings import time, but it does not
# connect to the production database during the image build.
RUN DJANGO_SECRET_KEY=build-only-static-collection-key \
    DJANGO_DEBUG=False \
    python manage.py collectstatic --noinput

EXPOSE 8000

CMD ["sh", "-c", "python manage.py migrate --noinput && if [ -n \"$PORTAL_ADMIN_USERNAME\" ] && [ -n \"$PORTAL_ADMIN_PASSWORD\" ]; then python manage.py bootstrap_portal_admin; fi && exec gunicorn core.wsgi:application --bind 0.0.0.0:8000 --workers 2 --timeout 120"]
