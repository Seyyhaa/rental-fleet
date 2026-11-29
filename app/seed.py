import os
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from app.core import engine, execute
from app.import_places import import_places

if os.getenv("DEMO_MODE") != "true":
    raise SystemExit("Demo mode is required")

import_places(
    Path(__file__).with_name("places.fixture.csv").read_text(encoding="utf-8"),
    "MotoKh offline demo fixture",
    date(2026, 11, 28),
    fixture=True,
)
with Session(engine) as db:
    for place, tenant, branch, label in (
        ("12", "demo-shop", "phnom-penh", "Riverside pickup"),
        ("17", "demo-shop", "siem-reap", "Old Market pickup"),
        ("07", "demo-shop", "kampot", "Kampot riverside"),
        ("12", "other-shop", "other", "Wat Phnom pickup"),
    ):
        execute(
            db,
            "INSERT INTO branches VALUES (:id,:tenant,:label,:place,:address) ON CONFLICT DO NOTHING",
            id=branch,
            tenant=tenant,
            label=label,
            place=place,
            address=f"{label}, Cambodia",
        )
    for bike, tenant, branch, label, kind, rate, deposit in (
        (
            "demo-scooter",
            "demo-shop",
            "phnom-penh",
            "Vespa LX 150",
            "scooter",
            850,
            3000,
        ),
        (
            "demo-motorbike",
            "demo-shop",
            "siem-reap",
            "Royal Enfield Classic",
            "motorbike",
            1200,
            4000,
        ),
        (
            "demo-bicycle",
            "demo-shop",
            "kampot",
            "Trail Mountain Bike",
            "bicycle",
            650,
            1800,
        ),
        ("other-scooter", "other-shop", "other", "City Scooter", "scooter", 950, 2500),
    ):
        execute(
            db,
            """
            INSERT INTO bikes(id,tenant_id,branch_id,name,registration,kind,daily_minor,deposit_minor,
                              currency,terms,published)
            VALUES (:id,:tenant,:branch,:label,:id,:kind,:rate,:deposit,'USD',
                    'Bring identification at pickup. Helmet included. Return at the pickup branch.',true)
            ON CONFLICT DO NOTHING
        """,
            id=bike,
            tenant=tenant,
            branch=branch,
            label=label,
            kind=kind,
            rate=rate,
            deposit=deposit,
        )
    db.commit()
