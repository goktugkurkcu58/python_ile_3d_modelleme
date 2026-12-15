#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KROKİDEN 3B BİNA ÜRETİCİ
------------------------
- Ek kütüphane gerekmez (sadece Python + tkinter).
- Katmanlar: Kat Planı / Merdiven / Çatı  (üst üste çizilir)
- Ölçüler santimetre (cm) cinsindendir. Çıktı: .glb (önerilen) veya .obj

Çalıştırma:   python kroki_3b_bina.py
"""
import json
import math
import os
import struct
import sys

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
except ImportError:  # tkinter yoksa sadece geometri fonksiyonları kullanılabilir
    tk = None

# =====================================================================
#  GEOMETRİ
# =====================================================================

def area2(p):
    """İşaretli alanın 2 katı (CCW ise pozitif)."""
    return sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1]
               for i in range(len(p)))


def clean(poly):
    """Ardışık aynı noktaları temizler."""
    out = []
    for pt in poly:
        if not out or math.hypot(pt[0] - out[-1][0], pt[1] - out[-1][1]) > 1e-6:
            out.append((float(pt[0]), float(pt[1])))
    while len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= 1e-6:
        out.pop()
    return out


def ccw(poly):
    p = clean(poly)
    if len(p) >= 3 and area2(p) < 0:
        p.reverse()
    return p


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def in_tri(p, a, b, c):
    return cross(a, b, p) >= -1e-9 and cross(b, c, p) >= -1e-9 and cross(c, a, p) >= -1e-9


def triangulate(poly):
    """Kulak kesme yöntemi. poly CCW olmalı. (i, j, k) indeks üçlüleri döner."""
    idx = list(range(len(poly)))
    tris = []
    guard = 0
    while len(idx) > 3 and guard < 100000:
        guard += 1
        m = len(idx)
        found = False
        for i in range(m):
            a, b, c = idx[i - 1], idx[i], idx[(i + 1) % m]
            if cross(poly[a], poly[b], poly[c]) <= 1e-9:
                continue
            if any(in_tri(poly[j], poly[a], poly[b], poly[c]) for j in idx if j not in (a, b, c)):
                continue
            tris.append((a, b, c))
            idx.pop(i)
            found = True
            break
        if not found:  # dejenere durum: en düz köşeyi at
            i = min(range(m), key=lambda k: abs(cross(poly[idx[k - 1]], poly[idx[k]],
                                                      poly[idx[(k + 1) % m]])))
            idx.pop(i)
    if len(idx) == 3:
        tris.append(tuple(idx))
    return tris


def centroid(p):
    a = area2(p)
    if abs(a) < 1e-9:
        return (sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p))
    cx = cy = 0.0
    for i in range(len(p)):
        x0, y0 = p[i]
        x1, y1 = p[(i + 1) % len(p)]
        k = x0 * y1 - x1 * y0
        cx += (x0 + x1) * k
        cy += (y0 + y1) * k
    return (cx / (3 * a), cy / (3 * a))


def clip_half(poly, axis, c, keep_ge):
    """Çokgeni eksene paralel x=c (axis=0) veya y=c (axis=1) çizgisiyle keser."""
    def inside(q):
        return q[axis] >= c - 1e-9 if keep_ge else q[axis] <= c + 1e-9

    def inter(a, b):
        t = (c - a[axis]) / (b[axis] - a[axis])
        q = [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]
        q[axis] = c
        return (q[0], q[1])

    out = []
    prev = poly[-1]
    for cur in poly:
        pi, ci = inside(prev), inside(cur)
        if ci:
            if not pi:
                out.append(inter(prev, cur))
            out.append(cur)
        elif pi:
            out.append(inter(prev, cur))
        prev = cur
    return out


# =====================================================================
#  MESH
# =====================================================================

COLORS = {
    "Temel": (0.45, 0.45, 0.47),
    "Duvar": (0.93, 0.91, 0.86),
    "Doseme": (0.60, 0.60, 0.62),
    "Merdiven": (0.72, 0.66, 0.55),
    "Cati": (0.62, 0.25, 0.20),
}


class Mesh:
    def __init__(self):
        self.parts = {}  # malzeme -> (köşeler, üçgenler)

    def tri(self, mat, a, b, c):
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        if nx * nx + ny * ny + nz * nz < 1e-12:
            return  # alanı sıfır olan üçgen
        verts, tris = self.parts.setdefault(mat, ([], []))
        base = len(verts)
        verts.extend([a, b, c])
        tris.append((base, base + 1, base + 2))

    def quad(self, mat, a, b, c, d):
        self.tri(mat, a, b, c)
        self.tri(mat, a, c, d)


def extrude(mesh, poly, z0, z1, mat, bottom=True, top=True):
    p = ccw(poly)
    if len(p) < 3 or z1 - z0 < 1e-6:
        return
    n = len(p)
    for i in range(n):
        a, b = p[i], p[(i + 1) % n]
        mesh.quad(mat, (a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], z1), (a[0], a[1], z1))
    for i, j, k in triangulate(p):
        if top:
            mesh.tri(mat, (*p[i], z1), (*p[j], z1), (*p[k], z1))
        if bottom:
            mesh.tri(mat, (*p[i], z0), (*p[k], z0), (*p[j], z0))


def build_stairs(mesh, st, plan_center, P, notes):
    st = ccw(st)
    xs = [q[0] for q in st]
    ys = [q[1] for q in st]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    along_x = (x1 - x0) >= (y1 - y0)
    run = (x1 - x0) if along_x else (y1 - y0)

    total = P["stair_h"]
    if total <= 0:
        if P["basman"] > 0:
            total = P["basman"]
        else:
            total = P["kat_h"] + P["doseme"]
            notes.append("Su basman 0 olduğu için merdiven 1. kat zeminine (%.0f cm) çıkarıldı." % total)

    n = max(1, int(round(total / P["rise"])))
    rise = total / n
    tread = P["tread"]
    if n * tread > run:
        tread = run / n
        notes.append("Merdiven alanı kısa: %d basamak için gereken boy %.0f cm, çizilen %.0f cm. "
                     "Basamak derinliği %.1f cm'ye düşürüldü." % (n, n * P["tread"], run, tread))

    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    sign = 1
    if plan_center is not None:  # yüksek uç binaya doğru
        d = (plan_center[0] - cx) if along_x else (plan_center[1] - cy)
        sign = 1 if d >= 0 else -1
    if P["flip"]:
        sign = -sign

    for i in range(n):
        u0 = i * tread
        u1 = (i + 1) * tread if i < n - 1 else run  # son basamak sahanlık olarak uzar
        if along_x:
            xr = (x0 + u0, x0 + u1) if sign > 0 else (x1 - u1, x1 - u0)
            yr = (y0, y1)
        else:
            yr = (y0 + u0, y0 + u1) if sign > 0 else (y1 - u1, y1 - u0)
            xr = (x0, x1)
        rect = [(xr[0], yr[0]), (xr[1], yr[0]), (xr[1], yr[1]), (xr[0], yr[1])]
        extrude(mesh, rect, 0, (i + 1) * rise, "Merdiven")
    notes.append("Merdiven: %d basamak, basamak yüksekliği %.1f cm, derinlik %.1f cm." % (n, rise, tread))


def build_roof(mesh, poly, z0, P):
    p = ccw(poly)
    if len(p) < 3:
        return
    kind, h, mat = P["roof_kind"], P["roof_h"], "Cati"
    xs = [q[0] for q in p]
    ys = [q[1] for q in p]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)

    def bottom_cap(q=None):
        q = q or p
        for i, j, k in triangulate(q):
            mesh.tri(mat, (*q[i], z0), (*q[k], z0), (*q[j], z0))

    if kind == "duz":
        extrude(mesh, p, z0, z0 + max(h, 1.0), mat)
        return

    if kind == "piramit":
        cx, cy = centroid(p)
        apex = (cx, cy, z0 + h)
        for i in range(len(p)):
            a, b = p[i], p[(i + 1) % len(p)]
            mesh.tri(mat, (*a, z0), (*b, z0), apex)
        bottom_cap()
        return

    along_x = (x1 - x0) >= (y1 - y0)   # mahya uzun kenar boyunca
    axis = 1 if along_x else 0
    lo, hi = (y0, y1) if along_x else (x0, x1)
    mid, half = (lo + hi) / 2, (hi - lo) / 2

    if kind == "tek":
        def f(q):
            return h * (q[axis] - lo) / (hi - lo)
        surfaces = [p]
        rim = p
    else:  # beşik
        def f(q):
            return h * max(0.0, 1 - abs(q[axis] - mid) / half)
        surfaces = [clean(clip_half(p, axis, mid, True)), clean(clip_half(p, axis, mid, False))]
        rim = []
        for i in range(len(p)):
            a, b = p[i], p[(i + 1) % len(p)]
            rim.append(a)
            if (a[axis] - mid) * (b[axis] - mid) < 0:
                t = (mid - a[axis]) / (b[axis] - a[axis])
                q = [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]
                q[axis] = mid
                rim.append((q[0], q[1]))

    for s in surfaces:
        s = ccw(s)
        if len(s) < 3:
            continue
        for i, j, k in triangulate(s):
            mesh.tri(mat, *[(s[t][0], s[t][1], z0 + f(s[t])) for t in (i, j, k)])
    for i in range(len(rim)):
        a, b = rim[i], rim[(i + 1) % len(rim)]
        fa, fb = f(a), f(b)
        if fa < 1e-6 and fb < 1e-6:
            continue
        mesh.quad(mat, (*a, z0), (*b, z0), (b[0], b[1], z0 + fb), (a[0], a[1], z0 + fa))
    bottom_cap(rim)


def build_model(plan, stairs, roofs, P):
    m = Mesh()
    notes = []
    N, H, S, B = P["kat"], P["kat_h"], P["doseme"], P["basman"]
    top = B + N * (H + S)

    for poly in plan:
        z = 0.0
        first = True
        if B > 0:
            extrude(m, poly, 0, B, "Temel", bottom=True, top=False)
            z = B
            first = False
        for k in range(N):
            extrude(m, poly, z, z + H, "Duvar", bottom=first, top=False)
            first = False
            z += H
            extrude(m, poly, z, z + S, "Doseme", bottom=False, top=(k == N - 1))
            z += S

    allpts = [q for poly in plan for q in poly]
    center = None
    if allpts:
        center = ((min(q[0] for q in allpts) + max(q[0] for q in allpts)) / 2,
                  (min(q[1] for q in allpts) + max(q[1] for q in allpts)) / 2)
    for st in stairs:
        build_stairs(m, st, center, P, notes)

    if roofs:
        for r in roofs:
            build_roof(m, r, top, P)
    else:
        notes.append("Çatı katmanında çizim yok; çatısız üretildi.")
    notes.append("Toplam bina yüksekliği (çatısız): %.0f cm." % top)
    return m, notes



# =====================================================================
#  3B ÖNİZLEME (saf hesaplar; çizimi arayüz yapar)
# =====================================================================

PV_COLORS = {"Temel": "#8aa0b8", "Duvar": "#6fd3ff", "Doseme": "#ffd166",
             "Merdiven": "#7dff9b", "Cati": "#ff7b72"}
PV_BG = (0x1b, 0x1f, 0x27)


def _normal(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    n = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
    l = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2) or 1.0
    return (n[0] / l, n[1] / l, n[2] / l)


def prepare_preview(mesh):
    """Mesh -> üçgenler + X-Ray için keskin kenarlar + kamera merkezi."""
    tris, edges = [], {}

    def key(v):
        return (round(v[0], 2), round(v[1], 2), round(v[2], 2))

    for mat, (vs, ts) in mesh.parts.items():
        for a, b, c in ts:
            A, B, C = vs[a], vs[b], vs[c]
            n = _normal(A, B, C)
            tris.append((A, B, C, mat, n))
            for p, q in ((A, B), (B, C), (C, A)):
                k = tuple(sorted((key(p), key(q))))
                edges.setdefault(k, [mat, p, q, []])[3].append(n)
    feat = []
    for mat, p, q, ns in edges.values():
        if len(ns) == 1 or any(sum(x * y for x, y in zip(ns[0], n)) < 0.995 for n in ns[1:]):
            feat.append((mat, p, q))
    pts = [v for t in tris for v in t[:3]]
    if not pts:
        return None
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    center = [(lo[i] + hi[i]) / 2 for i in range(3)]
    radius = math.sqrt(sum(((hi[i] - lo[i]) / 2) ** 2 for i in range(3))) or 1.0
    return {"tris": tris, "edges": feat, "center": center, "radius": radius, "lo": lo, "hi": hi}


def make_view(yaw, pitch):
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)

    def pt(v, c):
        x, y, z = v[0] - c[0], v[1] - c[1], v[2] - c[2]
        x1, y1 = x * cy - y * sy, x * sy + y * cy
        return (x1, z * cp + y1 * sp, y1 * cp - z * sp)   # sağ, yukarı, derinlik

    def dr(n):
        x1, y1 = n[0] * cy - n[1] * sy, n[0] * sy + n[1] * cy
        return (x1, n[2] * cp + y1 * sp, y1 * cp - n[2] * sp)
    return pt, dr


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in rgb)


def render_solid(pv, yaw, pitch, s, W, H):
    """Dolu görünüm: [(derinlik, [x1,y1,..], dolgu, çizgi)] uzaktan yakına sıralı."""
    pt, dr = make_view(yaw, pitch)
    light = (-0.4, 0.6, -0.7)
    ll = math.sqrt(sum(v * v for v in light))
    light = tuple(v / ll for v in light)
    out = []
    for A, B, C, mat, n in pv["tris"]:
        nv = dr(n)
        if nv[2] >= 0:
            continue  # arka yüz
        P = [pt(v, pv["center"]) for v in (A, B, C)]
        k = 0.40 + 0.60 * max(0.0, nv[0] * light[0] + nv[1] * light[1] + nv[2] * light[2])
        base = COLORS[mat]
        fill = _hex((base[0] * 255 * k, base[1] * 255 * k, base[2] * 255 * k))
        flat = []
        for p in P:
            flat += [W / 2 + p[0] * s, H / 2 - p[1] * s]
        out.append((sum(p[2] for p in P) / 3, flat, fill, _hex((base[0] * 110, base[1] * 110, base[2] * 110))))
    out.sort(key=lambda t: -t[0])
    return out


def render_xray(pv, yaw, pitch, s, W, H):
    """X-Ray: tüm keskin kenarlar (arkadakiler dahil). Uzak kenarlar biraz soluk."""
    pt, _ = make_view(yaw, pitch)
    items = []
    for mat, p, q in pv["edges"]:
        a, b = pt(p, pv["center"]), pt(q, pv["center"])
        items.append(((a[2] + b[2]) / 2, mat, W / 2 + a[0] * s, H / 2 - a[1] * s, W / 2 + b[0] * s, H / 2 - b[1] * s))
    if not items:
        return []
    dmin, dmax = min(i[0] for i in items), max(i[0] for i in items)
    out = []
    for d, mat, x1, y1, x2, y2 in sorted(items, key=lambda i: -i[0]):
        t = (d - dmin) / ((dmax - dmin) or 1.0)          # 0 yakın, 1 uzak
        base = [int(PV_COLORS[mat][i:i + 2], 16) for i in (1, 3, 5)]
        a = 1.0 - 0.60 * t
        col = _hex([base[i] * a + PV_BG[i] * (1 - a) for i in range(3)])
        out.append((x1, y1, x2, y2, col))
    return out


def render_ground(pv, yaw, pitch, s, W, H):
    pt, _ = make_view(yaw, pitch)
    lo, hi, c = pv["lo"], pv["hi"], pv["center"]
    m = 0.25 * max(hi[0] - lo[0], hi[1] - lo[1])
    x0, x1, y0, y1 = lo[0] - m, hi[0] + m, lo[1] - m, hi[1] + m
    P = [pt(v, c) for v in ((x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0))]
    return [v for p in P for v in (W / 2 + p[0] * s, H / 2 - p[1] * s)]


# =====================================================================
#  DIŞA AKTARMA
# =====================================================================

def to_out(v, scale):
    """Z-yukarı (kroki/Unreal) -> Y-yukarı (glTF/OBJ). Dönüşüm düzgün bir dönmedir."""
    x, y, z = v
    return (x * scale, z * scale, -y * scale)


def write_obj(path, mesh):
    base = os.path.splitext(path)[0]
    mtl = base + ".mtl"
    with open(mtl, "w", encoding="utf-8") as f:
        for name in mesh.parts:
            r, g, b = COLORS[name]
            f.write("newmtl %s\nKd %.3f %.3f %.3f\nKa 0 0 0\nKs 0 0 0\nd 1\n\n" % (name, r, g, b))
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Birim: cm, Y-yukari\nmtllib %s\n" % os.path.basename(mtl))
        off = 0
        for name, (vs, ts) in mesh.parts.items():
            f.write("o %s\nusemtl %s\n" % (name, name))
            for v in vs:
                x, y, z = to_out(v, 1.0)
                f.write("v %.4f %.4f %.4f\n" % (x, y, z))
            for a, b, c in ts:
                f.write("f %d %d %d\n" % (a + off + 1, b + off + 1, c + off + 1))
            off += len(vs)


def write_glb(path, mesh):
    blob = bytearray()
    views, accs, prims, mats = [], [], [], []
    for name, (vs, ts) in mesh.parts.items():
        pos = bytearray()
        mn = [float("inf")] * 3
        mx = [float("-inf")] * 3
        for v in vs:
            q = to_out(v, 0.01)  # glTF birimi metre
            pos += struct.pack("<3f", *q)
            for i in range(3):
                mn[i] = min(mn[i], q[i])
                mx[i] = max(mx[i], q[i])
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(pos), "target": 34962})
        blob += pos
        accs.append({"bufferView": len(views) - 1, "componentType": 5126, "count": len(vs),
                     "type": "VEC3", "min": mn, "max": mx})
        pa = len(accs) - 1
        flat = [i for t in ts for i in t]
        idx = struct.pack("<%dI" % len(flat), *flat)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(idx), "target": 34963})
        blob += idx
        accs.append({"bufferView": len(views) - 1, "componentType": 5125, "count": len(flat),
                     "type": "SCALAR"})
        r, g, b = COLORS[name]
        mats.append({"name": name, "pbrMetallicRoughness": {
            "baseColorFactor": [r, g, b, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.9}})
        prims.append({"attributes": {"POSITION": pa}, "indices": len(accs) - 1, "material": len(mats) - 1})
    doc = {"asset": {"version": "2.0", "generator": "kroki_3b_bina"},
           "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": "Bina"}],
           "meshes": [{"name": "Bina", "primitives": prims}], "materials": mats,
           "buffers": [{"byteLength": len(blob)}], "bufferViews": views, "accessors": accs}
    js = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    js += b" " * ((4 - len(js) % 4) % 4)
    blob += b"\x00" * ((4 - len(blob) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(blob)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total))
        f.write(struct.pack("<I4s", len(js), b"JSON"))
        f.write(js)
        f.write(struct.pack("<I4s", len(blob), b"BIN\x00"))
        f.write(blob)


# =====================================================================
#  ARAYÜZ
# =====================================================================

LAYER_INFO = {
    "plan": ("Kat Planı", "#1f6feb", "#a9c4ee"),
    "stair": ("Merdiven", "#1a9850", "#a9d9bb"),
    "roof": ("Çatı", "#d73027", "#efb5b0"),
}
ROOF_KINDS = {"Beşik (iki eğimli)": "besik", "Kırma (piramit)": "piramit",
              "Tek eğimli": "tek", "Düz": "duz"}
PARAM_FIELDS = [
    ("kat", "Kat adedi", "2"),
    ("kat_h", "Kat yüksekliği (cm)", "280"),
    ("doseme", "Katlar arası döşeme (cm)", "35"),
    ("basman", "Su basman yüksekliği (cm)", "40"),
    ("roof_h", "Çatı yüksekliği (cm)", "150"),
    ("rise", "Basamak yüksekliği (cm)", "17"),
    ("tread", "Basamak genişliği/derinliği (cm)", "28"),
    ("stair_h", "Merdiven toplam yük. (cm, 0=otomatik)", "0"),
]
HELP = ("ÇİZİM: tıkla veya yaz + Enter\n"
        "  555        → fare yönünde 555 cm\n"
        "  5,55m  40mm → birimli de olur\n"
        "  300<90     → uzunluk<açı (derece)\n"
        "  @100;50    → son noktadan dx;dy\n"
        "  0;0        → mutlak x;y\n"
        "  d 400;300  → dikdörtgen (imleçten)\n"
        "  boş Enter  → şekli kapat\n"
        "Sağ/orta tuş: kaydır • Tekerlek: yakınlaştır")


def num(s):
    return float(str(s).strip().replace(",", "."))


def val(s):
    """Birimli sayı -> cm."""
    s = s.strip().lower()
    if s.endswith("mm"):
        return float(s[:-2]) / 10
    if s.endswith("cm"):
        return float(s[:-2])
    if s.endswith("m"):
        return float(s[:-1]) * 100
    return float(s)


def fmt(v):
    return ("%.2f" % v).rstrip("0").rstrip(".").replace(".", ",")


class App:
    def __init__(self, root):
        self.root = root
        root.title("Krokiden 3B Bina Üretici")
        self.layers = {k: [] for k in LAYER_INFO}
        self.cur = []
        self.active = tk.StringVar(value="plan")
        self.scale, self.ox, self.oy = 0.5, 60.0, 600.0
        self.view_init = False
        self.mouse = (0.0, 0.0)
        self.pan = None
        self.ortho = tk.BooleanVar(value=True)
        self.gridsnap = tk.BooleanVar(value=True)
        self.osnap = tk.BooleanVar(value=True)
        self.grid_var = tk.StringVar(value="5")
        self.vars = {k: tk.StringVar(value=d) for k, _, d in PARAM_FIELDS}
        self.roof_kind = tk.StringVar(value="Beşik (iki eğimli)")
        self.flip = tk.BooleanVar(value=False)
        self.pv = None            # hazırlanmış önizleme verisi
        self.pv_visible = False
        self.pv_yaw, self.pv_pitch, self.pv_zoom = 0.6, 0.5, 1.0
        self.pv_mode = tk.StringVar(value="xray")
        self.pv_drag = None
        self.pv_job = None
        self.build_ui()

    # ---------------- arayüz kurulumu ----------------
    def build_ui(self):
        r = self.root
        self.status = ttk.Label(r, anchor="w", relief="sunken", padding=3)
        self.status.pack(side="bottom", fill="x")
        main = ttk.Frame(r)
        main.pack(fill="both", expand=True)
        self.main = main
        side = ttk.Frame(main, padding=6)
        side.pack(side="right", fill="y")
        self.canvas = tk.Canvas(main, bg="white", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(side="left", fill="both", expand=True)

        f = ttk.LabelFrame(side, text="Aktif katman", padding=4)
        f.pack(fill="x", pady=2)
        for k, (name, col, _) in LAYER_INFO.items():
            tk.Radiobutton(f, text=name, value=k, variable=self.active, fg=col,
                           command=self.on_layer).pack(anchor="w")

        f = ttk.LabelFrame(side, text="Çizim ayarları", padding=4)
        f.pack(fill="x", pady=2)
        ttk.Checkbutton(f, text="Ortho (yatay/dikey)", variable=self.ortho).pack(anchor="w")
        ttk.Checkbutton(f, text="Köşelere yakala", variable=self.osnap).pack(anchor="w")
        row = ttk.Frame(f)
        row.pack(fill="x")
        ttk.Checkbutton(row, text="Izgaraya yakala, aralık (cm):", variable=self.gridsnap).pack(side="left")
        ttk.Entry(row, textvariable=self.grid_var, width=5).pack(side="left", padx=3)

        f = ttk.LabelFrame(side, text="Komut satırı", padding=4)
        f.pack(fill="x", pady=2)
        self.cmd = ttk.Entry(f, width=30)
        self.cmd.pack(fill="x")
        self.cmd.bind("<Return>", self.on_cmd)
        row = ttk.Frame(f)
        row.pack(fill="x", pady=2)
        ttk.Button(row, text="Şekli Kapat", command=self.close_shape).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Geri Al", command=self.undo).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Katmanı Sil", command=self.clear_layer).pack(side="left", expand=True, fill="x")
        ttk.Label(f, text=HELP, justify="left", font=("Consolas", 8)).pack(anchor="w")

        f = ttk.LabelFrame(side, text="Bina parametreleri", padding=4)
        f.pack(fill="x", pady=2)
        for i, (k, label, _) in enumerate(PARAM_FIELDS):
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w")
            ttk.Entry(f, textvariable=self.vars[k], width=7).grid(row=i, column=1, padx=3, pady=1)
        n = len(PARAM_FIELDS)
        ttk.Label(f, text="Çatı tipi").grid(row=n, column=0, sticky="w")
        ttk.Combobox(f, textvariable=self.roof_kind, values=list(ROOF_KINDS), state="readonly",
                     width=18).grid(row=n, column=1, pady=1)
        ttk.Checkbutton(f, text="Merdiven yönünü ters çevir", variable=self.flip).grid(
            row=n + 1, column=0, columnspan=2, sticky="w")

        row = ttk.Frame(side)
        row.pack(fill="x", pady=2)
        ttk.Button(row, text="Çizimi Kaydet", command=self.save_project).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Çizimi Aç", command=self.load_project).pack(side="left", expand=True, fill="x")
        ttk.Button(side, text="3B Önizleme Aç / Kapat", command=self.toggle_preview).pack(fill="x", pady=2)
        tk.Button(side, text="✔  TAMAMLA  →  3B MODEL", bg="#2e9e4f", fg="white",
                  font=("Arial", 11, "bold"), pady=8, command=self.complete).pack(fill="x", pady=4)

        c = self.canvas
        c.bind("<Configure>", self.on_configure)
        c.bind("<Motion>", self.on_move)
        c.bind("<Button-1>", self.on_click)
        for b in (2, 3):
            c.bind("<ButtonPress-%d>" % b, self.pan_start)
            c.bind("<B%d-Motion>" % b, self.pan_move)
        c.bind("<MouseWheel>", self.on_wheel)
        c.bind("<Button-4>", self.on_wheel)
        c.bind("<Button-5>", self.on_wheel)
        r.bind("<Escape>", self.cancel)
        r.bind("<Control-z>", self.undo)
        self.build_preview()
        for v in list(self.vars.values()) + [self.roof_kind, self.flip]:
            v.trace_add("write", lambda *a: self.schedule_preview())
        self.cmd.focus_set()
        self.say("Hazır. İlk noktayı tıkla veya x;y yaz.")

    # ---------------- yardımcılar ----------------
    def say(self, t):
        self.status.config(text=t)

    def to_world(self, x, y):
        return ((x - self.ox) / self.scale, (self.oy - y) / self.scale)

    def sp(self, p):
        return (self.ox + p[0] * self.scale, self.oy - p[1] * self.scale)

    def all_vertices(self):
        for pts in self.layers.values():
            for poly in pts:
                for q in poly:
                    yield q
        for q in self.cur:
            yield q

    def snap_point(self, p):
        if self.osnap.get():
            best, bd = None, 12 / self.scale
            for q in self.all_vertices():
                d = math.hypot(q[0] - p[0], q[1] - p[1])
                if d < bd:
                    best, bd = q, d
            if best:
                return best
        if self.gridsnap.get():
            try:
                g = num(self.grid_var.get())
            except ValueError:
                g = 0
            if g > 0:
                p = (round(p[0] / g) * g, round(p[1] / g) * g)
        if self.ortho.get() and self.cur:
            l = self.cur[-1]
            if abs(p[0] - l[0]) >= abs(p[1] - l[1]):
                p = (p[0], l[1])
            else:
                p = (l[0], p[1])
        return p

    # ---------------- olaylar ----------------
    def on_configure(self, e):
        if not self.view_init and e.height > 100:
            self.oy = e.height - 60
            self.view_init = True
        self.redraw()

    def on_move(self, e):
        self.mouse = self.snap_point(self.to_world(e.x, e.y))
        t = "İmleç: x=%s  y=%s cm" % (fmt(self.mouse[0]), fmt(self.mouse[1]))
        if self.cur:
            l = self.cur[-1]
            dx, dy = self.mouse[0] - l[0], self.mouse[1] - l[1]
            t += "   |   Uzunluk: %s cm   Açı: %.1f°" % (fmt(math.hypot(dx, dy)), math.degrees(math.atan2(dy, dx)) % 360)
        self.say(t)
        self.redraw()

    def on_click(self, e):
        p = self.snap_point(self.to_world(e.x, e.y))
        if len(self.cur) >= 3 and math.hypot(p[0] - self.cur[0][0], p[1] - self.cur[0][1]) < 1e-6:
            self.close_shape()
        else:
            self.add_point(p)
        self.cmd.focus_set()

    def pan_start(self, e):
        self.pan = (e.x, e.y, self.ox, self.oy)

    def pan_move(self, e):
        if self.pan:
            self.ox = self.pan[2] + e.x - self.pan[0]
            self.oy = self.pan[3] + e.y - self.pan[1]
            self.redraw()

    def on_wheel(self, e):
        up = getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0
        f = 1.15 if up else 1 / 1.15
        wx, wy = self.to_world(e.x, e.y)
        self.scale = min(max(self.scale * f, 0.02), 60)
        self.ox = e.x - wx * self.scale
        self.oy = e.y + wy * self.scale
        self.redraw()

    def on_layer(self):
        self.cur = []
        self.redraw()

    def cancel(self, _=None):
        self.cur = []
        self.redraw()

    # ---------------- çizim işlemleri ----------------
    def add_point(self, p):
        if self.cur and math.hypot(p[0] - self.cur[-1][0], p[1] - self.cur[-1][1]) < 1e-6:
            return
        self.cur.append((float(p[0]), float(p[1])))
        self.redraw()

    def close_shape(self, _=None):
        if len(self.cur) < 3:
            self.say("Şekli kapatmak için en az 3 nokta gerekli.")
            return
        if abs(area2(self.cur)) < 1e-6:
            self.say("Şeklin alanı sıfır, kapatılamadı.")
            return
        self.layers[self.active.get()].append(self.cur[:])
        self.cur = []
        self.say("Şekil kapatıldı.")
        self.redraw()
        self.schedule_preview()

    def undo(self, _=None):
        if self.cur:
            self.cur.pop()
        elif self.layers[self.active.get()]:
            self.layers[self.active.get()].pop()
        self.redraw()
        self.schedule_preview()

    def clear_layer(self):
        name = LAYER_INFO[self.active.get()][0]
        if messagebox.askyesno("Katmanı sil", "'%s' katmanındaki tüm çizimler silinsin mi?" % name):
            self.layers[self.active.get()] = []
            self.cur = []
            self.redraw()
            self.schedule_preview()

    def on_cmd(self, _=None):
        t = self.cmd.get().strip().lower()
        self.cmd.delete(0, "end")
        if not t:
            if len(self.cur) >= 3:
                self.close_shape()
            return
        try:
            if t in ("c", "kapat"):
                self.close_shape()
                return
            tt = t.replace(",", ".")
            if tt.startswith("d "):
                w, h = [val(s) for s in tt[2:].split(";")]
                x, y = self.mouse
                self.layers[self.active.get()].append([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
                self.cur = []
                self.redraw()
                self.schedule_preview()
                return
            last = self.cur[-1] if self.cur else None
            rel = tt.startswith("@")
            tt = tt.lstrip("@")
            if "<" in tt:
                if not last:
                    raise ValueError("Önce ilk noktayı belirle (x;y).")
                L, A = tt.split("<")
                a = math.radians(float(A))
                p = (last[0] + val(L) * math.cos(a), last[1] + val(L) * math.sin(a))
            elif ";" in tt:
                x, y = [val(s) for s in tt.split(";")]
                p = (last[0] + x, last[1] + y) if (rel and last) else (x, y)
            else:
                L = val(tt)
                if not last:
                    raise ValueError("İlk nokta için x;y yaz (örn. 0;0) ya da tıkla.")
                dx, dy = self.mouse[0] - last[0], self.mouse[1] - last[1]
                n = math.hypot(dx, dy)
                if n < 1e-9:
                    raise ValueError("Yön için fareyi son noktadan uzaklaştır.")
                p = (last[0] + L * dx / n, last[1] + L * dy / n)
        except Exception as ex:
            self.say("Geçersiz giriş: %s  (%s)" % (t, ex))
            return
        self.add_point(p)

    # ---------------- çizim ekranı ----------------
    def draw_grid(self, W, H):
        c = self.canvas
        step = next((s for s in (1, 5, 10, 50, 100, 500, 1000, 5000) if s * self.scale >= 14), 5000)
        xmin, xmax = -self.ox / self.scale, (W - self.ox) / self.scale
        ymin, ymax = (self.oy - H) / self.scale, self.oy / self.scale
        i = math.floor(xmin / step)
        while i * step <= xmax:
            x = self.ox + i * step * self.scale
            c.create_line(x, 0, x, H, fill="#d0d0d0" if i % 10 == 0 else "#efefef")
            i += 1
        j = math.floor(ymin / step)
        while j * step <= ymax:
            y = self.oy - j * step * self.scale
            c.create_line(0, y, W, y, fill="#d0d0d0" if j % 10 == 0 else "#efefef")
            j += 1
        c.create_line(self.ox, 0, self.ox, H, fill="#999")
        c.create_line(0, self.oy, W, self.oy, fill="#999")
        c.create_text(8, H - 8, anchor="sw", fill="#777", text="Izgara: %s cm" % step)

    def draw_dims(self, pts, col, closed):
        n = len(pts)
        for i in range(n if closed else n - 1):
            a, b = pts[i], pts[(i + 1) % n]
            sa, sb = self.sp(a), self.sp(b)
            if math.hypot(sb[0] - sa[0], sb[1] - sa[1]) > 50:
                self.canvas.create_text((sa[0] + sb[0]) / 2, (sa[1] + sb[1]) / 2 - 9, fill=col,
                                        text=fmt(math.hypot(b[0] - a[0], b[1] - a[1])), font=("Arial", 8))

    def redraw(self):
        c = self.canvas
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        self.draw_grid(W, H)
        act = self.active.get()
        for k in [k for k in LAYER_INFO if k != act] + [act]:
            _, strong, light = LAYER_INFO[k]
            col = strong if k == act else light
            for poly in self.layers[k]:
                flat = [v for q in poly for v in self.sp(q)]
                c.create_polygon(*flat, outline=col, fill="", width=2 if k == act else 1)
                if k == act:
                    self.draw_dims(poly, col, True)
                    for q in poly:
                        x, y = self.sp(q)
                        c.create_rectangle(x - 2, y - 2, x + 2, y + 2, fill=col, outline=col)
        strong = LAYER_INFO[act][1]
        for i in range(len(self.cur) - 1):
            a, b = self.sp(self.cur[i]), self.sp(self.cur[i + 1])
            c.create_line(*a, *b, fill=strong, width=2)
        self.draw_dims(self.cur, strong, False)
        for q in self.cur:
            x, y = self.sp(q)
            c.create_rectangle(x - 3, y - 3, x + 3, y + 3, fill=strong, outline=strong)
        if self.cur:
            a, b = self.sp(self.cur[-1]), self.sp(self.mouse)
            c.create_line(*a, *b, fill=strong, dash=(4, 3))
            L = math.hypot(self.mouse[0] - self.cur[-1][0], self.mouse[1] - self.cur[-1][1])
            c.create_text((a[0] + b[0]) / 2 + 12, (a[1] + b[1]) / 2 + 10, text=fmt(L) + " cm", fill=strong)
        x, y = self.sp(self.mouse)
        c.create_rectangle(x - 5, y - 5, x + 5, y + 5, outline="#ff8800")

    # ---------------- proje / çıktı ----------------
    def get_params(self):
        try:
            P = {k: num(v.get()) for k, v in self.vars.items()}
        except ValueError:
            raise ValueError("Parametrelerde sayı olmayan bir değer var.")
        P["kat"] = int(round(P["kat"]))
        if P["kat"] < 1:
            raise ValueError("Kat adedi en az 1 olmalı.")
        for k in ("kat_h", "roof_h", "rise", "tread"):
            if P[k] <= 0:
                raise ValueError("'%s' sıfırdan büyük olmalı." % dict((a, b) for a, b, _ in PARAM_FIELDS)[k])
        for k in ("doseme", "basman", "stair_h"):
            if P[k] < 0:
                raise ValueError("Negatif değer girilemez.")
        P["roof_kind"] = ROOF_KINDS[self.roof_kind.get()]
        P["flip"] = self.flip.get()
        return P

    def save_project(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Kroki projesi", "*.json")])
        if not path:
            return
        data = {"layers": self.layers, "params": {k: v.get() for k, v in self.vars.items()},
                "roof": self.roof_kind.get(), "flip": self.flip.get()}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        self.say("Çizim kaydedildi: " + path)

    def load_project(self):
        path = filedialog.askopenfilename(filetypes=[("Kroki projesi", "*.json")])
        if not path:
            return
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.layers = {k: [[tuple(q) for q in poly] for poly in data["layers"].get(k, [])] for k in LAYER_INFO}
        for k, v in data.get("params", {}).items():
            if k in self.vars:
                self.vars[k].set(v)
        self.roof_kind.set(data.get("roof", self.roof_kind.get()))
        self.flip.set(data.get("flip", False))
        self.cur = []
        self.redraw()
        self.schedule_preview()

    # ---------------- 3B önizleme ----------------
    def build_preview(self):
        self.pv_frame = ttk.Frame(self.main)
        hdr = ttk.Frame(self.pv_frame, padding=3)
        hdr.pack(fill="x")
        ttk.Label(hdr, text="3B Önizleme:").pack(side="left")
        for text, v in (("X-Ray", "xray"), ("Dolu", "solid")):
            ttk.Radiobutton(hdr, text=text, value=v, variable=self.pv_mode,
                            command=self.draw_preview).pack(side="left", padx=4)
        ttk.Button(hdr, text="Sıfırla", command=self.reset_view).pack(side="left", padx=4)
        ttk.Button(hdr, text="Kapat", command=self.toggle_preview).pack(side="right")
        self.pvc = tk.Canvas(self.pv_frame, bg="#%02x%02x%02x" % PV_BG, width=520, highlightthickness=0,
                             cursor="fleur")
        self.pvc.pack(fill="both", expand=True)
        self.pvc.bind("<Configure>", lambda e: self.draw_preview())
        self.pvc.bind("<ButtonPress-1>", lambda e: setattr(self, "pv_drag", (e.x, e.y)))
        self.pvc.bind("<B1-Motion>", self.pv_rotate)
        self.pvc.bind("<MouseWheel>", self.pv_wheel)
        self.pvc.bind("<Button-4>", self.pv_wheel)
        self.pvc.bind("<Button-5>", self.pv_wheel)

    def reset_view(self):
        self.pv_yaw, self.pv_pitch, self.pv_zoom = 0.6, 0.5, 1.0
        self.draw_preview()

    def pv_rotate(self, e):
        if self.pv_drag:
            self.pv_yaw -= (e.x - self.pv_drag[0]) * 0.01
            self.pv_pitch = max(-1.5, min(1.5, self.pv_pitch + (e.y - self.pv_drag[1]) * 0.01))
            self.pv_drag = (e.x, e.y)
            self.draw_preview()

    def pv_wheel(self, e):
        up = getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0
        self.pv_zoom = min(max(self.pv_zoom * (1.12 if up else 1 / 1.12), 0.2), 8)
        self.draw_preview()

    def toggle_preview(self):
        if self.pv_visible:
            self.pv_frame.pack_forget()
            self.pv_visible = False
            return
        self.pv_frame.pack(side="right", fill="y", before=self.canvas)
        self.pv_visible = True
        r = self.root
        r.update_idletasks()
        w = min(r.winfo_width() + 520, r.winfo_screenwidth())
        r.geometry("%dx%d" % (w, r.winfo_height()))
        self.refresh_preview()

    def schedule_preview(self):
        if not self.pv_visible:
            return
        if self.pv_job:
            self.root.after_cancel(self.pv_job)
        self.pv_job = self.root.after(300, self.refresh_preview)

    def refresh_preview(self):
        self.pv_job = None
        self.pv = None
        try:
            if self.layers["plan"]:
                mesh, _ = build_model(self.layers["plan"], self.layers["stair"], self.layers["roof"],
                                      self.get_params())
                self.pv = prepare_preview(mesh)
        except Exception:
            pass  # yazım sırasında geçersiz parametre olabilir; eski görüntü kalmasın
        self.draw_preview()

    def draw_preview(self):
        if not self.pv_visible:
            return
        c = self.pvc
        c.delete("all")
        W, H = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
        if not self.pv:
            c.create_text(W / 2, H / 2, fill="#aab", justify="center",
                          text="Önizleme için 'Kat Planı' katmanında\nkapalı bir şekil çiz.")
            return
        s = min(W, H) * 0.45 / self.pv["radius"] * self.pv_zoom
        y, p = self.pv_yaw, self.pv_pitch
        c.create_polygon(*render_ground(self.pv, y, p, s, W, H), outline="#444", fill="")
        if self.pv_mode.get() == "xray":
            for x1, y1, x2, y2, col in render_xray(self.pv, y, p, s, W, H):
                c.create_line(x1, y1, x2, y2, fill=col)
        else:
            for _, flat, fill, line in render_solid(self.pv, y, p, s, W, H):
                c.create_polygon(*flat, fill=fill, outline=line)
        c.create_text(8, H - 8, anchor="sw", fill="#778",
                      text="Sürükle: döndür • Tekerlek: yakınlaştır")

    def complete(self):
        if len(self.cur) >= 3:
            self.close_shape()
        try:
            P = self.get_params()
        except ValueError as e:
            messagebox.showerror("Parametre hatası", str(e))
            return
        if not self.layers["plan"]:
            messagebox.showwarning("Eksik çizim", "Önce 'Kat Planı' katmanında en az bir kapalı şekil çiz.")
            return
        try:
            mesh, notes = build_model(self.layers["plan"], self.layers["stair"], self.layers["roof"], P)
        except Exception as ex:
            messagebox.showerror("Hata", "Model üretilemedi:\n%s" % ex)
            return
        # önce yanda 3B göster, sonra kayıt yerini sor
        if not self.pv_visible:
            self.toggle_preview()
        self.pv = prepare_preview(mesh)
        self.draw_preview()
        self.root.update()
        path = filedialog.asksaveasfilename(
            title="3B modeli nereye kaydedeyim?", defaultextension=".glb",
            filetypes=[("glTF Binary (.glb) - Unreal/Blender", "*.glb"), ("Wavefront OBJ (.obj)", "*.obj")])
        if not path:
            return
        try:
            if path.lower().endswith(".obj"):
                write_obj(path, mesh)
            else:
                write_glb(path, mesh)
        except Exception as ex:
            messagebox.showerror("Hata", "Dosya yazılamadı:\n%s" % ex)
            return
        tris = sum(len(t) for _, t in mesh.parts.values())
        messagebox.showinfo("Tamamlandı", "Model kaydedildi:\n%s\n\nÜçgen sayısı: %d\n\n%s"
                            % (path, tris, "\n".join(notes)))


def main():
    if tk is None:
        print("tkinter bulunamadı. Windows/macOS'ta Python'u python.org'dan kurun; "
              "Linux'ta: sudo apt install python3-tk")
        sys.exit(1)
    root = tk.Tk()
    root.geometry("1320x800")
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
