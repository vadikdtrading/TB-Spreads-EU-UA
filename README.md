# DAM Top-Bottom 2/4 Spread Dashboard — Production MVP

Production-ready MVP for daily top-bottom spreads on day-ahead electricity prices in Ukraine and selected EU bidding zones.

## Features

- Live EU DAM prices via Energy-Charts `/price` API.
- Live Ukraine DAM hourly prices via OREE public hourly table.
- NBU EUR/UAH official FX conversion.
- TB2/TB4 spread calculation by local market day.
- 2h/4h BESS arbitrage proxy with configurable round-trip efficiency.
- Parquet cache with TTL to avoid hammering public sources.
- Streamlit UI, optional FastAPI endpoints, Docker, CI, healthcheck.

## Local run

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open: http://localhost:8501

## Docker run

```bash
docker compose up --build
```

Open: http://localhost:8501

## Preload cache

```bash
python collector.py --days 120 --zones DE-LU,PL,HU,RO,SK
```

## Optional API

```bash
uvicorn api:app --host 0.0.0.0 --port 8000
```

Swagger: http://localhost:8000/docs

## Environment variables

Copy `.env.example` to `.env` if needed. Main variables:

- `CACHE_TTL_HOURS_EU=6`
- `CACHE_TTL_HOURS_UA=6`
- `CACHE_TTL_HOURS_FX=24`
- `DEFAULT_DAYS=90`
- `DEFAULT_ZONES=DE-LU,PL,HU,RO,SK`
- `APP_PASSWORD=...` optional simple UI password

## Deploy options

### Streamlit Community Cloud

1. Push this folder to a GitHub repo.
2. Go to Streamlit Cloud.
3. Select `app.py` as the main file.
4. Add environment variables if needed.

### Azure Container Apps

Use the existing `Dockerfile` and `docker-compose.yml` as the basis for deployment. For production, mount persistent storage or use Blob Storage for `/app/cache`.

## Production notes

- Keep public-source requests cached.
- For enterprise use, run `collector.py` as a scheduled job and let the UI read from cache.
- Add SSO/reverse proxy authentication for internal company deployment.
- Public data source structures can change; OREE parser has tests but should be monitored.
