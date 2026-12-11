from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, model_validator


class Branch(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    place_code: str = Field(pattern=r"^\d{2,10}$")
    address: str = Field(min_length=3, max_length=240)


class Bike(BaseModel):
    branch_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=2, max_length=100)
    registration: str = Field(min_length=1, max_length=40)
    # Restrict bike categories to the supported vehicle types.
    kind: Literal["scooter", "motorbike", "bicycle"]
    # Prevent zero, negative, or excessively large daily rental prices.
    daily_minor: int = Field(gt=0, le=100_000_000)
    deposit_minor: int = Field(ge=0, le=100_000_000)
    currency: Literal["USD", "KHR"]
    terms: str = Field(min_length=5, max_length=2000)
    published: bool = False
    # Each bike listing can contain a maximum of six image references.
    images: list[str] = Field(default_factory=list, max_length=6)


class Maintenance(BaseModel):
    start: AwareDatetime
    end: AwareDatetime
    reason: str = Field(min_length=3, max_length=300)
    key: str = Field(min_length=10, max_length=64)

    # Ensure maintenance ends after it starts to prevent invalid time ranges.
    @model_validator(mode="after")
    def validate_dates(self):
        if self.end <= self.start:
            raise ValueError("End must follow start")
        return self
