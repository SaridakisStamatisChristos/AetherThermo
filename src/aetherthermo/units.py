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
