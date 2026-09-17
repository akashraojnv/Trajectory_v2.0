
"""
==============================================================================
 ILI PIG TRAJECTORY RECONSTRUCTION  -  self-contained, target-blind
==============================================================================
Reconstructs an in-line-inspection pig's path from onboard sensors and outputs
a NED trajectory (~1 m spacing) plus the equivalent WGS84 lat/long/altitude.

USAGE
-----
  python reconstruct_trajectory.py --input  PATH_TO_INPUT_DIR
                                   [--target PATH_TO_TARGET_CSV]
                                   [--outdir OUTPUT_DIR]
                                   [--wheel-diameter 0.1266] [--counts-per-rev auto]
                                   [--leveling-tau 600] [--plot]

EXPECTED INPUT FILES (inside --input dir; column names are auto-detected)
  ins_data.csv            : time(s), accel x/y/z, gyro increments d_ang x/y/z
                            (or gyro rates gyro_x/y/z, converted with dt)
  odometer_1_data.csv     : time(s), odometer count   (3 wheels: _1/_2/_3)
  odometer_2_data.csv
  odometer_3_data.csv
  gps_magnetic_markers.csv: time(s), latitude(deg), longitude(deg), altitude(m)

OUTPUTS (in --outdir, default = --input)
  trajectory_ned.csv      : Time_s,Latitude,Longitude,Altitude_m,North_m,East_m,Down_m
  trajectory_latlon.csv   : Time_s,Latitude,Longitude,Altitude_m
  (if --target)  prints cross-track metrics
  (if --plot)    path_plan.png, altitude_comparison.png

TARGET-BLIND: the target CSV is used ONLY for scoring / plotting, never in the
reconstruction.  The reconstruction uses solely the IMU, odometers, surveyed
markers, and wheel parameters.

METHOD (see REPORT.md for full rationale)
  1. static pre-launch alignment (accel leveling + gyro bias)
  2. strapdown attitude (quaternion prefix-scan over all samples)
  3. complementary RE-LEVELING using the horizontal-travel prior  <-- key step
  4. heading = yaw-about-gravity with spin removed + Earth-rate comp
  5. robust 3-wheel odometer fusion -> along-track distance
  6. integrate distance along heading -> raw N/E
  7. per-segment similarity anchoring onto the surveyed markers
  8. marker-anchored grade-integrated altitude ; resample to ~1 m ; emit NED + geodetic
==============================================================================
"""
import os, sys, time, argparse, glob, re, json
import numpy as np
import pandas as pd
import vertical, pcto        # grade-based altitude (pignav Modules 8 & 7)

# -----------------------------------------------------------------------------
#  WGS84 geodesy  (hand-rolled; round-trips to machine precision)
# -----------------------------------------------------------------------------
_A = 6378137.0; _F = 1/298.257223563; _E2 = _F*(2-_F); _B = _A*(1-_F)
_EP2 = (_A*_A-_B*_B)/(_B*_B)

def geodetic_to_ecef(lat, lon, h):
    lat=np.radians(lat); lon=np.radians(lon); sl=np.sin(lat); cl=np.cos(lat)
    N=_A/np.sqrt(1-_E2*sl*sl)
    return np.stack([(N+h)*cl*np.cos(lon),(N+h)*cl*np.sin(lon),(N*(1-_E2)+h)*sl],axis=-1)

def ecef_to_geodetic(p):
    x,y,z=p[...,0],p[...,1],p[...,2]; lon=np.arctan2(y,x); r=np.hypot(x,y)
    th=np.arctan2(z*_A, r*_B); st=np.sin(th); ct=np.cos(th)
    lat=np.arctan2(z+_EP2*_B*st**3, r-_E2*_A*ct**3); sl=np.sin(lat)
    N=_A/np.sqrt(1-_E2*sl*sl); h=r/np.cos(lat)-N
    return np.degrees(lat),np.degrees(lon),h

def _enu_rot(lat0, lon0):
    lat=np.radians(lat0); lon=np.radians(lon0)
    sl=np.sin(lat); cl=np.cos(lat); so=np.sin(lon); co=np.cos(lon)
    return np.array([[-so,co,0],[-sl*co,-sl*so,cl],[cl*co,cl*so,sl]])

def geodetic_to_ned(lat, lon, h, lat0, lon0, h0):
    """True tangent-plane NED (N,E,D=-U)."""
    d=geodetic_to_ecef(lat,lon,h)-geodetic_to_ecef(lat0,lon0,h0)
    enu=d@_enu_rot(lat0,lon0).T
    return enu[...,1],enu[...,0],-enu[...,2]

def local_to_geodetic(N, E, Down, lat0, lon0, h0):
    """Inverse of the deliverable convention: N,E tangent-plane horizontal,
    Down=-(alt-h0).  Solves ENU-Up (Newton) so altitude round-trips exactly."""
    N=np.asarray(N,float); E=np.asarray(E,float); Down=np.asarray(Down,float)
    alt=h0-Down; R=_enu_rot(lat0,lon0); p0=geodetic_to_ecef(lat0,lon0,h0)
    U=alt-h0
    for _ in range(6):
        la,lo,hh=ecef_to_geodetic(p0+np.stack([E,N,U],axis=-1)@R)
        U=U+(alt-hh)
    la,lo,hh=ecef_to_geodetic(p0+np.stack([E,N,U],axis=-1)@R)
    return la,lo,alt

# -----------------------------------------------------------------------------
#  quaternion helpers (q = body->nav, [w,x,y,z])
# -----------------------------------------------------------------------------
def quat_mul(a,b):
    aw,ax,ay,az=a[...,0],a[...,1],a[...,2],a[...,3]
    bw,bx,by,bz=b[...,0],b[...,1],b[...,2],b[...,3]
    return np.stack([aw*bw-ax*bx-ay*by-az*bz, aw*bx+ax*bw+ay*bz-az*by,
                     aw*by-ax*bz+ay*bw+az*bx, aw*bz+ax*by-ay*bx+az*bw],axis=-1)

def dang_to_quat(d):
    ang=np.linalg.norm(d,axis=1); half=ang*0.5
    s=np.where(ang>1e-12, np.sin(half)/np.where(ang>1e-12,ang,1.0), 0.5)
    out=np.empty((len(d),4)); out[:,0]=np.cos(half)
    out[:,1]=d[:,0]*s; out[:,2]=d[:,1]*s; out[:,3]=d[:,2]*s
    return out

def prefix_quat(dq):
    """inclusive prefix product (Hillis-Steele): out[k]=dq[0]*...*dq[k]."""
    out=dq.copy(); n=len(dq); d=1
    while d<n:
        out=np.concatenate([out[:d], quat_mul(out[:-d], out[d:])],axis=0); d*=2
    return out

def rotate_vec(q,v):
    w,x,y,z=q[:,0],q[:,1],q[:,2],q[:,3]; vx,vy,vz=v
    tx=2*(y*vz-z*vy); ty=2*(z*vx-x*vz); tz=2*(x*vy-y*vx)
    return np.stack([vx+w*tx+(y*tz-z*ty), vy+w*ty+(z*tx-x*tz), vz+w*tz+(x*ty-y*tx)],axis=-1)

def align_quat(u,v):
    u=u/np.linalg.norm(u); v=v/np.linalg.norm(v); c=float(np.dot(u,v))
    if c>1-1e-9: return np.array([1.,0,0,0])
    if c<-1+1e-9:
        ax=np.cross(u,[1,0,0]);
        if np.linalg.norm(ax)<1e-6: ax=np.cross(u,[0,1,0])
        ax/=np.linalg.norm(ax); return np.array([0.,ax[0],ax[1],ax[2]])
    ax=np.cross(u,v); ax/=np.linalg.norm(ax); ang=np.arccos(np.clip(c,-1,1)); s=np.sin(ang/2)
    return np.array([np.cos(ang/2),ax[0]*s,ax[1]*s,ax[2]*s])

# -----------------------------------------------------------------------------
#  flexible column detection
# -----------------------------------------------------------------------------
def _find_legacy(cols, *keys):
    for c in cols:
        cl=c.lower().strip().lstrip('﻿')
        if all(k in cl for k in keys): return c
    return None

# Strict detector used by all loaders below.  This intentionally replaces the
# permissive legacy detector above: a bare "y" substring matched the y in
# "gyro", causing Auraiya's Gyro_Y channel to resolve to Gyro_X.
def _find(cols, *keys):
    aliases={
        'd_ang':('dang','deltaang','angularincrement'), 
        'gyro':('gyro','angularrate','omega'), 
        'acc':('acc','accelerometer','specificforce'),
        'time':('time','timestamp'), 'count':('count','tick','pulse','encoder'), 'lat':('lat',),
        'lon':('lon',), 'long':('long',), 'alt':('alt',),
        'height':('height',), 'north':('north',), 'east':('east',),
        'down':('down',),
    }
    axis=next((k.lower() for k in keys if k.lower() in ('x','y','z')),None)
    terms=[k.lower() for k in keys if k.lower() not in ('x','y','z')]
    for c in cols:
        cl=re.sub(r'[^a-z0-9]','',str(c).lower().strip().lstrip('\ufeff'))
        if not all(any(a in cl for a in aliases.get(k,(re.sub(r'[^a-z0-9]','',k),)))
                   for k in terms):
            continue
        if axis and not re.search(axis+r'(?:rad|rads|ms2|mps2|deg|degs)?$',cl):
            continue
        return c
    return None

def _csv_headers(path):
    try:
        return list(pd.read_csv(path,nrows=0).columns)
    except Exception:
        return []

def discover_input_files(input_dir):
    """Discover INS, marker and odometer CSVs from their columns."""
    if not os.path.isdir(input_dir):
        raise ValueError(f"input folder does not exist: {input_dir}")
    ins=[]; markers=[]; odometers=[]
    for path in sorted(glob.glob(os.path.join(input_dir,'*.csv'))):
        cols=_csv_headers(path)
        has_time=_find(cols,'time') is not None
        has_acc=all(_find(cols,'acc',a) is not None for a in ('x','y','z'))
        has_ang=all(_find(cols,'d_ang',a) is not None for a in ('x','y','z'))
        has_gyro=all(_find(cols,'gyro',a) is not None for a in ('x','y','z'))
        has_geo=(_find(cols,'lat') is not None and
                 (_find(cols,'lon') is not None or _find(cols,'long') is not None))
        has_count=_find(cols,'count') is not None
        if has_time and has_acc and (has_ang or has_gyro): ins.append(path)
        elif has_time and has_geo: markers.append(path)
        elif has_time and has_count: odometers.append(path)
    if len(ins)!=1:
        raise ValueError(f"expected one INS CSV, discovered {[os.path.basename(x) for x in ins]}")
    if len(markers)>1:
        # Reconstructed lat/lon deliverables may coexist in the input folder.
        # Survey marker files are normally the smallest geodetic time series and
        # often carry a label/name column.
        def marker_rank(path):
            cols=[str(c).lower() for c in _csv_headers(path)]
            has_label=any('label' in c or 'marker' in c or 'name' in c for c in cols)
            return (0 if has_label else 1,os.path.getsize(path))
        markers=[min(markers,key=marker_rank)]
    if len(markers)!=1:
        raise ValueError(f"expected one marker CSV, discovered {[os.path.basename(x) for x in markers]}")
    if not odometers:
        raise ValueError("no odometer CSV containing time and count columns was discovered")
    return dict(ins=ins[0],markers=markers[0],odometers=odometers)

def inspect_input(input_dir):
    """Fast input validation and summary for the CLI and GUI."""
    files=discover_input_files(input_dir)
    h=pd.read_csv(files['ins'],nrows=5000)
    tc=_find(h.columns,'time')
    tv=pd.to_numeric(h[tc],errors='coerce').dropna().to_numpy()
    dt=np.diff(tv); dt=dt[dt>0]
    markers=load_markers(files['markers'])
    return dict(
        input_dir=os.path.abspath(input_dir),
        ins_file=os.path.basename(files['ins']),
        marker_file=os.path.basename(files['markers']),
        odometer_files=[os.path.basename(x) for x in files['odometers']],
        marker_count=len(markers),
        run_start_s=float(markers.t.iloc[0]),
        run_end_s=float(markers.t.iloc[-1]),
        sample_hz=float(1/np.median(dt)) if len(dt) else None,
    )

def load_ins(path, log):
    head=pd.read_csv(path, nrows=5); cols=list(head.columns)
    tcol=_find(cols,'time')
    acc=[_find(cols,'acc',a) for a in ('x','y','z')]
    dang=[_find(cols,'d_ang',a) for a in ('x','y','z')]
    use_rate=False
    if any(c is None for c in dang):
        dang=[_find(cols,'gyro',a) for a in ('x','y','z')]; use_rate=True
    need=[tcol]+acc+dang
    if any(c is None for c in need):
        raise SystemExit(f"INS columns not found. have={cols}")
    log(f"  INS cols: time={tcol} acc={acc} gyro={'rate' if use_rate else 'incr'}{dang}")
    chunks=[]; n=0; t0=time.time()
    for ch in pd.read_csv(path, usecols=need, chunksize=2_000_000):
        chunks.append(ch[need].to_numpy(np.float64)); n+=len(ch)
        log(f"    read {n:,} rows  {time.time()-t0:.0f}s")
    a=np.concatenate(chunks)
    t=a[:,0]; acc_a=a[:,1:4]; gyr=a[:,4:7]
    if use_rate:                       # convert rate -> per-sample increment
        dt=np.empty_like(t); dt[1:]=np.diff(t); dt[0]=dt[1]; gyr=gyr*dt[:,None]
    return t, acc_a, gyr

def load_markers(path, duplicate_tolerance_m=0.25):
    m=pd.read_csv(path); cols=list(m.columns)
    tc=_find(cols,'time'); la=_find(cols,'lat'); lo=_find(cols,'lon') or _find(cols,'long')
    al=_find(cols,'alt') or _find(cols,'height')
    if any(c is None for c in (tc,la,lo,al)):
        raise SystemExit(f"marker columns not found. have={cols}")
    out=m[[tc,la,lo,al]].copy(); out.columns=['t','lat','lon','alt']
    out=out.apply(pd.to_numeric,errors='coerce').dropna().sort_values('t')
    rows=[]
    for tm,g in out.groupby('t',sort=True):
        if len(g)>1:
            n,e,_=geodetic_to_ned(g.lat.values,g.lon.values,g.alt.values,
                                  g.lat.iloc[0],g.lon.iloc[0],g.alt.iloc[0])
            if np.hypot(n,e).max()>duplicate_tolerance_m:
                raise ValueError(f"conflicting marker positions at t={tm}: "
                                 f"spread exceeds {duplicate_tolerance_m} m")
        rows.append([tm,g.lat.mean(),g.lon.mean(),g.alt.mean()])
    return pd.DataFrame(rows,columns=['t','lat','lon','alt'])

def load_odometer_distance(input_dir, t_grid, K, log, bin_dt=1.0, files=None, return_counts=False):
    files=files or discover_input_files(input_dir)['odometers']
    if not files: raise SystemExit("no odometer_*_data.csv found")
    log(f"  odometers: {[os.path.basename(f) for f in files]}")
    dist_edges=[]; tmax=t_grid[-1]
    for f in files:
        h=pd.read_csv(f,nrows=3); tc=_find(h.columns,'time'); cc=_find(h.columns,'count')
        o=pd.read_csv(f,usecols=[tc,cc]).to_numpy(np.float64)
        tmax=max(tmax,o[-1,0])
    edges=np.arange(0.0, tmax+bin_dt, bin_dt)
    for f in files:
        h=pd.read_csv(f,nrows=3); tc=_find(h.columns,'time'); cc=_find(h.columns,'count')
        o=pd.read_csv(f,usecols=[tc,cc]).to_numpy(np.float64)
        dist_edges.append(np.interp(edges, o[:,0], o[:,1], left=0.0, right=o[-1,1]))
    inc=np.clip(np.array([np.diff(d) for d in dist_edges]),0,None)
    scales=np.broadcast_to(np.asarray(K,dtype=float),(len(files),))
    Dedge=np.r_[0.0,np.cumsum(np.median(inc*scales[:,None],axis=0))]
    distance=np.interp(t_grid,edges,Dedge)
    return (distance,edges,inc) if return_counts else distance

def select_counts_per_rev(D_counts, t, markers, Nm, Em, requested, wheel_diam, log):
    """Choose the common 4/8-count encoder convention from marker geometry."""
    if requested not in (None,'auto'):
        cpr=float(requested)
        if cpr<=0: raise ValueError("counts-per-rev must be positive or 'auto'")
        return cpr
    raw=np.interp(markers.t.values,t,D_counts)
    count_span=raw[-1]-raw[0]
    chord_sum=np.hypot(np.diff(Nm),np.diff(Em)).sum()
    candidates=(1.0,2.0,4.0,8.0,16.0,32.0,64.0)
    lengths=[count_span*np.pi*wheel_diam/c for c in candidates]
    cpr=candidates[int(np.argmin(np.abs(np.log(np.maximum(lengths,1e-9)/chord_sum))))]
    log("  encoder auto-select: chord %.3f km, candidates %s -> %.0f counts/rev"%(
        chord_sum/1000, ", ".join(f"{c:g}:{v/1000:.3f}km" for c,v in zip(candidates,lengths)), cpr))
    return cpr

# -----------------------------------------------------------------------------
#  attitude + re-leveling
# -----------------------------------------------------------------------------
def build_attitude(t, acc, dang, t_launch, log):
    # auto static window: lowest gyro-norm std over 30 s, preferring pre-launch
    positive_dt=np.diff(t); positive_dt=positive_dt[positive_dt>0]
    if not len(positive_dt): raise ValueError("INS time must be strictly increasing")
    dt=float(np.median(positive_dt))
    W=max(100,int(round(30.0/dt)))
    gn=np.linalg.norm(dang,axis=1)
    pre=np.searchsorted(t,t_launch)
    search_hi=max(pre-W, W+1) if pre>2*W else len(t)-W
    best=None
    for s in range(0, search_hi, max(1,W//6)):
        v=gn[s:s+W].std()
        if best is None or v<best[1]: best=(s,v)
    s0=best[0]
    amean=acc[s0:s0+W].mean(0); bias=dang[s0:s0+W].mean(0)
    log(f"  static window: t={t[s0]:.0f}s std={best[1]:.1e} |g|={np.linalg.norm(amean):.3f}")
    q0=align_quat(amean/np.linalg.norm(amean), np.array([0,0,-1.0]))   # body up -> nav up
    dq=dang_to_quat(dang-bias)
    q_bn=quat_mul(q0[None,:], prefix_quat(dq))
    q_bn/=np.linalg.norm(q_bn,axis=1,keepdims=True)
    return q_bn, bias, dict(static_start_s=float(t[s0]), static_end_s=float(t[min(s0+W-1,len(t)-1)]), alignment_q=q0)

def relevel(q_bn, nb, tau, dt_s=0.01, step=None, log=print):
    """Complementary correction: drive travel-axis elevation to 0 (horizontal-travel
    prior).  Bleeds off slow pitch/roll drift without altering heading."""
    step=step or max(1,int(round(1.0/dt_s)))
    k=(step*dt_s)/tau; idx=np.arange(0,len(q_bn),step); C=np.array([1.,0,0,0])
    Csave=np.empty((len(idx),4))
    for n,j in enumerate(idx):
        q=quat_mul(C[None,:],q_bn[j:j+1])[0]; tn=rotate_vec(q[None,:],nb)[0]
        elev=np.arcsin(np.clip(-tn[2],-1,1)); az=np.arctan2(tn[1],tn[0])
        axis=np.array([np.sin(az),-np.cos(az),0.0]); ang=k*elev; sn=np.sin(ang/2)
        dC=np.array([np.cos(ang/2),axis[0]*sn,axis[1]*sn,axis[2]*sn])
        C=quat_mul(dC[None,:],C[None,:])[0]; C/=np.linalg.norm(C); Csave[n]=C
    full=np.empty((len(q_bn),4))
    for c in range(4): full[:,c]=np.interp(np.arange(len(q_bn)),idx,Csave[:,c])
    full/=np.linalg.norm(full,axis=1,keepdims=True)
    q=quat_mul(full,q_bn); q/=np.linalg.norm(q,axis=1,keepdims=True)
    axn=rotate_vec(q,nb)
    log(f"  re-leveled travel-axis |elev| deg: mean {np.degrees(np.abs(np.arcsin(np.clip(-axn[:,2],-1,1)))).mean():.2f}")
    return q

# -----------------------------------------------------------------------------
#  main reconstruction
# -----------------------------------------------------------------------------
def _travel_axis(forward_axis, dang, run):
    axes = {
        "+X": np.array([1., 0., 0.]), "+Y": np.array([0., 1., 0.]),
        "-X": np.array([-1., 0., 0.]), "-Y": np.array([0., -1., 0.]),
    }
    if forward_axis == "auto":
        axis = dang[run][::200].mean(0)
        norm = np.linalg.norm(axis)
        if not np.isfinite(norm) or norm < 1e-12:
            raise ValueError("cannot infer IMU forward axis; select a body axis explicitly")
        return axis / norm
    if forward_axis not in axes:
        raise ValueError(f"IMU forward axis must be auto, +X, +Y, -X, or -Y: {forward_axis}")
    return axes[forward_axis]


def _earth_rate_latitude(latitude_deg, marker_latitude_deg):
    latitude = float(marker_latitude_deg if latitude_deg is None else latitude_deg)
    if not np.isfinite(latitude) or not -90.0 <= latitude <= 90.0:
        raise ValueError("launcher latitude must be between -90 and 90 degrees")
    return latitude


def reconstruct(input_dir, wheel_diam, counts_per_rev, tau, step_m, log,
                heading_refinement='marker-smooth', wheel_calibrations=None,
                latitude_deg=None, forward_axis='auto'):
    files=discover_input_files(input_dir)
    log("[1/6] loading IMU ..."); t,acc,dang=load_ins(files['ins'],log)
    m=load_markers(files['markers'])
    if len(m)<2: raise ValueError("at least two distinct marker timestamps are required")
    positive_dt=np.diff(t); positive_dt=positive_dt[positive_dt>0]
    if not len(positive_dt): raise ValueError("INS time column has no positive sample interval")
    dt=float(np.median(positive_dt))
    log(f"  discovered: INS={os.path.basename(files['ins'])}, "
        f"markers={os.path.basename(files['markers'])}, odometers={len(files['odometers'])}, "
        f"rate={1/dt:.3f} Hz")
    mt=m.t.values; t_lo,t_hi=mt[0],mt[-1]
    lat0,lon0,h0=float(m.lat.iloc[0]),float(m.lon.iloc[0]),float(m.alt.iloc[0])
    log(f"  markers: {len(m)}  run window {t_lo:.0f}..{t_hi:.0f}s  origin ({lat0:.5f},{lon0:.5f},{h0:.2f})")

    log("[2/6] strapdown attitude ..."); q_bn,bias,alignment=build_attitude(t,acc,dang,t_lo,log)
    run=(t>=t_lo)&(t<=t_hi)
    nb=_travel_axis(forward_axis,dang,run)
    earth_rate_latitude=_earth_rate_latitude(latitude_deg,lat0)
    log(f"  IMU forward axis: {forward_axis} -> {nb.tolist()}")
    log(f"  Earth-rate latitude: {earth_rate_latitude:.7f} deg")

    log("[3/6] re-leveling attitude (horizontal-travel prior) ...")
    q_bn=relevel(q_bn, nb, tau, dt_s=dt, log=log)

    log("[4/6] heading (yaw-about-gravity, spin removed, Earth-rate comp) ...")
    qc=q_bn.copy(); qc[:,1:]*=-1; g_b=rotate_vec(qc,np.array([0,0,1.0]))
    g_b=g_b-(g_b@nb)[:,None]*nb[None,:]; g_b/=np.linalg.norm(g_b,axis=1,keepdims=True)
    w=dang-bias[None,:]
    spin=w@nb; w_turn=w-spin[:,None]*nb[None,:]
    dpsi=np.einsum('ij,ij->i', w_turn, g_b)
    # determine heading handedness target-blind, from marker-chord turn directions
    Nm,Em,_=geodetic_to_ned(m.lat.values,m.lon.values,m.alt.values,lat0,lon0,h0)
    axis_sign=_heading_sign(t,dpsi,mt,Nm,Em)
    OMEGA=7.292115e-5
    dpsi=axis_sign*dpsi + OMEGA*np.sin(np.radians(earth_rate_latitude))*dt   # Earth-rate after sign fix
    heading=np.cumsum(dpsi)
    log(f"  heading handedness sign = {axis_sign:+d}")

    log("[5/6] odometer fusion -> distance ...")
    D_counts,edges,counts_inc=load_odometer_distance(input_dir,t,1.0,log,files=files['odometers'],return_counts=True)
    if wheel_calibrations is not None:
        expected={os.path.basename(path) for path in files['odometers']}
        if set(wheel_calibrations)!=expected:
            raise ValueError(f"wheel calibrations must match discovered odometers: {sorted(expected)}")
    if wheel_calibrations is None:
        counts_per_rev=select_counts_per_rev(D_counts,t,m,Nm,Em,counts_per_rev,wheel_diam,log)
        scales=np.full(len(files['odometers']),np.pi*wheel_diam/counts_per_rev)
    else:
        scales=[]
        for path,inc in zip(files['odometers'],counts_inc):
            diameter,cpr=wheel_calibrations[os.path.basename(path)]
            diameter=float(diameter)
            if diameter<=0: raise ValueError(f'wheel diameter must be positive: {path}')
            wheel_counts=np.interp(t,edges,np.r_[0.0,np.cumsum(inc)])
            cpr=select_counts_per_rev(wheel_counts,t,m,Nm,Em,cpr if cpr else 'auto',diameter,log)
            scales.append(np.pi*diameter/cpr)
            log(f'  {os.path.basename(path)}: diameter={diameter:.4f} m, counts/rev={cpr:g}')
        scales=np.asarray(scales)
    D=np.interp(t,edges,np.r_[0.0,np.cumsum(np.median(counts_inc*scales[:,None],axis=0))])
    log(f"  along-track distance MM-first..MM-last = {(np.interp(t_hi,t,D)-np.interp(t_lo,t,D))/1000:.3f} km")

    log("[6/6] integrate + anchor + resample ...")
    d_lo=np.interp(t_lo,t,D)
    i0=np.searchsorted(t,t_lo); i1=min(len(t),np.searchsorted(t,t_hi)+1)
    tw=t[i0:i1]; Dw=D[i0:i1]-d_lo; hw=heading[i0:i1]
    md=np.interp(mt,t,D)-d_lo
    if np.any(np.diff(md)<=0):
        raise ValueError("marker distances must be strictly increasing after marker consolidation")
    ds=np.diff(Dw,prepend=Dw[0])
    Nraw=np.cumsum(ds*np.cos(hw)); Eraw=np.cumsum(ds*np.sin(hw))
    if heading_refinement=='marker-smooth':
        hw=_marker_smooth_heading(hw,Dw,md,Nraw,Eraw,Nm,Em,log)
        Nraw=np.cumsum(ds*np.cos(hw)); Eraw=np.cumsum(ds*np.sin(hw))
    Nr=np.interp(md,Dw,Nraw); Er=np.interp(md,Dw,Eraw)
    if step_m is None or float(step_m) <= 0:
        s_raw=np.r_[Dw, md]
        to_raw=np.r_[tw, np.interp(md, Dw, tw)]
        No_raw=np.r_[Nraw, np.interp(md, Dw, Nraw)]
        Eo_raw=np.r_[Eraw, np.interp(md, Dw, Eraw)]
        order=np.argsort(s_raw, kind='mergesort')
        s_out=s_raw[order]; to=to_raw[order]; No=No_raw[order]; Eo=Eo_raw[order]
        log(f"  output spacing disabled: using {len(tw)} INS rows plus {len(md)} marker anchors")
    else:
        s_out=np.union1d(np.arange(0,Dw[-1]+1e-9,float(step_m)), md)
        No=np.interp(s_out,Dw,Nraw); Eo=np.interp(s_out,Dw,Eraw); to=np.interp(s_out,Dw,tw)
    seg=np.clip(np.searchsorted(md,s_out,side='right')-1,0,len(mt)-2)
    Nc=np.empty_like(No); Ec=np.empty_like(Eo); segment_scales=[]
    for i in range(len(mt)-1):
        sel=seg==i
        if not sel.any(): continue
        vrx,vry=Nr[i+1]-Nr[i],Er[i+1]-Er[i]; vsx,vsy=Nm[i+1]-Nm[i],Em[i+1]-Em[i]
        lr=np.hypot(vrx,vry)
        if lr<1e-9: Nc[sel],Ec[sel]=Nm[i],Em[i]; continue
        scale=np.hypot(vsx,vsy)/lr; segment_scales.append(float(scale)); ang=np.arctan2(vsy,vsx)-np.arctan2(vry,vrx)
        ca,sa=np.cos(ang),np.sin(ang); px=No[sel]-Nr[i]; py=Eo[sel]-Er[i]
        Nc[sel]=Nm[i]+scale*(ca*px-sa*py); Ec[sel]=Em[i]+scale*(sa*px+ca*py)
    # marker-anchored altitude via IMU grade integration (pignav Module 8),
    # the grade first optimized by grade-only PCTO (pignav Module 7, vertical
    # subset).  grade = sin(pitch) = -(travel axis Down-component in NAV); we
    # integrate it along arc length and anchor to surveyed marker elevations,
    # instead of splining altitude through the markers.  Horizontal N/E is
    # untouched.
    axn=rotate_vec(q_bn, nb)                 # travel axis in NAV (NED)
    grade_w=-axn[i0:i1, 2]                   # sin(pitch); +ve uphill
    grade_w=vertical.smooth_grade(grade_w)   # smooth GRADE (attitude is noisy)
    grade_out=np.interp(s_out, Dw, grade_w)  # onto the output distance axis
    agm_idx=np.searchsorted(s_out, md)       # md is exactly present in s_out
    agm_D=-(m.alt.values-h0)                 # surveyed Down at markers
    gopt=pcto.optimize_grade(s_out, grade_out, agm_idx, agm_D)
    nodes=vertical.reconstruct(s_out, gopt, agm_idx, m.alt.values)
    alt=np.array([nd.altitude for nd in nodes])
    Down=-(alt-h0)
    lat,lon,_=local_to_geodetic(Nc,Ec,Down,lat0,lon0,h0)
    out=pd.DataFrame({"Time_s":to,"Latitude":lat,"Longitude":lon,"Altitude_m":alt,
                      "North_m":Nc,"East_m":Ec,"Down_m":Down})
    stride=max(1,int(round(1.0/dt)))
    ai=np.unique(np.r_[np.arange(i0,i1,stride),i1-1])
    qa=q_bn[ai]; qw,qx,qy,qz=qa.T
    roll=np.arctan2(2*(qw*qx+qy*qz),1-2*(qx*qx+qy*qy))
    pitch=np.arcsin(np.clip(2*(qw*qy-qz*qx),-1,1))
    attitude=dict(t=t[ai],roll=roll,pitch=pitch,yaw=np.interp(t[ai],tw,hw))
    w,x,y,z=alignment.pop('alignment_q')
    alignment.update(roll_deg=float(np.degrees(np.arctan2(2*(w*x+y*z),1-2*(x*x+y*y)))),
                     pitch_deg=float(np.degrees(np.arcsin(np.clip(2*(w*y-z*x),-1,1)))))
    meta=dict(lat0=lat0,lon0=lon0,h0=h0,Nm=Nm,Em=Em,length_km=Dw[-1]/1000.0,
              gyro_bias_dph=(bias/dt*np.degrees(1)*3600).tolist(),
              alignment=alignment,segment_scales=segment_scales,attitude=attitude,
              forward_axis=forward_axis,travel_axis_body=nb.tolist(),
              earth_rate_latitude_deg=earth_rate_latitude)
    return out, meta

def _marker_smooth_heading(hw, distance, marker_distance, Nraw, Eraw, Nm, Em, log,
                           regularization=2.0):
    """Apply a smooth target-blind heading correction inferred from marker chords."""
    def wrap(x): return (x+np.pi)%(2*np.pi)-np.pi
    nr=np.interp(marker_distance,distance,Nraw)
    er=np.interp(marker_distance,distance,Eraw)
    observed=wrap(np.arctan2(np.diff(Em),np.diff(Nm))-
                  np.arctan2(np.diff(er),np.diff(nr)))
    # Absolute heading is arbitrary because every segment is marker-anchored.
    # Remove the circular center and solve only the shape-varying component.
    center=np.arctan2(np.sin(observed).mean(),np.cos(observed).mean())
    observed=wrap(observed-center)
    n=len(marker_distance)
    A=np.zeros((n-1,n))
    j=np.arange(n-1); A[j,j]=0.5; A[j,j+1]=0.5
    if n>=3:
        L=np.zeros((n-2,n))
        j=np.arange(n-2); L[j,j]=1; L[j,j+1]=-2; L[j,j+2]=1
        M=np.vstack([A,np.sqrt(regularization)*L,0.05*np.eye(n)])
        b=np.r_[observed,np.zeros(n-2+n)]
    else:
        M=A; b=observed
    knots=np.linalg.lstsq(M,b,rcond=None)[0]
    correction=np.interp(distance,marker_distance,knots,left=knots[0],right=knots[-1])
    log("  marker-smooth heading correction: RMS %.2f deg, max %.2f deg"%(
        np.degrees(np.sqrt(np.mean(correction**2))),np.degrees(np.max(np.abs(correction)))))
    return hw+correction

def _heading_sign(t, dpsi, mt, Nm, Em):
    """choose +/-1 so reconstructed per-segment turns agree with marker-chord turns."""
    def wrap(x): return (x+np.pi)%(2*np.pi)-np.pi
    if len(mt)<4: return 1
    idx=np.clip(np.searchsorted(t,mt),0,len(dpsi)-1)
    h=np.cumsum(dpsi)
    seg=[]
    for i in range(len(mt)-1):
        a,b=idx[i],idx[i+1]
        if b<=a: seg.append(0.0); continue
        seg.append(np.arctan2(np.sin(h[a:b]).mean(),np.cos(h[a:b]).mean()))
    seg=np.array(seg); chord=np.arctan2(np.diff(Em),np.diff(Nm))
    chord_turn=wrap(np.diff(chord)); gyro_turn=wrap(np.diff(seg))
    if np.std(chord_turn)<1e-12 or np.std(gyro_turn)<1e-12: return 1
    c=np.corrcoef(chord_turn,gyro_turn)[0,1]
    return 1 if (np.isnan(c) or c>=0) else -1

# -----------------------------------------------------------------------------
#  scoring (target read here ONLY) + structural checks + plots
# -----------------------------------------------------------------------------
def load_clean_target(target_csv, lat0, lon0, h0, gap_m=50.0):
    t=pd.read_csv(target_csv);
    nc=_find(t.columns,'north'); ec=_find(t.columns,'east'); dc=_find(t.columns,'down')
    if nc is not None and ec is not None:
        keep=[nc,ec]+([dc] if dc is not None else [])
        t=t[keep].copy()
        t.columns=['N','E']+(['down'] if dc is not None else [])
        for c in t.columns: t[c]=pd.to_numeric(t[c],errors='coerce')
        t=t.dropna(subset=['N','E']).reset_index(drop=True)
        N=t.N.to_numpy(); E=t.E.to_numpy()
        step=np.hypot(np.diff(N),np.diff(E)); brk=np.where(step>gap_m)[0]
        bnds=[0]+list(brk+1)+[len(t)]
        chunks=[np.c_[N[bnds[i]:bnds[i+1]],E[bnds[i]:bnds[i+1]]]
                for i in range(len(bnds)-1) if bnds[i+1]-bnds[i]>=2]
        t.attrs['target_kind']='ned'
        return chunks,t
    # detect lat/lon/alt columns
    la=_find(t.columns,'lat'); lo=_find(t.columns,'lon') or _find(t.columns,'long')
    al=_find(t.columns,'alt') or _find(t.columns,'height')
    if la is None:    # headerless or odd: assume first 3 columns are lat,lon,alt
        t=pd.read_csv(target_csv); t=t.iloc[:,:3]; t.columns=['lat','lon','alt']; la,lo,al='lat','lon','alt'
    t=t[[la,lo,al]].copy(); t.columns=['lat','lon','alt']
    for c in t.columns: t[c]=pd.to_numeric(t[c],errors='coerce')
    t=t.dropna(subset=['lat','lon']).reset_index(drop=True)
    t['alt']=t['alt'].fillna(t['alt'].median())
    N,E,_=geodetic_to_ned(t.lat.values,t.lon.values,t.alt.values,lat0,lon0,h0)
    P=np.c_[N,E]; step=np.hypot(np.diff(N),np.diff(E)); brk=np.where(step>gap_m)[0]
    bnds=[0]+list(brk+1)+[len(P)]
    chunks=[P[bnds[i]:bnds[i+1]] for i in range(len(bnds)-1) if bnds[i+1]-bnds[i]>=2]
    t.attrs['target_kind']='geodetic'
    return chunks, t

def cross_track(gen, chunks):
    from scipy.spatial import cKDTree
    allv=[]; owner=[]
    for ci,c in enumerate(chunks):
        for j in range(len(c)): allv.append(c[j]); owner.append((ci,j))
    allv=np.array(allv); _,idx=cKDTree(allv).query(gen)
    def segd(p,A,B):
        AB=B-A; L2=AB@AB
        if L2<1e-12: return np.hypot(p[0]-A[0],p[1]-A[1])
        tt=np.clip(((p-A)@AB)/L2,0,1); pr=A+tt*AB; return np.hypot(p[0]-pr[0],p[1]-pr[1])
    d=np.empty(len(gen))
    for gi,vi in enumerate(idx):
        ci,j=owner[vi]; c=chunks[ci]; best=np.inf
        if j>0:        best=min(best,segd(gen[gi],c[j-1],c[j]))
        if j<len(c)-1: best=min(best,segd(gen[gi],c[j],c[j+1]))
        d[gi]=best
    return d

def score(out, meta, target_csv, log):
    chunks,_=load_clean_target(target_csv, meta['lat0'],meta['lon0'],meta['h0'])
    d=cross_track(np.c_[out.North_m,out.East_m], chunks)
    log("CROSS-TRACK (m): mean %.2f  median %.2f  rms %.2f  p95 %.2f  max %.2f"%(
        d.mean(),np.median(d),np.sqrt((d*d).mean()),np.percentile(d,95),d.max()))
    return d

def structural_checks(out, meta, log):
    from scipy.spatial import cKDTree
    la,lo,hh=local_to_geodetic(out.North_m.values,out.East_m.values,out.Down_m.values,
                               meta['lat0'],meta['lon0'],meta['h0'])
    rt=max(np.abs(la-out.Latitude).max(),np.abs(lo-out.Longitude).max())
    mh=cKDTree(np.c_[out.North_m,out.East_m]).query(np.c_[meta['Nm'],meta['Em']])[0].max()
    seglen=np.hypot(np.diff(out.North_m),np.diff(out.East_m)).sum()/1000
    log("STRUCTURE: marker_hit_max %.4f m | roundtrip %.1e deg | Down[0] %.4f m | length %.3f km | rows %d"%(
        mh, rt, out.Down_m.iloc[0], seglen, len(out)))

def make_plots(out, meta, target_csv, outdir, log):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    chunks=tgt=None
    if target_csv:
        chunks,tgt=load_clean_target(target_csv, meta['lat0'],meta['lon0'],meta['h0'])
    # plan view
    plt.figure(figsize=(11,9))
    if chunks:
        for k,c in enumerate(chunks):
            plt.plot(c[:,1],c[:,0],color='tab:orange',lw=0.7,label='Target' if k==0 else None)
    plt.plot(out.East_m,out.North_m,color='tab:blue',lw=0.8,label='Generated')
    plt.scatter(meta['Em'],meta['Nm'],s=12,color='k',zorder=5,label='Markers')
    plt.gca().set_aspect('equal'); plt.xlabel('East (m)'); plt.ylabel('North (m)')
    plt.title('Plan view: generated vs target'); plt.legend(); plt.grid(alpha=0.3)
    plt.tight_layout(); plt.savefig(os.path.join(outdir,'path_plan.png'),dpi=130); plt.close()
    # NED reference files may use a different vertical convention.  Score and
    # plot their horizontal N/E path only.
    if tgt is not None and tgt.attrs.get('target_kind')=='ned':
        log("  wrote path_plan.png (NED target: vertical comparison omitted)")
        return
    # altitude
    gd=np.concatenate([[0],np.cumsum(np.hypot(np.diff(out.North_m),np.diff(out.East_m)))])/1000
    fig,(a1,a2)=plt.subplots(2,1,figsize=(15,8),sharex=True,gridspec_kw={'height_ratios':[3,1]})
    if tgt is not None:
        Nt,Et,_=geodetic_to_ned(tgt.lat.values,tgt.lon.values,tgt.alt.values,meta['lat0'],meta['lon0'],meta['h0'])
        step=np.hypot(np.diff(Nt),np.diff(Et)); td=np.concatenate([[0],np.cumsum(step)])/1000
        xs=[]; ys=[]; prev=0
        for b in list(np.where(step>50)[0])+[len(td)-1]:
            xs.extend(td[prev:b+1]); ys.extend(tgt.alt.values[prev:b+1]); xs.append(np.nan); ys.append(np.nan); prev=b+1
        a1.plot(xs,ys,color='tab:orange',lw=0.8,label='Target')
        ti=np.interp(gd,td,tgt.alt.values); res=out.Altitude_m.values-ti
        a2.plot(gd,res,color='tab:red',lw=0.8); a2.axhline(0,color='k',lw=0.6)
        a2.text(0.99,0.9,"alt resid RMS %.1f m max|%.1f|"%(np.sqrt((res**2).mean()),np.abs(res).max()),
                transform=a2.transAxes,ha='right',va='top',fontsize=9)
    a1.plot(gd,out.Altitude_m,color='tab:blue',lw=1.0,label='Generated')
    a1.set_ylabel('Altitude (m)'); a1.set_title('Altitude: generated vs target'); a1.legend(); a1.grid(alpha=0.3)
    a2.set_xlabel('Along-track distance (km)'); a2.set_ylabel('Gen-Tgt (m)'); a2.grid(alpha=0.3)
    plt.tight_layout(); plt.savefig(os.path.join(outdir,'altitude_comparison.png'),dpi=130); plt.close()
    log("  wrote path_plan.png, altitude_comparison.png")

# -----------------------------------------------------------------------------
def main():
    ap=argparse.ArgumentParser(description="Target-blind ILI pig trajectory reconstruction")
    ap.add_argument('--input',required=True, help='input dir with ins/odometer/marker csvs')
    ap.add_argument('--target',default=None, help='target csv (scoring/plots only)')
    ap.add_argument('--outdir',default=None)
    ap.add_argument('--wheel-diameter',type=float,default=0.1266, help='metres')
    ap.add_argument('--counts-per-rev',default='auto',
                    help="encoder counts/revolution, or 'auto' (default)")
    ap.add_argument('--leveling-tau',type=float,default=600.0, help='re-leveling time constant (s)')
    ap.add_argument('--latitude',type=float,default=None,
                    help='launcher latitude for Earth-rate correction (default: first marker)')
    ap.add_argument('--forward-axis',choices=['auto','+X','+Y','-X','-Y'],default='auto',
                    help='IMU body axis pointing forward (default: infer from IMU)')
    ap.add_argument('--step-m',type=float,default=1.0, help='output spacing (m)')
    ap.add_argument('--plot',action='store_true')
    ap.add_argument('--heading-refinement',choices=['none','marker-smooth'],default='marker-smooth',
                    help='target-blind marker-constrained heading correction')
    ap.add_argument('--inspect',action='store_true',
                    help='discover/validate inputs and print JSON without reconstructing')
    a=ap.parse_args()
    if a.inspect:
        print(json.dumps(inspect_input(a.input),indent=2))
        return
    outdir=a.outdir or a.input; os.makedirs(outdir,exist_ok=True)
    def log(s): print(s,flush=True)
    t0=time.time()
    out,meta=reconstruct(a.input,a.wheel_diameter,a.counts_per_rev,a.leveling_tau,a.step_m,log,
                         heading_refinement=a.heading_refinement,
                         latitude_deg=a.latitude,forward_axis=a.forward_axis)
    nedp=os.path.join(outdir,'trajectory_ned.csv'); out.to_csv(nedp,index=False)
    ll=out[['Time_s','Latitude','Longitude','Altitude_m']]
    llp=os.path.join(outdir,'trajectory_latlon.csv'); ll.to_csv(llp,index=False)
    log(f"\nwrote {nedp}\nwrote {llp}")
    structural_checks(out,meta,log)
    if a.target: score(out,meta,a.target,log)
    if a.plot:   make_plots(out,meta,a.target,outdir,log)
    log(f"done in {time.time()-t0:.0f}s")

if __name__=='__main__':
    main()
