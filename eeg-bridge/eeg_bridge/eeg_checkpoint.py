import numpy as np
from .types import EEG0Baseline, EEG1Handoff
from .config import MONTAGE
from .gestures import contralateral
from .dsp import good_window


def extract(w):
    if not good_window(w):
        raise ValueError("静息窗质量不足")
    bands = {k: dict(zip(MONTAGE, map(float, v))) for k, v in w.powers().items()}
    ratios = [
        abs(b[left] - b[right]) / (b[left] + b[right] + 1e-9)
        for k, b in bands.items()
        if k != "emg"
        for left, right in (("C3", "C4"), ("CP3", "CP4"))
    ]
    return EEG0Baseline(
        bands, float(np.mean(ratios)), float(w.valid.mean()), len(w.valid)
    )


def emg(powers):
    return float(np.mean(list(powers["emg"].values())))


def handoff(patient_id, session_id, arm, gesture, side, pre, post, trials):
    n = len(trials)
    hits = sum(t["hit"] for t in trials)
    erd = [t["erd_db"] for t in trials]
    avg = float(np.mean(erd))
    tension = float(np.mean([t["emg_tension"] for t in trials]))
    metrics = dict(
        trials_total=n,
        trials_triggered=hits,
        trigger_rate=hits / n,
        mean_erd_db=avg,
        mean_confidence=float(np.mean([t["confidence"] for t in trials])),
        fatigue_slope=float(np.polyfit(np.arange(n), erd, 1)[0]) if n > 1 else 0.0,
        emg_tension_ratio=tension,
        trains_delivered=sum(t["trains"] for t in trials),
    )
    electrode = contralateral(side)
    before, after = pre.bandpowers, post.bandpowers
    delta = dict(
        contralateral_mu_change_db=float(
            10
            * np.log10(
                (after["mu"][electrode] + 1e-9) / (before["mu"][electrode] + 1e-9)
            )
        ),
        bilateral_symmetry_delta=post.bsi - pre.bsi,
        emg_change_ratio=emg(after) / (emg(before) + 1e-9) - 1,
    )
    alert = tension > 2 or delta["emg_change_ratio"] > 1
    hint = dict(
        central_drive_level="high" if avg < -6 else "moderate" if avg < -3 else "low",
        emg_tension_alert=alert,
        suggested_next_strategy=(
            "rest_first"
            if alert
            else "relax_conservative" if avg < -6 else "facilitate_dense_disperse"
        ),
        note="仿真规则，仅供模块联调。需独立复核，不可作为治疗处方。",
    )
    return EEG1Handoff(
        patient_id, session_id, arm, gesture, side, pre, post, metrics, delta, hint
    )
