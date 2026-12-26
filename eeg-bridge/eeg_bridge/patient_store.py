import json
from dataclasses import dataclass, asdict
from pathlib import Path
from uuid import uuid4
from .config import number
from .types import GestureId, Side


def save_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"
    )
    tmp.replace(path)


@dataclass(frozen=True)
class Patient:
    patient_id: str
    name: str
    affected_side: Side = "right"
    fma_ue: int = 36
    mas: str = "1"
    tcm_syndrome: str = ""
    default_gesture: GestureId = GestureId.OPEN
    notes: str = ""
    archived: bool = False

    def __post_init__(self):
        GestureId(self.default_gesture)
        number(self.fma_ue, 0, 66, True)
        if self.affected_side not in ("left", "right") or self.mas not in (
            "0",
            "1",
            "1+",
            "2",
            "3",
            "4",
        ):
            raise ValueError("请检查患侧及 MAS")
        if (
            type(self.archived) is not bool
            or not all(
                isinstance(s, str) and len(s) <= 500
                for s in (self.name, self.notes, self.tcm_syndrome)
            )
            or not self.name.strip()
        ):
            raise ValueError("请检查档案资料")


class PatientStore:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "patients.json"
        if not self.path.exists():
            save_json(
                self.path,
                [
                    asdict(Patient("P001", "林晓川", tcm_syndrome="气虚血瘀")),
                    asdict(
                        Patient(
                            "P002",
                            "周明月",
                            "left",
                            41,
                            "1+",
                            "风痰阻络",
                            GestureId.PINCH,
                        )
                    ),
                ],
            )
        self.records = {
            p["patient_id"]: Patient(**p) for p in json.loads(self.path.read_text())
        }

    def get(self, key):
        if key not in self.records:
            raise ValueError("档案不存在")
        return self.records[key]

    def save(self, patient_id="", **values):
        base = (
            asdict(self.get(patient_id))
            if patient_id
            else {"patient_id": "P" + uuid4().hex[:8]}
        )
        patient = Patient(**(base | values))
        records = self.records | {patient.patient_id: patient}
        save_json(self.path, list(map(asdict, records.values())))
        self.records = records
        return patient
