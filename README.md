# MotoKh Fleet

Independent FastAPI service. Owns `fleet_db` and its migrations. Set the variables listed in `.env.example` before starting.

```sh
python -m pip install -r requirements.lock
alembic upgrade head
uvicorn app.main:app --port 8002 --no-access-log
ruff check .
pytest -q
```

The service exposes `/health/live`, `/health/ready` and `/metrics`. APIs are versioned under `/v1`. See the sibling rental-global repository for integration and release instructions.

Use `python -m app.dataef --source-date 2026-09-24` to fetch the current pinned 2025 editions of the province, district and commune exports. Update the source date after reviewing source metadata on a future refresh. Pass `--from-dir` with the original files for offline reruns. Run `python -m app.seed` in demo mode for the synthetic catalog and small location fixture. The [DataEF terms](https://data.mef.gov.kh/terms-of-use) require attribution.
