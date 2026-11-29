import os

os.environ.setdefault("SERVICE_NAME", "fleet")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://test:test@localhost/fleet_db"
)
