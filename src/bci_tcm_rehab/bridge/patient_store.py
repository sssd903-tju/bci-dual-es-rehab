"""Single-process archive with atomic JSON replacement."""

from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from threading import RLock
from uuid import uuid4


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def points(value: object) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(s, str) and s.strip() for s in value):
        raise ValueError("穴位列表格式错误")
    return [s.strip() for s in value]


def validated(record: dict) -> dict:
    for key in ("name", "notes", "tcm_syndrome", "mas"):
        if not isinstance(record[key], str):
            raise ValueError(f"{key} 必须为文本")
        record[key] = record[key].strip()
    if not record["name"] or record["affected_side"] not in ("left", "right"):
        raise ValueError("请填写姓名并选择患侧")
    score = record["fma_ue"]
    if score is not None and (type(score) not in (float, int) or not 0 <= score <= 66):
        raise ValueError("FMA-UE 应在 0–66 之间")
    if record["mas"] not in ("", "0", "1", "1+", "2", "3", "4"):
        raise ValueError("MAS 等级错误")
    if not isinstance(record["archived"], bool):
        raise ValueError("归档状态错误")
    record["acupoint_preset"] = points(record["acupoint_preset"])
    if not re.fullmatch(r"p_[a-zA-Z0-9_-]+", record["id"]):
        raise ValueError("档案编号错误")
    return record


class PatientStore:
    defaults = dict(
        name="",
        affected_side="",
        fma_ue=None,
        mas="",
        tcm_syndrome="",
        acupoint_preset=[],
        notes="",
    )

    def __init__(self, path: str | Path = "recordings/patients.json"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        if self.path.exists():
            records = json.loads(self.path.read_text(encoding="utf-8"))
            self._records = {r["id"]: validated(r) for r in records}
        else:
            demo = dict(
                self.defaults,
                id="p_001",
                name="演示患者",
                affected_side="right",
                tcm_syndrome="气虚血瘀证",
                acupoint_preset=["合谷 LI4", "曲池 LI11", "内关 PC6"],
                archived=False,
                created_at=utc_now(),
            )
            self._save({demo["id"]: demo})

    def _save(self, records: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(list(records.values()), ensure_ascii=False, indent=2, allow_nan=False)
            + "\n",
            encoding="utf-8",
        )
        tmp.replace(self.path)
        self._records = records

    def list(self) -> list[dict]:
        with self._lock:
            return deepcopy(list(self._records.values()))

    def get(self, patient_id: str) -> dict:
        with self._lock:
            if not isinstance(patient_id, str) or patient_id not in self._records:
                raise KeyError("找不到患者档案")
            return deepcopy(self._records[patient_id])

    def create(self, data: dict) -> dict:
        with self._lock:
            if data.keys() - self.defaults.keys():
                raise ValueError("未知档案字段")
            pid = "p_" + uuid4().hex[:12]
            record = validated(
                dict(self.defaults, **data, id=pid, archived=False, created_at=utc_now())
            )
            self._save({**self._records, pid: record})
            return deepcopy(record)

    def update(self, patient_id: str, changes: dict) -> dict:
        with self._lock:
            if changes.keys() - self.defaults.keys() - {"archived"}:
                raise ValueError("不可修改档案编号或创建时间")
            record = validated({**self.get(patient_id), **changes})
            self._save({**self._records, patient_id: record})
            return deepcopy(record)
