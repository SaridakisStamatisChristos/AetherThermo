"""Conservative constant-property thermal models, SI units."""
import math
import numpy as np
from scipy.sparse import diags
from scipy.sparse.linalg import factorized
from .contracts import DomainError, number, integer, residual, checkpoint

def resistance(T_left,T_right,layers,area=1.,geometry="plane",length=1.,h_left=None,h_right=None):
    a=number(area,"area",positive=True)
    number(T_left,"left T",positive=True);number(T_right,"right T",positive=True)
    if not 1<=len(layers)<=1000: raise DomainError("layer count")
    if geometry not in ("plane","cylinder"): raise DomainError("unknown geometry")
    R=[];areas=[];labels=[]
    if geometry=="cylinder":
        length=number(length,"length",positive=True)
        a_left=2*math.pi*number(layers[0]["ri"],"ri",positive=True)*length
        a_right=2*math.pi*number(layers[-1]["ro"],"ro",positive=True)*length
    else:a_left=a_right=a
    for h in (h_left,h_right):
        if h is not None:number(h,"convection coefficient",nonnegative=True)
    insulated_left=h_left==0;insulated_right=h_right==0
    if h_left is not None and not insulated_left: R.append(1/(h_left*a_left));labels.append("left film");areas.append([a_left,a_left])
    previous=None
    for layer in layers:
        k=number(layer["k"],"k",positive=True)
        if geometry=="plane": R.append(number(layer["L"],"L",positive=True)/(k*a));areas.append([a,a])
        else:
            ri=number(layer["ri"],"ri",positive=True); ro=number(layer["ro"],"ro",positive=True)
            if ro<=ri or (previous is not None and ri!=previous): raise DomainError("invalid radial layer")
            R.append(math.log1p((ro-ri)/ri)/(2*math.pi*k*number(length,"length",positive=True)));previous=ro;areas.append([2*math.pi*ri*length,2*math.pi*ro*length])
        labels.append("layer "+str(len(labels)+1))
        if "contact" in layer: R.append(number(layer["contact"],"contact K/W",nonnegative=True));labels.append("contact");areas.append([areas[-1][1]]*2)
    if h_right is not None and not insulated_right:R.append(1/(h_right*a_right));labels.append("right film");areas.append([a_right,a_right])
    if insulated_left or insulated_right:
        T=None if insulated_left and insulated_right else T_right if insulated_left else T_left
        return dict(resistances=R,temperatures=[T]*(len(R)+1),heat_rate=0.,heat_flux=[[0.,0.] for _ in areas],resistance_labels=labels,insulated=True,warnings=["Insulated boundary; internal temperature undefined if both boundaries insulated"],residuals=[])
    q=(T_left-T_right)/math.fsum(R)
    temperatures=[T_left]+[T_left-q*math.fsum(R[:i+1]) for i in range(len(R))]
    return dict(resistances=R,temperatures=temperatures,heat_rate=q,heat_flux=[[q/x for x in pair] for pair in areas],resistance_labels=labels,residuals=[residual("boundary T",[temperatures[-1],-T_right],"K")])

def lumped(m,cp,h,A,T0,T_inf,times,Qgen=0.,Lc=None,k=None,acknowledge_biot=False):
    C=number(m,"m",positive=True)*number(cp,"cp",positive=True)
    G=number(h,"h",nonnegative=True)*number(A,"A",nonnegative=True)
    T0=number(T0,"T0",positive=True);T_inf=number(T_inf,"ambient",positive=True)
    Qgen=number(Qgen,"generation")
    if not 1<=len(times)<=10001: raise DomainError("time count","RESOURCE_LIMIT")
    t=np.array([number(x,"time",nonnegative=True) for x in times])
    if np.any(np.diff(t)<=0): raise DomainError("times must strictly increase")
    if G:
        # Avoid Qgen/G overflow and cancellation for small conductance.
        z=G*t/C
        phi=np.ones_like(z)
        np.divide(-np.expm1(-z),z,out=phi,where=z!=0)
        rate=(Qgen-G*(T0-T_inf))/C
        T=T0+rate*t*phi
        # Independent analytic integral of net heat input.
        heat=(Qgen-G*(T0-T_inf))*t*phi
    else:
        T=T0+Qgen*t/C;heat=Qgen*t
    if not np.all(np.isfinite(T)&(T>0)): raise DomainError("invalid absolute temperature","OUT_OF_DOMAIN")
    storage=C*(T-T0)
    bi=None if Lc is None or k is None else h*number(Lc,"Lc",positive=True)/number(k,"k",positive=True)
    if bi is not None and bi>.1 and not acknowledge_biot:raise DomainError("Bi > 0.1: acknowledge lumped-model limitation","NOT_QUALIFIED")
    checks=[residual("lumped energy",[float(q),-float(u)],"J") for q,u in zip(heat,storage)]
    return dict(times=t.tolist(),T=T.tolist(),heat=heat.tolist(),storage=storage.tolist(),tau=C/G if G else None,Bi=bi,warnings=["Bi > 0.1: lumped assumption questionable"] if bi is not None and bi>.1 else [],residuals=checks)

def exchanger(C_h,C_c,UA,T_h,T_c,configuration="counterflow"):
    ch=number(C_h,"C_h",positive=True);cc=number(C_c,"C_c",positive=True)
    ua=number(UA,"UA",nonnegative=True);th=number(T_h,"hot T",positive=True);tc=number(T_c,"cold T",positive=True)
    if th<tc: raise DomainError("hot inlet colder than cold inlet")
    cm=min(ch,cc);r=cm/max(ch,cc);ntu=ua/cm
    if configuration=="parallel": e=-math.expm1(-ntu*(1+r))/(1+r)
    elif configuration=="counterflow":
        if r==1: e=ntu/(1+ntu)
        else:
            z=-math.expm1(-ntu*(1-r));e=z/((1-r)+r*z)
    else: raise DomainError("unknown exchanger configuration")
    q=e*cm*(th-tc);ho=th-q/ch;co=tc+q/cc
    d1,d2=(th-co,ho-tc) if configuration=="counterflow" else (th-tc,ho-co)
    lm=None
    if min(d1,d2)>0:
        lo,hi=sorted((d1,d2))
        lm=lo if hi==lo else (hi-lo)/math.log1p((hi-lo)/lo)
    checks=[residual("hot duty",[q,-ch*(th-ho)],"W"),residual("cold duty",[q,-cc*(co-tc)],"W")]
    if lm is not None: checks.append(residual("UA LMTD",[q,-ua*lm],"W"))
    if not 0<=e<=1 or min(d1,d2)<0: raise DomainError("invalid exchanger result","NOT_QUALIFIED")
    # Exact constant-capacity solution in normalized conductance coordinate.
    x=np.linspace(0,1,65)
    if configuration=="parallel":
        rate=ua*(1/ch+1/cc)
        delta=(th-tc)*np.exp(-rate*x)
        partial=(th-tc)*(-np.expm1(-rate*x))/(1/ch+1/cc)
        hot=th-partial/ch;cold=tc+partial/cc
    else:
        rate=ua*(1/cc-1/ch)
        # Integrate temperature difference from the larger stable terminal.
        if rate>=0:
            delta=d2*np.exp(-rate*(1-x))
            integral=d2*x if rate==0 else d2*np.exp(-rate*(1-x))*(-np.expm1(-rate*x))/rate
        else:
            delta=d1*np.exp(rate*x)
            integral=d1*np.expm1(rate*x)/rate
        hot=th-ua*integral/ch;cold=hot-delta
    if not np.all(np.isfinite(hot)&np.isfinite(cold)) or not np.all(hot>=cold-1e-8):raise DomainError("exchanger profile failed","NUMERICAL_FAILURE")
    checks.extend([residual("hot profile endpoint",[float(hot[-1]),-ho],"K"),residual("cold profile endpoint",[float(cold[-1]),-(tc if configuration=="counterflow" else co)],"K")])
    return dict(effectiveness=e if th!=tc else None,model_effectiveness=e,NTU=ntu,C_r=r,heat_rate=q,T_hot_out=ho,T_cold_out=co,terminal_differences=[d1,d2],LMTD=lm,residuals=checks,configuration=configuration,profile={"coordinate":x.tolist(),"hot_K":hot.tolist(),"cold_K":cold.tolist(),"basis":"normalized cumulative UA; constant heat capacity rates, no losses"})

def slab(L,A,N,k,rho,cp,initial,left,right,dt,times,method="backward",source=0.,auto=False):
    L=number(L,"L",positive=True);A=number(A,"A",positive=True);N=integer(N,"N",1,2000)
    k=number(k,"k",positive=True);rho=number(rho,"rho",positive=True);cp=number(cp,"cp",positive=True)
    dt=number(dt,"dt",positive=True);source=number(source,"source")
    if method not in ("forward","backward"): raise DomainError("unknown time method")
    if not 1<=len(times)<=2000 or len(times)*N>1_000_000: raise DomainError("output budget","RESOURCE_LIMIT")
    times=[number(t,"time",nonnegative=True) for t in times]
    if any(b<=a for a,b in zip(times,times[1:])): raise DomainError("times must increase")
    dx=L/N;C=rho*cp*A*dx;g=k*A/dx
    diag=np.zeros(N);diag[:-1]+=g;diag[1:]+=g
    b=np.full(N,source*A*dx)
    boundary=[]
    for i,bc in [(0,left),(N-1,right)]:
        kind=bc["kind"]; G=const=0.
        if kind=="dirichlet": G=2*g;const=G*number(bc["T"],"boundary T",positive=True)
        elif kind=="neumann": const=-A*number(bc["flux"],"outward flux")
        elif kind=="robin":
            h=number(bc["h"],"h",nonnegative=True); T=number(bc["T"],"ambient",positive=True)
            G=0. if not h else 1/(1/(2*g)+1/(h*A));const=G*T
        elif kind!="adiabatic": raise DomainError("unknown boundary kind")
        diag[i]+=G;b[i]+=const;boundary.append((i,G,const))
    maxrate=float(max(diag))/C
    if method=="forward" and dt*maxrate>1:
        if not auto: raise DomainError("explicit timestep unstable")
        dt=1/maxrate
    if times[-1]/dt+len(times)>200000: raise DomainError("step budget","RESOURCE_LIMIT")
    K=diags([-g*np.ones(N-1),diag,-g*np.ones(N-1)],[-1,0,1],shape=(N,N),format="csc")
    if isinstance(initial,(int,float)): T=np.full(N,number(initial,"T initial",positive=True))
    elif len(initial)==N: T=np.array([number(x,"T initial",positive=True) for x in initial])
    else: raise DomainError("initial cell count")
    start=T.copy();t=0.;energy=0.;snap=[];checks=[];flux=[];scheme_flux=[];internal=[];last_flux=None;steps=0;last=None;solve=None
    for target in times:
        while t<target:
            checkpoint()
            step=min(dt,target-t)
            if step<=0 or t+step<=t: raise DomainError("time resolution exhausted","NUMERICAL_FAILURE")
            if method=="forward":
                level=T;new=T+step*(b-K@T)/C
            else:
                if step!=last: solve=factorized(K+diags(np.full(N,C/step),format="csc"));last=step
                new=solve(C/step*T+b);level=new
            if not np.all(np.isfinite(new)&(new>0)): raise DomainError("invalid slab temperature","NUMERICAL_FAILURE")
            last_flux=[float(v-G*level[i]) for i,G,v in boundary]
            energy+=step*(source*A*L+sum(last_flux))
            T=new;t=min(target,t+step);steps+=1
            if steps>200000: raise DomainError("step budget","RESOURCE_LIMIT")
        snap.append(T.tolist())
        flux.append([float(v-G*T[i]) for i,G,v in boundary])
        scheme_flux.append(last_flux if last_flux is not None else flux[-1])
        internal.append((g*(T[:-1]-T[1:])).tolist())
        checks.append(residual("slab energy",[energy,-C*float(np.sum(T-start))],"J"))
    return dict(times=times,x=((np.arange(N)+.5)*dx).tolist(),edges=np.linspace(0,L,N+1).tolist(),T=snap,
                boundary_inward_W=flux,last_step_boundary_inward_W=scheme_flux,interface_plus_x_W=internal,residuals=checks,method=method,actual_max_dt=dt,explicit_stability_limit_s=1/maxrate if maxrate else None,steps=steps)

def slab_refinement(parameters):
    """Compare two spatial resolutions at identical physical sample times.
    The coarse initial cell averages are conservatively split, not smoothed.
    The difference estimates resolution sensitivity, not a certified error.
    """
    args=dict(parameters)
    n=integer(args["N"],"coarse N",1,1000)
    coarse=slab(**args)
    fine_args=dict(args,N=2*n,dt=args["dt"]/4)
    if isinstance(args["initial"],(tuple,list,np.ndarray)):
        fine_args["initial"]=np.repeat(args["initial"],2).tolist()
    fine=slab(**fine_args)
    averaged=np.asarray(fine["T"]).reshape(len(fine["times"]),n,2).mean(axis=2)
    diff=averaged-np.asarray(coarse["T"])
    return {"times":coarse["times"],"coarse_N":n,"fine_N":2*n,
            "coarse_dt":coarse["actual_max_dt"],"fine_dt":fine["actual_max_dt"],
            "l2_K":np.sqrt(np.mean(diff**2,axis=1)).tolist(),
            "max_abs_K":np.max(np.abs(diff),axis=1).tolist(),
            "interpretation":"Two-grid sensitivity; not an exact solution or a convergence-order estimate"}
