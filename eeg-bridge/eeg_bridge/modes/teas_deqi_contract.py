"""Read-only integration example. No automatic start or output authority."""

import json
from dataclasses import asdict
from math import isclose, isfinite
from pathlib import Path
from ..config import MONTAGE, number
from ..dsp import BANDS
from ..types import (
    EEG0Baseline,
    EEG1Handoff,
    ProtocolArm,
    GestureId,
    Metrics,
    Delta,
    Hint,
)


def _parse(data: dict) -> EEG1Handoff:
    if not isinstance(data, dict) or any(
        not isinstance(data.get(key), str) or not data[key].strip()
        for key in ("patient_id", "session_id")
    ):
        raise ValueError("invalid checkpoint identity")
    if data.get("schema_version") != "eeg1_handoff.v1" or data.get(
        "affected_side"
    ) not in ("left", "right"):
        raise ValueError("invalid checkpoint version or side")
    data["protocol_arm"] = ProtocolArm(data["protocol_arm"])
    data["gesture_id"] = GestureId(data["gesture_id"])
    for key in ("eeg0_summary", "eeg1_summary"):
        summary = EEG0Baseline(**data[key])
        number(summary.samples, 250, 45000, True)
        number(summary.quality, 0, 1)
        number(summary.bsi, 0, 1)
        if not isinstance(summary.bandpowers, dict) or set(summary.bandpowers) != set(
            BANDS
        ):
            raise ValueError("invalid bands")
        for band in summary.bandpowers.values():
            if not isinstance(band, dict) or set(band) != set(MONTAGE):
                raise ValueError("invalid montage")
            for value in band.values():
                number(value, 0, 1e12)
        data[key] = summary
    for key, schema in (
        ("mi_fes_metrics", Metrics),
        ("delta_eeg1_minus_eeg0", Delta),
        ("downstream_teas_hint", Hint),
    ):
        if (
            not isinstance(data[key], dict)
            or set(data[key]) != schema.__required_keys__
        ):
            raise ValueError(f"invalid {key}")

    metrics = data["mi_fes_metrics"]
    total = number(metrics["trials_total"], 1, 100, True)
    hits = number(metrics["trials_triggered"], 0, total, True)
    number(metrics["trains_delivered"], 0, hits, True)
    rate = number(metrics["trigger_rate"], 0, 1)
    if not isclose(rate, hits / total):
        raise ValueError("inconsistent trigger rate")
    number(metrics["mean_confidence"], 0, 1)
    delta = data["delta_eeg1_minus_eeg0"]
    for value in (
        metrics["mean_erd_db"],
        metrics["fatigue_slope"],
        metrics["emg_tension_ratio"],
        *delta.values(),
    ):
        if type(value) not in (int, float) or not isfinite(value):
            raise ValueError("invalid checkpoint metric")
    number(delta["bilateral_symmetry_delta"], -1, 1)
    if metrics["emg_tension_ratio"] < 0 or delta["emg_change_ratio"] < -1:
        raise ValueError("invalid EMG ratio")

    hint = data["downstream_teas_hint"]
    if (
        hint["central_drive_level"] not in ("low", "moderate", "high")
        or hint["suggested_next_strategy"]
        not in ("facilitate_dense_disperse", "relax_conservative", "rest_first")
        or type(hint["emg_tension_alert"]) is not bool
        or not isinstance(hint["note"], str)
        or not hint["note"].strip()
    ):
        raise ValueError("invalid downstream hint")
    return EEG1Handoff(**data)


def _validated(data: dict) -> EEG1Handoff:
    try:
        return _parse(data)
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("invalid checkpoint structure") from exc


def load_handoff(path: Path) -> EEG1Handoff:
    return _validated(json.loads(path.read_text(encoding="utf8")))


class TeasDeqiContract:
    name = "teas_deqi"

    def prepare(self, checkpoint: EEG1Handoff) -> dict:
        # Dataclasses are only shallowly frozen. Validate a detached copy even
        # for in-memory transfers so review cannot mutate the source recording.
        if not isinstance(checkpoint, EEG1Handoff):
            raise ValueError("invalid checkpoint type")
        checkpoint = _validated(asdict(checkpoint))
        if checkpoint.protocol_arm != ProtocolArm.C:
            raise ValueError("expected Arm C block 1")
        return {
            "patient_id": checkpoint.patient_id,
            "source_session": checkpoint.session_id,
            "baseline": checkpoint.eeg1_summary.bandpowers,
            "hint": checkpoint.downstream_teas_hint,
            "requires_review": True,
        }
