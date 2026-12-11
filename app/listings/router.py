from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import AwareDatetime
from sqlalchemy.exc import IntegrityError

from app.core import actor, call, database, execute, internal, many, one, staff, uid
from app.listings.schemas import Bike, Branch, Maintenance
from app.listings.service import listing, save_bike, search

router = APIRouter()


@router.get("/places")
def places(q: str = Query("", max_length=100), db=Depends(database)):
    return many(
        db,
        """
        SELECT * FROM places WHERE code=:q OR name_en ILIKE :like OR name_km ILIKE :like
        ORDER BY length(code),name_en LIMIT 50
    """,
        q=q,
        like=f"%{q}%",
    )


@router.get("/listings")
def listings(
    request: Request,
    destination: str = Query("", max_length=100),
    kind: Literal["", "scooter", "motorbike", "bicycle"] = "",
    max_price: int = Query(100_000_000, ge=1),
    currency: Literal["USD", "KHR"] = "USD",
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
    db=Depends(database),
):
    # Ensure pickup and return dates are both provided and the return date is later.
    if (start is None) != (end is None) or (start and end <= start):
        raise HTTPException(422, "Enter a valid pickup and return range")
    return search(db, request, destination, kind, max_price, currency, start, end)


@router.get("/listings/{bike_id}")
def listing_detail(bike_id: str, request: Request, db=Depends(database)):
    return listing(db, bike_id, request)


@router.get("/internal/listings/{bike_id}", dependencies=[Depends(internal)])
def eligibility(bike_id: str, request: Request, db=Depends(database)):
    return listing(db, bike_id, request, eligibility=True)


@router.get("/shops/{tenant}/branches")
def branches(tenant: str, request: Request, db=Depends(database)):
    staff(actor(request), tenant)
    return many(
        db,
        "SELECT * FROM branches WHERE tenant_id=:tenant ORDER BY name",
        tenant=tenant,
    )


@router.post("/shops/{tenant}/branches", status_code=201)
def create_branch(tenant: str, body: Branch, request: Request, db=Depends(database)):
    staff(actor(request), tenant, ("owner",))
    # Verify that the selected administrative location exists before creating a branch.
    if not one(db, "SELECT code FROM places WHERE code=:code", code=body.place_code):
        raise HTTPException(422, "Select an administrative location")
    branch = uid()
    execute(
        db,
        "INSERT INTO branches VALUES (:id,:tenant,:name,:place_code,:address)",
        id=branch,
        tenant=tenant,
        **body.model_dump(),
    )
    db.commit()
    return {"id": branch}


@router.put("/shops/{tenant}/branches/{branch}")
def update_branch(
    tenant: str, branch: str, body: Branch, request: Request, db=Depends(database)
):
    # Only shop owners are authorized to register new bikes.
    staff(actor(request), tenant, ("owner",))
    if not one(db, "SELECT code FROM places WHERE code=:code", code=body.place_code):
        raise HTTPException(422, "Select an administrative location")
    updated = one(
        db,
        """
        UPDATE branches SET name=:name,place_code=:place_code,address=:address
        WHERE id=:id AND tenant_id=:tenant RETURNING id
    """,
        id=branch,
        tenant=tenant,
        **body.model_dump(),
    )
    if not updated:
        raise HTTPException(404, "Branch not found")
    db.commit()
    return updated


@router.get("/shops/{tenant}/bikes")
def bikes(tenant: str, request: Request, db=Depends(database)):
    staff(actor(request), tenant)
    return many(
        db, "SELECT * FROM bikes WHERE tenant_id=:tenant ORDER BY name", tenant=tenant
    )


@router.post("/shops/{tenant}/bikes", status_code=201)
def create_bike(tenant: str, body: Bike, request: Request, db=Depends(database)):
    staff(actor(request), tenant, ("owner",))
    return save_bike(db, request, tenant, uid(), body, True)


@router.put("/shops/{tenant}/bikes/{bike_id}")
def update_bike(
    tenant: str, bike_id: str, body: Bike, request: Request, db=Depends(database)
):
    staff(actor(request), tenant, ("owner",))
    try:
        return save_bike(db, request, tenant, bike_id, body, False)
    except IntegrityError:
        raise HTTPException(409, "Registration already exists") from None


@router.post("/shops/{tenant}/bikes/{bike_id}/maintenance", status_code=201)
def maintenance(
    tenant: str, bike_id: str, body: Maintenance, request: Request, db=Depends(database)
):
    user = actor(request)
    staff(user, tenant)
    if not one(
        db,
        "SELECT id FROM bikes WHERE id=:id AND tenant_id=:tenant",
        id=bike_id,
        tenant=tenant,
    ):
        raise HTTPException(404, "Bike not found")
    db.rollback()
    return call(
        "booking",
        "POST",
        "/internal/maintenance",
        request,
        json={
            **body.model_dump(mode="json"),
            "bike_id": bike_id,
            "tenant_id": tenant,
            "actor_id": user["id"],
        },
    )


@router.delete("/shops/{tenant}/bikes/{bike_id}/maintenance/{block}")
def remove_maintenance(tenant: str, bike_id: str, block: str, request: Request):
    staff(actor(request), tenant)
    return call(
        "booking",
        "DELETE",
        f"/internal/maintenance/{tenant}/{bike_id}/{block}",
        request,
    )


@router.get("/shops/{tenant}/bikes/{bike_id}/maintenance")
def maintenance_blocks(tenant: str, bike_id: str, request: Request):
    staff(actor(request), tenant)
    return call("booking", "GET", f"/internal/maintenance/{tenant}/{bike_id}", request)


@router.get(
    "/internal/media/{tenant}/{bike_id}/{file_id}", dependencies=[Depends(internal)]
)
def media_access(
    tenant: str, bike_id: str, file_id: str, request: Request, db=Depends(database)
):
    bike = one(
        db,
        "SELECT published,images FROM bikes WHERE id=:id AND tenant_id=:tenant",
        id=bike_id,
        tenant=tenant,
    )
    db.rollback()
    if not bike:
        raise HTTPException(404, "Bike not found")
    if (
        bike["published"]
        and file_id in bike["images"]
        and call("identity", "GET", f"/shops/{tenant}/status", request)["status"]
        == "approved"
    ):
        return {"public": True}
    staff(actor(request), tenant, ("owner",))
    return {"public": False}


@router.get(
    "/internal/media-target/{tenant}/{bike_id}", dependencies=[Depends(internal)]
)
def media_target(tenant: str, bike_id: str, request: Request, db=Depends(database)):
    staff(actor(request), tenant, ("owner",))
    if not one(
        db,
        "SELECT id FROM bikes WHERE id=:id AND tenant_id=:tenant",
        id=bike_id,
        tenant=tenant,
    ):
        raise HTTPException(404, "Bike not found")
    return {"allowed": True}


@router.get(
    "/internal/media-reference/{tenant}/{bike_id}/{file_id}",
    dependencies=[Depends(internal)],
)
def media_reference(tenant: str, bike_id: str, file_id: str, db=Depends(database)):
    item = one(
        db,
        "SELECT images FROM bikes WHERE id=:id AND tenant_id=:tenant",
        id=bike_id,
        tenant=tenant,
    )
    return {"attached": bool(item and file_id in item["images"])}
