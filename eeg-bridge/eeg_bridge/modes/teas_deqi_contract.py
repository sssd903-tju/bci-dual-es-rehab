"""Read-only integration example. No automatic start or output authority."""

import json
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


def load_handoff(path: Path) -> EEG1Handoff:
    data = json.loads(path.read_text(encoding="utf8"))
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
        if set(summary.bandpowers) != set(BANDS):
            raise ValueError("invalid bands")
        for band in summary.bandpowers.values():
            if set(band) != set(MONTAGE):
                raise ValueError("invalid montage")
            for value in band.values():
                number(value, 0, 1e12)
        data[key] = summary
    for key, schema in (
        ("mi_fes_metrics", Metrics),
        ("delta_eeg1_minus_eeg0", Delta),
        ("downstream_teas_hint", Hint),
    ):
        if set(data[key]) != schema.__required_keys__:
            raise ValueError(f"invalid {key}")
    return EEG1Handoff(**data)


class TeasDeqiContract:
    name = "teas_deqi"

    def prepare(self, checkpoint: EEG1Handoff) -> dict:
        if (
            checkpoint.schema_version != "eeg1_handoff.v1"
            or checkpoint.protocol_arm != ProtocolArm.C
        ):
            raise ValueError("expected Arm C block 1")
        return {
            "patient_id": checkpoint.patient_id,
            "source_session": checkpoint.session_id,
            "baseline": checkpoint.eeg1_summary.bandpowers,
            "hint": checkpoint.downstream_teas_hint,
            "requires_review": True,
        }
