"""Renderer-independent, immutable scene contract."""
from dataclasses import dataclass
from .contracts import DomainError,integer

@dataclass(frozen=True)
class SceneSpec:
    kind:str="auto"
    width:int=1600
    height:int=900
    theme:str="dark"
    frame:int|None=None
    log_pressure:bool=False
    transparent:bool=False
    def __post_init__(self):
        integer(self.width,"width",320,3840);integer(self.height,"height",240,2160)
        if self.frame is not None:integer(self.frame,"frame",0,1000000)
        if type(self.log_pressure) is not bool or type(self.transparent) is not bool:raise DomainError("log_pressure must be boolean")
        if self.theme not in ("dark","light"):raise DomainError("unsupported theme")
        if self.kind not in ("auto","cycle-pv","cycle-ts","cycle-ph","field","profile","diagnostics","energy"):raise DomainError("unsupported scene")

