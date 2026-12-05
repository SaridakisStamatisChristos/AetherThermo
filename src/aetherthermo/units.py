"""Narrow explicit registry: absolute and difference temperatures are distinct."""
from .contracts import number, DomainError

UNITS={
"K":("temperature",1,0),"degC":("temperature",1,273.15),"degF":("temperature",5/9,273.15-32*5/9),
"delta_K":("temperature_difference",1,0),"delta_C":("temperature_difference",1,0),"delta_F":("temperature_difference",5/9,0),
"Pa":("pressure",1,0),"kPa":("pressure",1000,0),"bar":("pressure",100000,0),"MPa":("pressure",1000000,0),
"J/kg":("specific_energy",1,0),"kJ/kg":("specific_energy",1000,0),"J":("energy",1,0),"W":("power",1,0),
"kg":("mass",1,0),"m":("length",1,0),"s":("time",1,0),"m3/kg":("specific_volume",1,0),
"J/(kg K)":("specific_entropy",1,0),"kJ/(kg K)":("specific_entropy",1000,0)}
def convert(value, source, target):
    value=number(value,"quantity")
    if source not in UNITS or target not in UNITS:
        raise DomainError("unknown unit")
    d,a,b=UNITS[source]; e,c,f=UNITS[target]
    if d!=e:
        raise DomainError("dimension mismatch")
    si=number(value*a+b,"SI quantity",positive=d in ("temperature","pressure"))
    return number((si-f)/c,"converted quantity")
def gauge_to_absolute(value, ambient_pa):
    return number(number(value,"gauge Pa")+number(ambient_pa,"ambient Pa",positive=True),"absolute Pa",positive=True)
def mass_to_molar(value, molar_mass):
    return number(number(value,"mass basis")*number(molar_mass,"kg/mol",positive=True),"molar basis")

from dataclasses import dataclass
import numpy as np
UNITS.update({"kg/m3":("density",1,0),"kg/s":("mass_flow",1,0),"J/K":("entropy",1,0),
 "J/(mol K)":("molar_entropy",1,0),"J/mol":("molar_energy",1,0),"mol":("amount",1,0),
 "m/s":("velocity",1,0),"W/m2":("heat_flux",1,0),"W/(m K)":("conductivity",1,0),
 "W/(m2 K)":("film_coefficient",1,0),"K/W":("thermal_resistance",1,0),"W/K":("conductance",1,0)})
@dataclass(frozen=True)
class Quantity:
    value:float
    unit:str
    def __post_init__(self):
        if self.unit not in UNITS:raise DomainError("unknown unit")
        convert(self.value,self.unit,self.unit)
    def to(self,unit):return Quantity(convert(self.value,self.unit,unit),unit)
    def to_dict(self):return {"value":self.value,"unit":self.unit}

def convert_array(values,source,target):
    if source not in UNITS or target not in UNITS:raise DomainError("unknown unit")
    a=np.asarray(values)
    if a.dtype.kind not in "iuf" or a.size>1_000_000:raise DomainError("invalid numeric array")
    # Reject mixed booleans before NumPy coerces them to numbers.
    if isinstance(values,(list,tuple)):
        def inspect(x):
            if isinstance(x,(list,tuple)):
                for v in x:inspect(v)
            elif isinstance(x,(bool,np.bool_)):raise DomainError("boolean quantity")
        inspect(values)
    d,k,b=UNITS[source];e,l,m=UNITS[target]
    if d!=e:raise DomainError("dimension mismatch")
    with np.errstate(over="ignore",invalid="ignore"):
        si=a.astype(float)*k+b;out=(si-m)/l
    if not np.all(np.isfinite(si)&np.isfinite(out)) or d in ("temperature","pressure") and np.any(si<=0):raise DomainError("array outside domain")
    return out

def molar_to_mass(value,molar_mass):
    return number(number(value,"molar basis")/number(molar_mass,"kg/mol",positive=True),"mass basis")

def in_units(value,unit):
    """Accept an SI scalar or a dimension-checked Quantity, returning SI."""
    if isinstance(value,Quantity):return value.to(unit).value
    return number(value,unit)

def to_specific(value,mass):
    """Extensive energy/entropy divided by positive kg, never by mole."""
    if not isinstance(value,Quantity) or value.unit not in ("J","J/K"):raise DomainError("expected extensive energy or entropy")
    m=in_units(mass,"kg")
    return Quantity(value.value/number(m,"mass kg",positive=True),"J/kg" if value.unit=="J" else "J/(kg K)")

STATE_UNITS={"T":"K","p":"Pa","v":"m3/kg","rho":"kg/m3","h":"J/kg","s":"J/(kg K)","Q":"1"}
UNITS["1"]=("dimensionless",1,0)

def parse_state_quantity(key, text):
    """Parse bare SI or explicit unit suffix; retain the original value/unit."""
    import re
    if key not in STATE_UNITS:raise DomainError("unknown state property")
    match=re.fullmatch(r"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(.*?)\s*",text)
    if not match:raise DomainError("invalid quantity syntax")
    original=Quantity(float(match[1]),match[2] or STATE_UNITS[key])
    return original.to(STATE_UNITS[key]).value,original.to_dict()
