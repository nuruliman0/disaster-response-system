# Railway Deployment Checklist

## Recommended Tonight

Use Railway first for the demo link. It is faster than VPS setup and can be changed later.

## Railway Project Setup

1. Push this project to GitHub.
2. Go to Railway and create a new project.
3. Choose `Deploy from GitHub repo`.
4. Select this repository.
5. Add a PostgreSQL database service in the same Railway project.
6. Open the Flask web service settings and confirm:
   - Build command: leave empty unless Railway asks.
   - Start command: `gunicorn backend.wsgi:app --bind 0.0.0.0:$PORT`

## Environment Variables

Set these in the Railway web service variables:

```text
SECRET_KEY=<generate-a-long-random-value>
DATABASE_URL=<Railway PostgreSQL DATABASE_URL>
TELEGRAM_BOT_TOKEN=<your Telegram bot token>
TELEGRAM_CHAT_IDS=<comma-separated Telegram chat ids, optional but recommended>
FLASK_ENV=production
```

Railway usually injects `DATABASE_URL` automatically if the PostgreSQL service is attached. If it does not, copy the database connection URL from the PostgreSQL service variables.

## After Deploy

Open the generated Railway domain and test:

1. `/login`
2. Login with `admin / admin123`
3. `/dashboard`
4. `/shelters`
5. `/responders`
6. `/incidents`
7. Submit a test incident and check Telegram delivery.

## Important Notes

- The deployment start file is `backend/wsgi.py`.
- The local command still works: `./venv/bin/python -m backend.app`.
- Railway starts the production app using the `Procfile`.
- Telegram subscriber auto-discovery uses a local JSON file, so for deployment it is safer to set `TELEGRAM_CHAT_IDS` directly.
