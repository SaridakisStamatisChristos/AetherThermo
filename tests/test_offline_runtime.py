import socket
from aetherthermo.examples import TEMPLATES,template
from aetherthermo.sdk import run_experiment
def test_gallery_replay_without_network(monkeypatch):
    def blocked(*args,**kwargs):raise AssertionError("outbound connection attempted")
    monkeypatch.setattr(socket.socket,"connect",blocked)
    monkeypatch.setattr(socket,"create_connection",blocked)
    for name in TEMPLATES:
        a=run_experiment(template(name));b=run_experiment(template(name))
        assert a["qualified"],(name,a["status"])
        assert a["input_sha256"]==b["input_sha256"]
        assert a["values"]==b["values"]
