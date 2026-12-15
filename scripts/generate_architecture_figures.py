"""Draw the Phase 5B schematics and verify every exported page with Poppler.

Run with the macOS framework Python 3.11, Matplotlib, fontTools and Pillow.
The temporary font subsets and the checks do not write into the project tree.
"""

import os
from collections import Counter
from itertools import combinations, groupby, pairwise
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_cache")

import matplotlib as mpl
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyBboxPatch, Polygon
from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "docs" / "figures"
PING = Path(
    "/System/Library/AssetsV2/com_apple_MobileAsset_Font8/"
    "86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc"
)
HELV = Path("/System/Library/Fonts/HelveticaNeue.ttc")
POPPLER = "/opt/homebrew/bin/pdftotext"
NAVY, BLUE = "#0F4C81", "#EDF4FA"
TEAL, MINT = "#0F766E", "#E6F5F2"
AMBER, CREAM = "#B45309", "#FEF6E7"
RED, ROSE = "#B91C1C", "#FEE2E2"
INK, MUTED, LINE, GRAY, WHITE = "#0F2236", "#52677D", "#CBD5E1", "#F6F7F9", "#FFFFFF"
W = 792


def find_face(collection, name):
    for i in range(64):
        face = TTFont(collection, fontNumber=i, lazy=True)
        if face["name"].getDebugName(6) == name:
            return face
        face.close()
    raise ValueError(name)


def sc_subset(face, chars, path):
    """Convert just the required PingFang SC CFF outlines to Type 42-compatible glyf."""
    source = face.getGlyphSet()
    cmap = {ord(c): face.getBestCmap()[ord(c)] for c in sorted(chars)}
    names = [".notdef", *sorted(set(cmap.values()))]
    glyphs = {}
    for name in names:
        pen = TTGlyphPen(None)
        source[name].draw(Cu2QuPen(pen, max_err=0.5, reverse_direction=True))
        glyphs[name] = pen.glyph()
    builder = FontBuilder(face["head"].unitsPerEm, isTTF=True)
    builder.setupGlyphOrder(names)
    builder.setupCharacterMap(cmap)
    builder.setupGlyf(glyphs)
    builder.setupHorizontalMetrics({n: face["hmtx"][n] for n in names})
    top, bottom = face["hhea"].ascent, face["hhea"].descent
    builder.setupHorizontalHeader(ascent=top, descent=bottom)
    builder.setupNameTable({i: face["name"].getDebugName(i) for i in (1, 2, 4, 6)})
    builder.setupOS2(
        sTypoAscender=top,
        sTypoDescender=bottom,
        usWinAscent=top,
        usWinDescent=-bottom,
        usWeightClass=face["OS/2"].usWeightClass,
    )
    builder.setupPost()
    builder.setupMaxp()
    builder.save(path)


def latin(c):
    return c.isascii() or c in "μθβ≥·"


def prepare_fonts(folder, pages):
    fonts = {}
    for weight, style in enumerate(("Regular", "Medium", "Semibold")):
        for western in (True, False):
            family = ("HelveticaNeue", "HelveticaNeue-Medium", "HelveticaNeue-Bold")[weight]
            name = family if western else "PingFangSC-" + style
            path = folder / (name + ".ttf")
            chars = {
                c
                for page in pages
                for _, _, s, _, w, *_ in page.labels
                if w == weight
                for c in s
                if latin(c) == western
            }
            with find_face(HELV if western else PING, name) as font:
                if western:
                    font.save(path)
                else:
                    # Matplotlib measures "lp" for baseline metrics on every face.
                    sc_subset(font, chars | set("lp"), path)
                cmap = font.getBestCmap()
                widths = {c: font["hmtx"][cmap[ord(c)]][0] / font["head"].unitsPerEm for c in chars}
                fonts[western, weight] = path, widths
    return fonts


class Page:
    """Point coordinates from top left. Label y is the optical center line."""

    def __init__(self, stem, height, title, scope):
        self.stem, self.height, self.title = stem, height, title
        self.figure = Figure(figsize=(W / 72, height / 72), facecolor=WHITE)
        self.ax = self.figure.add_axes([0, 0, 1, 1], xlim=(0, W), ylim=(height, 0))
        self.ax.set_axis_off()
        self.labels = []
        self.text(22, 30, title, 20, 2, INK, limit=540)
        self.text(W - 22, 32, scope, 10.5, 1, MUTED, "right", 210)
        self.line([(22, 52), (W - 22, 52)], LINE, 0.9)

    def text(self, x, y, s, size=11, weight=0, color=INK, align="left", limit=None):
        self.labels.append((x, y, s, size, weight, color, align, limit))

    def box(self, x, y, w, h, fill=WHITE, edge=LINE, radius=4):
        self.ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle=f"round,pad=0,rounding_size={radius}",
                facecolor=fill,
                edgecolor=edge,
                lw=0.8,
                zorder=1,
            )
        )

    def line(self, points, color=NAVY, width=1.15, dashed=False):
        self.ax.plot(
            *zip(*points),
            color=color,
            linewidth=width,
            solid_capstyle="butt",
            linestyle=(0, (4, 3)) if dashed else "-",
            zorder=2,
        )

    def arrow(self, points, color=NAVY, dashed=False):
        x, y = points[-1]
        a, b = points[-2]
        assert (x == a) != (y == b)
        dx, dy = (x - a) / (abs(x - a) + abs(y - b)), (y - b) / (abs(x - a) + abs(y - b))
        self.line([*points[:-1], (x - 3 * dx, y - 3 * dy)], color, dashed=dashed)
        base = x - 5.6 * dx, y - 5.6 * dy
        self.ax.add_patch(
            Polygon(
                [
                    (x, y),
                    (base[0] - 2.9 * dy, base[1] + 2.9 * dx),
                    (base[0] + 2.9 * dy, base[1] - 2.9 * dx),
                ],
                color=color,
                lw=0,
                zorder=3,
            )
        )

    def node(self, x, y, w, h, name, detail, color=NAVY, fill=WHITE):
        self.box(x, y, w, h, fill)
        self.text(x + 12, y + h / 2 - 9, name, 12.5, 1, color, limit=w - 24)
        self.text(x + 12, y + h / 2 + 10, detail, 10.5, 0, INK, limit=w - 24)

    def render(self, fonts):
        for x, y, s, size, weight, color, align, limit in self.labels:
            runs = []
            for western, group in groupby(s, key=latin):
                run = "".join(group)
                path, widths = fonts[western, weight]
                advance = size * sum(widths[c] for c in run)
                runs.append((run, path, advance))
            total = sum(r[2] for r in runs)
            if limit and total > limit:
                raise ValueError(f"{s} needs {total:.1f} pt, available {limit}")
            x -= total * {"center": 0.5, "left": 0, "right": 1}[align]
            for run, path, advance in runs:
                self.ax.text(
                    x,
                    y + 0.365 * size,
                    run,
                    color=color,
                    va="baseline",
                    fontproperties=FontProperties(fname=path, size=size),
                    zorder=4,
                )
                x += advance
        base = OUT / self.stem
        self.figure.savefig(base.with_suffix(".pdf"), metadata={"Title": self.title, "CreationDate": None})
        self.figure.savefig(base.with_suffix(".png"), dpi=300)
        verify(base, self)


def check_geometry(drawing, words, width, height):
    """Compare Poppler boxes to the same point-grid artists sent to the PDF backend."""
    if (width, height) != (W, drawing.height):
        raise ValueError("PDF page no longer matches the drawing grid")
    connectors, borders = [], []
    for line in drawing.ax.lines:
        # Bound the full stroke, including dashed gaps and the joins at elbows.
        r = line.get_linewidth() / 2
        for (x, y), (u, v) in pairwise(line.get_xydata()):
            connectors.append((min(x, u) - r, min(y, v) - r, max(x, u) + r, max(y, v) + r))
    for patch in drawing.ax.patches:
        x, y, u, v = patch.get_path().get_extents().extents
        if isinstance(patch, Polygon):
            connectors.append((x, y, u, v))  # Include the full arrowhead envelope.
        else:
            r = patch.get_linewidth() / 2
            borders.extend(
                [
                    (x - r, y - r, u + r, y + r),
                    (x - r, v - r, u + r, v + r),
                    (x - r, y - r, x + r, v + r),
                    (u - r, y - r, u + r, v + r),
                ]
            )
    for x, y, u, v in connectors + borders:
        if not (0 <= x < u <= width and 0 <= y < v <= height):
            raise ValueError(f"Clipped drawing at {(x, y, u, v)}")

    def check_gap(marks, kind):
        # Axis separation is a conservative lower bound on Euclidean distance.
        gap, label = min(
            (max(a - u, x - c, b - v, y - d), text) for text, x, y, u, v in words for a, b, c, d in marks
        )
        if gap <= 4:
            raise ValueError(f"{label!r} too close to {kind}: {gap:.2f} pt")
        return gap

    return check_gap(connectors, "connector"), check_gap(borders, "border")


def verify(base, drawing):
    pdf = base.with_suffix(".pdf")
    root = ElementTree.fromstring(check_output([POPPLER, "-bbox", pdf, "-"]))
    (page,) = root.findall(".//{*}page")
    width, height = (float(page.get(k)) for k in ("width", "height"))
    words = [
        (w.text or "", *(float(w.get(k)) for k in ("xMin", "yMin", "xMax", "yMax")))
        for w in page.findall(".//{*}word")
    ]
    clipped = [t for t, x, y, u, v in words if not (0 <= x < u <= width and 0 <= y < v <= height)]
    clashes = [
        (a[0], b[0])
        for a, b in combinations(words, 2)
        if min(a[3], b[3]) > max(a[1], b[1]) and min(a[4], b[4]) > max(a[2], b[2])
    ]
    expected = Counter("".join(t[2] for t in drawing.labels).replace(" ", ""))
    actual = Counter("".join(w[0] for w in words).replace(" ", ""))
    if not words or clipped or clashes or expected != actual:
        raise ValueError((pdf, clipped, clashes, expected - actual, actual - expected))
    fonts = check_output([Path(POPPLER).with_name("pdffonts"), pdf], text=True).splitlines()[2:]
    if not all(any(name in row for row in fonts) for name in ("HelveticaNeue", "PingFangSC")) or any(
        row.split()[-5:-2] != ["yes", "yes", "yes"] for row in fonts
    ):
        raise ValueError(f"Check embedded Unicode font subsets: {fonts}")
    connector_gap, border_gap = check_geometry(drawing, words, width, height)
    clearance = min(min(x, y, width - u, height - v) for _, x, y, u, v in words)
    with Image.open(base.with_suffix(".png")) as png:
        if clearance < 12 or any(abs(d - 300) > 0.01 for d in png.info["dpi"]):
            raise ValueError("Check margins and resolution")
        print(
            f"{pdf.name}: {len(words)} words, 0 overlaps, 0 clipped boxes, "
            f"connector gap >= {connector_gap:.2f} pt, border gap >= {border_gap:.2f} pt, "
            f"minimum text margin {clearance:.1f} pt | PNG {png.size} at 300 dpi"
        )


def architecture():
    p = Page(
        "fig1_system_architecture",
        558,
        "卒中康复的双层临床闭环",
        "Phase 5B   /   目标架构，当前仅仿真",
    )
    p.box(22, 70, 724, 60, INK, INK)
    p.text(384, 89, "临床前端与疗程评估中枢", 15, 2, WHITE, "center")
    p.text(384, 112, "前端主干管理患者与疗程，每次会话只启动一种治疗微闭环", 11.5, 0, WHITE, "center")

    p.line([(384, 130), (384, 144)], INK)
    branches = [
        (
            22,
            NAVY,
            BLUE,
            "主动治疗   /   MI-FES",
            "设定手势代偿",
            "解码张手、抓握等目标手势的运动意图",
            "触发对应肌群的 FES，记录意图与动作反馈时差",
        ),
        (
            394,
            TEAL,
            MINT,
            "被动治疗   /   TEAS-Deqi",
            "穴位方案寻优",
            "用刺激后 EEG 评估得气反应，无需想象穴位",
            "优化波形与参数，记录不适并提出调穴建议",
        ),
    ]
    for x, color, fill, name, purpose, action, result in branches:
        mid = x + 176
        p.arrow([(384, 144), (mid, 144), (mid, 158)], color)
        p.box(x, 158, 352, 88, fill, LINE)
        p.text(x + 15, 179, name, 14, 2, color)
        p.text(x + 337, 179, purpose, 12, 1, color, "right")
        p.text(x + 15, 205, action, 11.5, limit=322)
        p.text(x + 15, 226, result, 11.5, limit=322)
        p.arrow([(mid, 246), (mid, 272)], color)

    p.box(22, 272, 724, 90, CREAM)
    p.text(38, 293, "标准化评估检查点", 14, 2, AMBER)
    p.text(730, 293, "疗程宏闭环   /   独立疗效归因", 11.5, 1, AMBER, "right")
    for y, label, detail in [
        (318, "通用基线", "Pre / Mid / Post 静息态 EEG 对称性与脑网络变化，结合 FMA-UE 和 MAS 量表"),
        (
            340,
            "分模式归因",
            "按 protocol_arm 隔离即时反应，结合单模式对照与交叉试验洗脱期，分别评估主动、被动及序贯效果",
        ),
    ]:
        p.text(38, y, label, 11.5, 1, AMBER)
        p.text(130, y, detail, 11.5, limit=600)
    p.arrow([(384, 362), (384, 386)], AMBER)
    p.box(22, 386, 724, 52, GRAY)
    p.text(38, 412, "下一疗程处方决策", 14, 2, INK)
    p.text(195, 412, "团队复核独立评估报告，决定延续、调整或暂停，将决定写回工作台", 11.5)
    p.arrow([(746, 412), (769, 412), (769, 100), (746, 100)], INK)

    p.text(22, 466, "两种微闭环的共用支撑", 12, 1, MUTED)
    p.text(770, 466, "真机同步与独立关断待台架验证", 10.5, 0, MUTED, "right")
    p.node(22, 482, 268, 56, "MetaBCI 兼容管线", "brainflow  /  brainstim  /  brainda  /  bridge")
    p.node(302, 482, 200, 56, "共用安全互锁", "模式、限值、心跳与急停锁存", RED)
    p.node(514, 482, 256, 56, "硬件与采集", "超微脑电采集仪与自研双模式电刺激器", INK)
    return p


def closed_loop():
    p = Page(
        "fig2_dual_mode_closed_loop",
        636,
        "单模式微闭环与独立疗效评估",
        "Phase 5B   /   研究设计，尚未临床验证",
    )
    active = [
        ("设定患者尚不能独立完成的手势", "提示手掌张开、抓握或伸腕，患者想象目标动作"),
        ("解码目标手势的运动意图", "相对静息基线检测对侧 μ / β ERD，校准 CSP / LDA"),
        ("连续确认意图，核对肌群与通道", "置信度持续达标且已过不应期，才允许申请反馈"),
        ("经互锁触发肌肉 FES", "双相电荷平衡刺激辅助完成手势，配对意图与感觉回传"),
        ("记录反馈，进入不应期", "分手势统计误触发、漏检、反馈时延与动作完成情况"),
    ]
    passive = [
        ("按穴位方案采集个体静息基线", "患者被动接受刺激，无需想象穴位"),
        ("经互锁施加穴位刺激", "记录刺激串、波形与时刻，刺激结束后再取评估窗"),
        (
            "用在线 EEG 量化得气反应，拟用 MASS / VAS 标定",
            "候选指数 D(t) 综合额中线 θ、体感 μ 调制、频谱平衡和连接性",
        ),
        ("优先排查不适与伪迹", "肌电代理或尖峰提示过刺激时衰减，信号差时暂停"),
        ("优化下一串参数与波形", "阈下微调、守气维持、适应时切换疏密波。调穴须复核"),
    ]
    for x, color, fill, title, sub, steps, side, restart in [
        (44, NAVY, BLUE, "主动治疗   /   MI-FES", "设定手势代偿", active, 23, 150),
        (406, TEAL, MINT, "被动治疗   /   TEAS-Deqi", "脑电评估与寻优", passive, 769, 224),
    ]:
        p.box(x, 68, 342, 38, color, color)
        p.text(x + 13, 87, title, 14, 2, WHITE)
        p.text(x + 329, 87, sub, 11.5, 1, WHITE, "right")
        for i, (name, detail) in enumerate(steps):
            y = 122 + 74 * i
            p.node(x, y, 342, 56, name, detail, color, fill if i in (0, 4) else WHITE)
            if i:
                p.arrow([(x + 171, y - 18), (x + 171, y)], color)
        edge = x if side < x else x + 342
        p.arrow([(edge, 446), (side, 446), (side, restart), (edge, restart)], color)
    p.arrow([(215, 474), (215, 498)], NAVY)
    p.arrow([(577, 474), (577, 486), (490, 486), (490, 498)], TEAL)

    p.box(22, 498, 556, 76, CREAM)
    p.text(36, 516, "独立疗效评估检查点与防混杂机制", 13, 2, AMBER)
    p.text(
        36,
        538,
        "按 protocol_arm 隔离记录，Pre / Mid / Post 各采集 2–3 分钟静息态 EEG，缺测禁止切换模式",
        11,
        limit=528,
    )
    p.text(36, 558, "结合共同基线和分模式即时反应，设置单模式对照，受试者内交叉试验设洗脱期", 11, limit=528)
    p.arrow([(578, 536), (604, 536)], AMBER)
    p.box(604, 498, 166, 76, GRAY)
    p.text(687, 524, "下一疗程处方决策", 13, 2, INK, "center")
    p.text(687, 548, "复核后延续、调整或暂停", 10.5, 0, MUTED, "center")
    p.box(22, 586, 748, 32, ROSE, ROSE)
    p.text(36, 602, "共用安全互锁", 11.5, 1, RED)
    p.text(
        132,
        602,
        "每次输出均检查模式、限值、心跳与急停状态。一次会话只允许一种模式，序贯方案先被动、后主动，分会话执行。",
        11,
        limit=624,
    )
    return p


def roadmap():
    p = Page(
        "fig3_roadmap_and_team_collab",
        522,
        "前端与公共平台主干如何支撑双模式应用",
        "Phase 5B   /   M0 已完成，M1 至 M3 为计划",
    )
    centers = [263, 405, 547, 689]
    p.text(42, 84, "协作泳道", 13, 1, INK)
    p.text(42, 105, "主干牵头，硬件支撑", 10.5, 0, MUTED)
    stages = ["仿真原型", "真机与接口联调", "标定与独立评估", "交叉预实验与归因"]
    for i, x in enumerate(centers):
        if i:
            p.arrow([(x - 114, 77), (x - 28, 77)], MUTED, True)
        p.box(x - 23, 63, 46, 28, WHITE if i else INK, INK, 12)
        p.text(x, 77, f"M{i}", 12.5, 2, INK if i else WHITE, "center")
        p.text(x, 105, stages[i], 12, 1, INK, "center")
    rows = [
        (
            "前端与公共平台",
            "主干   /   牵头",
            INK,
            GRAY,
            [
                ("工作台与会话", "MetaBCI 公共管线"),
                ("统一前端与评估契约", "约定硬件和算法接口"),
                ("锁定方案与检查点", "分臂生成独立报告"),
                ("复核独立疗效归因", "记录下一疗程决策"),
            ],
        ),
        (
            "主动手势应用",
            "延伸 A   /   MI-FES",
            NAVY,
            BLUE,
            [
                ("模拟意图触发", "驻留与不应期回放"),
                ("手势映射到肌群", "核对通道与触发沿"),
                ("张手与抓握标定", "验证误触发与时延"),
                ("主动单模式对照", "复核手势与功能变化"),
            ],
        ),
        (
            "被动穴位应用",
            "延伸 B   /   TEAS-Deqi",
            TEAL,
            MINT,
            [
                ("模拟得气判定", "回放适应与不适"),
                ("核对穴位刺激方案", "评估刺激后伪迹"),
                ("用 MASS / VAS 标定", "优化波形与调穴建议"),
                ("被动单模式对照", "复核得气与不适"),
            ],
        ),
        (
            "硬件与真机协同",
            "超微脑电与自研刺激器",
            MUTED,
            GRAY,
            [
                ("设备协议草案", "模拟收发与校验"),
                ("接入 SDK 与固件", "同步打标与独立关断"),
                ("锁定固件与时钟", "配对脑电和实测输出"),
                ("复测停机与故障", "归档同步与输出记录"),
            ],
        ),
    ]
    for i, (name, desc, color, fill, cells) in enumerate(rows):
        y = 124 + 76 * i
        p.box(42, y, 142, 56, color, color)
        p.text(53, y + 18, name, 12.5, 1, WHITE, limit=120)
        p.text(53, y + 38, desc, 10.5, 0, WHITE, limit=120)
        for x, (a, b) in zip(centers, cells):
            p.box(x - 67, y, 134, 56, fill, LINE)
            p.text(x, y + 18, a, 11.5, 1, INK, "center", 118)
            p.text(x, y + 38, b, 10.5, 0, MUTED, "center", 118)
    # Both extensions consume the trunk contracts. Hardware supports both.
    p.line([(42, 152), (22, 152), (22, 380), (42, 380)], INK)
    for y in (228, 304):
        p.arrow([(22, y), (42, y)], INK)
    p.arrow([(689, 200), (689, 180)], NAVY)
    p.arrow([(756, 304), (778, 304), (778, 152), (756, 152)], TEAL)

    p.box(42, 430, 722, 70, CREAM, CREAM)
    p.text(53, 454, "阶段验收依据", 12, 1, AMBER)
    p.text(53, 476, "四组共同复核", 10.5, 0, INK)
    for x, (a, b) in zip(
        centers,
        [
            ("双模式仿真回归", "协议向量可复现"),
            ("同步误差达标", "关断有实测记录"),
            ("留出验证与分臂回放", "缺失检查点阻断切换"),
            ("交叉洗脱与序贯比较", "归档归因报告与安装包"),
        ],
    ):
        p.text(x, 454, a, 11.5, 1, AMBER, "center", 120)
        p.text(x, 476, b, 10.5, 0, INK, "center", 120)
    return p


def main():
    mpl.rcParams.update(
        {"pdf.fonttype": 42, "text.kerning_factor": 6, "text.hinting": "none", "savefig.bbox": None}
    )
    OUT.mkdir(parents=True, exist_ok=True)
    pages = [architecture(), closed_loop(), roadmap()]
    with TemporaryDirectory() as folder:
        fonts = prepare_fonts(Path(folder), pages)
        for page in pages:
            page.render(fonts)


if __name__ == "__main__":
    main()
