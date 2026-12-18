"""Draw the clinical schematics and verify every exported page with Poppler.

Run with the macOS framework Python 3.11, Matplotlib, NumPy, fontTools and Pillow.
By default only Figures 1 and 2 are written. Use --include-roadmap for all three.
The temporary font subsets and the checks do not write into the project tree.
"""

import argparse
import os
from collections import Counter
from itertools import combinations, groupby, pairwise
from math import ceil
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_cache")

import matplotlib as mpl
import numpy as np
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from matplotlib.figure import Figure
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle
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
RED = "#B91C1C"
INK, MUTED, LINE, GRAY, WHITE = "#0F2236", "#52677D", "#CBD5E1", "#F6F7F9", "#FFFFFF"
SLATE = "#334155"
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
    return c.isascii() or c in "μθβτΣ≥·"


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
        if scope is None:
            return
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
        path = patch.get_path().transformed(patch.get_patch_transform())
        x, y, u, v = path.get_extents().extents
        r = patch.get_linewidth() / 2
        if isinstance(patch, Polygon) and r:
            # A decision contains text. Bound its sloping edges in short
            # sections so the clear interior isn't counted as an arrowhead.
            for start, end in pairwise(path.vertices):
                n = ceil(max(abs(end - start)))
                for a, b in pairwise(np.linspace(start, end, n + 1)):
                    borders.append((*np.minimum(a, b) - r, *np.maximum(a, b) + r))
        elif isinstance(patch, Circle):
            connectors.append((x - r, y - r, u + r, v + r))
        elif isinstance(patch, Polygon):
            connectors.append((x, y, u, v))  # Include the full arrowhead envelope.
        else:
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
        if gap <= 4 or (isinstance(drawing, Diagram) and gap < 5):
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


class Diagram(Page):
    """Clinical schematics on a 1 pt grid, with a shared type scale and line key."""

    def __init__(self, stem, height, title, *, note):
        super().__init__(stem, height, title, scope=None)
        self.text(18, 26, title, 17, 2)
        self.text(18, height - 20, "注：" + note, 9, color=MUTED, limit=W - 36)

    def center(self, x, y, label, size=9.5, weight=0, limit=None):
        self.text(x, y, label, size, weight, align="center", limit=limit)

    def panel(self, x, y, w, h, letter, title, subtitle):
        self.ax.add_patch(
            Rectangle((x, y), w, h, facecolor="none", edgecolor="#94A3B8", lw=0.8, linestyle=(0, (4, 3)))
        )
        self.text(x + 13, y + 18, letter, 16, 2)
        self.text(x + 34, y + 19, title, 12, 2)
        self.text(x + w - 14, y + 19, subtitle, 9.5, 0, MUTED, "right")

    def frame(self, x, y, w, h, accent=None):
        self.ax.add_patch(
            FancyBboxPatch(
                (x, y), w, h, boxstyle="round,pad=0,rounding_size=2", facecolor=WHITE, edgecolor=SLATE, lw=1
            )
        )
        if accent:
            self.line([(x + 1.4, y + 1), (x + 1.4, y + h - 1)], accent, 2.4)

    def block(self, x, y, w, h, title, *details, accent=None):
        self.frame(x, y, w, h, accent)
        cy = y + h / 2 - 7.5 * len(details)
        self.center(x + w / 2, cy, title, 10.5, 2, w - 16)
        for i, detail in enumerate(details):
            self.center(x + w / 2, cy + 16 + 14 * i, detail, 9.3, limit=w - 16)

    def decision(self, x, y, rx, ry, color, first, second):
        corners = [(x, y - ry), (x + rx, y), (x, y + ry), (x - rx, y)]
        self.ax.add_patch(Polygon(corners, facecolor=WHITE, edgecolor=color, lw=1.2, joinstyle="round"))
        self.center(x, y - 8, first, 10.5, 1)
        self.center(x, y + 8, second, 10.5, 1)

    def junction(self, x, y, color=SLATE):
        self.ax.add_patch(Circle((x, y), 1.8, fc=color, lw=0, zorder=3))

    def eeg(self, x, y, width, scale=1):
        # Three schematic channels with distinct phase and amplitude envelopes.
        t = np.linspace(0, 1, 200)
        for i in range(3):
            wave = (1.7 + np.cos(9 * t + i)) * np.sin(54 * t + 2 * i)
            wave += 0.9 * np.sin(113 * t - i) + 0.6 * np.cos(23 * t + 3 * i)
            self.line(list(zip(x + width * t, y + scale * (9 * (i - 1) + wave))), NAVY, 0.75)

    def pulses(self, x, y, color, dense=False):
        # Equal and opposite phases. Pulse spacing is illustrative, not to scale.
        starts = (4, 26, 48, 58, 68) if dense else (6, 26, 46, 66)
        points = [(x, y)]
        for start in starts:
            a = x + start
            points.extend(
                [
                    (a, y),
                    (a, y - 7),
                    (a + 3, y - 7),
                    (a + 3, y),
                    (a + 4, y),
                    (a + 4, y + 7),
                    (a + 7, y + 7),
                    (a + 7, y),
                ]
            )
        self.line([*points, (x + 79, y)], color, 1)


def architecture():
    class ArchitectureDiagram(Diagram):
        def rounded(self, x, y, w, h, radius, fill=WHITE, edge=LINE, lw=0.75):
            return self.ax.add_patch(
                FancyBboxPatch(
                    (x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}",
                    facecolor=fill, edgecolor=edge, lw=lw,
                )
            )

        def frame(self, x, y, w, h, accent=None):
            card = self.rounded(x, y, w, h, 3, edge="#64748B", lw=0.9)
            if accent:
                # Follow the rounded corners without widening the outside stroke.
                bar = Rectangle((x, y), 3, h, facecolor=accent, edgecolor="none", zorder=2)
                bar.set_clip_path(card)
                self.ax.add_patch(bar)

        def arrow(self, points, color=SLATE, *, small=False):
            tip = np.array(points[-1])
            delta = tip - points[-2]
            assert np.count_nonzero(delta) == 1
            direction = np.sign(delta)
            normal = np.array([-direction[1], direction[0]])
            length, half_width = (4, 1.65) if small else (5, 2)
            base = tip - length * direction
            self.line([*points[:-1], base + direction], color, 1.05)
            corners = [tip, base + half_width * normal, base - half_width * normal]
            self.ax.add_patch(Polygon(corners, color=color, lw=0, zorder=3))

    p = ArchitectureDiagram(
        "fig1_system_architecture", 696, "卒中康复双层闭环系统总体架构",
        note="当前 v0.2 为仿真原型验证，真机同步与独立硬件关断待台架测试。",
    )
    eeg_x, request_x = 322, 449

    def pill(cx, cy, w, h, label, size, color=SLATE, weight=1):
        p.rounded(cx - w / 2, cy - h / 2, w, h, h / 2)
        p.text(cx, cy, label, size, weight, color, "center", w - 14)

    def panel(edge, opposite, letter, title, subtitle):
        top = min(edge, opposite)
        p.ax.fill_between([18, W - 18], edge, opposite, color="#F8FAFC", linewidth=0)
        # Leave openings in the facing edges for the two inter-panel arrows.
        for points in [
            [(eeg_x - 6, edge), (18, edge), (18, opposite), (774, opposite),
             (774, edge), (request_x + 6, edge)],
            [(eeg_x + 6, edge), (request_x - 6, edge)],
        ]:
            p.line(points, LINE, 0.8, dashed=True)
        p.text(31, top + 18, letter, 16, 2)
        p.text(52, top + 19, title, 12, 2)
        p.text(760, top + 19, subtitle, 9.5, 0, MUTED, "right")

    panel(430, 50, "a", "宏观疗程闭环", "前端与疗程评估中枢   ·   天至周")
    panel(464, 658, "b", "微观实时软硬件支撑层", "采集、处理与执行   ·   毫秒至秒")

    active, mid, passive = 180, 276, 372
    left, right, top, bottom = 257, 597, 125, 417
    header, header_w = (left + right) / 2, 100
    p.ax.fill_between([left, right], top, bottom, color=WHITE, linewidth=0)
    # Interrupt the dashed outline at the header, three rows and two hardware ports.
    for points in [
        [(left, active - 6), (left, top), (header - header_w / 2, top)],
        [(header + header_w / 2, top), (right, top), (right, active - 6)],
        [(left, passive + 6), (left, bottom), (eeg_x - 6, bottom)],
        [(eeg_x + 6, bottom), (request_x - 6, bottom)],
        [(request_x + 6, bottom), (right, bottom), (right, passive + 6)],
    ]:
        p.line(points, "#94A3B8", 0.75, dashed=True)
    for x in (left, right):
        for start, end in ((active, mid), (mid, passive)):
            p.line([(x, start + 6), (x, end - 6)], "#94A3B8", 0.75, dashed=True)
    pill(header, top, header_w, 26, "三轨治疗执行区", 10, weight=2)

    for x, title, details in [
        (30, "卒中患者与临床档案", ("患侧与证型", "FMA-UE · MAS")),
        (140, "疗程处方与前端中枢", ("按 protocol_arm", "分配路径 A / B / C", "单块内锁定单模式")),
    ]:
        p.frame(x, mid - 41, 98, 82)
        y = mid - 7.5 * len(details)
        p.center(x + 49, y, title, 9.5, 2, 86)
        for i, detail in enumerate(details):
            p.center(x + 49, y + 17 + 14 * i, detail, 9.3, limit=86)
    p.arrow([(128, mid), (140, mid)], SLATE)

    # Keep the letter badges in one column and the three titles on the same axis.
    for y, letter, color, title in [
        (active, "A", NAVY, "路径 A · 纯主动 MI-FES"),
        (mid, "C", AMBER, "路径 C · 分块交替互调"),
        (passive, "B", TEAL, "路径 B · 纯被动 TEAS-Deqi"),
    ]:
        height = 102 if y == mid else 66
        p.frame(265, y - height / 2, 216, height, color)
        p.frame(497, y - height / 2, 92, height, color)
        cy = y - (36 if y == mid else 16)
        p.rounded(278, cy - 11, 22, 22, 5, color, "none")
        p.text(289, cy, letter, 9, 2, WHITE, "center")
        p.text(375, cy, title, 10.5, 2, color, "center", 138)

    p.center(375, active + 1, "张手 / 抓握 / 伸腕意图解码", 9.3)
    p.center(375, active + 16, "触发肌肉 FES 代偿", 9.3)
    p.center(375, passive + 1, "无需想象 · 刺激后评估得气", 9.3)
    p.center(375, passive + 16, "优化波形与穴位", 9.3)

    for y, color, title, first, second in [
        (active, NAVY, "A 轨独立评估", "手势意图率 · ERD", "主动臂量表"),
        (mid, AMBER, "C 轨融合评估", "块间动态轨迹", "整体量表变化"),
        (passive, TEAL, "B 轨独立评估", "得气响应 · 脑网络", "被动臂量表"),
    ]:
        p.text(544.5, y - 16, title, 10.5, 2, color, "center", 76)
        p.center(544.5, y + 1, first, 9.3, limit=76)
        p.center(544.5, y + 16, second, 9.3, limit=76)

    # Reserve tinted fills for the sequence of alternating blocks in C.
    for x, block, mode, color, fill in [
        (297, "块 I", "主动", NAVY, BLUE),
        (375, "块 II", "被动", TEAL, MINT),
        (453, "块 III", "主动", NAVY, BLUE),
    ]:
        p.rounded(x - 19, mid - 18, 38, 40, 7, fill, color, 0.65)
        p.text(x, mid - 5, block, 9, 1, color, "center")
        p.text(x, mid + 9, mode, 9.5, 2, color, "center")
    for x in (336, 414):
        p.text(x, mid - 5, "静息窗", 8.5, 1, AMBER, "center")
        p.arrow([(x - 17, mid + 9), (x + 17, mid + 9)], AMBER, small=True)
    p.center(375, mid + 36, "穴位后脑电门控主动 · 驱动画像反哺被动", 9.3, limit=190)

    # The horizontal C route terminates at the same two nodes as A and B.
    fork, join = 249, 605
    p.line([(238, mid), (fork, mid)], SLATE, 1.05)
    p.junction(fork, mid)
    for y, color in [(active, NAVY), (mid, AMBER), (passive, TEAL)]:
        branch = [(fork, mid)] if y == mid else [(fork, mid), (fork, y)]
        p.arrow([*branch, (265, y)], color)
        p.arrow([(481, y), (497, y)], color)
        merge = [(join, mid)] if y == mid else [(join, y), (join, mid)]
        p.line([(589, y), *merge], color, 1.05)
    p.junction(join, mid)
    p.arrow([(join, mid), (617, mid)], SLATE)
    p.frame(617, mid - 41, 145, 82, AMBER)
    p.center(691, mid - 23, "三轨独立归因与下一疗程决策", 9.7, 2, 131)
    p.center(691, mid - 6, "对照 A / B / C 拆解", 9.3)
    p.center(691, mid + 8, "纯主动、纯被动与交替增益", 9.3)
    p.center(691, mid + 22, "结合洗脱交叉复核", 9.3)
    # Split the return path at the pill edges, including in the vector output.
    loop_x, loop_y, loop_w = (189 + 689.5) / 2, 90, 220
    p.line([(689.5, mid - 41), (689.5, loop_y), (loop_x + loop_w / 2, loop_y)], AMBER, 1.05)
    p.arrow([(loop_x - loop_w / 2, loop_y), (189, loop_y), (189, mid - 41)], AMBER)
    pill(loop_x, loop_y, loop_w, 26, "延续治疗 · 进阶主动治疗 · 调整穴位或参数", 10, AMBER)

    p.arrow([(eeg_x, 502), (eeg_x, bottom)], NAVY)
    p.arrow([(request_x, bottom), (request_x, 502)], SLATE)
    pill(eeg_x - 35, 447, 56, 24, "脑电特征", 9, NAVY)
    pill(request_x + 35, 447, 56, 24, "刺激请求", 9)

    p.frame(32, 502, 140, 82, NAVY)
    p.center(102, 518, "超微脑电采集", 10.5, 2)
    p.eeg(52, 544, 100)
    p.center(102, 569, "8 导联 · 250 Hz")
    p.block(
        196, 502, 180, 82, "MetaBCI 兼容流与因果处理", "brainflow 同步缓冲", "brainda 严格因果滤波与去伪迹"
    )
    p.block(416, 502, 170, 82, "共用医疗安全互锁", "模式限幅与单相电荷检查", "看门狗与锁存急停", accent=RED)
    p.frame(610, 502, 150, 82, TEAL)
    p.center(685, 518, "自研双模式电刺激器", 10.5, 2)
    p.pulses(645, 542, TEAL)
    p.center(685, 569, "串口 CRC16 · 硬件独立关断", 9.3)
    p.line([(376, 543), (396, 543)], SLATE, 1.05)
    for start, end in [(172, 196), (396, 416), (586, 610)]:
        p.arrow([(start, 543), (end, 543)], SLATE)
    p.junction(396, 543)
    p.arrow([(396, 543), (396, 603)], SLATE)
    p.frame(239, 603, 314, 39)
    p.text(253, 622.5, "审计与回放存储", 10.5, 2)
    p.text(539, 622.5, "session_meta / events / eeg_snapshot", 9.5, align="right")
    return p


def closed_loop():
    p = Diagram(
        "fig2_dual_mode_closed_loop", 704, "主/被动单模式微闭环与独立疗效评估设计",
        note="k 与 τ_mi 按受试者个体校准，w_i、τ_low、τ_opt 与 τ_safe 待 M2 阶段用 MASS/VAS 标定。"
        "v0.2 采用仿真默认值，真机同步与独立硬件关断待台架测试。",
    )
    p.panel(18, 50, 352, 377, "a", "主动治疗微闭环", "MI-FES   ·   设定手势代偿")
    p.panel(384, 50, 390, 377, "b", "被动治疗微闭环", "TEAS-Deqi   ·   脑电评估与寻优")

    # Active path: a rejected window resets the detector, not the stimulus.
    p.block(42, 95, 138, 70, "卒中患者想象设定手势", "张手 / 抓握 / 伸腕", accent=NAVY)
    p.arrow([(180, 130), (207, 130)], NAVY)
    p.frame(207, 95, 141, 70)
    p.center(277.5, 108, "因果滤波与意图解码", 10.5, 2)
    p.eeg(231, 130, 93, scale=0.65)
    p.center(277.5, 152, "对侧 μ/β ERD · CSP/LDA", 9.3)
    p.arrow([(267, 165), (267, 202)], NAVY)
    p.center(318, 184, "个体校准 / 块间门控", 9.5)
    p.decision(267, 261, 89, 59, NAVY, "连续 k 窗 ≥ τ_mi", "且已过不应期？")
    p.arrow([(178, 261), (116, 261), (116, 185), (227, 185), (227, 165)], SLATE)
    p.center(149, 247, "否", 10, 1)
    p.center(158, 201, "清零继续监测")
    p.arrow([(267, 320), (267, 350)], NAVY)
    p.center(283, 335, "是", 10, 1)
    p.frame(182, 350, 166, 58, NAVY)
    p.center(265, 366, "安全互锁 → 双相 FES 输出", 10.5, 2)
    p.pulses(225, 390, NAVY)
    p.arrow([(182, 379), (60, 379), (60, 165)], NAVY)
    p.center(121, 348, "动作代偿与", 10, 1)
    p.center(121, 364, "本体感觉回传", 10, 1)

    # Passive path: discomfort overrides the three-way adaptation rule.
    p.frame(417, 95, 142, 57, TEAL)
    p.center(488, 111, "穴位电刺激输出", 10.5, 2)
    p.pulses(448, 134, TEAL, dense=True)
    p.arrow([(559, 123), (600, 123)], TEAL)
    p.block(600, 95, 153, 57, "患者被动响应", "无需想象穴位")
    p.arrow([(674, 152), (674, 171)], TEAL)
    p.frame(417, 171, 336, 55, AMBER)
    p.center(585, 187, "刺激后无伪迹窗 · 四维得气指数 D(t) = Σ w_i f_i", 10.5, 2)
    p.center(585, 209, "额中线 θ · 体感 μ · 频谱平衡 · 连接性，待 MASS/VAS 标定", 9.5)
    p.arrow([(674, 226), (674, 245)], TEAL)
    p.decision(674, 291, 82, 46, RED, "EMG / 不适度", "≥ τ_safe？")
    p.arrow([(674, 337), (674, 359)], RED)
    p.center(695, 346, "是", 10, 1)
    p.block(596, 359, 157, 49, "安全降流并保护保持", accent=RED)
    p.arrow([(592, 291), (559, 291)], AMBER)
    p.center(575, 276, "否", 10, 1)
    p.frame(417, 245, 142, 92, AMBER)
    for y in (276, 306):
        p.line([(424, y), (552, y)], LINE, 0.6)
    for i, (condition, action) in enumerate(
        [
            ("D < τ_low", "小步升流"),
            ("D ≥ τ_opt", "守气维持"),
            ("适应回落", "切换疏密波"),
        ]
    ):
        p.text(426, 261 + 30 * i, condition, 9.5, 1)
        p.text(550, 261 + 30 * i, action, 9.5, align="right")
    p.arrow([(488, 337), (488, 359)], AMBER)
    p.arrow([(596, 383), (559, 383)], RED)
    p.block(417, 359, 142, 49, "下一脉冲串参数", "调穴与起始策略须复核", accent=TEAL)
    p.arrow([(417, 383), (399, 383), (399, 123), (417, 123)], TEAL)
    timeline(p)
    return p


def timeline(p):
    p.panel(
        18, 443, 756, 222, "c", "三轨独立疗效归因与交替互调实验时间轴",
        "按 protocol_arm 分臂记录   ·   块间静息检查",
    )
    checkpoints = (152, 298, 444, 590)
    rows = (543, 579, 615)
    blocks = [(a + b) / 2 for a, b in pairwise(checkpoints)]
    for x, label in zip(blocks, ("块 I", "块 II", "块 III")):
        p.center(x, 497, label, 10.5, 2)
    for i, (x, detail) in enumerate(zip(checkpoints, ("Pre 静息基线", "静息检查窗", "静息检查窗", "Post + 量表"))):
        p.center(x, 489, f"EEG{i}", 10.5, 2)
        p.center(x, 505, detail, 9)
        # Stop the guides on either side of each checkpoint.
        for start, end in zip((519, rows[0] + 5, rows[1] + 5), rows):
            p.line([(x, start), (x, end - 5)], "#94A3B8", 0.8, True)
    p.center(644, 489, "Washout", 10.5, 2)
    p.center(644, 505, "洗脱交叉", 9)
    p.center(724, 497, "独立归因", 10.5, 2)

    arms = [
        ("Arm A  纯主动轨", (NAVY, NAVY, NAVY), "纯主动效应"),
        ("Arm B  纯被动轨", (TEAL, TEAL, TEAL), "纯被动效应"),
        ("Arm C  交替互调轨", (NAVY, TEAL, NAVY), "交替融合增益"),
    ]
    for y, (arm, course, effect) in zip(rows, arms):
        p.text(34, y - 6, arm, 10, 1)
        for (x, end), center, color in zip(pairwise(checkpoints), blocks, course):
            p.arrow([(x + 5, y), (end - 5, y)], color, dashed=color == TEAL)
            p.center(center, y - 13, "MI-FES" if color == NAVY else "TEAS", 9.5, 1)
        p.arrow([(checkpoints[-1] + 5, y), (684, y)], SLATE, dashed=True)
        for x in checkpoints:
            p.ax.add_patch(Circle((x, y), 4, fc=WHITE, ec=AMBER, lw=1.2, zorder=3))
        p.center(724, y, effect, 10, 1)

    # Route the EEG2 gate beneath the last MI-FES block, clear of the time axis.
    y = rows[-1]
    start, end = checkpoints[2], blocks[2]
    t = np.linspace(0, np.pi, 40)
    arc = list(zip(start + (end - start) * (1 - np.cos(t)) / 2, y + 12 + 10 * np.sin(t)))
    p.arrow([(start, y + 5), *arc, (end, y + 3)], AMBER)
    p.text((start + end) / 2, y + 35, "门控/调门槛", 9.5, 1, AMBER, "center")
    p.text(644, y - 13, "反哺下轮穴位", 9.5, 1, AMBER, "center")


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-roadmap", action="store_true", help="also regenerate Figure 3")
    pages = [architecture(), closed_loop()]
    if parser.parse_args().include_roadmap:
        pages.append(roadmap())
    with TemporaryDirectory() as folder:
        fonts = prepare_fonts(Path(folder), pages)
        for page in pages:
            page.render(fonts)


if __name__ == "__main__":
    main()
