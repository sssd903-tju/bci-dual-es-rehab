"""Draw the Phase 5 schematics and verify every exported page with Poppler.

Run with the macOS framework Python 3.11, Matplotlib, fontTools and Pillow.
The temporary font subsets and the checks do not write into the project tree.
"""

import os
from collections import Counter
from itertools import combinations, groupby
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
        self.figure.savefig(
            base.with_suffix(".pdf"), metadata={"Title": self.title, "CreationDate": None}
        )
        self.figure.savefig(base.with_suffix(".png"), dpi=300)
        verify(base, self.labels)


def verify(base, labels):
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
    expected = Counter("".join(t[2] for t in labels).replace(" ", ""))
    actual = Counter("".join(w[0] for w in words).replace(" ", ""))
    if not words or clipped or clashes or expected != actual:
        raise ValueError((pdf, clipped, clashes, expected - actual, actual - expected))
    clearance = min(min(x, y, width - u, height - v) for _, x, y, u, v in words)
    with Image.open(base.with_suffix(".png")) as png:
        if clearance < 12 or any(abs(d - 300) > 0.01 for d in png.info["dpi"]):
            raise ValueError("Check margins and resolution")
        print(
            f"{pdf.name}: {len(words)} words, 0 overlaps, 0 clipped, "
            f"minimum text margin {clearance:.1f} pt | PNG {png.size} at 300 dpi"
        )


def architecture():
    p = Page(
        "fig1_system_architecture", 504, "系统总体软硬件分层架构", "v0.2   /   仿真通路与拟接入设备"
    )
    layers = [
        (
            "硬件传感与执行",
            "设备接口",
            "超微脑电采集仪",
            "当前由 SyntheticEEG 提供脑电",
            "自研双模式电刺激器",
            "当前由模拟传输层返回 ACK",
        ),
        (
            "采集流与范式",
            "MetaBCI 兼容层",
            "brainflow",
            "采样索引、环形缓冲与同步分发",
            "brainstim",
            "按采样点标记试次与阶段边界",
        ),
        (
            "因果处理与解码",
            "brainda",
            "运动意图解码",
            "因果滤波与质控后估计意图置信度",
            "得气量化",
            "相对静息基线提取四维脑电特征",
        ),
        (
            "闭环控制与互锁",
            "控制与输出层",
            "control",
            "按当前模式生成候选刺激指令",
            "stimulator / safety",
            "校验限值、心跳与急停锁存",
        ),
        (
            "桥接与工作台",
            "会话与记录层",
            "bridge  +  clinical-console",
            "会话控制、实时遥测与训练记录",
            "storage",
            "归档原始脑电、事件与会话元数据",
        ),
    ]
    for i, (title, sub, a, b, c, d) in enumerate(layers):
        y = 70 + 82 * i
        p.box(22, y, 158, 58, GRAY, GRAY)
        p.text(34, y + 20, f"0{i + 1}", 12, 2, NAVY)
        p.text(59, y + 20, title, 12.5, 1, INK, limit=113)
        p.text(59, y + 39, sub, 10.5, 0, MUTED)
        p.node(196, y, 244, 58, a, b, NAVY, BLUE if i == 2 else WHITE)
        color = [NAVY, NAVY, TEAL, RED, NAVY][i]
        p.node(470, y, 244, 58, c, d, color, [WHITE, WHITE, MINT, ROSE, WHITE][i])
    p.arrow([(318, 128), (318, 152)])
    p.arrow([(470, 181), (440, 181)])
    p.line([(318, 210), (318, 222), (592, 222)])
    for x, color in [(318, NAVY), (592, TEAL)]:
        p.arrow([(x, 222), (x, 234)], color)
    p.line([(592, 292), (592, 304), (318, 304)], TEAL)
    p.arrow([(318, 292), (318, 316)])
    p.arrow([(440, 345), (470, 345)], RED)
    p.arrow([(714, 345), (750, 345), (750, 99), (714, 99)], RED)
    p.arrow([(318, 374), (318, 398)])
    p.arrow([(592, 374), (592, 398)], MUTED)
    p.line([(22, 478), (52, 478)], NAVY)
    p.text(60, 478, "采集、解码与遥测", 10.5, 0, MUTED)
    p.line([(186, 478), (216, 478)], TEAL)
    p.text(224, 478, "得气量化", 10.5, 0, MUTED)
    p.line([(302, 478), (332, 478)], RED)
    p.text(340, 478, "刺激指令与互锁", 10.5, 0, MUTED)
    p.text(770, 478, "真机接入与独立硬件关断待验证", 10.5, 1, AMBER, "right")
    return p


def closed_loop():
    p = Page(
        "fig2_dual_mode_closed_loop",
        552,
        "双模式闭环控制与“得气”量化",
        "v0.2   /   仿真默认值，仅供研究",
    )
    for x, title, sub, color in [
        (22, "A    MI-FES", "主动意图触发肌肉电刺激", NAVY),
        (406, "B    TEAS-Deqi", "刺激后评估与逐轮调节", TEAL),
    ]:
        p.box(x, 66, 364, 36, color, color)
        p.text(x + 13, 84, title, 14, 2, WHITE)
        p.text(x + 351, 84, sub, 11, 1, WHITE, "right")

    steps = [
        ("静息校准与运动想象", "建立个体基线，按提示想象运动"),
        ("对侧感觉运动区解码", "默认检测 μ / β ERD，训练后可用 CSP / LDA"),
        ("驻留确认与触发迟滞", "置信度 ≥ 0.70 连续命中 3 次，未达标则清零"),
        ("反馈期提交双相 FES 指令", "互锁通过后模拟输出，正负两相电荷平衡"),
        ("不应期与下一试次", "刺激串结束后 2 s 内禁止再次触发"),
    ]
    for i, (name, detail) in enumerate(steps):
        y = 116 + 77 * i
        p.node(44, y, 342, 57, name, detail, NAVY, BLUE if i == 3 else WHITE)
        if i:
            p.arrow([(215, y - 20), (215, y)])
    p.arrow([(44, 452), (23, 452), (23, 144), (44, 144)])
    p.node(406, 116, 342, 51, "个体静息基线", "记录 5 s 静息脑电，作为本次会话的参照", TEAL)
    p.node(
        406,
        183,
        342,
        51,
        "模拟穴位刺激与刺激后评估",
        "额中线 θ 35%   体感 μ 调制 30%   频谱平衡 15%   功能连接 20%",
        TEAL,
    )
    p.node(
        406,
        250,
        342,
        54,
        "得气指数 D(t) 与优先门控",
        "四维加权得分在 0 至 1 之间。信号差时暂停，不适优先",
        TEAL,
        MINT,
    )
    for y in [167, 234]:
        p.arrow([(577, y), (577, y + 16)], TEAL)
    branches = [
        ("过刺激衰减", "EMG 代理或幅值提示不适，降流 25%", RED, ROSE),
        ("适应切换", "得气后连续回落，可切换 2/100 Hz 疏密波", AMBER, CREAM),
        ("守气维持", "得气且无不适，维持当前强度与波形", TEAL, MINT),
        ("阈下升流", "低分时小步上调，接近阈值时减半步长", TEAL, GRAY),
    ]
    p.line([(421, 304), (421, 464)], TEAL)
    for i, (name, detail, color, fill) in enumerate(branches):
        y = 321 + 42 * i
        p.box(440, y, 308, 34, fill, fill)
        p.text(450, y + 17, name, 11.5, 1, color, limit=68)
        p.text(520, y + 17, detail, 10.25, 0, INK, limit=220)
        p.arrow([(421, y + 17), (440, y + 17)], color)
        p.line([(748, y + 17), (769, y + 17)], TEAL)
    p.arrow([(769, 464), (769, 208), (748, 208)], TEAL)
    p.box(22, 498, 748, 36, GRAY, GRAY)
    p.text(35, 516, "共用安全互锁", 11.5, 1, RED)
    p.text(
        130, 516, "两种模式均须通过限值、心跳与急停检查。右栏各分支仅调整下一串指令。", 11, 0, INK
    )
    return p


def roadmap():
    p = Page(
        "fig3_roadmap_and_team_collab",
        504,
        "四阶段技术路线与小组协作",
        "v0.2   /   M0 已完成，后续为计划",
    )
    centers = [226, 380, 534, 688]
    p.text(32, 97, "协作小组", 12.5, 1, MUTED)
    stages = ["仿真原型", "硬件联调", "个体标定", "预实验与交付"]
    for i, x in enumerate(centers):
        color = NAVY if i == 0 else TEAL
        if i:
            p.arrow([(x - 126, 76), (x - 28, 76)], TEAL, True)
        p.box(x - 23, 64, 46, 24, NAVY if not i else WHITE, color, 12)
        p.text(x, 76, f"M{i}", 12.5, 2, WHITE if not i else color, "center")
        p.text(x, 104, stages[i], 12.5, 1, INK, "center")
    rows = [
        (
            "系统软件组",
            "MetaBCI 集成",
            [
                ("双模式会话", "桌面打包路径"),
                ("接入设备适配层", "联测互锁与审计"),
                ("接入个体模型", "回放核对决策"),
                ("完善量表与报告", "冻结双平台安装包"),
            ],
        ),
        (
            "电刺激组",
            "硬件与固件",
            [
                ("串口协议草案", "CRC16 测试向量"),
                ("核对指令与应答", "验证独立关断"),
                ("锁定实验固件", "记录波形与故障"),
                ("复测故障场景", "提交台架记录"),
            ],
        ),
        (
            "超微脑电组",
            "接入与实验范式",
            [
                ("合成数据流", "采样点事件标记"),
                ("对接真机 SDK", "对齐硬件打标"),
                ("同步采集脑电", "配对 MASS / VAS"),
                ("组织多被试预实验", "复核异常试次"),
            ],
        ),
        (
            "算法组",
            "解码与得气标定",
            [
                ("意图识别基线", "得气经验权重"),
                ("分析刺激伪迹", "复核因果消隐"),
                ("校准 CSP / FBCSP", "回归权重与阈值"),
                ("评估跨被试稳定性", "复核电生理报告"),
            ],
        ),
    ]
    for i, (name, desc, cells) in enumerate(rows):
        y = 122 + 78 * i
        p.box(22, y, 118, 54, GRAY, GRAY)
        p.text(33, y + 18, name, 12.5, 1, NAVY)
        p.text(33, y + 37, desc, 10.5, 0, MUTED)
        for j, (x, (a, b)) in enumerate(zip(centers, cells)):
            p.box(x - 72, y, 144, 54, BLUE if not j else WHITE, LINE)
            p.text(x, y + 18, a, 11.5, 1, INK, "center", 126)
            p.text(x, y + 36, b, 10.5, 0, MUTED, "center", 126)
    for col, row, tag, up in [
        (1, 0, "应答与故障码", True),
        (1, 1, "同步脉冲", False),
        (1, 2, "伪迹片段", False),
        (2, 2, "配对数据", False),
        (3, 0, "台架证据", True),
        (3, 2, "结果复核", True),
    ]:
        x, y = centers[col] - 40, 176 + 78 * row
        p.arrow([(x, y + 24 * up), (x, y + 24 * (not up))], TEAL)
        p.text(x + 9, y + 12, tag, 10, 1, TEAL)
    p.box(22, 426, 748, 57, CREAM, CREAM)
    p.text(33, 445, "阶段冻结门", 12.5, 1, AMBER)
    p.text(33, 464, "验收依据", 10.5, 0, MUTED)
    for x, (a, b) in zip(
        centers,
        [
            ("仿真回归通过", "协议草案可复现"),
            ("台架联调通过", "同步与关断有记录"),
            ("留出验证通过", "冻结模型与阈值"),
            ("预实验完成复核", "归档报告与安装包"),
        ],
    ):
        p.text(x, 445, a, 11.5, 1, INK, "center", 130)
        p.text(x, 464, b, 10.5, 0, MUTED, "center", 130)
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
