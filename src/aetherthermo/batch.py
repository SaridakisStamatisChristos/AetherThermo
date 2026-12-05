"""Bounded vector kernels. Invalid rows are retained; undefined values are masked."""
from dataclasses import dataclass
import numpy as np
from .contracts import FluidSpec, DomainError, checkpoint

@dataclass(frozen=True)
class Batch:
    values: dict[str, np.ndarray]
    valid: np.ndarray
    defined: dict[str, np.ndarray]

def _columns(*columns):
    sizes=[len(c) for c in columns]
    if not sizes or len(set(sizes))!=1 or not 1<=sizes[0]<=100000:
        raise DomainError("batch size/shape","RESOURCE_LIMIT")
    result=[]
    for c in columns:
        a=np.asarray(c)
        if a.ndim!=1 or a.dtype.kind not in "iuf":
            raise DomainError("batch requires numeric one-dimensional columns")
        if not isinstance(c,np.ndarray) and any(isinstance(v,(bool,np.bool_)) for v in c):
            raise DomainError("boolean batch input")
        result.append(a.astype(float,copy=False))
    return result

def _result(values, valid, undefined=()):
    for a in values.values():
        valid &= np.isfinite(a)
    out={k:np.where(valid,v,np.nan) for k,v in values.items()}
    for k in undefined:out[k]=np.full(valid.shape,np.nan)
    return Batch(out,valid,{k:valid & np.isfinite(v) for k,v in out.items()})

def ideal_tp(fluid: FluidSpec, temperatures, pressures) -> Batch:
    """T,p batch with the scalar ideal model domain and reference convention."""
    if fluid.backend!="ideal":raise DomainError("ideal batch requires ideal model")
    checkpoint()
    t,p=_columns(temperatures,pressures)
    valid=np.isfinite(t)&np.isfinite(p)&(t>=200)&(t<=1500)&(p>=1000)&(p<=30e6)
    T=np.where(valid,t,fluid.T0);P=np.where(valid,p,fluid.p0)
    R,cp=fluid.R,fluid.cp;cv=cp-R
    v=R*T/P
    h=fluid.h0+cp*(T-fluid.T0);u=fluid.u0+cv*(T-fluid.T0)
    s=fluid.s0+cp*(np.log(T)-np.log(fluid.T0))-R*(np.log(P)-np.log(fluid.p0))
    tol=1e-6+1e-10*(np.abs(h)+np.abs(u)+np.abs(P*v))
    valid &= np.abs(h-u-P*v)<=tol
    checkpoint()
    return _result(dict(T=T,p=P,v=v,rho=1/v,h=h,u=u,s=s,cp=np.full(t.shape,cp),cv=np.full(t.shape,cv),gamma=np.full(t.shape,cp/cv),dpdT_v=R/v,dpdv_T=-P/v),valid,("Q","vapor_volume_fraction"))

def exchanger_duty(hot_capacity,cold_capacity,conductance,hot_temperature,cold_temperature,configuration="counterflow") -> Batch:
    """Duty/outlet summary only, not the scalar solver's spatial profile."""
    checkpoint()
    ch,cc,ua,th,tc=_columns(hot_capacity,cold_capacity,conductance,hot_temperature,cold_temperature)
    valid=np.isfinite(ch)&np.isfinite(cc)&np.isfinite(ua)&np.isfinite(th)&np.isfinite(tc)&(ch>0)&(cc>0)&(ua>=0)&(tc>0)&(th>=tc)
    ch,cc,ua,th,tc=[np.where(valid,x,f) for x,f in zip((ch,cc,ua,th,tc),(1.,1.,0.,300.,300.))]
    with np.errstate(over="ignore",invalid="ignore",divide="ignore"):
        cm=np.minimum(ch,cc);r=cm/np.maximum(ch,cc);ntu=ua/cm
        if configuration=="parallel":e=-np.expm1(-ntu*(1+r))/(1+r)
        elif configuration=="counterflow":
            z=-np.expm1(-ntu*(1-r))
            e=np.divide(z,1-r+r*z,out=np.zeros_like(z),where=r!=1)
            e=np.where(r==1,ntu/(1+ntu),e)
        else:raise DomainError("unknown exchanger configuration")
        q=e*cm*(th-tc);ho=th-q/ch;co=tc+q/cc
        valid &= (e>=0)&(e<=1)&(np.minimum(th-co,ho-tc)>=0)
        if configuration=="parallel":valid &= ho>=co
        valid &= np.abs(q-ch*(th-ho))<=1e-6+1e-8*(np.abs(q)+np.abs(ch*(th-ho)))
        valid &= np.abs(q-cc*(co-tc))<=1e-6+1e-8*(np.abs(q)+np.abs(cc*(co-tc)))
    result=_result(dict(model_effectiveness=e,NTU=ntu,C_r=r,heat_rate=q,T_hot_out=ho,T_cold_out=co),valid)
    effectiveness=np.where(result.valid&(th!=tc),e,np.nan)
    result.values["effectiveness"]=effectiveness;result.defined["effectiveness"]=np.isfinite(effectiveness)
    checkpoint()
    return result
