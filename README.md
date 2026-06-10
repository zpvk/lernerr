# Learning Hub

This project is now set up as a small Python web app with:

- `index.html` as the home page
- `learning_roadmap.html`
- `leetcode-90day.html`
- `ml_learning_platform.html`
- `sync-client.js` for shared browser sync logic
- `app.py` for static hosting plus the backend API
- SQLite storage in `data/progress.db`

Progress is now stored in SQLite through a lightweight backend API, and each browser also keeps a local copy for fallback.

## Run locally

```bash
python3 app.py
```

Then open `http://localhost:8000`.

## Deploy

You can deploy this as a Python app on platforms that support running a Python web process.

The app serves:

- the HTML files
- `sync-client.js`
- backend API routes under `/api/*`
- SQLite-backed progress sync by sync key

## Cross-device progress

Open the home page and set a sync key.

- Use the same sync key on another device
- Open the same deployed app URL
- Your saved progress will load from the backend database

## Progress backup

Use the `Export Progress` and `Import Progress` buttons on the home page to back up or restore the synced progress bundle.
