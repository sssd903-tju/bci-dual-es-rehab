from dataclasses import dataclass
from .types import GestureId


@dataclass(frozen=True)
class Gesture:
    id: GestureId
    name: str
    muscle: str
    channel: int


GESTURES = {
    g.id: g
    for g in (
        Gesture(GestureId.OPEN, "手掌张开（伸指）", "指总伸肌 EDC", 1),
        Gesture(GestureId.GRASP, "全掌抓握（握拳）", "指浅/深屈肌 FDS/FDP", 2),
        Gesture(GestureId.PINCH, "拇食指对捏", "大鱼际 + 拇/食指屈肌", 3),
        Gesture(GestureId.WRIST, "腕背伸", "桡/尺侧腕伸肌 ECR/ECU", 4),
        Gesture(GestureId.TRIPOD, "三指抓握", "拇/食/中指协同肌群", 5),
    )
}


def contralateral(side: str) -> str:
    return {"right": "C3", "left": "C4"}[side]
