import numpy as np
import pytest
from aetherthermo.batch import ideal_tp, exchanger_duty
from aetherthermo.contracts import FluidSpec,DomainError
from aetherthermo.properties import state
from aetherthermo.thermal import exchanger

def test_ideal_batch_scalar_equivalence():
    f=FluidSpec();T=np.linspace(200,1500,100000);p=np.linspace(1000,30e6,100000)
    b=ideal_tp(f,T,p);assert b.valid.all()
    for i in np.linspace(0,len(T)-1,101,dtype=int):
        s=state(f,T=T[i],p=p[i])
        for k,v in b.values.items():
            if s[k] is None:assert not b.defined[k][i]
            else:assert v[i]==pytest.approx(s[k],rel=1e-10,abs=1e-7)
    bad=ideal_tp(f,[300.,-1.,400.,float("nan")],[1e5]*4)
    assert bad.valid.tolist()==[True,False,True,False]
    with pytest.raises(DomainError):ideal_tp(f,[True],[1e5])

@pytest.mark.parametrize("configuration",["parallel","counterflow"])
def test_exchanger_batch_scalar_equivalence(configuration):
    ch=np.linspace(50,200,101);cc=np.full(101,125.);ua=np.linspace(0,200,101)
    th=np.full(101,400.);tc=np.full(101,300.)
    b=exchanger_duty(ch,cc,ua,th,tc,configuration);assert b.valid.all()
    for i in range(101):
        s=exchanger(ch[i],cc[i],ua[i],th[i],tc[i],configuration)
        for k,v in b.values.items():assert v[i]==pytest.approx(s[k],rel=1e-9,abs=1e-7)
    e=exchanger_duty([1,1],[1,1],[0,1],[300,200],[300,300])
    assert e.valid.tolist()==[True,False] and not e.defined["effectiveness"][0]
