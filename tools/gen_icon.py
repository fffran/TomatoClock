# tools/gen_icon.py —— 纯标准库生成番茄图标（PNG + ICO）
import struct
import zlib
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
ASSETS.mkdir(exist_ok=True)
SIZE = 256

# 简单番茄：红圆 + 绿蒂，抗锯齿用 4x 超采样
def px(x, y):
    # 归一化到 [-1,1]
    nx = (x / SIZE) * 2 - 1
    ny = (y / SIZE) * 2 - 1
    r = (nx) ** 2 + (ny + 0.12) ** 2
    if r < 0.62 ** 2:
        return (255, 127, 80)  # primary-100 珊瑚橙
    # 蒂
    if (nx - 0.0) ** 2 + (ny - 0.55) ** 2 < 0.16 ** 2:
        return (139, 69, 19)   # accent-100
    return (0, 0, 0, 0)        # 透明


rows = b""
for y in range(SIZE):
    row = bytearray([0])  # filter none
    for x in range(SIZE):
        c = px(x + 0.5, y + 0.5)
        row += bytes(c[:4] if len(c) == 4 else (c[0], c[1], c[2], 255))
    rows += bytes(row)


def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


png = (b"\x89PNG\r\n\x1a\n"
       + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0))
       + chunk(b"IDAT", zlib.compress(rows))
       + chunk(b"IEND", b""))
(ASSETS / "tray.png").write_bytes(png)

# ICO（内含 256 PNG）
ico = (struct.pack("<HHH", 0, 1, 1)
       + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22)
       + png)
(ASSETS / "app.ico").write_bytes(ico)
print("已生成 assets/tray.png 与 assets/app.ico")
