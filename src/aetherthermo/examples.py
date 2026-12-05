"""Original synthetic editable templates; names are stable."""
import math
from .sdk import Experiment
WATER={"id":"Water","backend":"IF97","reference_id":"provider-default"}
CO2={"id":"CO2","backend":"HEOS","reference_id":"provider-default"}
def make(kind,parameters,title):
    return {"schema_version":"1.0","kind":kind,"parameters":parameters,"title":title,
            "sources":[{"id":"demo","locator":"builtin:"+title,"rights":"original-synthetic","notes":"Illustrative model, not measured data"}]}
TEMPLATES={
"ideal-state":make("state",{"pair":{"T":300.,"p":100000.}},"Ideal air state"),
"ideal-isotherm":make("closed_process",{"T":300.,"p":100000.,"ratio":2.,"kind":"isothermal"},"Isothermal expansion"),
"ideal-polytrope":make("closed_process",{"T":300.,"p":100000.,"ratio":.5,"kind":"polytropic","n":1.2},"Polytropic compression"),
"ideal-adiabatic":make("closed_process",{"T":300.,"p":100000.,"ratio":.5,"kind":"adiabatic"},"Adiabatic compression"),
"water-if97":make("state",{"pair":{"T":300.,"p":3000000.},"fluid":WATER},"IF97 reference state"),
"water-saturation":make("sweep",{"fixed":{"p":100000.},"axis":"Q","values":[0.,.25,.5,.75,1.],"fluid":WATER},"Water saturation"),
"co2-heos":make("state",{"pair":{"T":320.,"p":5000000.},"fluid":CO2},"Real carbon dioxide"),
"water-dome":make("saturation",{"T_K":[300.+5*i for i in range(65)],"fluid":WATER},"Water saturation dome"),
"otto":make("otto",{},"Air-standard Otto cycle"),
"brayton":make("brayton",{},"Air-standard Brayton cycle"),
"rankine":make("rankine",{},"Water Rankine cycle"),
"refrigeration":make("refrigeration",{},"R134a vapor compression"),
"composite-wall":make("resistance",{"T_left":400.,"T_right":300.,"layers":[{"L":.1,"k":1.},{"L":.05,"k":.1}]},"Composite wall"),
"cylindrical-wall":make("resistance",{"T_left":400.,"T_right":300.,"geometry":"cylinder","layers":[{"ri":.01,"ro":.02,"k":.1}]},"Cylindrical wall"),
"lumped-cooling":make("lumped",{"m":1.,"cp":1000.,"h":10.,"A":1.,"T0":400.,"T_inf":300.,"times":[10.*i for i in range(31)]},"Lumped body cooling"),
"slab-sine":make("slab",{"L":1.,"A":1.,"N":40,"k":1.,"rho":1.,"cp":1.,"dt":.0002,"times":[.005*i for i in range(21)],"left":{"kind":"dirichlet","T":300.},"right":{"kind":"dirichlet","T":300.},"initial":[300.+100.*40/math.pi*(math.cos(math.pi*i/40)-math.cos(math.pi*(i+1)/40)) for i in range(40)]},"Transient sine profile"),
"slab-insulated":make("slab",{"L":1.,"A":1.,"N":10,"k":1.,"rho":1.,"cp":1.,"dt":.001,"times":[.01*i for i in range(11)],"left":{"kind":"adiabatic"},"right":{"kind":"adiabatic"},"initial":[300.+5*i for i in range(10)]},"Insulated slab"),
"counterflow-exchanger":make("exchanger",{"C_h":200.,"C_c":100.,"UA":100.,"T_h":400.,"T_c":300.},"Counterflow heat exchanger"),
}
# Populate actual editable default arguments instead of displaying empty cycle forms.
import inspect
from .sdk import REGISTRY
for name in ("otto","brayton","rankine","refrigeration"):
    TEMPLATES[name]["parameters"]={k:p.default for k,p in inspect.signature(REGISTRY[name]).parameters.items() if k!="fluid" and p.default is not inspect.Parameter.empty and p.default is not None}
def template(name):
    if name not in TEMPLATES: raise KeyError("unknown template")
    from copy import deepcopy
    return Experiment.from_dict(deepcopy(TEMPLATES[name]))

# Invalid fixtures deliberately pass structural validation where possible so
# users can observe model-domain diagnostics through the normal run workflow.
INVALID_TEMPLATES={
    "negative-temperature":make("state",{"pair":{"T":-1.,"p":1e5}},"Invalid absolute temperature"),
    "ambiguous-saturation":make("state",{"fluid":WATER,"pair":{"T":373.1242958476665,"p":101325.}},"Ambiguous water saturation"),
    "reversed-otto-heat":make("otto",{"T3":310.},"Invalid Otto heat ordering"),
    "unstable-explicit-slab":make("slab",{"L":1.,"A":1.,"N":5,"k":1.,"rho":1.,"cp":1.,"initial":300.,"left":{"kind":"dirichlet","T":300.},"right":{"kind":"dirichlet","T":300.},"dt":.016,"times":[.02],"method":"forward"},"Unstable half-cell explicit step"),
    "invalid-efficiency":make("brayton",{"eta_c":0.},"Invalid compressor efficiency"),
    "reversed-exchanger":make("exchanger",{"C_h":100.,"C_c":100.,"UA":100.,"T_h":300.,"T_c":400.},"Invalid hot/cold inlet ordering"),
}
