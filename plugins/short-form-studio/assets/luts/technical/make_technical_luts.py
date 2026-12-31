#!/usr/bin/env python3
"""Build the Short-Form Studio technical conversion LUTs (log footage -> normal Rec.709).

These are generated from the camera makers' PUBLISHED transfer curves and standard colour-space
maths, so they belong to this project and can be shipped freely:

  applelog_to_rec709.cube  Apple Log curve (Apple Log Profile White Paper) + Rec.2020 -> Rec.709 primaries.
                           Apple Log 2 uses the same curve with a wider gamut: this conversion works
                           for it, but colours can look slightly muted.
  slog3_to_rec709.cube     Sony S-Log3 curve + S-Gamut3.Cine -> Rec.709 primaries.

  hlg_to_rec709.cube       HDR video as iPhones record it by default (HLG, ITU-R BT.2100) -> Rec.709.
  pq_to_rec709.cube        HDR10 video (PQ, SMPTE ST 2084 / BT.2100) -> Rec.709.

The HDR pair starts from the brightness a screen would show and rolls it into normal range, tuned to match the normal
video Apple makes from the same iPhone clips.

The log pair is a neutral starting point: log -> scene linear -> Rec.709 primaries -> soft highlight
roll-off (18% grey stays at 18%) -> Rec.709 camera curve. A creative Rec.709 look can go on top.

Run:  python3 make_technical_luts.py   (writes the .cube files next to this script)
"""
from pathlib import Path
import numpy as np

N = 33  # grid size

# ---- log decoders (code value 0..1 -> scene-linear, 0.18 = mid grey) ----
def applelog_to_linear(p):
    R0, Rt, c, beta, gamma, delta = -0.05641088, 0.01, 47.28711236, 0.00964052, 0.08550479, 0.69336945
    Pt = gamma * np.log2(Rt + beta) + delta
    return np.where(p >= Pt, 2.0 ** ((p - delta) / gamma) - beta,
                    np.where(p >= 0, np.sqrt(np.maximum(p, 0) / c) + R0, R0))


def slog3_to_linear(p):
    cv = p * 1023.0
    return np.where(cv >= 171.2102946929,
                    10.0 ** ((cv - 420.0) / 261.5) * (0.18 + 0.01) - 0.01,
                    (cv - 95.0) * 0.01125 / (171.2102946929 - 95.0))


# ---- primaries -> Rec.709 (linear RGB, rows sum to 1 so neutrals stay neutral) ----
REC2020_TO_709 = np.array([[1.6605, -0.5876, -0.0728],
                           [-0.1246, 1.1329, -0.0083],
                           [-0.0182, -0.1006, 1.1187]])
SGAMUT3CINE_TO_709 = np.array([[1.6269474, -0.5401385, -0.0868089],
                               [-0.1785155, 1.4179409, -0.2394254],
                               [-0.0444361, -0.1959199, 1.2403560]])


def tone(x, white=8.0):
    """Extended-Reinhard shoulder, pre-scaled so 0.18 maps to 0.18 (mid grey unchanged)."""
    f = lambda v: v * (1 + v / white ** 2) / (1 + v)
    lo, hi = 0.18, 0.5
    for _ in range(60):  # solve f(k*0.18) = 0.18
        k = (lo + hi) / 2
        lo, hi = (k, hi) if f(k) < 0.18 else (lo, k)
    k = k / 0.18
    x = np.maximum(x, 0) * k
    return np.clip(f(x), 0, 1)


def oetf709(L):
    return np.where(L < 0.018, 4.5 * L, 1.099 * np.power(L, 0.45) - 0.099)


def convert(rgb, decode, matrix, use_matrix=True):
    lin = decode(rgb)
    if use_matrix:
        lin = lin @ matrix.T
    return np.clip(oetf709(tone(lin)), 0, 1)


# ---- HDR signal (0..1) -> screen light, 1.0 = HDR reference white (203 nits) ----
Y2020 = np.array([0.2627, 0.6780, 0.0593])
Y709 = np.array([0.2126, 0.7152, 0.0722])


def hlg_to_light(p):
    a, b, c = 0.17883277, 0.28466892, 0.55991073
    scene = np.where(p <= 0.5, p ** 2 / 3, (np.exp((p - c) / a) + b) / 12)
    y = np.maximum(scene @ Y2020, 1e-9)[..., None]
    return scene * y ** 0.2 * 1000 / 203          # BT.2100 system gamma 1.2 on a 1000-nit screen


def pq_to_light(p):
    m1, m2, c1, c2, c3 = 2610 / 16384, 2523 / 32, 3424 / 4096, 2413 / 128, 2392 / 128
    e = np.power(p, 1 / m2)
    return 10000 * np.power(np.maximum(e - c1, 0) / (c2 - c3 * e), 1 / m1) / 203


def convert_hdr(rgb, decode, gain=0.39, knee=0.05, sat=1.1, hue=0.9, soft=0.1, gamma=2.4):
    """The numbers were tuned on real iPhone clips so the result matches the normal video Apple's own converter makes
    from them (average difference about 2%, also on clips not used for the tuning)."""
    peak = 1000 / 203 * gain
    lin = np.minimum(decode(rgb) * gain, peak)
    w = (peak - knee) / (1 - knee)

    def roll(x):                                    # straight up to the knee, then a soft shoulder that ends at white
        s = np.maximum(x - knee, 0) / (1 - knee)
        return np.where(x <= knee, x, knee + (1 - knee) * s * (1 + s / w ** 2) / (1 + s))

    top = np.maximum(lin.max(-1, keepdims=True), 1e-9)
    lin = hue * lin * roll(top) / top + (1 - hue) * roll(lin)     # mostly by the brightest channel: keeps the hue
    lin = lin @ REC2020_TO_709.T
    y = np.maximum(lin @ Y709, 0)[..., None]
    lin = y + (lin - y) * sat
    low = lin.min(-1, keepdims=True)
    eased = y + (lin - y) * np.where(low < 0, y / np.maximum(y - low, 1e-9), 1)    # too vivid for Rec.709: toward grey
    return np.clip(soft * eased + (1 - soft) * lin, 0, 1) ** (1 / gamma)


def write_cube(path, title, decode, matrix=None):
    g = np.linspace(0, 1, N)
    # .cube order: red changes fastest, then green, then blue
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")
    rgb = np.stack([r, gg, b], -1).reshape(-1, 3)
    out = convert_hdr(rgb, decode) if matrix is None else convert(rgb, decode, matrix)
    with open(path, "w") as fh:
        fh.write(f'TITLE "{title}"\n# Generated by Short-Form Studio make_technical_luts.py from published camera curves.\n')
        fh.write(f"LUT_3D_SIZE {N}\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n")
        for v in out:
            fh.write(f"{v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    write_cube(here / "applelog_to_rec709.cube", "Apple Log to Rec.709 (Short-Form Studio)", applelog_to_linear, REC2020_TO_709)
    write_cube(here / "slog3_to_rec709.cube", "S-Log3 to Rec.709 (Short-Form Studio)", slog3_to_linear, SGAMUT3CINE_TO_709)
    write_cube(here / "hlg_to_rec709.cube", "HLG to Rec.709 (Short-Form Studio)", hlg_to_light)
    write_cube(here / "pq_to_rec709.cube", "PQ to Rec.709 (Short-Form Studio)", pq_to_light)
    print("wrote the four .cube files in", here)
