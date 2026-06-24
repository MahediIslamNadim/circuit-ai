"""Pydantic models for circuit data"""
from pydantic import BaseModel
from typing import Optional, Any


class Component(BaseModel):
    ref: str
    part_name: str
    value: Optional[str] = None
    footprint: Optional[str] = None
    pins: Optional[Any] = None
    manufacturer: Optional[str] = None
    datasheet: Optional[str] = None
    # Extra fields returned by LLM
    part: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    role: Optional[str] = None
    quantity: Optional[int] = None
    priority: Optional[str] = None
    specs: Optional[Any] = None

    class Config:
        extra = "allow"


class Connection(BaseModel):
    from_ref: str
    from_pin: str = ""
    to_ref: str
    to_pin: str = ""
    net_name: Optional[str] = None
    # Extra fields returned by LLM
    signal: Optional[str] = None
    net_type: Optional[str] = None
    type: Optional[str] = None

    class Config:
        extra = "allow"


class CircuitJSON(BaseModel):
    title: str
    description: Optional[str] = None
    components: list[Component] = []
    connections: list[Connection] = []
    power_nets: list[str] = ["VCC", "GND"]


class CircuitRequest(BaseModel):
    prompt: str
    language: str = "auto"  # "bn", "en", "auto"


class CircuitResponse(BaseModel):
    success: bool
    circuit_json: CircuitJSON
    skidl_code: str
    error: Optional[str] = None
