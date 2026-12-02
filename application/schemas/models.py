from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field

class Opening(BaseModel):
    kind: Literal["door", "window"] = "door"
    wall: Literal["north", "south", "east", "west"] = "south"
    offset: float = Field(ge=0, description="Distance from the left/bottom corner along the wall, metres")
    width: float = Field(gt=0)
    swing: Literal["in", "out", "sliding", "fixed"] = "in"

class Room(BaseModel):
    length: float = Field(gt=0, le=100)
    width: float = Field(gt=0, le=100)
    ceiling_height: float | None = Field(default=None, gt=0, le=20)
    openings: list[Opening] = Field(default_factory=list)

class Furniture(BaseModel):
    id: str
    name: str
    category: str = "Other"
    quantity: int = Field(default=1, ge=1, le=50)
    width: float = Field(gt=0, le=20)
    depth: float = Field(gt=0, le=20)
    height: float = Field(default=0.8, gt=0, le=20)
    colour: str = "Natural"
    material: str = ""
    style: str = ""
    image_path: str | None = None
    cutout_path: str | None = None
    notes: str = ""
    source_image_url: str | None = None
    source_license: str | None = None
    image_processing_status: str = "photo-only · original preserved"

class DesignRequest(BaseModel):
    style: str = "Contemporary"
    objective: str = "Preserve walking paths"
    instruction: str = ""
    clearance: float = Field(default=0.65, ge=0.3, le=2.0)
    seed: int = 41
