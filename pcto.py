"""Module 7 - Physics-Constrained Spatial Optimization (PCTO).

Takes the Module-6 smoothed trajectory and computes the best physically possible
3D pipeline centerline. This is NOT another Kalman filter - it is one global
nonlinear least-squares problem whose residuals are PHYSICS, not robotics:

    J = J_prior(INS) + J_AGM + J_ODO(arc-length) + J_GRADE + J_GRADE_INT
        + J_CURVATURE(pipe limit) + J_SMOOTHNESS

The factor graph is an implementation detail; the engineering value is the
constraints. Solved with Levenberg-Marquardt / trust-region (scipy
`least_squares`, sparse Jacobian) under a Huber robust loss so a bad AGM cannot
drag the solution (§18).

Three architecture choices from the spec, all adopted:
  * **Distance-domain nodes** - one node every `ds` metres of travel (e.g. 25 cm),
    not per 100 Hz sample: uniform spatial resolution, speed-independent, ~400 k
    nodes for 100 km at 25 cm instead of ~10 M epochs.
  * **Grade, not altitude** - `grade = sin(pitch)` is the optimized vertical
    variable; **Down is obtained by INTEGRATING the optimized grade**, anchored
    by AGM elevations. This preserves hills (§8/§9).
  * **Segment-by-segment** (AGM-to-AGM or fixed windows with overlap), stitched -
    keeps each solve tractable while the AGM anchors carry the global constraint.

Optimized variables per node: North, East, Down, grade. (Velocity, bias and
covariance from Module 6 stay fixed - we optimize geometry.)

Ported from the pignav codebase (pignav/pcto.py). In the Trajectory reconstructor
only the grade channel is optimized (see `optimize_grade` at the bottom): the
horizontal N/E solution is Trajectory's own and is held fixed, so `optimize` /
`optimize_segments` (the full N/E/D/grade solve) are kept for faithfulness but
are NOT wired into the reconstruction.
"""
from dataclasses import dataclass, field
import numpy as np
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix


# --------------------------------------------------------------------------- #
# configuration (§22) - weights expressed as 1-sigma (residual/sigma)
# --------------------------------------------------------------------------- #
DEFAULT_CFG = {
    "ds": 0.25,                  # node spacing (m) in the distance domain
    "max_iterations": 200,
    "robust_loss": "huber",
    # robust-loss knee as a PHYSICAL distance, not an arbitrary sigma multiple:
    # a marker more than this far from the converged trajectory is an outlier.
    # The INS starts metres off, so a knee of a few cm (the survey sigma) would
    # wrongly suppress every legitimate correction and never converge.
    "robust_outlier_m": 3.0,
    "sigma": {                   # 1-sigma for each physical constraint
        "prior_ne": 1.0,         # INS horizontal anchor (weak)
        "agm_h": 0.05,           # survey horizontal accuracy (strong)
        "agm_v": 0.10,           # survey elevation accuracy
        "odometer": 0.02,        # arc-length between nodes (tight)
        "grade": 0.01,           # grade prior from INS
        "grade_int": 0.01,       # grade-integration link to Down
        "smoothness": 5e-3,      # 2nd-difference (weak; never dominates)
    },
    "pipe": {"min_bend_radius_m": 40.0, "curvature_weight": 50.0},
    "segment": {"window_m": 800.0, "overlap_m": 100.0},
}


# --------------------------------------------------------------------------- #
# problem definition
# --------------------------------------------------------------------------- #
@dataclass
class Problem:
    """One optimization segment in the distance domain."""
    ds: float
    N0: np.ndarray               # INS/RTS prior positions (M,)
    E0: np.ndarray
    g0: np.ndarray               # INS grade prior (M,)
    D_init: np.ndarray           # initial Down (from grade integration)
    agm_idx: np.ndarray          # node indices carrying an AGM fix
    agm_NED: np.ndarray          # (n_agm, 3) surveyed N,E,D at those nodes
    cfg: dict = field(default_factory=lambda: DEFAULT_CFG)
    prior_sigma_ne: np.ndarray = None   # per-node horizontal prior 1-sigma from
                                        # the Module-6 covariance; high in a slip
                                        # region so corrections spread there
    agm_sigma_v: np.ndarray = None      # per-AGM vertical 1-sigma; a marker whose
                                        # elevation fails Module 4's consistency
                                        # gate gets a huge sigma (keeps its
                                        # horizontal anchor, loses vertical vote)

    @property
    def M(self):
        return self.N0.size


@dataclass
class OptimizedNode:
    distance: float
    N: float
    E: float
    D: float                     # Down; altitude = -D
    grade: float
    heading: float
    curvature_h: float
    confidence: float


# --------------------------------------------------------------------------- #
# variable packing:  x = [N(M) | E(M) | D(M) | g(M)]
# --------------------------------------------------------------------------- #
def _unpack(x, M):
    return x[:M], x[M:2 * M], x[2 * M:3 * M], x[3 * M:]


def residuals(x, prob):
    M = prob.M
    ds = prob.ds
    s = prob.cfg["sigma"]
    N, E, D, g = _unpack(x, M)
    r = []

    # J_prior: INS horizontal anchor (no Down prior - vertical is grade-built).
    # Per-node sigma from the Module-6 covariance when supplied: a slip region is
    # uncertain, so its prior is weak and the AGM correction spreads into it.
    w_ne = prob.prior_sigma_ne if prob.prior_sigma_ne is not None else s["prior_ne"]
    r.append((N - prob.N0) / w_ne)
    r.append((E - prob.E0) / w_ne)

    # J_GRADE: grade prior from the INS/RTS
    r.append((g - prob.g0) / s["grade"])

    # J_ODO: arc length between consecutive nodes must equal ds (§6)
    dN, dE, dD = np.diff(N), np.diff(E), np.diff(D)
    seg = np.sqrt(dN ** 2 + dE ** 2 + dD ** 2)
    r.append((seg - ds) / s["odometer"])

    # J_GRADE_INT: Down built by integrating grade, height = +grade*ds (§9)
    #   height up => Down down => D_{i+1}-D_i = -g_i*ds
    r.append((dD + g[:-1] * ds) / s["grade_int"])

    # J_AGM: surveyed anchors (robust loss handles a bad one) (§5)
    if prob.agm_idx.size:
        idx = prob.agm_idx
        r.append((N[idx] - prob.agm_NED[:, 0]) / s["agm_h"])
        r.append((E[idx] - prob.agm_NED[:, 1]) / s["agm_h"])
        w_v = prob.agm_sigma_v if prob.agm_sigma_v is not None else s["agm_v"]
        r.append((D[idx] - prob.agm_NED[:, 2]) / w_v)

    # J_SMOOTHNESS: 2nd difference (weak) (§14)
    r.append((N[:-2] - 2 * N[1:-1] + N[2:]) / s["smoothness"])
    r.append((E[:-2] - 2 * E[1:-1] + E[2:]) / s["smoothness"])
    r.append((g[:-2] - 2 * g[1:-1] + g[2:]) / (s["smoothness"] * 4))

    # J_CURVATURE: pipe elasticity - hinge penalty when horizontal curvature
    # exceeds 1/R_min (§10-§13). kappa ~ |2nd diff of horizontal pos| / ds^2
    kx = (N[:-2] - 2 * N[1:-1] + N[2:]) / ds ** 2
    ky = (E[:-2] - 2 * E[1:-1] + E[2:]) / ds ** 2
    kappa = np.sqrt(kx ** 2 + ky ** 2)
    kmax = 1.0 / prob.cfg["pipe"]["min_bend_radius_m"]
    over = np.maximum(0.0, kappa - kmax)
    r.append(over * prob.cfg["pipe"]["curvature_weight"])

    return np.concatenate(r)


def _jac_sparsity(prob):
    """Sparsity pattern: residuals couple a node only to its 1-2 neighbours."""
    M = prob.M
    rows = residuals(np.concatenate([prob.N0, prob.E0, prob.D_init, prob.g0]),
                     prob).size
    S = lil_matrix((rows, 4 * M), dtype=np.int8)
    # cheap and safe: mark each variable-band. We just band-fill generously;
    # scipy only needs an over-set of the true nonzeros.
    # (Numeric finite-diff respects the pattern for speed.)
    r0 = 0

    def band(nres, cols_per_node, node_of):
        nonlocal r0
        for j in range(nres):
            for c in node_of(j):
                if 0 <= c < 4 * M:
                    S[r0 + j, c] = 1
        r0 += nres

    iN = lambda i: i
    iE = lambda i: M + i
    iD = lambda i: 2 * M + i
    ig = lambda i: 3 * M + i
    band(M, 1, lambda j: [iN(j)])                         # prior N
    band(M, 1, lambda j: [iE(j)])                         # prior E
    band(M, 1, lambda j: [ig(j)])                         # grade prior
    band(M - 1, 6, lambda j: [iN(j), iN(j+1), iE(j), iE(j+1), iD(j), iD(j+1)])  # arc
    band(M - 1, 3, lambda j: [iD(j), iD(j+1), ig(j)])     # grade int
    if prob.agm_idx.size:
        band(prob.agm_idx.size, 1, lambda j: [iN(prob.agm_idx[j])])
        band(prob.agm_idx.size, 1, lambda j: [iE(prob.agm_idx[j])])
        band(prob.agm_idx.size, 1, lambda j: [iD(prob.agm_idx[j])])
    band(M - 2, 3, lambda j: [iN(j), iN(j+1), iN(j+2)])   # smooth N
    band(M - 2, 3, lambda j: [iE(j), iE(j+1), iE(j+2)])   # smooth E
    band(M - 2, 3, lambda j: [ig(j), ig(j+1), ig(j+2)])   # smooth g
    band(M - 2, 4, lambda j: [iN(j), iN(j+1), iN(j+2),
                              iE(j), iE(j+1), iE(j+2)])    # curvature
    return S.tocsr()


# --------------------------------------------------------------------------- #
# solve one segment
# --------------------------------------------------------------------------- #
def optimize(prob):
    M = prob.M
    x0 = np.concatenate([prob.N0, prob.E0, prob.D_init, prob.g0])
    # residuals are in sigma units, so the huber knee in those units is the
    # outlier distance divided by the (tightest) AGM sigma.
    f_scale = prob.cfg["robust_outlier_m"] / prob.cfg["sigma"]["agm_h"]
    sol = least_squares(
        residuals, x0, args=(prob,), method="trf",
        jac_sparsity=_jac_sparsity(prob),
        loss=prob.cfg["robust_loss"], f_scale=f_scale,
        max_nfev=prob.cfg["max_iterations"], x_scale="jac")
    N, E, D, g = _unpack(sol.x, M)
    heading = np.zeros(M)
    heading[:-1] = np.arctan2(np.diff(E), np.diff(N))
    heading[-1] = heading[-2] if M > 1 else 0.0
    kappa = np.zeros(M)
    kappa[1:-1] = np.sqrt((N[:-2] - 2 * N[1:-1] + N[2:]) ** 2 +
                          (E[:-2] - 2 * E[1:-1] + E[2:]) ** 2) / prob.ds ** 2
    nodes = [OptimizedNode(distance=i * prob.ds, N=N[i], E=E[i], D=D[i],
                           grade=g[i], heading=heading[i], curvature_h=kappa[i],
                           confidence=100.0) for i in range(M)]
    return nodes, sol


# --------------------------------------------------------------------------- #
# helpers: distance-domain resampling + Down initialization from grade
# --------------------------------------------------------------------------- #
def resample_distance(dist, N, E, grade, ds):
    """Resample an INS/RTS trajectory to uniform `ds` node spacing."""
    dist = np.asarray(dist, float)
    L = dist[-1] - dist[0]
    s = np.arange(0.0, L + ds, ds)
    sd = dist[0] + s
    return (s, np.interp(sd, dist, N), np.interp(sd, dist, E),
            np.interp(sd, dist, grade))


def optimize_segments(prob, window_m=None, overlap_m=None):
    """Segment-by-segment optimization with overlapping windows, stitched by a
    weighted blend in the overlaps (§ scalability improvement). Each window is an
    independent, tractable solve; shared AGMs + overlap keep the seams continuous.
    For M <= one window this is just `optimize`."""
    ds = prob.ds
    M = prob.M
    window_m = window_m or prob.cfg["segment"]["window_m"]
    overlap_m = overlap_m or prob.cfg["segment"]["overlap_m"]
    win = max(4, int(window_m / ds))
    ov = max(1, int(overlap_m / ds))
    if M <= win:
        return optimize(prob)[0]
    step = max(1, win - ov)
    acc = np.zeros((4, M))          # N,E,D,g weighted sums
    wsum = np.zeros(M)
    a = 0
    while a < M - 1:
        b = min(a + win, M)
        idx = np.arange(a, b)
        sel = (prob.agm_idx >= a) & (prob.agm_idx < b)
        # rebase the vertical channel consistently: the sub-problem's D is
        # relative to the segment start, so AGM Down must be rebased too
        agm_sub = prob.agm_NED[sel].copy()
        agm_sub[:, 2] -= prob.D_init[a]
        sub = Problem(ds=ds, N0=prob.N0[a:b], E0=prob.E0[a:b], g0=prob.g0[a:b],
                      D_init=prob.D_init[a:b] - prob.D_init[a],
                      agm_idx=prob.agm_idx[sel] - a, agm_NED=agm_sub,
                      cfg=prob.cfg,
                      prior_sigma_ne=(None if prob.prior_sigma_ne is None
                                      else prob.prior_sigma_ne[a:b]),
                      agm_sigma_v=(None if prob.agm_sigma_v is None
                                   else prob.agm_sigma_v[sel]))
        nodes, _ = optimize(sub)
        # triangular blend weight: full in the core, ramp across the overlaps
        L = b - a
        w = np.ones(L)
        w[:ov] = np.linspace(0, 1, ov, endpoint=False) if a > 0 else 1.0
        w[-ov:] = np.linspace(1, 0, ov, endpoint=False) if b < M else 1.0
        arr = np.array([[nd.N, nd.E, nd.D + prob.D_init[a], nd.grade]
                        for nd in nodes]).T
        acc[:, idx] += arr * w
        wsum[idx] += w
        if b >= M:
            break
        a += step
    wsum[wsum == 0] = 1.0
    N, E, D, g = acc / wsum
    heading = np.zeros(M)
    heading[:-1] = np.arctan2(np.diff(E), np.diff(N))
    kappa = np.zeros(M)
    kappa[1:-1] = np.sqrt((N[:-2] - 2 * N[1:-1] + N[2:]) ** 2 +
                          (E[:-2] - 2 * E[1:-1] + E[2:]) ** 2) / ds ** 2
    return [OptimizedNode(i * ds, N[i], E[i], D[i], g[i], heading[i], kappa[i],
                          100.0) for i in range(M)]


def integrate_grade(grade, ds, d0=0.0):
    """Down from grade: height gain = grade*ds -> Down_{i+1}=Down_i - grade_i*ds.
    `ds` may be a scalar (uniform spacing) or a per-segment array of length
    grade.size-1 (non-uniform spacing)."""
    D = np.empty(grade.size)
    D[0] = d0
    D[1:] = d0 - np.cumsum(grade[:-1] * ds)
    return D


# --------------------------------------------------------------------------- #
# grade-only PCTO (vertical channel), horizontal N/E held fixed
# --------------------------------------------------------------------------- #
def _grade_residuals(x, M, ds_arr, grade0, agm_idx, agm_D, s):
    """Vertical subset of the PCTO residuals. Variables x = [Down(M) | grade(M)];
    N/E are NOT variables here (the caller's horizontal solution is fixed)."""
    D, g = x[:M], x[M:]
    r = []
    # J_GRADE: grade prior from the INS attitude
    r.append((g - grade0) / s["grade"])
    # J_GRADE_INT: Down built by integrating grade (height = +grade*ds)
    r.append((np.diff(D) + g[:-1] * ds_arr) / s["grade_int"])
    # J_AGM (vertical): surveyed elevation anchors (robust loss handles a bad one)
    if agm_idx.size:
        r.append((D[agm_idx] - agm_D) / s["agm_v"])
    # J_SMOOTHNESS on grade (weak; matches full PCTO's grade smoothness term)
    r.append((g[:-2] - 2 * g[1:-1] + g[2:]) / (s["smoothness"] * 4))
    return np.concatenate(r)


def _grade_jac_sparsity(M, ds_arr, grade0, agm_idx, agm_D, s):
    """Sparsity for the grade-only solve over 2*M variables (D | g)."""
    rows = _grade_residuals(np.zeros(2 * M), M, ds_arr, grade0, agm_idx, agm_D, s).size
    S = lil_matrix((rows, 2 * M), dtype=np.int8)
    r0 = 0

    def band(nres, node_of):
        nonlocal r0
        for j in range(nres):
            for c in node_of(j):
                if 0 <= c < 2 * M:
                    S[r0 + j, c] = 1
        r0 += nres

    iD = lambda i: i
    ig = lambda i: M + i
    band(M, lambda j: [ig(j)])                                   # grade prior
    band(M - 1, lambda j: [iD(j), iD(j + 1), ig(j)])             # grade int
    if agm_idx.size:
        band(agm_idx.size, lambda j: [iD(agm_idx[j])])           # AGM vertical
    band(M - 2, lambda j: [ig(j), ig(j + 1), ig(j + 2)])         # smooth g
    return S.tocsr()


def optimize_grade(distance, grade0, agm_idx, agm_D, cfg=None):
    """Grade-only PCTO for the vertical channel. Runs the SAME grade physics and
    sigmas as the full PCTO (grade prior, grade->Down integration, AGM elevation
    anchors, grade smoothness) but optimizes ONLY [Down | grade]; the horizontal
    N/E solution is the caller's and is left untouched.

    Parameters
    ----------
    distance : (M,) cumulative along-track distance (m); need not be uniform.
    grade0   : (M,) grade prior (= sin pitch) from the INS attitude.
    agm_idx  : (K,) node indices carrying a surveyed elevation.
    agm_D    : (K,) surveyed Down at those nodes (= -(alt - h0)).
    Returns the optimized grade `gopt` (M,). Down is discarded; Module 8
    (`vertical.reconstruct`) re-integrates `gopt` with bidirectional anchoring.
    """
    cfg = cfg or DEFAULT_CFG
    s = cfg["sigma"]
    distance = np.asarray(distance, float)
    grade0 = np.asarray(grade0, float)
    agm_idx = np.asarray(agm_idx)
    agm_D = np.asarray(agm_D, float)
    M = grade0.size
    ds_arr = np.diff(distance)

    # initialize Down by integrating the prior grade, then offset so the first
    # AGM sits on its surveyed elevation (a good, well-conditioned start).
    D_init = integrate_grade(grade0, ds_arr)
    if agm_idx.size:
        D_init = D_init + (agm_D[0] - D_init[agm_idx[0]])
    x0 = np.concatenate([D_init, grade0])

    f_scale = cfg["robust_outlier_m"] / s["agm_v"]
    sol = least_squares(
        _grade_residuals, x0, args=(M, ds_arr, grade0, agm_idx, agm_D, s),
        method="trf", jac_sparsity=_grade_jac_sparsity(M, ds_arr, grade0,
                                                       agm_idx, agm_D, s),
        loss=cfg["robust_loss"], f_scale=f_scale,
        max_nfev=cfg["max_iterations"], x_scale="jac")
    return sol.x[M:]
