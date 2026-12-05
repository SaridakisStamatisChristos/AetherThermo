import math
import pytest
from scipy.integrate import quad
from aetherthermo.cycles import otto,brayton,report
from aetherthermo.contracts import DomainError

def test_otto_equilibrium_paths_and_independent_work():
    cycle=otto()
    assert len(cycle["state_ids"])==4
    work=0.
    for leg in cycle["legs"]:
        a,b=leg["inlet"],leg["outlet"]
        assert leg["path"][0]==a and leg["path"][-1]==b
        if leg["kind"]=="adiabatic":
            assert all(math.isclose(x["s"],a["s"],abs_tol=1e-7) for x in leg["path"])
            work+=quad(lambda v:a["p"]*(a["v"]/v)**a["gamma"],a["v"],b["v"])[0]
        else:
            assert all(math.isclose(x["v"],a["v"],rel_tol=1e-12) for x in leg["path"])
    assert work==pytest.approx(cycle["net_work"],rel=1e-9)
    assert all(r["passed"] for r in cycle["residuals"])

def test_brayton_irreversible_paths_and_topology_rejection():
    reversible=brayton()
    assert all("path" in l for l in reversible["legs"])
    actual=brayton(eta_c=.8,eta_t=.85)
    assert "path" not in actual["legs"][0] and "path" not in actual["legs"][2]
    with pytest.raises(DomainError):
        report("brayton",actual["states"],list(reversed(actual["legs"])))
    actual["legs"][0]["work"]+=1000
    with pytest.raises(DomainError):
        report("brayton",actual["states"],actual["legs"])
