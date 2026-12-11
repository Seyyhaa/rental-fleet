import json

from fastapi import HTTPException

from app.core import call, execute, many, one

PUBLIC_FIELDS = """
    b.id,b.tenant_id,b.name,b.kind,b.daily_minor,b.deposit_minor,b.currency,b.terms,b.images,
    r.name AS branch,r.address,p.code AS place_code,p.name_en AS place_en,p.name_km AS place_km,
    p.fixture AS place_fixture
"""
LISTINGS = """
    FROM bikes b JOIN branches r ON r.id=b.branch_id JOIN places p ON p.code=r.place_code
    LEFT JOIN places province ON province.code=p.province_code
    LEFT JOIN places district ON district.code=p.district_code
"""


def approved(tenant, request):
    # Only allow listings from shops that have completed the approval process.
    return (
        call("identity", "GET", f"/shops/{tenant}/status", request)["status"]
        == "approved"
    )


def listing(db, bike_id, request, eligibility=False):
    fields = PUBLIC_FIELDS + (",b.registration" if eligibility else "")
    result = one(
        db, f"SELECT {fields} {LISTINGS} WHERE b.id=:id AND b.published", id=bike_id
    )
    db.rollback()
    if not result or not approved(result["tenant_id"], request):
        raise HTTPException(404, "Listing unavailable")
    return result


def search(db, request, destination, kind, max_price, currency, start, end):
    result = many(
        db,
        f"""
        SELECT {PUBLIC_FIELDS} {LISTINGS} WHERE b.published
        AND (:destination='' OR p.code=:destination OR p.province_code=:destination
             OR p.district_code=:destination OR p.name_en ILIKE :like OR p.name_km ILIKE :like
             OR province.name_en ILIKE :like OR province.name_km ILIKE :like
             OR district.name_en ILIKE :like OR district.name_km ILIKE :like)
        AND (:kind='' OR b.kind=:kind) AND b.currency=:currency AND b.daily_minor<=:price
        ORDER BY b.daily_minor,b.id LIMIT 100
    """,
        destination=destination,
        like=f"%{destination}%",
        kind=kind,
        currency=currency,
        price=max_price,
    )
    db.rollback()
    # Collect unique shop IDs to avoid checking the same shop multiple times.
    shops = {bike["tenant_id"] for bike in result}
    eligible = {tenant for tenant in shops if approved(tenant, request)}
    result = [bike for bike in result if bike["tenant_id"] in eligible]
    # Check booking availability only when the customer provides a date range.
    if start and result:
        blocked = set(
            call(
                "booking",
                "POST",
                "/internal/availability",
                request,
                json={
                    "bike_ids": [bike["id"] for bike in result],
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                },
            )["blocked"]
        )
        result = [bike for bike in result if bike["id"] not in blocked]
    return result


def save_bike(db, request, tenant, bike_id, body, create):
    if len(set(body.images)) != len(body.images):
        raise HTTPException(422, "Listing images must be distinct")
    if body.images:
        call(
            "media",
            "POST",
            "/internal/validate",
            request,
            json={
                "ids": body.images,
                "tenant_id": tenant,
                "scope": "listing",
                "resource": bike_id,
            },
        )
    if not one(
        db,
        "SELECT 1 FROM branches WHERE id=:id AND tenant_id=:tenant",
        id=body.branch_id,
        tenant=tenant,
    ):
        raise HTTPException(404, "Branch not found")
    values = body.model_dump()
    values.update(id=bike_id, tenant=tenant, images=json.dumps(body.images))
    if create:
        result = execute(
            db,
            """
            INSERT INTO bikes (id,tenant_id,branch_id,name,registration,kind,daily_minor,deposit_minor,
                               currency,terms,published,images)
            VALUES (:id,:tenant,:branch_id,:name,:registration,:kind,:daily_minor,:deposit_minor,
                    :currency,:terms,:published,CAST(:images AS jsonb)) ON CONFLICT DO NOTHING
        """,
            **values,
        )
    else:
        result = execute(
            db,
            """
            UPDATE bikes SET branch_id=:branch_id,name=:name,registration=:registration,kind=:kind,
            daily_minor=:daily_minor,deposit_minor=:deposit_minor,currency=:currency,
            terms=:terms,published=:published,images=CAST(:images AS jsonb)
            WHERE id=:id AND tenant_id=:tenant
        """,
            **values,
        )
    if not result.rowcount:
        raise HTTPException(
            409 if create else 404,
            "Registration already exists" if create else "Bike not found",
        )
    db.commit()
    return {"id": bike_id}
