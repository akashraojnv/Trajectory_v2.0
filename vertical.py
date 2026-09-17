"""Module 8 - Vertical Grade & Altitude Reconstruction Engine.

Reconstructs the final vertical channel (altitude / Down) from the optimized
horizontal trajectory + grade. It does NOT interpolate altitude - it integrates
the physically measured grade and anchors it to AGM elevations, preserving real
hills while removing accumulated vertical drift.

Design (all adopted from the spec):
  * **Optimize grade, integrate to altitude** - grade = sin(pitch) is the
    measured quantity; altitude = integral of grade. Never smooth altitude,
    only grade (§2, §5, §6, §16).
  * **VerticalState** per node {grade, altitude, vertical_curvature, confidence}
    - richer than altitude alone, so Module 10 can classify sag/crest bends from
    curvature, not noisy pitch (the "one change").
  * **Bidirectional reconstruction** - integrate FORWARD from AGM A and BACKWARD
    from AGM B, blend by accumulated confidence (the "further improvement").
    Drift cannot pile up in one direction; endpoints are exact; the seam through
    the middle is smooth and its disagreement drives the confidence dip (§15).

Ported near-verbatim from the pignav codebase (pignav/vertical.py) for use in
the ILI pig Trajectory reconstructor. Self-contained: numpy + scipy.signal only.
"""
from dataclasses import dataclass
import numpy as np
from scipy.signal import savgol_filter


DEFAULT_CFG = {
    "smoothing": {"method": "savgol", "window": 21, "polyorder": 3},
    "confidence": {"minimum": 0.0,
                   "straight": 100.0, "normal": 95.0, "small_bend": 90.0,
                   "slip": 60.0, "vibration": 50.0, "saturation": 0.0},
    "optimization": {"marker_weight": 100.0, "grade_weight": 1.0,
                     "smoothness_weight": 0.1},
    "curvature": {"enabled": True},
    "max_grade": 0.30,           # ~17 deg; steeper is physically suspect (§13)
}


@dataclass
class VerticalNode:
    distance: float
    altitude: float
    grade: float
    vertical_curvature: float
    confidence: float
    physically_valid: bool = True


# --------------------------------------------------------------------------- #
# §4 confidence assignment from Module-4 flags
# --------------------------------------------------------------------------- #
def assign_confidence(n, straight=None, slip=None, saturated=None,
                      vibration=None, cfg=None):
    """Per-node grade confidence (0..100) from measurement conditions. Priority:
    saturation kills it, then slip, vibration, small-bend, straight, else normal."""
    c = (cfg or DEFAULT_CFG)["confidence"]
    conf = np.full(n, c["normal"])
    if straight is not None:
        conf[straight] = c["straight"]
    if vibration is not None:
        conf[vibration] = np.minimum(conf[vibration], c["vibration"])
    if slip is not None:
        conf[slip] = np.minimum(conf[slip], c["slip"])
    if saturated is not None:
        conf[saturated] = c["saturation"]
    return conf


# --------------------------------------------------------------------------- #
# §5/§6 smooth GRADE (never altitude); preserve genuine steep sections
# --------------------------------------------------------------------------- #
def smooth_grade(grade, conf=None, cfg=None):
    cfg = cfg or DEFAULT_CFG
    w = cfg["smoothing"]["window"]
    if grade.size < w or w < 3:
        return grade.copy()
    w = w if w % 2 == 1 else w + 1
    sm = savgol_filter(grade, w, cfg["smoothing"]["polyorder"])
    if conf is None:
        return sm
    # confidence-adaptive: trust the raw grade where confident, smooth where not
    a = np.clip(conf / 100.0, 0.0, 1.0)
    return a * grade + (1.0 - a) * sm


# --------------------------------------------------------------------------- #
# §7/§8/§10/§11 + bidirectional reconstruction (the "further improvement")
# --------------------------------------------------------------------------- #
def _segment_bidirectional(grade, ds, zA, zB, conf):
    """One AGM-to-AGM segment. Forward integral anchored at A, backward integral
    anchored at B, blended by accumulated (inverse-)confidence so endpoints are
    exact and the drift is shared. Returns (altitude[L], disagreement[L])."""
    L = grade.size
    # trapezoidal grade integral (height gain = grade * ds)
    inc = 0.5 * (grade[:-1] + grade[1:]) * ds
    I = np.concatenate([[0.0], np.cumsum(inc)])         # I[i] = rise A->i
    z_fwd = zA + I
    z_bwd = zB - (I[-1] - I)                            # anchored at B
    # blend weight from accumulated uncertainty (1-conf); exact at both ends
    var = (1.0 - np.clip(conf, 0, 100) / 100.0) + 1e-3
    c = np.concatenate([[0.0], np.cumsum(var[:-1] * ds)])
    w = c / c[-1] if c[-1] > 0 else np.linspace(0, 1, L)
    z = (1.0 - w) * z_fwd + w * z_bwd
    return z, np.abs(z_fwd - z_bwd)


def reconstruct(distance, grade, agm_idx, agm_elev, conf=None, cfg=None):
    """Full vertical solution. `distance` is cumulative arc length (m), `grade`
    the (smoothed) per-node grade, `agm_idx`/`agm_elev` the surveyed anchors.
    Returns a list of VerticalNode. Segments before the first / after the last
    AGM integrate one-sided from the nearest anchor."""
    cfg = cfg or DEFAULT_CFG
    n = grade.size
    if conf is None:
        conf = np.full(n, cfg["confidence"]["normal"])
    distance = np.asarray(distance, dtype=float)
    if n < 2 or distance.size != n or np.any(np.diff(distance) < 0) or distance[-1] <= distance[0]:
        raise ValueError("distance and grade need at least two nondecreasing samples with positive span")
    ds_arr = np.diff(distance)
    alt = np.full(n, np.nan)
    disagree = np.zeros(n)

    order = np.argsort(agm_idx)
    aidx = np.asarray(agm_idx)[order]
    aelev = np.asarray(agm_elev)[order]

    # interior AGM-to-AGM segments: bidirectional
    for a, b, zA, zB in zip(aidx[:-1], aidx[1:], aelev[:-1], aelev[1:]):
        sl = slice(a, b + 1)
        z, dis = _segment_bidirectional(grade[sl], ds_arr[a:b], zA, zB, conf[sl])
        alt[sl] = z
        disagree[sl] = dis

    # ends: one-sided integral from the nearest AGM (§15 confidence will drop)
    if aidx[0] > 0:
        a0 = aidx[0]
        inc = 0.5 * (grade[:a0] + grade[1:a0 + 1]) * ds_arr[:a0]
        alt[:a0] = aelev[0] - np.cumsum(inc[::-1])[::-1]
    if aidx[-1] < n - 1:
        aN = aidx[-1]
        inc = 0.5 * (grade[aN:-1] + grade[aN + 1:]) * ds_arr[aN:]
        alt[aN + 1:] = aelev[-1] + np.cumsum(inc)

    # §12 vertical curvature d(grade)/ds
    if cfg["curvature"]["enabled"]:
        unique_distance, unique_index = np.unique(distance, return_index=True)
        unique_grade = np.interp(unique_distance, distance[unique_index], grade[unique_index])
        dgds = np.interp(distance, unique_distance,
                         np.gradient(unique_grade, unique_distance))
    else:
        dgds = np.zeros(n)

    # §13 physical validity + §14/§15 confidence propagation
    valid = np.abs(grade) <= cfg["max_grade"]
    span_conf = _marker_span_confidence(n, aidx)
    node_conf = np.clip(conf * span_conf / 100.0
                        - 100.0 * disagree / (np.abs(alt) + 5.0), 0, 100)
    node_conf[~valid] = 0.0

    return [VerticalNode(float(distance[i]), float(alt[i]), float(grade[i]),
                         float(dgds[i]), float(node_conf[i]), bool(valid[i]))
            for i in range(n)]


def _marker_span_confidence(n, aidx):
    """§15 U-shape: confidence highest at AGMs, lowest midway between them."""
    s = np.full(n, 100.0)
    for a, b in zip(aidx[:-1], aidx[1:]):
        L = b - a
        if L < 2:
            continue
        x = np.linspace(0, 1, L + 1)
        s[a:b + 1] = 100.0 - 15.0 * np.sin(np.pi * x)     # dip to ~85% midway
    return s


# --------------------------------------------------------------------------- #
# §12 bend classification input (curvature -> Module 10)
# --------------------------------------------------------------------------- #
def classify_vertical(nodes, sag_thresh=1e-3):
    """Tag each node CREST / SAG / STRAIGHT from vertical curvature sign."""
    out = []
    for nd in nodes:
        k = nd.vertical_curvature
        out.append("SAG" if k > sag_thresh else
                   "CREST" if k < -sag_thresh else "STRAIGHT")
    return out
