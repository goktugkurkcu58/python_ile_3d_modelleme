#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
KROKİDEN 3B BİNA ÜRETİCİ
------------------------
- Ek kütüphane gerekmez (sadece Python + tkinter).
- Katmanlar: Kat Planı / Merdiven / Çatı  (üst üste çizilir)
- DXF içe aktarma: DXF katmanları listelenir, kullanıcı her birini bu katmanlardan
  biriyle eşleştirir (ASCII DXF; LINE, LWPOLYLINE, POLYLINE, CIRCLE, ARC)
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
    "Zemin": (0.36, 0.50, 0.30),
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


def build_model(plan, stairs, roofs, P, ground=None, inner=None):
    m = Mesh()
    notes = []
    plan = list(plan) + list(inner or [])      # iç duvarlar dış duvarlarla aynı kat yüksekliğinde
    gt = P.get("ground_t", 0.0)
    ground = list(ground or [])
    pad = P.get("ground_pad", 0.0)
    if not ground and pad > 0 and plan:          # Zemin katmanı boşsa: bina sınırının çevresinde z=0 düz zemin
        xs = [p[0] for poly in plan for p in poly]
        ys = [p[1] for poly in plan for p in poly]
        ground = [[(min(xs) - pad, min(ys) - pad), (max(xs) + pad, min(ys) - pad),
                   (max(xs) + pad, max(ys) + pad), (min(xs) - pad, max(ys) + pad)]]
    for g in ground:                 # ZEMİN: her yerde z=0 düz; üst yüzü tam z=0'da, bina üstüne oturur
        if gt > 1e-6:
            extrude(m, g, -gt, 0.0, "Zemin", bottom=True, top=True)
        else:
            gp = ccw(g)
            if len(gp) >= 3:
                for i, j, k in triangulate(gp):
                    m.tri("Zemin", (*gp[i], 0.0), (*gp[j], 0.0), (*gp[k], 0.0))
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
             "Merdiven": "#7dff9b", "Cati": "#ff7b72", "Zemin": "#6b8f5a"}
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
        out.append((1e12 if mat == "Zemin" else sum(p[2] for p in P) / 3, flat, fill, _hex((base[0] * 110, base[1] * 110, base[2] * 110))))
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
#  DXF İÇE AKTARMA  (saf Python; ek kütüphane gerekmez)
#  Desteklenen varlıklar: LINE, LWPOLYLINE, POLYLINE, CIRCLE, ARC  (ASCII DXF)
# =====================================================================

DXF_UNIT_CM = {1: 2.54, 2: 30.48, 4: 0.1, 5: 1.0, 6: 100.0, 10: 91.44, 14: 10.0}
DXF_UNIT_NAME = {1: "inç", 2: "fit", 4: "mm", 5: "cm", 6: "m", 10: "yarda", 14: "dm"}
DXF_SKIP_NAME = {"INSERT": "blok (INSERT)", "SPLINE": "spline", "ELLIPSE": "elips",
                 "HATCH": "tarama (HATCH)", "SOLID": "SOLID", "3DFACE": "3DFACE"}
# Katman adından otomatik eşleştirme önerisi (ilk eşleşen kazanır)
LAYER_HINTS = (("inner", ("ic duvar", "icduvar", "inner", "partition", "bolme", "room")),
               ("stair", ("merdiven", "stair", "basamak")),
               ("roof", ("cati", "roof", "mahya")),
               ("plan", ("duvar", "wall", "plan", "bina", "building", "footprint",
                         "outline", "dis hat")),
               ("ground", ("zemin", "arsa", "parsel", "ground", "terrain", "topo")))


def tr_norm(s):
    """Küçük harf + Türkçe karakterleri sadeleştir (karşılaştırma için)."""
    s = s.replace("İ", "i").replace("I", "ı").lower()
    for a, b in zip("çğıöşü", "cgiosu"):
        s = s.replace(a, b)
    return s


def suggest_target(layer_name):
    n = tr_norm(layer_name)
    for key, words in LAYER_HINTS:
        if key == "ground" and ("kat" in n or "floor" in n):   # 'zemin kat' = bina katı, arazi değil
            continue
        if any(w in n for w in words):
            return key
    return None


class DxfLayer:
    def __init__(self, name):
        self.name = name
        self.closed = []   # kapalı şekiller: [(x, y), ...]
        self.open = []     # açık parçalar (LINE, açık polyline, yay): [(x, y), ...]


class DxfData:
    def __init__(self, path=""):
        self.path = path
        self.layers = {}     # katman adı -> DxfLayer
        self.insunits = 0    # $INSUNITS (0 = tanımsız)
        self.skipped = {}    # desteklenmeyen varlık türü -> adet

    def layer(self, name):
        if name not in self.layers:
            self.layers[name] = DxfLayer(name)
        return self.layers[name]


def _dxf_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:18] == b"AutoCAD Binary DXF":
        raise ValueError("Bu DXF ikili (binary) biçimde. CAD programında 'Farklı Kaydet' ile "
                         "ASCII DXF olarak kaydedip tekrar deneyin.")
    if raw[:2] == b"AC" and raw[2:6].isdigit():
        raise ValueError("Bu bir DWG dosyası. DWG'yi CAD programında DXF olarak kaydedip "
                         "(ASCII DXF) tekrar deneyin.")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1254", errors="replace")   # eski DXF'lerde Türkçe kod sayfası


def _dxf_pairs(text):
    lines = text.splitlines()
    for i in range(0, len(lines) - 1, 2):
        try:
            code = int(lines[i].strip())
        except ValueError:
            raise ValueError("DXF okunamadı: %d. satırda grup kodu bekleniyordu, '%s' bulundu."
                             % (i + 1, lines[i][:30]))
        yield code, lines[i + 1].strip()


def _f(rec, code, default=0.0):
    for c, v in rec[1:]:
        if c == code:
            try:
                return float(v)
            except ValueError:
                return default
    return default


def _s(rec, code, default=""):
    for c, v in rec[1:]:
        if c == code:
            return v
    return default


def _bulge_pts(p1, p2, b, step_deg=6.0):
    """İki köşe arasındaki yay (bulge) için ara noktalar (uç noktalar hariç)."""
    if abs(b) < 1e-9:
        return []
    theta = 4 * math.atan(b)
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    d = math.hypot(dx, dy)
    if d < 1e-9:
        return []
    h = (d / 2) / math.tan(theta / 2)           # kirişin ortasından merkeze (işaretli)
    cx = (p1[0] + p2[0]) / 2 + h * (-dy / d)
    cy = (p1[1] + p2[1]) / 2 + h * (dx / d)
    a0 = math.atan2(p1[1] - cy, p1[0] - cx)
    n = max(2, int(math.ceil(abs(math.degrees(theta)) / step_deg)))
    return [(cx + math.hypot(p1[0] - cx, p1[1] - cy) * math.cos(a0 + theta * k / n),
             cy + math.hypot(p1[0] - cx, p1[1] - cy) * math.sin(a0 + theta * k / n))
            for k in range(1, n)]


def _poly_points(verts, closed):
    pts, n = [], len(verts)
    for i in range(n):
        x, y, b = verts[i]
        pts.append((x, y))
        if b and (i < n - 1 or closed):
            j = (i + 1) % n
            pts.extend(_bulge_pts((x, y), (verts[j][0], verts[j][1]), b))
    return pts


def _add_shape(data, layer, pts, closed):
    L = data.layer(layer)
    if closed:
        if len(pts) >= 3:
            L.closed.append(pts)
    elif len(pts) >= 2:
        L.open.append(pts)


def parse_dxf(path):
    """ASCII DXF dosyasını okur -> DxfData (katman adı -> kapalı/açık şekiller)."""
    data = DxfData(path)
    header, ents = [], []
    sec, rec, want_name = None, None, False
    for code, value in _dxf_pairs(_dxf_text(path)):
        if code == 0 and value == "SECTION":
            sec, rec, want_name = "?", None, True
        elif want_name and code == 2:
            sec, want_name = value, False
        elif code == 0 and value == "ENDSEC":
            sec, rec = None, None
        elif sec == "HEADER":
            header.append((code, value))
        elif sec == "ENTITIES":
            if code == 0:
                rec = [value]
                ents.append(rec)
            elif rec is not None:
                rec.append((code, value))

    for i, (c, v) in enumerate(header):
        if c == 9 and v == "$INSUNITS" and i + 1 < len(header):
            try:
                data.insunits = int(float(header[i + 1][1]))
            except ValueError:
                pass

    i = 0
    while i < len(ents):
        rec = ents[i]
        i += 1
        t = rec[0]
        layer = _s(rec, 8, "0")
        if t == "LINE":
            _add_shape(data, layer, [(_f(rec, 10), _f(rec, 20)), (_f(rec, 11), _f(rec, 21))], False)
        elif t == "LWPOLYLINE":
            verts, flags = [], 0
            for c, v in rec[1:]:
                try:
                    if c == 70:
                        flags = int(float(v))
                    elif c == 10:
                        verts.append([float(v), 0.0, 0.0])
                    elif c == 20 and verts:
                        verts[-1][1] = float(v)
                    elif c == 42 and verts:
                        verts[-1][2] = float(v)
                except ValueError:
                    pass
            closed = bool(flags & 1)
            _add_shape(data, layer, _poly_points(verts, closed), closed)
        elif t == "POLYLINE":
            flags = int(_f(rec, 70))
            verts = []
            while i < len(ents) and ents[i][0] in ("VERTEX", "SEQEND"):
                v = ents[i]
                i += 1
                if v[0] == "SEQEND":
                    break
                if int(_f(v, 70)) & 16:      # spline çerçeve kontrol noktası
                    continue
                verts.append([_f(v, 10), _f(v, 20), _f(v, 42)])
            if flags & (16 | 64):            # 3B ağ (mesh) -> desteklenmiyor
                data.skipped["POLYLINE (3B ağ)"] = data.skipped.get("POLYLINE (3B ağ)", 0) + 1
                continue
            closed = bool(flags & 1)
            _add_shape(data, layer, _poly_points(verts, closed), closed)
        elif t == "CIRCLE":
            cx, cy, r = _f(rec, 10), _f(rec, 20), _f(rec, 40)
            if r > 0:
                _add_shape(data, layer, [(cx + r * math.cos(2 * math.pi * k / 48),
                                          cy + r * math.sin(2 * math.pi * k / 48))
                                         for k in range(48)], True)
        elif t == "ARC":
            cx, cy, r = _f(rec, 10), _f(rec, 20), _f(rec, 40)
            a0, a1 = _f(rec, 50), _f(rec, 51)
            sweep = (a1 - a0) % 360 or 360
            n = max(2, int(math.ceil(sweep / 6.0)))
            if r > 0:
                _add_shape(data, layer, [(cx + r * math.cos(math.radians(a0 + sweep * k / n)),
                                          cy + r * math.sin(math.radians(a0 + sweep * k / n)))
                                         for k in range(n + 1)], False)
        elif t in DXF_SKIP_NAME:
            data.skipped[DXF_SKIP_NAME[t]] = data.skipped.get(DXF_SKIP_NAME[t], 0) + 1
    return data


def dxf_extent(data, names):
    """Verilen katmanların sınır kutusu (ham DXF birimiyle): (x0, y0, x1, y1) veya None."""
    xs, ys = [], []
    for n in names:
        L = data.layers.get(n)
        if L:
            for pts in L.closed + L.open:
                xs.extend(p[0] for p in pts)
                ys.extend(p[1] for p in pts)
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def dxf_unit_factor(insunits, choice, size):
    """DXF biriminden cm'ye çarpan. choice: 'auto' | 'mm' | 'cm' | 'm'. -> (çarpan, etiket)"""
    fixed = {"mm": 0.1, "cm": 1.0, "m": 100.0}
    if choice in fixed:
        return fixed[choice], choice
    if insunits in DXF_UNIT_CM:
        return DXF_UNIT_CM[insunits], DXF_UNIT_NAME[insunits] + " (dosyadan)"
    # Dosyada birim yok: çizim boyutuna bakarak tahmin et
    if size <= 300:
        return 100.0, "m (tahmin)"
    if size <= 6000:
        return 1.0, "cm (tahmin)"
    return 0.1, "mm (tahmin)"


def chain_loops(pieces, tol):
    """Açık parçaları uç uca ekleyip kapalı şekiller üretir.
    -> (kapalı şekiller, kapatılamayan parça sayısı)"""
    n = len(pieces)
    if n == 0:
        return [], 0
    ends = []
    for pc in pieces:
        ends.append(pc[0])
        ends.append(pc[-1])
    parent = list(range(len(ends)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    grid = {}
    for idx, (x, y) in enumerate(ends):          # tolerans içindeki uçları aynı düğümde birleştir
        cx, cy = int(math.floor(x / tol)), int(math.floor(y / tol))
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for j in grid.get((gx, gy), ()):
                    if math.hypot(ends[j][0] - x, ends[j][1] - y) <= tol:
                        ra, rb = find(idx), find(j)
                        if ra != rb:
                            parent[ra] = rb
        grid.setdefault((cx, cy), []).append(idx)
    node = [find(i) for i in range(len(ends))]

    adj = {}
    for k in range(n):
        for nd in {node[2 * k], node[2 * k + 1]}:
            adj.setdefault(nd, []).append(k)

    used = [False] * n
    in_loop = [False] * n
    loops = []
    for k0 in range(n):
        if used[k0]:
            continue
        used[k0] = True
        start, cur = node[2 * k0], node[2 * k0 + 1]
        pts, chain, ok = list(pieces[k0]), [k0], True
        while cur != start:
            nxt = next((k for k in adj.get(cur, ()) if not used[k]), None)
            if nxt is None:
                ok = False
                break
            used[nxt] = True
            chain.append(nxt)
            seg = pieces[nxt]
            if node[2 * nxt] == cur:
                pts.extend(seg[1:])
                cur = node[2 * nxt + 1]
            else:
                pts.extend(reversed(seg[:-1]))
                cur = node[2 * nxt]
        if ok:
            pts.pop()                      # son nokta başlangıçla aynı düğüm
            loops.append(pts)
            for k in chain:
                in_loop[k] = True
        else:
            for k in chain[1:]:            # başarısız zinciri geri al; parçalar başka döngüye girebilir
                used[k] = False
    return loops, n - sum(in_loop)


def close_open_pieces(pieces, tol, close_ends=True, _extra=0, _n_orig=None):
    """Açık parçaları (katmanlar üst üste olsa bile) birleştirip kapalı şekiller üretir.
    - Uçlar tol (cm) içindeyse birbirine yapıştırılır.
    - Bir ucun başka çizginin ORTASINA denk geldiği (T birleşimi) yerlerde çizgi bölünür.
    - Kesişen çizgiler kesişim noktasından bölünür (köşede taşma sorunu biter).
    - Çakışan/aynı çizgiler tek kenara indirilir.
    Sonra düzlemsel graftan kapalı bölgeler (yüzler) çıkarılır.
    -> (kapalı şekiller, kapatılamayan parça sayısı)"""
    n = len(pieces)
    if n == 0:
        return [], 0
    n_orig = n if _n_orig is None else _n_orig
    tol = max(tol, 1e-6)
    pcs = [[(float(x), float(y)) for x, y in pc] for pc in pieces]

    # 1) uç noktaları tolerans içinde kümele (union-find) ve küme merkezine çek
    ends = []
    for k, pc in enumerate(pcs):
        ends.append((k, 0))
        ends.append((k, len(pc) - 1))
    epos = [pcs[k][i] for k, i in ends]
    parent = list(range(len(ends)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    grid = {}
    for idx, (x, y) in enumerate(epos):
        cx, cy = int(math.floor(x / tol)), int(math.floor(y / tol))
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for j in grid.get((gx, gy), ()):
                    if math.hypot(epos[j][0] - x, epos[j][1] - y) <= tol:
                        ra, rb = find(idx), find(j)
                        if ra != rb:
                            parent[ra] = rb
        grid.setdefault((cx, cy), []).append(idx)
    groups = {}
    for idx in range(len(ends)):
        groups.setdefault(find(idx), []).append(idx)
    for members in groups.values():
        mx = sum(epos[i][0] for i in members) / len(members)
        my = sum(epos[i][1] for i in members) / len(members)
        for i in members:
            k, vi = ends[i]
            pcs[k][vi] = (mx, my)

    # 2) parçaları doğru parçalara ayır
    segs = []          # [a, b, parça_no, parça_içi_sıra]
    nseg = [0] * n
    for k, pc in enumerate(pcs):
        for i in range(len(pc) - 1):
            a, b = pc[i], pc[i + 1]
            if math.hypot(b[0] - a[0], b[1] - a[1]) > 1e-9:
                segs.append([a, b, k, i])
                nseg[k] = i + 1
    if not segs:
        return [], n_orig
    cell = max(tol * 10.0, 50.0)
    sgrid = {}
    for si, (a, b, _, _) in enumerate(segs):
        for gx in range(int(math.floor((min(a[0], b[0]) - tol) / cell)),
                        int(math.floor((max(a[0], b[0]) + tol) / cell)) + 1):
            for gy in range(int(math.floor((min(a[1], b[1]) - tol) / cell)),
                            int(math.floor((max(a[1], b[1]) + tol) / cell)) + 1):
                sgrid.setdefault((gx, gy), []).append(si)

    splits = [[] for _ in segs]     # her doğru parçası üzerindeki ek düğümler
    remap = {}                      # uç nokta -> yapışacağı nokta

    # 3) T birleşimi: uç, başka bir çizginin ortasına (tolerans içinde) denk geliyorsa oraya yapıştır
    for k, vi in {(k, vi) for (k, vi) in ends}:
        E = pcs[k][vi]
        own = 0 if vi == 0 else nseg[k] - 1
        best = None
        for si in sgrid.get((int(math.floor(E[0] / cell)), int(math.floor(E[1] / cell))), ()):
            a, b, pk, pi = segs[si]
            if a == E or b == E:
                continue
            if pk == k and abs(pi - own) <= 2:
                continue            # kendi komşu parçalarına yapışma
            dx, dy = b[0] - a[0], b[1] - a[1]
            L2 = dx * dx + dy * dy
            t = ((E[0] - a[0]) * dx + (E[1] - a[1]) * dy) / L2
            tc = min(1.0, max(0.0, t))
            P = (a[0] + tc * dx, a[1] + tc * dy)
            d = math.hypot(E[0] - P[0], E[1] - P[1])
            if d <= tol and (best is None or d < best[0]):
                best = (d, si, tc, P)
        if best:
            _, si, tc, P = best
            if tc <= 0.0:
                P = segs[si][0]
            elif tc >= 1.0:
                P = segs[si][1]
            else:
                splits[si].append((tc, P))
            remap[E] = P

    # 4) kesişen çizgileri kesişim noktasından böl
    seen = set()
    for lst in sgrid.values():
        for ii in range(len(lst)):
            for jj in range(ii + 1, len(lst)):
                i, j = lst[ii], lst[jj]
                if (i, j) in seen:
                    continue
                seen.add((i, j))
                a, b = segs[i][0], segs[i][1]
                c, d = segs[j][0], segs[j][1]
                if a in (c, d) or b in (c, d):
                    continue
                rx, ry = b[0] - a[0], b[1] - a[1]
                sx, sy = d[0] - c[0], d[1] - c[1]
                den = rx * sy - ry * sx
                if abs(den) < 1e-12:
                    continue        # paralel / çakışık
                t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / den
                u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / den
                if 1e-9 < t < 1 - 1e-9 and 1e-9 < u < 1 - 1e-9:
                    X = (a[0] + t * rx, a[1] + t * ry)
                    splits[i].append((t, X))
                    splits[j].append((u, X))

    # 5) düğümler ve kenarlar (aynı kenar iki kez eklenirse tek sayılır)
    nodes, coords = {}, []

    def nid(p):
        key = (round(p[0], 4), round(p[1], 4))
        if key not in nodes:
            nodes[key] = len(coords)
            coords.append(p)
        return nodes[key]

    edges = {}                      # (düğüm, düğüm) -> parça numaraları
    for si, (a, b, pk, _) in enumerate(segs):
        chain = [remap.get(a, a)] + [p for _, p in sorted(splits[si], key=lambda s: s[0])] + [remap.get(b, b)]
        for p, q in zip(chain, chain[1:]):
            u, v = nid(p), nid(q)
            if u != v:
                edges.setdefault((min(u, v), max(u, v)), set()).add(pk)

    adj = {}
    for (u, v) in edges:
        adj.setdefault(u, set()).add(v)
        adj.setdefault(v, set()).add(u)
    # 5b) tolerans içinde kapanmayan TEK YOLLU (iki serbest uçlu) çizimleri uçlarından düz çizgiyle kapat
    #     ör.  a-b-c / a-d / d-e-f  -> c-f eklenir ve dikdörtgen olur
    if close_ends and not _extra:
        closers, seen_n = [], set()
        for s0 in adj:
            if s0 in seen_n:
                continue
            comp, st = [], [s0]
            seen_n.add(s0)
            while st:
                x = st.pop()
                comp.append(x)
                for y in adj[x]:
                    if y not in seen_n:
                        seen_n.add(y)
                        st.append(y)
            free = [x for x in comp if len(adj[x]) == 1]
            if len(comp) < 3 or len(free) != 2 or any(len(adj[x]) > 2 for x in comp):
                continue
            path, prev, cur = [free[0]], None, free[0]
            while True:
                nxt = [y for y in adj[cur] if y != prev]
                if not nxt:
                    break
                prev, cur = cur, nxt[0]
                path.append(cur)
            poly = [coords[x] for x in path]
            a2 = abs(area2(poly))
            per = sum(math.hypot(poly[i][0] - poly[i - 1][0], poly[i][1] - poly[i - 1][1])
                      for i in range(len(poly)))
            if a2 > 2.0 and per > 0 and a2 / per >= tol:     # düz/dejenere yolları kapatma
                closers.append([coords[path[-1]], coords[path[0]]])
        if closers:
            return close_open_pieces(list(pieces) + closers, tol, close_ends, len(closers), n_orig)

    stack = [u for u, s in adj.items() if len(s) < 2]        # boşta kalan (dangling) uçları buda
    while stack:
        u = stack.pop()
        if u not in adj or len(adj[u]) >= 2:
            continue
        for v in adj.pop(u):
            adj[v].discard(u)
            edges.pop((min(u, v), max(u, v)), None)
            stack.append(v)

    # 6) yüzleri çıkar (her yarım kenar için saat yönünde bir sonraki kenar)
    order = {}
    for u, nb in adj.items():
        order[u] = sorted(nb, key=lambda v: math.atan2(coords[v][1] - coords[u][1], coords[v][0] - coords[u][0]))
    visited, faces, used_pieces = set(), [], set()
    for u0 in adj:
        for v0 in adj[u0]:
            if (u0, v0) in visited:
                continue
            walk, u, v = [], u0, v0
            while (u, v) not in visited:
                visited.add((u, v))
                walk.append(u)
                lst = order[v]
                u, v = v, lst[(lst.index(u) - 1) % len(lst)]
            # aynı düğümden iki kez geçen yürüyüşü (köprü kenarlar) ayrı döngülere böl
            loopstack, loops = [], []
            for nd in walk:
                if nd in loopstack:
                    pos = loopstack.index(nd)
                    loops.append(loopstack[pos:])
                    del loopstack[pos + 1:]
                else:
                    loopstack.append(nd)
            if len(loopstack) >= 3:
                loops.append(loopstack)
            for lp in loops:
                poly = [coords[x] for x in lp]
                a2 = area2(poly)
                if a2 <= 2.0:                 # dış yüz (negatif) veya çok küçük
                    continue
                per = sum(math.hypot(poly[i][0] - poly[i - 1][0], poly[i][1] - poly[i - 1][1])
                          for i in range(len(poly)))
                if per > 0 and a2 / per < tol:    # ortalama genişlik < tol: iki yakın çizgi arası ince şerit
                    continue
                faces.append(poly)
                for i in range(len(lp)):
                    e = (min(lp[i - 1], lp[i]), max(lp[i - 1], lp[i]))
                    used_pieces |= edges.get(e, set())
    return faces, n_orig - len([k for k in used_pieces if k < n_orig])


def _poly_sig(p):
    a = area2(p)
    c = centroid(p)
    return (round(abs(a) / 2.0, 0), round(c[0], 0), round(c[1], 0))


def point_in_poly(pt, poly):
    x, y = pt
    ins = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i - 1]
        x2, y2 = poly[i]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            ins = not ins
    return ins


def inner_walls(segments, thickness, plan_polys, tol):
    """Tek çizgi (merkez hattı) duvarlardan kalınlıklı iç duvar dikdörtgenleri üretir.
    - Üst üste/aynı doğrultudaki çizgiler (iki odanın ortak duvarı iki kez çizilmiş olabilir) tek çizgiye indirilir.
    - Boşluklar (kapı) korunur; tol'dan küçük boşluklar birleştirilir.
    - Uçlar thickness/2 uzatılır (L/T köşeler dolsun), sonra dış duvar (Kat Planı) içinde kalan kısımlar kesilir.
    -> [dikdörtgen çokgenler]"""
    h = thickness / 2.0
    items = []                                   # (theta, c, t0, t1)
    for (x0, y0), (x1, y1) in segments:
        dx, dy = x1 - x0, y1 - y0
        if math.hypot(dx, dy) < 1e-6:
            continue
        if dx < -1e-12 or (abs(dx) <= 1e-12 and dy < 0):
            x0, y0, x1, y1, dx, dy = x1, y1, x0, y0, -dx, -dy
        th = math.atan2(dy, dx)
        if th > math.pi - 1e-9:
            th = 0.0
        ct, st = math.cos(th), math.sin(th)
        items.append((th, -x0 * st + y0 * ct, x0 * ct + y0 * st, x1 * ct + y1 * st))
    items.sort()
    merged = []                                  # (theta, c, t0, t1)
    i = 0
    while i < len(items):                        # önce açıya göre grupla
        j = i + 1
        while j < len(items) and items[j][0] - items[j - 1][0] <= 0.01:
            j += 1
        grp = sorted(items[i:j], key=lambda it: it[1])
        a = 0
        while a < len(grp):                      # sonra doğrultuya dik uzaklığa göre kümele
            b = a + 1
            while b < len(grp) and grp[b][1] - grp[b - 1][1] <= tol:
                b += 1
            cl = grp[a:b]
            th = sum(it[0] for it in cl) / len(cl)
            c = sum(it[1] for it in cl) / len(cl)
            ivs = sorted((min(it[2], it[3]), max(it[2], it[3])) for it in cl)
            cur = list(ivs[0])
            for lo, hi in ivs[1:]:
                if lo <= cur[1] + tol:
                    cur[1] = max(cur[1], hi)
                else:
                    merged.append((th, c, cur[0], cur[1]))
                    cur = [lo, hi]
            merged.append((th, c, cur[0], cur[1]))
            a = b
        i = j

    edges = [(poly[k - 1], poly[k]) for poly in plan_polys for k in range(len(poly))]
    out = []
    for th, c, t0, t1 in merged:
        ct, st = math.cos(th), math.sin(th)
        t0 -= h
        t1 += h
        A = (t0 * ct - c * st, t0 * st + c * ct)
        B = (t1 * ct - c * st, t1 * st + c * ct)
        L = t1 - t0
        ts = [0.0, 1.0]
        for P, Q in edges:                       # dış duvar kenarlarıyla kesişimler
            rx, ry = B[0] - A[0], B[1] - A[1]
            sx, sy = Q[0] - P[0], Q[1] - P[1]
            den = rx * sy - ry * sx
            if abs(den) < 1e-12:
                continue
            t = ((P[0] - A[0]) * sy - (P[1] - A[1]) * sx) / den
            u = ((P[0] - A[0]) * ry - (P[1] - A[1]) * rx) / den
            if 0.0 < t < 1.0 and 0.0 <= u <= 1.0:
                ts.append(t)
        ts = sorted(set(ts))
        for ta, tb in zip(ts, ts[1:]):
            if (tb - ta) * L < max(1.0, thickness * 0.9):     # duvar kalınlığından kısa kırıntıları at
                continue
            mid = (A[0] + (ta + tb) / 2 * (B[0] - A[0]), A[1] + (ta + tb) / 2 * (B[1] - A[1]))
            if any(point_in_poly(mid, pp) for pp in plan_polys):
                continue                         # dış duvarın içinde -> zaten duvar var
            p0 = (A[0] + ta * (B[0] - A[0]), A[1] + ta * (B[1] - A[1]))
            p1 = (A[0] + tb * (B[0] - A[0]), A[1] + tb * (B[1] - A[1]))
            nx, ny = -st * h, ct * h
            out.append([(p0[0] - nx, p0[1] - ny), (p1[0] - nx, p1[1] - ny),
                        (p1[0] + nx, p1[1] + ny), (p0[0] + nx, p0[1] + ny)])    # saat yönünün tersi (CCW)
    return out


def dxf_collect(data, mapping, factor, tol_cm=1.0, to_origin=True, close_ends=True, inner_t=10.0):
    """mapping: DXF katman adı -> 'plan' | 'inner' | 'stair' | 'roof' | 'ground'.
    -> (sonuç {hedef: [çokgen, ...]}, bilgi {'left','bad','chained','offset'})"""
    out = {"plan": [], "inner": [], "stair": [], "roof": [], "ground": []}
    info = {"left": 0, "bad": 0, "chained": {k: 0 for k in out}, "offset": (0.0, 0.0)}

    def sc(pts):
        return [(x * factor, y * factor) for x, y in pts]

    for target in out:
        if target == "inner":
            continue                      # tek çizgi duvarlar aşağıda, kat planından sonra işlenir
        closed, opens = [], []
        for name, tg in mapping.items():
            L = data.layers.get(name)
            if L and tg == target:
                closed += [sc(p) for p in L.closed]
                opens += [sc(p) for p in L.open]
        loops, left = close_open_pieces(opens, max(tol_cm, 1e-6), close_ends)
        info["left"] += left
        info["chained"][target] = len(loops)
        sigs = set()
        for poly in closed + loops:
            p = clean(poly)
            if len(p) >= 3 and abs(area2(p)) > 2.0:      # > 1 cm²
                sg = _poly_sig(p)
                if sg in sigs:                           # iki katmanda aynı şekil -> tek say
                    continue
                sigs.add(sg)
                out[target].append(p)
            else:
                info["bad"] += 1
    segs = []                              # İÇ DUVAR: açık/kapalı tüm çizgiler merkez hattı sayılır
    for name, tg in mapping.items():
        L = data.layers.get(name)
        if L and tg == "inner":
            for pc in [sc(p) for p in L.open]:
                segs += [(pc[i], pc[i + 1]) for i in range(len(pc) - 1)]
            for pc in [sc(p) for p in L.closed]:
                segs += [(pc[i - 1], pc[i]) for i in range(len(pc))]
    if segs:
        out["inner"] = inner_walls(segs, max(inner_t, 1.0), out["plan"], max(tol_cm, 1e-6))
        info["chained"]["inner"] = len(out["inner"])
    allpts = [q for polys in out.values() for p in polys for q in p]
    if to_origin and allpts:
        dx, dy = min(q[0] for q in allpts), min(q[1] for q in allpts)
        for k in out:
            out[k] = [[(x - dx, y - dy) for x, y in p] for p in out[k]]
        info["offset"] = (dx, dy)
    return out, info


# =====================================================================
#  ARAYÜZ
# =====================================================================

LAYER_INFO = {
    "plan": ("Kat Planı", "#1f6feb", "#a9c4ee"),
    "inner": ("İç Duvar", "#8250df", "#d0bfee"),
    "stair": ("Merdiven", "#1a9850", "#a9d9bb"),
    "roof": ("Çatı", "#d73027", "#efb5b0"),
    "ground": ("Zemin", "#8a6d3b", "#d9c9a8"),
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
    ("ground_t", "Zemin kalınlığı (cm, 0=düz yüzey)", "20"),
    ("ground_pad", "Otomatik zemin payı (cm, 0=yok)", "300"),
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


class DxfImportDialog(tk.Toplevel):
    """DXF katmanlarını bu programın katmanlarıyla eşleştirme penceresi.
    Sonuç: self.result (iptalde None)."""
    NONE = "— Yoksay —"
    UNITS = {"Otomatik": "auto", "Milimetre (mm)": "mm", "Santimetre (cm)": "cm", "Metre (m)": "m"}

    def __init__(self, app, data):
        super().__init__(app.root)
        self.app, self.data, self.result = app, data, None
        self.title("DXF İçe Aktar — Katman Eşleştirme")
        self.geometry("1020x640")
        self.minsize(860, 560)
        self.transient(app.root)
        self.target_names = {k: v[0] for k, v in LAYER_INFO.items()}
        self.key_of = {v: k for k, v in self.target_names.items()}
        self.names = sorted(data.layers, key=lambda n: (suggest_target(n) is None, tr_norm(n)))
        mem = app.dxf_memory
        self.map = {n: (mem[n] if n in mem else suggest_target(n)) for n in self.names}
        self.bbox = dxf_extent(data, self.names)

        body = ttk.Frame(self, padding=8)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=4)
        body.rowconfigure(1, weight=1)
        ttk.Label(body, wraplength=960, justify="left", text=(
            "Dosyada %d katman bulundu. Bir ya da birkaç katmanı seçip aşağıdan hedef katmanı belirleyin; "
            "sağdaki önizlemede seçili katman turuncu, eşlenenler hedef rengiyle görünür. "
            "Adından tahmin edilen eşleşmeler hazır geldi, kontrol edin." % len(self.names))
                  ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))

        # ---- sol: katman listesi ----
        lf = ttk.Frame(body)
        lf.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        lf.rowconfigure(0, weight=1)
        lf.columnconfigure(0, weight=1)
        cols = ("n", "closed", "open", "target")
        self.tree = ttk.Treeview(lf, columns=cols, show="headings", selectmode="extended")
        for c, t, w, a in (("n", "DXF katmanı", 190, "w"), ("closed", "Kapalı şekil", 80, "e"),
                           ("open", "Çizgi / açık", 80, "e"), ("target", "Hedef katman", 110, "w")):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor=a)
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        for k, (_, strong, _) in LAYER_INFO.items():
            self.tree.tag_configure(k, foreground=strong)
        self.tree.tag_configure("none", foreground="#888888")
        for i, n in enumerate(self.names):
            self.tree.insert("", "end", iid=str(i), values=self.row_values(n), tags=(self.map[n] or "none",))
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.refresh())

        row = ttk.Frame(lf)
        row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        ttk.Label(row, text="Seçili katmanları şuraya ata:").pack(side="left")
        self.assign_var = tk.StringVar(value=self.NONE)
        cb = ttk.Combobox(row, textvariable=self.assign_var, state="readonly", width=16,
                          values=[self.NONE] + list(self.target_names.values()))
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", self.assign)
        ttk.Button(row, text="Tümünü seç", command=lambda: self.tree.selection_set(self.tree.get_children())
                   ).pack(side="right")

        # ---- sağ: önizleme + seçenekler ----
        rf = ttk.Frame(body)
        rf.grid(row=1, column=1, sticky="nsew")
        rf.rowconfigure(0, weight=1)
        rf.columnconfigure(0, weight=1)
        self.pc = tk.Canvas(rf, bg="white", highlightthickness=1, highlightbackground="#bbb")
        self.pc.grid(row=0, column=0, sticky="nsew")
        self.pc.bind("<Configure>", lambda e: self.draw())

        opt = ttk.LabelFrame(rf, text="Ayarlar", padding=6)
        opt.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ttk.Label(opt, text="Çizim birimi:").grid(row=0, column=0, sticky="w")
        self.unit_var = tk.StringVar(value="Otomatik")
        ucb = ttk.Combobox(opt, textvariable=self.unit_var, state="readonly", width=16,
                           values=list(self.UNITS))
        ucb.grid(row=0, column=1, sticky="w", padx=6)
        ucb.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        u = data.insunits
        ttk.Label(opt, text="Dosyadaki birim bilgisi: " + (DXF_UNIT_NAME[u] if u in DXF_UNIT_NAME
                                                          else "tanımsız")).grid(row=0, column=2, sticky="w", padx=8)
        self.size_lbl = ttk.Label(opt, text="", foreground="#0b5394")
        self.size_lbl.grid(row=1, column=0, columnspan=3, sticky="w", pady=2)
        self.origin_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Çizimi (0;0) noktasına taşı (sol-alt köşe)", variable=self.origin_var
                        ).grid(row=2, column=0, columnspan=3, sticky="w")
        self.replace_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Hedef katmanlardaki mevcut çizimleri sil (yerine koy)", variable=self.replace_var
                        ).grid(row=3, column=0, columnspan=3, sticky="w")
        ttk.Label(opt, text="Çizgi uçlarını birleştirme toleransı (cm):").grid(row=4, column=0, columnspan=2,
                                                                            sticky="w")
        self.tol_var = tk.StringVar(value="1")
        ttk.Entry(opt, textvariable=self.tol_var, width=6).grid(row=4, column=2, sticky="w", padx=6)
        self.close_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="Tek yollu açık çizimin iki serbest ucunu düz çizgiyle kapat (U → dikdörtgen)",
                        variable=self.close_var).grid(row=5, column=0, columnspan=3, sticky="w")
        ttk.Label(opt, text="İç duvar kalınlığı (cm):").grid(row=6, column=0, columnspan=2, sticky="w")
        self.inner_var = tk.StringVar(value="10")
        ttk.Entry(opt, textvariable=self.inner_var, width=6).grid(row=6, column=2, sticky="w", padx=6)

        # ---- alt: bilgi + düğmeler ----
        foot = ttk.Frame(body)
        foot.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        note = ""
        if data.skipped:
            note = "Desteklenmediği için atlanan: " + ", ".join("%s × %d" % kv for kv in data.skipped.items())
        ttk.Label(foot, text=note, foreground="#a15c00", wraplength=620, justify="left").pack(side="left")
        ttk.Button(foot, text="İptal", command=self.destroy).pack(side="right")
        ttk.Button(foot, text="İçe Aktar", command=self.on_ok).pack(side="right", padx=6)
        self.bind("<Escape>", lambda e: self.destroy())

        first = self.tree.get_children()
        if first:
            self.tree.selection_set(first[0])
        self.refresh()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def row_values(self, name):
        L = self.data.layers[name]
        k = self.map[name]
        return (name, len(L.closed), len(L.open), self.target_names[k] if k else self.NONE)

    def assign(self, _=None):
        key = self.key_of.get(self.assign_var.get())      # Yoksay -> None
        for iid in self.tree.selection():
            name = self.names[int(iid)]
            self.map[name] = key
            self.tree.item(iid, values=self.row_values(name), tags=(key or "none",))
        self.refresh()

    def current_factor(self):
        mapped = [n for n, k in self.map.items() if k]
        ext = dxf_extent(self.data, mapped)
        size = max(ext[2] - ext[0], ext[3] - ext[1]) if ext else 0.0
        return dxf_unit_factor(self.data.insunits, self.UNITS[self.unit_var.get()], size), ext

    def refresh(self):
        (f, label), ext = self.current_factor()
        if ext is None:
            self.size_lbl.config(text="Henüz bir katman eşlenmedi.")
        else:
            w, h = (ext[2] - ext[0]) * f / 100.0, (ext[3] - ext[1]) * f / 100.0
            self.size_lbl.config(text="Eşlenen katmanların boyutu: %s m × %s m   (birim: %s)"
                                      % (fmt(w), fmt(h), label))
        self.draw()

    def draw(self):
        c = self.pc
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        if self.bbox is None or W < 30 or H < 30:
            return
        x0, y0, x1, y1 = self.bbox
        m = 12
        s = min((W - 2 * m) / max(x1 - x0, 1e-9), (H - 2 * m) / max(y1 - y0, 1e-9))

        def T(p):
            return (m + (p[0] - x0) * s, H - m - (p[1] - y0) * s)

        sel = {self.names[int(i)] for i in self.tree.selection()}
        order = ([n for n in self.names if not self.map[n] and n not in sel] +
                 [n for n in self.names if self.map[n] and n not in sel] +
                 [n for n in self.names if n in sel])
        for n in order:
            L = self.data.layers[n]
            if n in sel:
                col, w = "#ff8800", 2
            elif self.map[n]:
                col, w = LAYER_INFO[self.map[n]][1], 1
            else:
                col, w = "#c9c9c9", 1
            for pts in L.closed:
                c.create_polygon(*[v for p in pts for v in T(p)], outline=col, fill="", width=w)
            for pts in L.open:
                c.create_line(*[v for p in pts for v in T(p)], fill=col, width=w)

    def on_ok(self):
        mapped = {n: k for n, k in self.map.items() if k}
        if not mapped:
            messagebox.showwarning("Eşleştirme yok", "En az bir DXF katmanını bir hedef katmana eşleyin.",
                                   parent=self)
            return
        if "plan" not in mapped.values() and not self.app.layers["plan"]:
            if not messagebox.askyesno("Kat Planı yok", "Hiçbir katman 'Kat Planı'na eşlenmedi; 3B model için "
                                       "kat planı gerekir.\nYine de devam edilsin mi?", parent=self):
                return
        try:
            tol = max(num(self.tol_var.get()), 0.01)
        except ValueError:
            messagebox.showwarning("Tolerans", "Birleştirme toleransı bir sayı olmalı.", parent=self)
            return
        try:
            inner_t = max(num(self.inner_var.get()), 1.0)
        except ValueError:
            messagebox.showwarning("İç duvar", "İç duvar kalınlığı bir sayı olmalı.", parent=self)
            return
        (factor, label), _ = self.current_factor()
        self.result = {"mapping": mapped, "all": dict(self.map), "factor": factor, "unit": label,
                       "tol": tol, "origin": self.origin_var.get(), "replace": self.replace_var.get(),
                       "close": self.close_var.get(), "inner_t": inner_t}
        self.destroy()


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
        self.dxf_memory = {}      # DXF katman adı -> hedef katman (son seçimler)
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
        bot = ttk.Frame(side)                     # alt düğmeler önce paketlenir -> pencere kısa olsa da kesilmez
        bot.pack(side="bottom", fill="x")
        self.canvas = tk.Canvas(main, bg="white", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(side="left", fill="both", expand=True)

        f = ttk.LabelFrame(side, text="Aktif katman", padding=4)
        f.pack(fill="x", pady=2)
        for i, (k, (name, col, _)) in enumerate(LAYER_INFO.items()):
            tk.Radiobutton(f, text=name, value=k, variable=self.active, fg=col,
                           command=self.on_layer).grid(row=i // 2, column=i % 2, sticky="w", padx=6)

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
        ttk.Button(f, text="Komut yardımı…",
                   command=lambda: messagebox.showinfo("Komut yardımı", HELP, parent=self.root)).pack(fill="x")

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

        ttk.Button(bot, text="DXF İçe Aktar…", command=self.import_dxf).pack(fill="x", pady=2)
        row = ttk.Frame(bot)
        row.pack(fill="x", pady=2)
        ttk.Button(row, text="Çizimi Kaydet", command=self.save_project).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Çizimi Aç", command=self.load_project).pack(side="left", expand=True, fill="x")
        ttk.Button(bot, text="3B Önizleme Aç / Kapat", command=self.toggle_preview).pack(fill="x", pady=2)
        tk.Button(bot, text="✔  TAMAMLA  →  3B MODEL", bg="#2e9e4f", fg="white",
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

    # ---------------- DXF içe aktarma ----------------
    def fit_view(self):
        pts = list(self.all_vertices())
        if not pts:
            return
        W, H = max(self.canvas.winfo_width(), 200), max(self.canvas.winfo_height(), 200)
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        w, h = max(max(xs) - min(xs), 1.0), max(max(ys) - min(ys), 1.0)
        self.scale = min(max(min((W - 120) / w, (H - 120) / h), 0.02), 60)
        self.ox = (W - w * self.scale) / 2 - min(xs) * self.scale
        self.oy = (H + h * self.scale) / 2 + min(ys) * self.scale
        self.view_init = True
        self.redraw()

    def import_dxf(self):
        path = filedialog.askopenfilename(title="DXF dosyası seç",
                                          filetypes=[("AutoCAD DXF", "*.dxf"), ("Tüm dosyalar", "*.*")])
        if not path:
            return
        try:
            data = parse_dxf(path)
        except Exception as ex:
            messagebox.showerror("DXF okunamadı", str(ex))
            return
        if not data.layers:
            extra = ""
            if data.skipped:
                extra = "\n\nAtlanan: " + ", ".join("%s × %d" % kv for kv in data.skipped.items())
            messagebox.showwarning("Çizim bulunamadı",
                                   "Dosyada okunabilen çizgi, polyline, daire veya yay yok." + extra)
            return
        dlg = DxfImportDialog(self, data)
        self.root.wait_window(dlg)
        res = dlg.result
        if not res:
            return
        out, info = dxf_collect(data, res["mapping"], res["factor"], res["tol"], res["origin"], res.get("close", True),
                              res.get("inner_t", 10.0))
        targets = sorted(set(res["mapping"].values()), key=list(LAYER_INFO).index)
        if not any(out[k] for k in targets):
            msg = "Seçilen katmanlardan kapalı şekil üretilemedi; mevcut çizime dokunulmadı."
            if info["left"]:
                msg += ("\n\n%d çizgi/açık parça kapanmadı. Uçlar birbirine değmiyor olabilir; "
                        "içe aktarma penceresinde birleştirme toleransını büyütmeyi deneyin." % info["left"])
            messagebox.showwarning("Şekil yok", msg)
            return
        self.dxf_memory.update(res["all"])
        for k in targets:
            if res["replace"]:
                self.layers[k] = []
            self.layers[k].extend(out[k])
        self.cur = []
        if not self.pv_visible:
            self.toggle_preview()          # 3B paneli aç (pencere genişler, çizim alanı daralır)
        self.root.update()                 # yeni boyutlar otursun, sonra 2B görünümü sığdır
        self.fit_view()
        self.schedule_preview()

        lines = ["%s içe aktarıldı." % os.path.basename(path), "Birim: %s → cm'ye çevrildi." % res["unit"]]
        for k in targets:
            extra = " (%d tanesi çizgilerden birleştirildi)" % info["chained"][k] if info["chained"][k] else ""
            lines.append("• %s: %d şekil%s" % (LAYER_INFO[k][0], len(out[k]), extra))
        if res["origin"]:
            lines.append("Çizim (0;0) noktasına taşındı.")
        allp = [q for k in targets for p in out[k] for q in p]
        if allp:
            size = max(max(q[0] for q in allp) - min(q[0] for q in allp),
                       max(q[1] for q in allp) - min(q[1] for q in allp))
            if size > 100000 or size < 100:
                lines.append("UYARI: Çizim boyutu %s m çıktı. Birim yanlış olabilir; tekrar içe aktarıp "
                             "'Çizim birimi'ni elle seçin." % fmt(size / 100))
        if info["left"]:
            lines.append("UYARI: %d çizgi/açık parça kapalı şekle birleştirilemedi, atlandı." % info["left"])
        if info["bad"]:
            lines.append("%d şekil geçersiz/çok küçük olduğu için atlandı." % info["bad"])
        if data.skipped:
            lines.append("Atlanan varlıklar: " + ", ".join("%s × %d" % kv for kv in data.skipped.items()))
        self.say("DXF içe aktarıldı: " + os.path.basename(path))
        messagebox.showinfo("DXF içe aktarma", "\n".join(lines))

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
        for k in ("doseme", "basman", "stair_h", "ground_t", "ground_pad"):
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
        ttk.Button(hdr, text="Kuş bakışı", command=self.bird_view).pack(side="left", padx=4)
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

    def bird_view(self):
        """Tam tepeden (kuş bakışı) görünüm; plan yönü 2B çizimle aynı (x sağ, y yukarı)."""
        self.pv_yaw, self.pv_pitch, self.pv_zoom = 0.0, math.pi / 2, 1.0
        self.pv_mode.set("solid")
        self.draw_preview()

    def pv_rotate(self, e):
        if self.pv_drag:
            self.pv_yaw -= (e.x - self.pv_drag[0]) * 0.01
            self.pv_pitch = max(-math.pi / 2, min(math.pi / 2, self.pv_pitch + (e.y - self.pv_drag[1]) * 0.01))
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
                                      self.get_params(), self.layers["ground"], self.layers["inner"])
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
            mesh, notes = build_model(self.layers["plan"], self.layers["stair"], self.layers["roof"], P,
                                      self.layers["ground"], self.layers["inner"])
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
