import argparse
import csv
import io
import os
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.core import engine, execute

SOURCE = "https://data.mef.gov.kh/en/datasets/pd_66a8603900604c000123e146"


def import_places(content, source, source_date, fixture=False):
    records = {}
    for row in csv.DictReader(io.StringIO(content.lstrip("\ufeff"))):
        code = row["code"].strip()
        english, khmer = row["name_en"].strip(), row["name_km"].strip()
        if (
            not code.isascii()
            or not code.isdigit()
            or not english
            or not khmer
            or code in records
        ):
            raise ValueError(f"Invalid or duplicate place record: {code}")
        records[code] = {
            "code": code,
            "name_en": english,
            "name_km": khmer,
            "province_code": row.get("province_code", "").strip() or None,
            "district_code": row.get("district_code", "").strip() or None,
        }
    if not records:
        raise ValueError("Location import is empty")
    with Session(engine) as db:
        execute(db, "SELECT pg_advisory_xact_lock(4544)")
        for row in records.values():
            execute(
                db,
                """
                INSERT INTO places(code,name_km,name_en,province_code,district_code,source,source_date,fixture)
                VALUES (:code,:name_km,:name_en,:province_code,:district_code,:source,:date,:fixture)
                ON CONFLICT (code) DO UPDATE SET name_km=excluded.name_km,name_en=excluded.name_en,
                province_code=excluded.province_code,district_code=excluded.district_code,
                source=excluded.source,source_date=excluded.source_date,fixture=excluded.fixture,refreshed_at=now()
                WHERE NOT excluded.fixture OR places.fixture
            """,
                **row,
                source=source,
                date=source_date,
                fixture=fixture,
            )
        db.commit()
    return len(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv")
    parser.add_argument("--source-date", required=True, type=date.fromisoformat)
    parser.add_argument("--fixture", action="store_true")
    args = parser.parse_args()
    if args.fixture and os.getenv("DEMO_MODE") != "true":
        parser.error("Demo mode is required for fixtures")
    location = urlparse(args.csv)
    if location.scheme == "https":
        if location.hostname != "data.mef.gov.kh":
            parser.error("Use a verified MEF URL or a downloaded and normalized CSV")
        content = httpx.get(args.csv, timeout=30).raise_for_status().text
    else:
        content = Path(args.csv).read_text(encoding="utf-8-sig")
    print(
        import_places(
            content,
            "MotoKh offline demo fixture" if args.fixture else SOURCE,
            args.source_date,
            args.fixture,
        )
    )
