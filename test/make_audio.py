# SPDX-FileCopyrightText: © 2026 Lorenz Schwarz
# SPDX-License-Identifier: Apache-2.0
#
# Turn audio_tb.v captures into WAV files and a waveform plot.
# Usage: python3 make_audio.py <noise_capture> <freeze_capture> <outdir>

import struct
import sys
import wave
from pathlib import Path

SR = 48000
AMP = 0.6


def load(path):
    """Each line is uo_out as 8 binary chars, MSB (bit 7, MUX_OUT) first."""
    lines = Path(path).read_text().split()
    return [[int(c) for c in line] for line in lines]  # row[0]=uo[7] ... row[7]=uo[0]


def write_wav(path, bits, samples_per_bit):
    frames = bytearray()
    for b in bits:
        v = int((AMP if b else -AMP) * 32767)
        frames += struct.pack("<h", v) * samples_per_bit
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(bytes(frames))
    print(f"wrote {path} ({len(bits)*samples_per_bit/SR:.1f}s)")


def plot_taps(rows, path, n=160):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # rows[i] = [uo7 .. uo0]; display MUX_OUT on top, TAP28..TAP4 below
    names = ["MUX_OUT (stage 32)", "TAP28", "TAP24", "TAP20", "TAP16",
             "TAP12", "TAP8", "TAP4"]
    fig, ax = plt.subplots(figsize=(12, 7))
    t = range(n)
    for trace_idx in range(8):
        sig = [rows[i][trace_idx] for i in range(n)]
        offset = (7 - trace_idx) * 2
        ax.step(t, [s * 1.4 + offset for s in sig], where="post", linewidth=1.2)
        ax.text(-2, offset + 0.6, names[trace_idx], ha="right", va="center",
                fontsize=10, family="monospace")
    ax.set_xlim(-22, n)
    ax.set_yticks([])
    ax.set_xlabel("LFSR steps (clock cycles)")
    ax.set_title("tt_um_sclw_lfsr32 simulation — output pins\n"
                 "parallel taps are the same sequence, phase-shifted by 4 steps each")
    for spine in ("left", "right", "top"):
        ax.spines[spine].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    print(f"wrote {path}")


def find_period(bits, max_p=128):
    for p in range(1, max_p):
        if all(bits[i] == bits[i + p] for i in range(len(bits) - p)):
            return p
    return None


if __name__ == "__main__":
    noise_cap, freeze_cap, outdir = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    outdir.mkdir(parents=True, exist_ok=True)

    rows = load(noise_cap)
    mux = [r[0] for r in rows]
    # 1 sample/bit -> 48 kHz step rate (RATE=0 relative to a 48 kHz-equivalent clock)
    write_wav(outdir / "01_noise_48k.wav", mux, 1)
    # 8 samples/bit -> 6 kHz step rate (what the RATE divider does): grainy
    write_wav(outdir / "02_grainy_6k.wav", mux[: len(mux) // 8], 8)
    plot_taps(rows, outdir / "taps_waveform.png")

    frows = load(freeze_cap)
    fmux = [r[0] for r in frows]
    p = find_period(fmux[100:2000])
    print(f"freeze-mode period: {p} steps (expected 32)")
    write_wav(outdir / "03_freeze_loop_1500hz.wav", fmux, 1)
    write_wav(outdir / "04_freeze_loop_187hz.wav", fmux[: len(fmux) // 8], 8)
