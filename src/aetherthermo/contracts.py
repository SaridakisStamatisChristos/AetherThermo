"""Strict SI contracts. Domain errors never imply a successful state."""
from dataclasses import dataclass, asdict
import hashlib
import json
import math
from typing import Mapping
from contextvars import ContextVar

ACTIVE_POLICY=ContextVar('thermo_policy',default=None)
ACTIVE_CANCEL=ContextVar('thermo_cancel',default=None)
def checkpoint():
    check=ACTIVE_CANCEL.get()
    if check is not None and check():raise DomainError('cancelled','CANCELLED')

class DomainError(ValueError):
    def __init__(self, message, code="INVALID_INPUT"):
        super().__init__(message)
        self.code = code

def number(x, name, positive=False, nonnegative=False):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise DomainError(f"{name} must be a finite number")
    try:
        x = float(x)
    except OverflowError as exc:
        raise DomainError(f"{name} overflows") from exc
    if not math.isfinite(x) or (positive and x <= 0) or (nonnegative and x < 0):
        raise DomainError(f"{name} outside domain")
    return x

def integer(x, name, lo, hi):
    if type(x) is not int or not lo <= x <= hi:
        raise DomainError(f"{name} must be integer in [{lo}, {hi}]", "RESOURCE_LIMIT")
    return x

def canonical(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")

def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()

def strict_loads(data,max_bytes=8_000_000):
    if len(data) > max_bytes:
        raise DomainError("JSON size limit", "RESOURCE_LIMIT")
    def pairs(items):
        out = {}
        for k, v in items:
            if k in out:
                raise DomainError(f"duplicate key: {k}")
            out[k] = v
        return out
    def invalid(x):
        raise DomainError(f"nonfinite JSON: {x}")
    try:
        result = json.loads(data, object_pairs_hook=pairs, parse_constant=invalid)
        canonical(result)
        return result
    except (ValueError, RecursionError, OverflowError) as exc:
        if isinstance(exc, DomainError):
            raise
        raise DomainError("invalid JSON") from exc

@dataclass(frozen=True)
class NumericalPolicy:
    rtol: float = 1e-8
    atol: float = 1e-6
    def __post_init__(self):
        number(self.rtol, "rtol", positive=True)
        number(self.atol, "atol", positive=True)
        if self.rtol > 1e-4 or self.atol > 1e-2:
            raise DomainError("tolerance exceeds admitted numerical policy")

@dataclass(frozen=True)
class FluidSpec:
    id: str = "Air"
    backend: str = "ideal"
    R: float = 287.
    cp: float = 1004.5
    T0: float = 300.
    p0: float = 100000.
    u0: float = 0.
    h0: float = 86100.
    s0: float = 0.
    reference_id: str = "air-demo-300K"
    def __post_init__(self):
        if self.backend == "ideal":
            if self.id != "Air":
                raise DomainError("only illustrative ideal air is admitted")
            for name in ("R","cp","T0","p0"):
                number(getattr(self,name),name,positive=True)
            for name in ("h0","u0","s0"):
                number(getattr(self,name),name)
            if self.cp <= self.R or not math.isclose(self.h0-self.u0,self.R*self.T0,rel_tol=1e-10,abs_tol=1e-6):
                raise DomainError("inconsistent ideal reference or heat capacity")
        elif self.backend == "IF97" and self.id == "Water" or self.backend == "HEOS" and self.id in ("Water","CO2","Nitrogen","R134a"):
            if self.reference_id != "provider-default":
                raise DomainError("real fluids require provider-default reference")
        else:
            raise DomainError("unsupported fluid/backend", "UNSUPPORTED_MODEL")
        if not isinstance(self.reference_id,str) or not self.reference_id:
            raise DomainError("reference ID required")

@dataclass(frozen=True)
class StateRequest:
    fluid: FluidSpec
    pair: tuple[tuple[str,float],tuple[str,float]]
    def __post_init__(self):
        if len(self.pair)!=2 or self.pair[0][0]==self.pair[1][0]:
            raise DomainError("two independent properties required")
        object.__setattr__(self,"pair",tuple(tuple(p) for p in self.pair))
        for key,val in self.pair:
            if key not in ("T","p","v","rho","h","s","Q"):
                raise DomainError("unknown property")
            number(val,key,positive=key in ("T","p","v","rho"))
            if key=="Q" and not 0<=val<=1:
                raise DomainError("quality outside [0,1]")

def residual(name, terms, units, policy=NumericalPolicy()):
    policy=ACTIVE_POLICY.get() or policy
    vals=[number(x,name) for x in terms]
    value=math.fsum(vals)
    scale=math.fsum(abs(x) for x in vals)
    tol=number(policy.atol+policy.rtol*scale,"residual tolerance",positive=True)
    return dict(name=name,value=value,scale=scale,tolerance=tol,units=units,passed=abs(value)<=tol)

def compatible(a,b):
    if a["fluid"] != b["fluid"]:
        raise DomainError("incompatible fluid or reference identities")
