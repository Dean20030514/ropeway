# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.2: what Iray's lights, dome, emission and tone mapper come to in Blender's units, from the renders of
tests/daz/light_compare.dsa (its run folder: truth.json and the PNGs).

The unit is the dome: Blender's world strength is the dome's radiance (Environment Intensity times the map), so the
grey plane under the uniform dome (calib) gives the plane's albedo, and a light's irradiance on the plane follows from
the plane's brightness under it, E = pi * plane / calib in W/m^2 of Blender. From E:
  point (and sphere) lights: Blender power P = 4 pi E d^2 (W), spot the same (Blender's spot power is the power of the
  point light it is cut from), sun strength = E (W/m^2), area lights from their exact on-axis irradiance;
  emission: radiance of the plate seen face on; tone mapper: pixel / radiance, Blender's exposure its log2;
  dome: the map's (u, v) the centre of each view shows.

Run: python -I tests/daz/light_fit.py <run folder> [--json <file>]
Exit: 0 printed, 2 usage or missing files.
"""

import json
import math
import os
import struct
import sys
import zlib

GAMMA = 2.2  # Iray's PNGs under the tone mapper's gamma (platform-facts.md "rendering with Iray")
CLIP = 0.85  # linear values above this may be clipped


def read_png(path):
    """(width, height, rows of [r, g, b] linear floats) of an 8-bit RGB or RGBA PNG without interlacing."""
    with open(path, "rb") as f:
        data = f.read()
    pos, idat, header = 8, b"", None
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", data[pos + 8:pos + 8 + n])
        elif kind == b"IDAT":
            idat += data[pos + 8:pos + 8 + n]
        pos += 12 + n
    if header is None:
        raise ValueError(f"{path}: no IHDR")
    w, h, depth, ctype, _, _, interlace = header
    if depth != 8 or ctype not in (2, 6) or interlace:
        raise ValueError(f"{path}: {depth}-bit colour type {ctype}, interlace {interlace}")
    bpp = 3 if ctype == 2 else 4
    raw = zlib.decompress(idat)
    stride = w * bpp
    prev = bytearray(stride)
    rows = []
    for y in range(h):
        ft = raw[y * (stride + 1)]
        cur = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = cur[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if ft == 1:
                cur[i] = (cur[i] + a) & 255
            elif ft == 2:
                cur[i] = (cur[i] + b) & 255
            elif ft == 3:
                cur[i] = (cur[i] + (a + b) // 2) & 255
            elif ft == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                cur[i] = (cur[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append([[(cur[x * bpp + k] / 255.0) ** GAMMA for k in range(3)] for x in range(w)])
        prev = cur
    return w, h, rows


def patch(rows, cx, cy, r):
    """Mean [r, g, b] and the largest channel value of the (2r) x (2r) pixels around (cx, cy)."""
    px = [rows[y][x] for y in range(cy - r, cy + r) for x in range(cx - r, cx + r)]
    mean = [sum(p[k] for p in px) / len(px) for k in range(3)]
    return mean, max(max(p) for p in px)


def luminance(c):
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def mat_axes(m):
    return [[m[r][c] for r in range(3)] for c in range(3)], [m[0][3], m[1][3], m[2][3]]


def pixel_ray(shot, px, py):
    """World origin and direction of the ray through pixel (px, py) (Frame Width is the image height, square image)."""
    n = shot["size"]
    cam = shot["camera"]
    (ax, ay, az), o = mat_axes(cam["matrix"])
    t = cam["frame_width"] / 2.0 / cam["focal_length"]
    x = ((px + 0.5) / n * 2.0 - 1.0) * t
    y = (1.0 - (py + 0.5) / n * 2.0) * t
    d = [x * ax[i] + y * ay[i] - az[i] for i in range(3)]
    return o, d


class Run:
    def __init__(self, folder):
        self.folder = folder
        with open(os.path.join(folder, "truth.json"), encoding="utf-8") as f:
            self.truth = json.load(f)
        self.groups = {}
        for s in self.truth["shots"]:
            self.groups.setdefault(s["group"], []).append(s)
        self.images = {}

    def image(self, shot):
        if shot["file"] not in self.images:
            self.images[shot["file"]] = read_png(os.path.join(self.folder, shot["file"]))
        return self.images[shot["file"]]

    def best(self, group, r=None):
        """The group's brightest shot whose centre is not clipped: (shot, centre colour / cm^2 factor, levels seen)."""
        best, seen = None, []
        for s in self.groups[group]:
            w, h, rows = self.image(s)
            mean, peak = patch(rows, w // 2, h // 2, r or 1)  # 2 x 2 px: the plane's light falls off
            seen.append((s["level"], round(luminance(mean), 4), round(peak, 3)))
            if peak < CLIP and (best is None or luminance(mean) > luminance(best[1])):
                best = (s, mean)
        if best is None:
            return None, None, seen
        return best[0], [c / best[0]["tonemapper"]["cm2 Factor"] for c in best[1]], seen


def rect_irradiance(width, height, d, n=200):
    """On-axis irradiance at distance d from a uniform Lambertian rectangle of unit radiance (same units)."""
    total = 0.0
    for i in range(n):
        x = (i + 0.5) / n * width - width / 2.0
        for j in range(n):
            y = (j + 0.5) / n * height - height / 2.0
            r2 = x * x + y * y + d * d
            total += d * d / (r2 * r2)
    return total * (width / n) * (height / n)


def fit(folder):
    run = Run(folder)
    res = {"groups": {}, "notes": []}
    sky = run.best("calib-sky")[1]
    calib = run.best("calib")[1]
    if sky is None or calib is None:
        raise ValueError("calib or calib-sky clipped or missing")
    k_lin = luminance(sky)  # pixel per dome radiance per cm^2 factor
    albedo = luminance(calib) / k_lin
    res["linear_scale"] = k_lin
    res["albedo"] = albedo
    unit = luminance(calib)  # plane under radiance 1, per cm^2 factor
    lights = {}
    for g in sorted(run.groups):
        if g.startswith(("calib", "tm-", "emission-", "dome-", "sky-")):
            continue
        s, val, seen = run.best(g)
        entry: dict = {"levels": seen}
        res["groups"][g] = entry
        if s is None or val is None:
            entry["error"] = "every level clipped or none rendered"
            continue
        e_rgb = [math.pi * v / unit for v in val]  # Blender W/m^2 on the plane under the light (per channel)
        e = luminance(e_rgb)
        entry["E"] = e
        entry["rgb"] = [c / e for c in e_rgb] if e > 0 else None
        light = s["lights"][0]
        props = light["props"]
        d = light["matrix"][1][3] / 100.0  # metres above the plane
        entry["height_m"] = d
        flux = props.get("Flux")
        cls = light["class"]
        geometry = props.get("Light Geometry", "Point")
        if cls == "DzDistantLight":
            tilt = math.acos(max(-1.0, min(1.0, -light["minus_z"][1])))
            entry["sun_strength"] = e / math.cos(tilt)
            if flux:
                entry["sun_per_lux"] = entry["sun_strength"] / flux
        elif geometry in ("Rectangle", "Disc"):
            wid, hei = props["Width"] / 100.0, props["Height"] / 100.0
            if geometry == "Rectangle":
                area, ff = wid * hei, rect_irradiance(wid, hei, d)
            else:
                rad = wid / 2.0
                area, ff = math.pi * rad * rad, math.pi * rad * rad / (rad * rad + d * d)
            radiance = e / ff
            entry["area_power"] = math.pi * area * radiance  # Blender's area light: P = pi A L, one-sided
            if flux:
                entry["area_watt_per_lm"] = entry["area_power"] / flux
        else:
            entry["point_power"] = 4.0 * math.pi * e * d * d
            if flux:
                entry["watt_per_lm"] = entry["point_power"] / flux
        entry["photometric"] = props.get("Photometric Mode")
        lights[g] = entry
    # spot and IES: intensity against the angle from the light's axis, along the image's middle row and column
    for g in [g for g in run.groups if g.startswith(("spot-", "ies", "disc-spot", "plain-spot", "point-1500", "plain-point", "sphere-1500", "rectangle-1500", "disc-1500"))]:
        s, _, _ = run.best(g)
        if s is None:
            continue
        w, h, rows = run.image(s)
        light = s["lights"][0]
        lp = [light["matrix"][i][3] for i in range(3)]
        prof = {}
        for px in range(w):
            for py in (h // 2,):
                o, dvec = pixel_ray(s, px, py)
                if dvec[1] >= 0:
                    continue
                t = -o[1] / dvec[1]
                hit = [o[i] + t * dvec[i] for i in range(3)]
                v = [hit[i] - lp[i] for i in range(3)]
                dist = math.sqrt(sum(c * c for c in v))
                ang = math.degrees(math.acos(max(-1.0, min(1.0, -v[1] / dist))))
                irr = luminance(rows[py][px]) / s["tonemapper"]["cm2 Factor"] * math.pi / unit
                intensity = irr * (dist / 100.0) ** 2 / (-v[1] / dist)  # W/sr (Blender)
                prof[round(ang)] = round(intensity * 4.0 * math.pi, 3)  # as point light power
        res["groups"][g]["profile_deg_to_power"] = dict(sorted(prof.items()))
    # tone mapper: pixel / radiance under each setting; Blender's exposure is its log2
    tms = {}
    for g in [g for g in run.groups if g.startswith("tm-")]:
        best = None
        for s in run.groups[g]:
            w, h, rows = run.image(s)
            mean, peak = patch(rows, w // 2, h // 2, 2)
            f = s["environment"]["Environment Intensity"]
            if peak < CLIP and (best is None or luminance(mean) > best[0]):
                best = (luminance(mean), luminance(mean) / (albedo * f), s["level"])
        if best:
            tms[g] = {"scale": best[1], "exposure": math.log2(best[1]), "level": best[2]}
    res["tonemapper"] = tms
    # emission: radiance of the plate face on, per unit value
    em = {}
    for g in [g for g in run.groups if g.startswith("emission-")]:
        s, val, seen = run.best(g, 2)
        if s is None:
            em[g] = {"error": "clipped", "levels": seen}
            continue
        radiance = luminance(val) / k_lin
        lum = s["emitter"]["Luminance"]
        em[g] = {"unit": s.get("unit"), "radiance_per_value": radiance / lum,
                 "efficacy": s["emitter"].get("Luminous Efficacy"), "level": s["level"]}
    res["emission"] = em
    # dome: which (u, v) of the map the centre of each view shows
    dome = {}
    for g in [g for g in run.groups if g.startswith("dome-")]:
        s = run.groups[g][0]
        w, h, rows = run.image(s)
        mean, _ = patch(rows, w // 2, h // 2, 2)
        c = [v / (k_lin * s["tonemapper"]["cm2 Factor"]) for v in mean]
        u = (math.atan2(c[1] - 0.5, c[0] - 0.5) / (2.0 * math.pi)) % 1.0
        v = 1.0 - (c[2] - 0.1) / 0.8
        az = mat_axes(s["camera"]["matrix"])[0][2]
        dome[g] = {"view": [round(-a, 3) for a in az], "u": round(u, 3), "v": round(v, 3),
                   "colour": [round(x, 3) for x in c]}
    res["dome"] = dome
    # sun and sky: where the sun's disc is (the brightest pixels of a camera looking up, at a level where the sky is
    # not clipped), and the plane's light under them (E, as for the lights)
    sky = {}
    for g in [g for g in run.groups if g.startswith("sky-up-")]:
        best = None
        for s in run.groups[g]:
            w, h, rows = run.image(s)
            lum = [[luminance(p) for p in row] for row in rows]
            top = max(max(r) for r in lum)
            if best is None or (top < CLIP and (best[0] >= CLIP or top > best[0])):
                best = (top, s, lum)
        top, s, lum = best
        w, h = len(lum[0]), len(lum)
        pts = [(x, y, lum[y][x]) for y in range(h) for x in range(w) if lum[y][x] >= 0.5 * top]
        tw = sum(p[2] for p in pts)
        cx, cy = sum(p[0] * p[2] for p in pts) / tw, sum(p[1] * p[2] for p in pts) / tw
        o, d = pixel_ray(s, cx - 0.5, cy - 0.5)
        n = math.sqrt(sum(c * c for c in d))
        sky[g] = {"sun_direction": [round(c / n, 4) for c in d], "peak": round(top, 3), "pixels": len(pts),
                  "level": s["level"], "sky_mean": sum(map(sum, lum)) / (w * h) / s["tonemapper"]["cm2 Factor"] / k_lin}
    for g in [g for g in run.groups if g.startswith("sky-plane-")]:
        s, val, seen = run.best(g)
        if s is not None and val is not None:
            sky[g] = {"E": math.pi * luminance(val) / unit, "rgb": [round(c / luminance(val), 3) for c in val]}
    res["sky"] = sky
    return res


def main(argv):
    args = list(argv)
    out_json = None
    if "--json" in args:
        i = args.index("--json")
        out_json = args[i + 1]
        del args[i:i + 2]
    if len(args) != 1 or not os.path.isfile(os.path.join(args[0], "truth.json")):
        print(__doc__)
        return 2
    res = fit(args[0])
    text = json.dumps(res, indent=1)
    if out_json:
        with open(out_json, "w", encoding="utf-8") as f:
            f.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
