"""Rasterize BrandMark.vue at 4x resolution and encode PNG, ICO and ICNS."""

from math import ceil, hypot, sqrt
from pathlib import Path
from struct import pack
import zlib

ICONS = Path(__file__).resolve().parents[1] / "clinical-console/src-tauri/icons"
PALETTE = ((0, 0, 0), (15, 76, 129), (255, 255, 255), (120, 225, 207))


def raster(size: int) -> bytes:
    width = size * 4
    scale = width / 48
    rows = [bytearray(width) for _ in range(width)]

    def span(y, left, right, color):
        lo = ceil(left * scale - 0.5)
        hi = ceil(right * scale - 0.5)
        rows[y][lo:hi] = bytes([color]) * (hi - lo)

    for y in range(width):
        dy = max(0, abs((y + 0.5) / scale - 24) - 11)
        edge = 13 - sqrt(169 - dy * dy)
        span(y, edge, 48 - edge, 1)

    def dot(x, y, radius, color):
        for i in range(ceil((y - radius) * scale - 0.5), ceil((y + radius) * scale - 0.5)):
            half = sqrt(max(0, radius**2 - ((i + 0.5) / scale - y) ** 2))
            span(i, x - half, x + half, color)

    def stroke(start, segments, radius, color):
        x, y = start
        for a, b, c, d, end_x, end_y in segments:
            steps = ceil(
                3
                * scale
                * max(hypot(a - x, b - y), hypot(c - a, d - b), hypot(end_x - c, end_y - d))
            )
            for i in range(steps + 1):
                t = i / steps
                u = 1 - t
                dot(
                    u**3 * x + 3 * u * u * t * a + 3 * u * t * t * c + t**3 * end_x,
                    u**3 * y + 3 * u * u * t * b + 3 * u * t * t * d + t**3 * end_y,
                    radius,
                    color,
                )
            x, y = end_x, end_y

    stroke(
        (7, 25),
        [
            (9, 25, 11, 25, 13, 25),
            (18, 25, 18, 12, 23, 12),
            (29, 12, 26, 35, 32, 35),
            (36, 35, 36, 25, 41, 25),
        ],
        1.65,
        2,
    )
    stroke(
        (10, 32),
        [(12, 32, 14, 32, 15, 32), (23, 32, 21, 18, 30, 18), (32, 18, 34, 18, 36, 18)],
        1.3,
        3,
    )
    dot(36, 18, 3.8, 3)

    raw = bytearray()
    for y in range(0, width, 4):
        raw.append(0)  # PNG filter byte
        for x in range(0, width, 4):
            samples = b"".join(row[x : x + 4] for row in rows[y : y + 4])
            count = 16 - samples.count(0)
            if count == 16 and samples.count(samples[0]) == 16:
                raw.extend(PALETTE[samples[0]])
            else:
                for channel in range(3):
                    raw.append(round(sum(PALETTE[i][channel] for i in samples) / max(1, count)))
            raw.append(round(count * 255 / 16))
    return raw


def png(size):
    def chunk(kind, data):
        return pack(">I", len(data)) + kind + data + pack(">I", zlib.crc32(kind + data))

    header = pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raster(size), 9))
        + chunk(b"IEND", b"")
    )


def main():
    ICONS.mkdir(parents=True, exist_ok=True)
    types = {
        16: b"icp4",
        32: b"icp5",
        64: b"icp6",
        128: b"ic07",
        256: b"ic08",
        512: b"ic09",
        1024: b"ic10",
    }
    images = {size: png(size) for size in (*types, 48)}
    for size, name in [(32, "32x32"), (128, "128x128"), (256, "128x128@2x"), (512, "icon")]:
        (ICONS / (name + ".png")).write_bytes(images[size])

    sizes = (16, 32, 48, 64, 128, 256)
    directory = pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    for size in sizes:
        length = len(images[size])
        directory += pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, length, offset)
        offset += length
    (ICONS / "icon.ico").write_bytes(directory + b"".join(images[s] for s in sizes))

    data = b"".join(kind + pack(">I", len(images[s]) + 8) + images[s] for s, kind in types.items())
    (ICONS / "icon.icns").write_bytes(b"icns" + pack(">I", len(data) + 8) + data)


if __name__ == "__main__":
    main()
