# AI-Enhanced Photo-Based Travel Recommendation System (`YatraLens`)

A modular Flask web application that identifies landmarks from uploaded photos or image URLs (with or without EXIF GPS metadata), discovers nearby destination clusters across India, blends friend ratings and preferences, and displays stays, food spots, bus routes, and interactive maps.

## Directory Structure

```text
Travel_Recommendation_System/
├── app.py                   # Flask app factory & HTTP routes
├── config.py                # SQLite/MySQL config, upload limits & scoring weights
├── requirements.txt
├── database/
│   ├── db_connection.py     # SQLAlchemy engine & session scope
│   ├── models.py            # 13 ORM models matching schema.sql
│   ├── schema.sql           # MySQL 8.0 DDL schema
│   └── seed_data.py         # Tirupati cluster + Indian Top-500 pilot seed
├── modules/
│   ├── authentication.py    # Registration, hashed password auth & route guard
│   ├── image_processing.py  # Pillow/OpenCV validation & SSRF-protected URL fetch
│   ├── geolocation.py       # EXIF GPS DMS parsing & Haversine distance
│   ├── ai_recognition.py    # Hybrid CLIP (optional GPU) + OpenCV visual matcher
│   ├── recommendation.py    # S = w1*I + w2*G + w3*P + w4*C cluster scoring
│   └── social_graph.py      # Friend requests, reviews & comparative sentiment
├── static/
│   ├── css/style.css        # Clean minimalist editorial design system
│   ├── js/script.js         # Upload dropzone, GPS opt-in, Leaflet maps & QR entry
│   ├── images/destinations/ # Reference destination illustrations
│   └── uploads/             # Validated user uploads
├── templates/               # 9 responsive Jinja2 templates
└── tests/
    └── test_app.py          # Automated verification suite
```

## Quick Start (Local Development)

1. Use Python 3.12 (pinned in `.python-version`) and install dependencies with `pip install -r requirements.txt`.
2. Start the server:
   ```powershell
   cd Travel_Recommendation_System
   python app.py
   ```
3. Open the printed local URL (default `http://127.0.0.1:5891`) in your browser.
   - Demo explorer login: `asha@travel.local` / `travel123` (or click **Use demo account** on `/login`).

## Render Deployment

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn --bind 0.0.0.0:$PORT 'app:create_app()'`

The ONNX CLIP index builder is optional and is skipped when its model files are not present. Gemini AI and the OpenCV image-processing path do not require those files.

For TiDB Cloud Serverless, set `DATABASE_URL` to a SQLAlchemy URL in the form `mysql+pymysql://USER:PASSWORD@HOST:4000/DATABASE`. URL-encode reserved characters in the username and password (for example, `@` as `%40`, `:` as `%3A`, and `/` as `%2F`); do not add raw credentials to source code or logs. The application uses PyMySQL with the certifi CA bundle and verifies both the server certificate and hostname over TLS.

Run `python -m database.db_connection` from the project root to check whether `DATABASE_URL` is configured and whether TiDB accepts a connection. The diagnostic prints only configuration-presence flags and a status, never credential values.

## Run Tests

```powershell
cd Travel_Recommendation_System
pytest -v
```

Leaflet is installed through npm and its browser assets are checked in under `static/vendor/leaflet` for Python-only deployments. After upgrading Leaflet, run `npm install` and `npm run build:leaflet` from the project root.