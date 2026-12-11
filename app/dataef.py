"""Public DataEF 2025 administrative hierarchy import."""

import argparse
import csv
import io
from datetime import date
from pathlib import Path

import httpx
from sqlalchemy.orm import Session

from app.core import engine, execute

DATASETS = {
    "province": ("pd_66a8603700604c000123e144", 2),
    "district": ("pd_66a8603800604c000123e145", 4),
    "commune": ("pd_66a8603900604c000123e146", 6),
}
PORTAL = "https://data.mef.gov.kh"


def records(level, content, source_date):
    dataset, size = DATASETS[level]
    result = {}
    # Remove the CSV byte-order mark and read the exported administrative records.
    for row in csv.DictReader(io.StringIO(content.lstrip("\ufeff\r\n"))):
        code = row[f"{level}_code"].strip()
        names = [row[f"{level}_{locale}"].strip() for locale in ("en", "kh")]
        # Validate administrative codes and reject duplicate or incomplete records.
        if (
            len(code) != size
            or not code.isascii()
            or not code.isdigit()
            or code in result
            or not all(names)
        ):
            raise ValueError(f"Invalid DataEF {level} record")
        result[code] = {
            "code": code,
            "name_en": names[0],
            "name_km": names[1],
            "source_date": source_date,
            "source": f"{PORTAL}/datasets/{dataset}",
            "province": row["province_code"].strip(),
            "district": row.get("district_code", "").strip() or None,
        }
    if not result:
        raise ValueError(f"Empty DataEF {level} export")
    return result

# Validate province and district relationships before updating the database.
def refresh(data):
    if any(
        r["province"] not in data["province"]
        for r in (*data["district"].values(), *data["commune"].values())
    ):
        raise ValueError("DataEF hierarchy has unknown provinces")
    if any(r["district"] not in data["district"] for r in data["commune"].values()):
        raise ValueError("DataEF hierarchy has unknown districts")
    with Session(engine) as db:
        execute(db, "SELECT pg_advisory_xact_lock(4544)")
        for result in data.values():
            for row in result.values():
                execute(
                    db,
                    """
                    INSERT INTO places(code,name_en,name_km,province_code,district_code,source,source_date,fixture)
                    VALUES (:code,:name_en,:name_km,:province,:district,:source,:source_date,false)
                    ON CONFLICT (code) DO UPDATE SET name_en=excluded.name_en,name_km=excluded.name_km,
                    province_code=excluded.province_code,district_code=excluded.district_code,source=excluded.source,
                    source_date=excluded.source_date,fixture=false,refreshed_at=now()
                    WHERE places.fixture OR places.source_date<=excluded.source_date
                """,
                    **row,
                )
        db.commit()
    return {level: len(records) for level, records in data.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-date",
        required=True,
        type=date.fromisoformat,
        help="Publisher's revision date",
    )
    parser.add_argument(
        "--from-dir",
        type=Path,
        help="Directory with unchanged province.csv, district.csv, commune.csv",
    )
    args = parser.parse_args()
    data = {}
    for level, (dataset, _) in DATASETS.items():
        if args.from_dir:
            contents = (args.from_dir / f"{level}.csv").read_text(encoding="utf-8-sig")
        else:
            url = f"{PORTAL}/api/v1/public-datasets/{dataset}/file"
            contents = (
                httpx.get(url, timeout=45)
                .raise_for_status()
                .content.decode("utf-8-sig")
            )
        data[level] = records(level, contents, args.source_date)
    print(refresh(data))
