# QuestPlatform

QuestPlatform is a Django-based referral and task rewards platform. It runs on a regular Linux VPS using Gunicorn, with Nginx recommended for HTTPS and static/media files.

## Requirements

- Python 3.12 or newer
- SQLite by default, or PostgreSQL through `DATABASE_URL`
- Nginx or another reverse proxy for production HTTPS and static/media delivery

## Local Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
```

Set a strong Django secret and initial admin password before seeding:

```bash
export SECRET_KEY="replace-with-a-long-random-secret"
export INITIAL_ADMIN_PASSWORD="replace-with-a-unique-admin-password"
python seed.py
python manage.py runserver 0.0.0.0:8000
```

Open `http://localhost:8000`. `run.py` is a convenience wrapper for Django's development server; do not use it as the production server.

## VPS Configuration

Create a private environment file for the service and set at least:

```dotenv
SECRET_KEY=replace-with-a-long-random-secret
DEBUG=false
ALLOWED_HOSTS=example.com,www.example.com
CSRF_TRUSTED_ORIGINS=https://example.com,https://www.example.com
```

SQLite is stored at `instance/quest_platform_django.db` by default. The previous `instance/quest_platform.db` file is left untouched. To use PostgreSQL, set `DATABASE_URL` to a PostgreSQL URL such as `postgresql://user:password@127.0.0.1:5432/questplatform`.

Install and initialize the application from the project directory:

```bash
python3 -m venv venv
venv/bin/pip install -r requirements.txt
venv/bin/python manage.py migrate
SECRET_KEY='your-secret' INITIAL_ADMIN_PASSWORD='your-admin-password' venv/bin/python seed.py
venv/bin/python manage.py collectstatic --noinput
```

Run the WSGI application with Gunicorn:

```bash
venv/bin/gunicorn --workers 3 --bind 127.0.0.1:8000 questplatform.wsgi:application
```

Run Gunicorn under systemd with an unprivileged service account and a protected environment file. Configure Nginx to proxy requests to `127.0.0.1:8000`, serve `STATIC_ROOT` at `/static/`, and serve `MEDIA_ROOT` at `/media/`. Keep uploaded proof files writable by the application account; keep code and secrets read-only to that account where practical.

The application needs writable access to `instance/` when using SQLite and to `media/` for screenshot uploads. Back up both before upgrades. Do not expose Django's development server or SQLite database file to the public internet.

## Fresh Database

The initial migration creates the Django schema, including the custom user model. Initialize a fresh database with `manage.py migrate`, then run `seed.py` with `INITIAL_ADMIN_PASSWORD` set.

## Tests

```bash
venv/bin/python manage.py test tests
venv/bin/python manage.py check
```
