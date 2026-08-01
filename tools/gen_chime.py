# tools/gen_chime.py —— 生成一个柔和的两音提示音（880Hz → 1320Hz，带淡入淡出）
import math
import struct
import wave
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "static" / "chime.wav"
SR = 44100
DUR = 0.9


samples = []
# 音符1：880Hz 0.45s
samples += [0.45 * math.sin(2 * math.pi * 880 * (n / SR)) for n in range(int(0.45 * SR))]
# 音符2：1320Hz 0.35s（延迟 0.45s）
samples += [0.45 * math.sin(2 * math.pi * 1320 * (n / SR)) for n in range(int(0.35 * SR))]
# 淡出到末尾
total = len(samples)
samples = [s * min(1, (total - i) / (0.06 * SR)) for i, s in enumerate(samples)]

with wave.open(str(OUT), "w") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s)) * 32767)) for s in samples))

print(f"生成 {OUT}")
