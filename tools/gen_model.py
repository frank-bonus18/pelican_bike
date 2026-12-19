#!/usr/bin/env python3
"""Procedurally build the animated pelican-on-a-bicycle model (B3D).

Units: 1 unit = 1 decimetre (Luanti renders animated B3D/X models at 10 units = 1 node).
Axes:   +Z = forward, +Y = up, +X = right (Irrlicht / Luanti, left-handed).

Output: models/pelican_bike.b3d

Skeleton (all joints are children of "root" unless noted):
  frame                                static bicycle frame, basket, fish, bell ...
  wheel_front, wheel_rear              spin about X
  crank                                chainring + arms + pedals, spins about X
  body                                 torso + neck + tail, bobs (translation keys)
  head  -> (child of root)             head + upper beak + eyes
  pouch                                lower beak + throat pouch, opens about X
  wing_R / wing_L                      flapping wings (Z roll + Y sweep)
  leg_R / leg_L -> knee_R / knee_L     2-bone IK pedalling legs

Animation timeline (single B3D track, 0..52):
  [0, 24]   idle  (loop, pose at both ends = neutral)
  [24, 40]  ride  (loop, 1 crank rev + 2 wheel revs, pose at both ends = neutral)
  [40, 52]  ring  (one-shot hop/bell pose, pose at both ends = neutral)
"""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gen_textures import IDX  # noqa: E402

TILE_PX = 32
ATLAS_PX = 256
UV_INSET = 1.5

# ---------------------------------------------------------------- geometry ---

WHEEL_R = 3.40          # ground to axle (tire outer radius)
ZR, ZF = -4.8, 4.8      # rear / front axle z
BB = np.array([0.0, 3.0, -0.3])  # bottom bracket
CRANK_R = 1.55
L1, L2 = 3.7, 4.2       # thigh / shin lengths
HIP_Y, HIP_Z, HIP_X = 9.2, -1.4, 1.05
ANKLE_LIFT = 0.35

# animation frames
# More keyframes per cycle than before (ride: 16 -> 48) so the pedalling and
# wheel motion stays smooth at every speed instead of stepping between poses.
F_IDLE = (0, 32)
F_RIDE = (32, 80)
F_RING = (80, 98)
F_TOTAL = 98


def v3(x, y, z):
    return np.array([x, y, z], dtype=float)


def norm(v):
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def qaxis(axis, deg):
    """Quaternion (w,x,y,z) for a rotation about a unit axis."""
    a = math.radians(deg) * 0.5
    s = math.sin(a)
    ax = norm(axis)
    return np.array([math.cos(a), ax[0] * s, ax[1] * s, ax[2] * s])


def qx(deg):
    return qaxis((1, 0, 0), deg)


def qy(deg):
    return qaxis((0, 1, 0), deg)


def qz(deg):
    return qaxis((0, 0, 1), deg)


def qmul(a, b):
    """Hamilton product; rotation a*b applies b first, then a."""
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return np.array([
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    ])


def qnorm(q):
    return np.asarray(q, dtype=float) / np.linalg.norm(q)


def qrot_matrix(q):
    w, x, y, z = qnorm(q)
    return np.array([
        [1 - 2 * y * y - 2 * z * z, 2 * x * y - 2 * z * w, 2 * x * z + 2 * y * w],
        [2 * x * y + 2 * z * w, 1 - 2 * x * x - 2 * z * z, 2 * y * z - 2 * x * w],
        [2 * x * z - 2 * y * w, 2 * y * z + 2 * x * w, 1 - 2 * x * x - 2 * y * y],
    ])


def qrot(q, v):
    return qrot_matrix(q) @ np.asarray(v, dtype=float)


def uv_of(tile, u, v):
    gx, gy = IDX[tile] % 8, IDX[tile] // 8
    u = min(1.0, max(0.0, u))
    v = min(1.0, max(0.0, v))
    x = gx * TILE_PX + UV_INSET + u * (TILE_PX - 2 * UV_INSET)
    y = gy * TILE_PX + UV_INSET + v * (TILE_PX - 2 * UV_INSET)
    return x / ATLAS_PX, y / ATLAS_PX


class Part:
    """Triangle soup in joint-local coordinates."""

    def __init__(self, name):
        self.name = name
        self.verts = []   # (x, y, z, nx, ny, nz, u, v)
        self.tris = []    # (i, j, k)

    def _v(self, p, n, tile, u, v):
        uu, vv = uv_of(tile, u, v)
        self.verts.append((float(p[0]), float(p[1]), float(p[2]),
                           float(n[0]), float(n[1]), float(n[2]), uu, vv))
        return len(self.verts) - 1

    def quad(self, p0, p1, p2, p3, n0, n1, n2, n3, tile,
             uv=((0, 0), (1, 0), (1, 1), (0, 1))):
        """Quad with per-corner normals (smooth or flat depending on inputs)."""
        a = self._v(p0, n0, tile, *uv[0])
        b = self._v(p1, n1, tile, *uv[1])
        c = self._v(p2, n2, tile, *uv[2])
        d = self._v(p3, n3, tile, *uv[3])
        self.tris.append((a, b, c))
        self.tris.append((a, c, d))

    def tri(self, p0, p1, p2, n0, n1, n2, tile, uv=((0, 0), (1, 0), (0.5, 1))):
        a = self._v(p0, n0, tile, *uv[0])
        b = self._v(p1, n1, tile, *uv[1])
        c = self._v(p2, n2, tile, *uv[2])
        self.tris.append((a, b, c))

    # -- primitives ---------------------------------------------------------

    def box(self, center, size, tile, rot=None):
        c = np.asarray(center, dtype=float)
        sx, sy, sz = [s * 0.5 for s in size]
        R = np.eye(3) if rot is None else rot
        faces = [
            ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
            ((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
            ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
            ((0, -1, 0), (0, 0, 1), (-1, 0, 0)),
            ((0, 0, 1), (1, 0, 0), (0, 1, 0)),
            ((0, 0, -1), (1, 0, 0), (0, -1, 0)),
        ]
        half = (sx, sy, sz)
        for nloc, uloc, vloc in faces:
            nloc = np.array(nloc, float)
            uloc = np.array(uloc, float)
            vloc = np.array(vloc, float)
            n = R @ nloc
            axes = [abs(nloc[0]), abs(nloc[1]), abs(nloc[2])]
            hi = half[int(np.argmax(axes))]
            u = R @ uloc
            v = R @ vloc
            hu = half[int(np.argmax(np.abs(uloc)))]
            hv = half[int(np.argmax(np.abs(vloc)))]
            fc = c + n * hi
            p0 = fc - u * hu - v * hv
            p1 = fc + u * hu - v * hv
            p2 = fc + u * hu + v * hv
            p3 = fc - u * hu + v * hv
            self.quad(p0, p1, p2, p3, n, n, n, n, tile)

    def beam(self, p0, p1, w, h, tile, up_hint=(0, 1, 0), caps=True):
        p0 = np.asarray(p0, float)
        p1 = np.asarray(p1, float)
        a = norm(p1 - p0)
        up_hint = np.asarray(up_hint, float)
        side = np.cross(a, up_hint)
        if np.linalg.norm(side) < 1e-6:
            side = np.cross(a, v3(0, 0, 1))
            if np.linalg.norm(side) < 1e-6:
                side = np.cross(a, v3(1, 0, 0))
        side = norm(side)
        up = norm(np.cross(side, a))
        corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        pts = lambda base: [base + side * (sx * w / 2) + up * (sy * h / 2) for sx, sy in corners]
        q0, q1 = pts(p0), pts(p1)
        normals = [-side, up, side, -up]
        for i in range(4):
            j = (i + 1) % 4
            n = normals[i]
            self.quad(q0[i], q0[j], q1[j], q1[i], n, n, n, n, tile,
                      uv=((i / 4, 0), ((i + 1) / 4, 0), ((i + 1) / 4, 1), (i / 4, 1)))
        if caps:
            for base, n in ((q0, -a), (q1, a)):
                self.quad(base[0], base[1], base[2], base[3], n, n, n, n, tile,
                          uv=((0, 0), (1, 0), (1, 1), (0, 1)))

    def tube(self, p0, p1, r, tile, sides=8, caps=True, r1=None):
        sides = max(5, min(sides, 8))
        p0 = np.asarray(p0, float)
        p1 = np.asarray(p1, float)
        r1 = r if r1 is None else r1
        a = norm(p1 - p0)
        ref = v3(0, 1, 0) if abs(a[1]) < 0.9 else v3(0, 0, 1)
        u0 = norm(np.cross(a, ref))
        v0 = norm(np.cross(a, u0))
        rings = []
        normals = []
        for base, rr in ((p0, r), (p1, r1)):
            ring, nring = [], []
            for i in range(sides):
                th = 2 * math.pi * i / sides
                d = u0 * math.cos(th) + v0 * math.sin(th)
                ring.append(base + d * rr)
                nring.append(d)
            rings.append(ring)
            normals.append(nring)
        for i in range(sides):
            j = (i + 1) % sides
            self.quad(rings[0][i], rings[0][j], rings[1][j], rings[1][i],
                      normals[0][i], normals[0][j], normals[1][j], normals[1][i], tile,
                      uv=((i / sides, 0), ((i + 1) / sides, 0), ((i + 1) / sides, 1), (i / sides, 1)))
        if caps:
            for ring, base, n, rr in ((rings[0], p0, -a, r), (rings[1], p1, a, r1)):
                for i in range(sides):
                    j = (i + 1) % sides
                    self.tri(base, ring[i], ring[j], n, n, n, tile,
                             uv=((0.5, 0.5), (0.5 + 0.5 * math.cos(2 * math.pi * i / sides),
                                              0.5 + 0.5 * math.sin(2 * math.pi * i / sides)),
                                 (0.5 + 0.5 * math.cos(2 * math.pi * (i + 1) / sides),
                                  0.5 + 0.5 * math.sin(2 * math.pi * (i + 1) / sides))))

    def ellipsoid(self, center, radii, tile, nu=14, nv=9, rot=None):
        nu = max(6, int(round(nu * 0.72)))
        nv = max(4, int(round(nv * 0.72)))
        c = np.asarray(center, float)
        rx, ry, rz = radii
        R = np.eye(3) if rot is None else rot
        # rows from south pole to north pole
        grid, ngrid = [], []
        for j in range(nv + 1):
            lat = -math.pi / 2 + math.pi * j / nv
            row, nrow = [], []
            for i in range(nu + 1):
                lon = 2 * math.pi * i / nu
                lp = v3(math.cos(lat) * math.cos(lon), math.sin(lat), math.cos(lat) * math.sin(lon))
                p = c + R @ (lp * np.array([rx, ry, rz]))
                nl = lp / np.array([rx, ry, rz])
                n = norm(R @ nl)
                row.append(p)
                nrow.append(n)
            grid.append(row)
            ngrid.append(nrow)
        for j in range(nv):
            for i in range(nu):
                p00, p01 = grid[j][i], grid[j][i + 1]
                p10, p11 = grid[j + 1][i], grid[j + 1][i + 1]
                n00, n01 = ngrid[j][i], ngrid[j][i + 1]
                n10, n11 = ngrid[j + 1][i], ngrid[j + 1][i + 1]
                u0, u1 = i / nu, (i + 1) / nu
                v0, v1 = j / nv, (j + 1) / nv
                if j == 0:
                    self.tri(p00, p11, p10, n00, n11, n10, tile, uv=((u0, v0), (u1, v1), (u0, v1)))
                elif j == nv - 1:
                    self.tri(p00, p01, p10, n00, n01, n10, tile, uv=((u0, v0), (u1, v0), (u0, v1)))
                else:
                    self.quad(p00, p01, p11, p10, n00, n01, n11, n10, tile,
                              uv=((u0, v0), (u1, v0), (u1, v1), (u0, v1)))

    def torus(self, center, R_major, r_minor, tile, axis="x", seg=24, tseg=8,
              arc=(0.0, 2 * math.pi), xscale=1.0, thickness_scale=1.0):
        """Torus in the plane perpendicular to `axis`. For axis='x' the ring lies in YZ."""
        seg = max(12, int(round(seg * 0.72)))
        tseg = max(5, int(round(tseg * 0.72)))
        c = np.asarray(center, float)
        full = abs((arc[1] - arc[0]) - 2 * math.pi) < 1e-6
        nseg = seg if full else seg + 1
        grid, ngrid = [], []
        for i in range(nseg):
            a = arc[0] + (arc[1] - arc[0]) * i / seg
            row, nrow = [], []
            for j in range(tseg + 1):
                b = 2 * math.pi * j / tseg
                # axis='x': major circle in YZ plane, angle a from +Y towards +Z
                ring = R_major + r_minor * math.sin(b)
                if axis == "x":
                    p = c + v3(r_minor * math.cos(b) * xscale, ring * math.cos(a), ring * math.sin(a))
                    n = v3(math.cos(b) / max(xscale, 1e-6), math.sin(b) * math.cos(a), math.sin(b) * math.sin(a))
                elif axis == "y":
                    p = c + v3(ring * math.cos(a), r_minor * math.cos(b) * xscale, ring * math.sin(a))
                    n = v3(math.sin(b) * math.cos(a), math.cos(b) / max(xscale, 1e-6), math.sin(b) * math.sin(a))
                else:
                    p = c + v3(ring * math.cos(a), ring * math.sin(a), r_minor * math.cos(b) * xscale)
                    n = v3(math.sin(b) * math.cos(a), math.sin(b) * math.sin(a), math.cos(b) / max(xscale, 1e-6))
                if thickness_scale != 1.0:
                    p = c + (p - c) * thickness_scale
                row.append(p)
                nrow.append(norm(n))
            grid.append(row)
            ngrid.append(nrow)
        for i in range(seg):
            ii = i % nseg if full else i
            jj = (i + 1) % nseg if full else i + 1
            for j in range(tseg):
                self.quad(grid[i][j], grid[jj][j], grid[jj][j + 1], grid[i][j + 1],
                          ngrid[i][j], ngrid[jj][j], ngrid[jj][j + 1], ngrid[i][j + 1], tile,
                          uv=((i / seg, j / tseg), ((i + 1) / seg, j / tseg),
                              ((i + 1) / seg, (j + 1) / tseg), (i / seg, (j + 1) / tseg)))
        if not full:
            for a, sign in ((arc[0], -1.0), (arc[1], 1.0)):
                ring_c = c + np.array([0, R_major * math.cos(a), R_major * math.sin(a)])
                tan = v3(0, -math.sin(a), math.cos(a)) * sign
                pts = [grid[0 if sign < 0 else -1][j] for j in range(tseg)]
                for j in range(tseg):
                    k = (j + 1) % tseg
                    mid = (pts[j] + pts[k] + ring_c) / 3
                    self.tri(ring_c, pts[j], pts[k], norm(tan), norm(tan), norm(tan), tile,
                             uv=((0.5, 0.5), (0.5 + 0.5 * math.cos(2 * math.pi * j / tseg),
                                              0.5 + 0.5 * math.sin(2 * math.pi * j / tseg)),
                                 (0.5 + 0.5 * math.cos(2 * math.pi * (j + 1) / tseg),
                                  0.5 + 0.5 * math.sin(2 * math.pi * (j + 1) / tseg))))

    def disc(self, center, r, thick, tile, axis="x", sides=16, cap_tile=None):
        """Cylinder centred at `center`, extruded along `axis`."""
        sides = max(8, int(round(sides * 0.72)))
        c = np.asarray(center, float)
        cap_tile = cap_tile or tile
        if axis == "x":
            a = v3(1, 0, 0)
            u0, v0 = v3(0, 1, 0), v3(0, 0, 1)
        elif axis == "y":
            a = v3(0, 1, 0)
            u0, v0 = v3(1, 0, 0), v3(0, 0, 1)
        else:
            a = v3(0, 0, 1)
            u0, v0 = v3(1, 0, 0), v3(0, 1, 0)
        c0, c1 = c - a * thick / 2, c + a * thick / 2
        ring0, ring1 = [], []
        for i in range(sides):
            th = 2 * math.pi * i / sides
            d = u0 * math.cos(th) + v0 * math.sin(th)
            ring0.append(c0 + d * r)
            ring1.append(c1 + d * r)
        for i in range(sides):
            j = (i + 1) % sides
            n0 = norm(ring0[i] - c0 + a * 0)
            n1 = norm(ring1[j] - c1 + a * 0)
            n2 = norm(ring1[i] - c1 + a * 0)
            self.quad(ring0[i], ring0[j], ring1[j], ring1[i],
                      norm(ring0[i] - c0), norm(ring0[j] - c0), norm(ring1[j] - c1), norm(ring1[i] - c1),
                      tile, uv=((i / sides, 0), ((i + 1) / sides, 0), ((i + 1) / sides, 1), (i / sides, 1)))
        for cc, n in ((c0, -a), (c1, a)):
            for i in range(sides):
                j = (i + 1) % sides
                def cap_uv(p):
                    d = p - cc
                    return (0.5 + (np.dot(d, u0) / (2 * r)), 0.5 + (np.dot(d, v0) / (2 * r)))
                self.tri(cc, cc + (ring0[i] - c0) if cc is c0 else cc + (ring1[i] - c1),
                         cc + (ring0[j] - c0) if cc is c0 else cc + (ring1[j] - c1),
                         n, n, n, cap_tile, uv=(cap_uv(cc), cap_uv(ring0[i] if cc is c0 else ring1[i]),
                                                cap_uv(ring0[j] if cc is c0 else ring1[j])))

    def loft(self, rings, tile, caps=True, cap_tile=None, smooth=False):
        """Loft a closed ring vertex loop list. Flat shaded, outward normals auto-fixed."""
        cap_tile = cap_tile or tile
        rings = [np.asarray(r, dtype=float) for r in rings]
        m = len(rings)
        n = len(rings[0])
        centers = [r.mean(axis=0) for r in rings]
        for k in range(m - 1):
            r0, r1 = rings[k], rings[k + 1]
            axis_mid = (centers[k] + centers[k + 1]) / 2
            for i in range(n):
                j = (i + 1) % n
                p0, p1, p2, p3 = r0[i], r0[j], r1[j], r1[i]
                nrm = np.cross(p2 - p0, p3 - p1)
                if np.linalg.norm(nrm) < 1e-9:
                    nrm = np.cross(p1 - p0, p3 - p0)
                nrm = norm(nrm)
                fc = (p0 + p1 + p2 + p3) / 4
                if np.dot(nrm, fc - axis_mid) < 0:
                    nrm = -nrm
                self.quad(p0, p1, p2, p3, nrm, nrm, nrm, nrm, tile,
                          uv=((i / n, k / (m - 1)), ((i + 1) / n, k / (m - 1)),
                              ((i + 1) / n, (k + 1) / (m - 1)), (i / n, (k + 1) / (m - 1))))
        if caps:
            for idx, sign in ((0, -1.0), (m - 1, 1.0)):
                ring = rings[idx]
                axis_dir = norm(centers[-1] - centers[0]) * sign
                cc = centers[idx]
                for i in range(n):
                    j = (i + 1) % n
                    self.tri(cc, ring[i], ring[j], axis_dir, axis_dir, axis_dir, cap_tile,
                             uv=((0.5, 0.5), (0.5 + 0.5 * math.cos(2 * math.pi * i / n),
                                              0.5 + 0.5 * math.sin(2 * math.pi * i / n)),
                                 (0.5 + 0.5 * math.cos(2 * math.pi * j / n),
                                  0.5 + 0.5 * math.sin(2 * math.pi * j / n))))

    def transform(self, q=None, t=(0, 0, 0)):
        R = qrot_matrix(q) if q is not None else np.eye(3)
        t = np.asarray(t, float)
        nv = []
        for v in self.verts:
            p = R @ np.array(v[:3]) + t
            n = R @ np.array(v[3:6])
            nv.append((p[0], p[1], p[2], n[0], n[1], n[2], v[6], v[7]))
        self.verts = nv


def rrect_ring(z, w, ytop, ybot, corner=0.28):
    """Rounded-rectangle cross-section in the XY plane at depth z (8 points)."""
    h = ytop - ybot
    c = corner * h
    pts = [
        (-w * 0.55, ytop), (w * 0.55, ytop),
        (w, ytop - c), (w, ybot + c),
        (w * 0.6, ybot), (-w * 0.6, ybot),
        (-w, ybot + c), (-w, ytop - c),
    ]
    return [v3(x, y, z) for x, y in pts]


# --------------------------------------------------------------- the parts ---

def build_frame(part: Part):
    """Static bicycle frame, panels, basket and trinkets (joint-local = world)."""
    p = part
    # --- main triangle ---
    p.tube(v3(0, 3.0, -0.3), v3(0, 8.5, -2.6), 0.27, "frame_teal")           # seat tube
    p.tube(v3(0, 8.1, -2.42), v3(0, 9.32, 3.62), 0.25, "frame_teal")          # top tube
    p.tube(v3(0, 3.0, -0.3), v3(0, 7.9, 3.98), 0.28, "frame_teal")            # down tube
    p.tube(v3(0, 7.45, 4.12), v3(0, 9.8, 3.5), 0.34, "frame_dark")            # head tube
    # head tube chrome rings
    for t in (0.05, 0.95):
        a = v3(0, 7.45, 4.12) * (1 - t) + v3(0, 9.8, 3.5) * t
        p.disc(a, 0.4, 0.16, "chrome", axis="y", sides=12)
    # --- saddle ---
    p.tube(v3(0, 8.3, -2.5), v3(0, 8.82, -2.68), 0.2, "chrome")
    p.ellipsoid(v3(0, 8.98, -2.85), (1.18, 0.38, 1.9), "leather_brown", nu=14, nv=7)
    p.ellipsoid(v3(0, 8.95, -1.35), (0.55, 0.3, 1.25), "leather_brown", nu=12, nv=6)
    p.beam(v3(-0.9, 8.66, -4.4), v3(0.9, 8.66, -4.4), 0.5, 0.12, "chrome_dark")
    # --- cockpit ---
    p.tube(v3(0, 9.8, 3.5), v3(0, 10.02, 4.18), 0.2, "chrome")
    p.tube(v3(-1.8, 10.02, 4.18), v3(1.8, 10.02, 4.18), 0.18, "chrome")
    for s in (-1, 1):
        p.tube(v3(1.8 * s, 10.02, 4.18), v3(2.95 * s, 10.08, 3.48), 0.18, "chrome")
        p.tube(v3(2.32 * s, 10.05, 3.84), v3(3.08 * s, 10.09, 3.41), 0.3, "leather_brown")
        p.disc(v3(3.1 * s, 10.09, 3.4), 0.32, 0.14, "leather_dark", axis="y", sides=10)
    # --- bell (right handlebar) ---
    p.disc(v3(1.35, 10.2, 4.18), 0.42, 0.14, "chrome_dark", axis="y", sides=12)
    p.ellipsoid(v3(1.35, 10.26, 4.18), (0.42, 0.38, 0.42), "gold", nu=12, nv=7)
    p.ellipsoid(v3(1.35, 10.63, 4.18), (0.1, 0.1, 0.1), "gold_light", nu=6, nv=4)
    p.beam(v3(0.98, 10.22, 4.1), v3(1.62, 10.22, 4.1), 0.1, 0.26, "gold_light")
    # --- fork ---
    p.beam(v3(-0.72, 7.42, 4.13), v3(0.72, 7.42, 4.13), 0.46, 0.42, "frame_dark")
    for s in (-1, 1):
        p.tube(v3(0.6 * s, 7.42, 4.13), v3(0.62 * s, 3.4, 4.8), 0.2, "frame_teal")
        p.disc(v3(0.68 * s, 3.4, 4.8), 0.34, 0.14, "chrome", sides=12)
    # --- stays ---
    for s in (-1, 1):
        p.tube(v3(0.5 * s, 3.0, -0.45), v3(0.68 * s, 3.4, -4.8), 0.17, "frame_teal")
        p.tube(v3(0.32 * s, 8.05, -2.55), v3(0.68 * s, 3.4, -4.8), 0.16, "frame_teal")
        p.disc(v3(0.72 * s, 3.4, -4.8), 0.36, 0.14, "chrome", sides=12)
    # --- fenders ---
    p.torus(v3(0, 3.4, -4.8), 3.72, 0.25, "frame_teal", axis="x", seg=22, tseg=6,
            arc=(math.radians(-128), math.radians(14)), xscale=2.5)
    p.torus(v3(0, 3.4, 4.8), 3.72, 0.25, "frame_light", axis="x", seg=20, tseg=6,
            arc=(math.radians(-20), math.radians(118)), xscale=2.5)
    # fender struts
    for s in (-1, 1):
        p.tube(v3(0.7 * s, 3.4, -4.8), v3(0.95 * s, 3.4 + 3.72 * math.cos(math.radians(-135)), -4.8 + 3.72 * math.sin(math.radians(-135))), 0.06, "chrome", sides=5, caps=False)
        p.tube(v3(0.66 * s, 3.4, 4.8), v3(0.95 * s, 3.4 + 3.72 * math.cos(math.radians(110)), 4.8 + 3.72 * math.sin(math.radians(110))), 0.06, "chrome", sides=5, caps=False)
    # --- rear reflector ---
    p.beam(v3(-0.34, 6.86, -7.02), v3(0.34, 6.86, -7.02), 0.42, 0.14, "red_accent")
    # --- chain ---
    p.beam(v3(0.9, 4.06, -0.3), v3(0.9, 3.92, -4.8), 0.1, 0.15, "chain_dark")
    p.beam(v3(0.9, 1.94, -0.3), v3(0.9, 2.88, -4.8), 0.1, 0.15, "chain_dark")
    # --- rear rack + cushion ---
    p.box(v3(0, 7.66, -5.35), (2.34, 0.14, 3.3), "chrome")
    p.box(v3(0, 7.94, -5.35), (2.02, 0.42, 2.7), "leather_brown")
    for s in (-1, 1):
        p.tube(v3(1.06 * s, 7.62, -4.3), v3(0.74 * s, 3.4, -4.8), 0.085, "chrome", sides=5)
        p.tube(v3(1.06 * s, 7.62, -6.5), v3(0.74 * s, 3.4, -4.8), 0.085, "chrome", sides=5)
        p.tube(v3(1.06 * s, 7.62, -4.3), v3(0.4 * s, 8.1, -2.55), 0.085, "chrome", sides=5)

    # --- front basket ---
    bc = v3(0, 8.55, 5.95)
    levels = [(7.52, 1.32, 0.92), (8.2, 1.5, 1.06), (9.1, 1.58, 1.14), (9.62, 1.62, 1.18)]
    rings = []
    for y, hx, hz in levels:
        pts = []
        r = 0.28
        for cx, cz, a0 in ((hx - r, hz - r, 0), (-(hx - r), hz - r, 90), (-(hx - r), -(hz - r), 180), (hx - r, -(hz - r), 270)):
            for k in range(3):
                ang = math.radians(a0 + 90 * k / 2)
                pts.append(v3(bc[0] + cx + r * math.cos(ang), y, bc[2] + cz + r * math.sin(ang)))
        rings.append(pts)
    p.loft(rings, "wicker", caps=False)
    # basket bottom
    bot = rings[0]
    cb = v3(bc[0], 7.52, bc[2])
    for i in range(len(bot)):
        j = (i + 1) % len(bot)
        p.tri(cb, bot[j], bot[i], v3(0, -1, 0), v3(0, -1, 0), v3(0, -1, 0), "wicker_dark")
    # basket rim
    top = rings[-1]
    for i in range(len(top)):
        j = (i + 1) % len(top)
        p.beam(top[i], top[j], 0.2, 0.2, "wicker_dark")
    # basket supports
    for s in (-1, 1):
        p.tube(v3(0.85 * s, 7.62, 5.25), v3(0.64 * s, 3.95, 4.86), 0.085, "chrome", sides=5)
        p.tube(v3(1.2 * s, 9.45, 4.9), v3(1.45 * s, 10.0, 4.2), 0.1, "leather_dark", sides=5)
        p.tube(v3(1.3 * s, 9.62, 5.6), v3(1.55 * s, 9.5, 5.55), 0.13, "wicker_dark", sides=5)
    # headlamp on basket front
    p.disc(v3(0, 8.35, 7.14), 0.5, 0.42, "chrome", axis="z", sides=14)
    p.disc(v3(0, 8.35, 7.38), 0.42, 0.08, "lamp_yellow", axis="z", sides=14)
    p.box(v3(0, 8.35, 7.1), (0.9, 0.16, 0.5), "frame_dark")

    # --- fish in the basket ---
    def fish(center, yaw_deg, pitch_deg, body_tile, scale=1.0):
        R = qrot_matrix(qmul(qy(yaw_deg), qx(pitch_deg)))
        c = np.asarray(center, float)
        p.ellipsoid(c, (0.52 * scale, 0.42 * scale, 1.25 * scale), body_tile, nu=12, nv=7, rot=R)
        p.ellipsoid(c + R @ v3(0, 0, 1.05 * scale), (0.4 * scale, 0.32 * scale, 0.45 * scale), "fish_blue", nu=10, nv=6, rot=R)
        # tail fin (two lobes)
        for s in (-1, 1):
            tc = c + R @ v3(0.35 * scale * s, 0.1 * scale, -1.65 * scale)
            p.ellipsoid(tc, (0.12 * scale, 0.5 * scale, 0.72 * scale), "fish_blue", nu=8, nv=5,
                        rot=R @ qrot_matrix(qx(22 * s)))
        # eyes
        for s in (-1, 1):
            ec = c + R @ v3(0.43 * scale * s, 0.14 * scale, 0.95 * scale)
            p.ellipsoid(ec, (0.1, 0.14, 0.14), "eye_black", nu=6, nv=4, rot=R)
        # dorsal fin
        dc = c + R @ v3(0, 0.42 * scale, -0.1 * scale)
        p.ellipsoid(dc, (0.08, 0.36 * scale, 0.55 * scale), "fish_blue", nu=8, nv=5, rot=R @ qrot_matrix(qx(-15)))

    fish(v3(-0.36, 9.82, 5.86), 18, -58, "fish_silver", 1.0)
    fish(v3(0.55, 9.86, 5.66), -14, -68, "fish_blue", 0.88)


def build_wheel(part: Part, with_cog=False):
    """Wheel in joint-local coords (axle at origin, rotation axis X)."""
    p = part
    # tire
    p.torus(v3(0, 0, 0), 3.05, 0.36, "tire_black", axis="x", seg=28, tseg=8)
    # cream sidewalls
    for s in (-1, 1):
        p.torus(v3(0.25 * s, 0, 0), 2.86, 0.15, "tire_side", axis="x", seg=28, tseg=6)
    # rim
    p.torus(v3(0, 0, 0), 2.56, 0.15, "chrome", axis="x", seg=28, tseg=6, xscale=1.5)
    # spokes
    n_spokes = 12
    for i in range(n_spokes):
        ang = 2 * math.pi * i / n_spokes
        ang2 = ang + (0.32 if i % 2 == 0 else -0.32)
        xh = 0.2 if i % 2 == 0 else -0.2
        p0 = v3(xh, 0.28 * math.sin(ang), 0.28 * math.cos(ang))
        p1 = v3(0.0, 2.5 * math.sin(ang2), 2.5 * math.cos(ang2))
        p.tube(p0, p1, 0.045, "spoke_glint", sides=4, caps=False)
    # hub + flanges
    p.disc(v3(0, 0, 0), 0.34, 1.0, "chrome", axis="x", sides=12)
    for s in (-1, 1):
        p.disc(v3(0.24 * s, 0, 0), 0.52, 0.1, "chrome_dark", axis="x", sides=12)
        p.disc(v3(0.62 * s, 0, 0), 0.2, 0.16, "chrome", axis="x", sides=8)
    if with_cog:
        p.disc(v3(0.82, 0, 0), 0.54, 0.12, "chain_dark", axis="x", sides=14)
        p.disc(v3(0.9, 0, 0), 0.2, 0.1, "chrome", axis="x", sides=8)


def build_crank(part: Part):
    """Chainring, crank arms and pedals in BB-local coords; spins about X."""
    p = part
    # chainring (drive side = +X)
    p.disc(v3(0.86, 0, 0), 1.06, 0.1, "chrome", axis="x", sides=20)
    p.disc(v3(0.86, 0, 0), 0.7, 0.12, "chain_dark", axis="x", sides=16)
    p.disc(v3(0.8, 0, 0), 0.42, 0.24, "chrome_dark", axis="x", sides=12)
    # spider arms
    for k in range(5):
        a = 2 * math.pi * k / 5 + 0.3
        p.beam(v3(0.8, 0.25 * math.sin(a), 0.25 * math.cos(a)), v3(0.8, 0.95 * math.sin(a), 0.95 * math.cos(a)),
               0.12, 0.2, "chrome_dark")
    # crank arms: right points +Z, left points -Z
    p.beam(v3(0.94, 0, 0), v3(0.94, 0, CRANK_R), 0.16, 0.3, "chrome_dark")
    p.beam(v3(-0.94, 0, 0), v3(-0.94, 0, -CRANK_R), 0.16, 0.3, "chrome_dark")
    # pedals
    for s, z in ((1, CRANK_R), (-1, -CRANK_R)):
        px = 1.32 * s
        p.tube(v3(0.94 * s, 0, z), v3(1.72 * s, 0, z), 0.09, "chrome", sides=6)
        p.box(v3(px, 0, z), (0.8, 0.2, 0.74), "chain_dark")
        p.box(v3(px, 0, z + 0.38), (0.52, 0.14, 0.08), "red_accent")
        p.box(v3(px, 0, z - 0.38), (0.52, 0.14, 0.08), "red_accent")
    # hub caps
    p.disc(v3(0.5, 0, 0), 0.22, 0.5, "chrome", axis="x", sides=10)


def build_body(part: Part):
    """Pelican torso, chest, neck, tail. Local origin = body joint (0, 11.5, -1.3)."""
    p = part
    R = qrot_matrix(qx(20))  # lean torso forward
    p.ellipsoid(v3(0, 0, 0), (2.45, 2.55, 3.65), "feather_white", nu=18, nv=11, rot=R)
    # cream belly bulge
    p.ellipsoid(v3(0, -1.05, 0.75), (2.25, 1.85, 2.9), "feather_cream", nu=16, nv=9, rot=R)
    # proud chest
    p.ellipsoid(v3(0, -0.45, 2.55), (1.7, 1.85, 1.45), "feather_white", nu=14, nv=8, rot=R)
    # back / shoulder mantle
    p.ellipsoid(v3(0, 1.15, -0.75), (2.05, 1.55, 2.75), "feather_white", nu=14, nv=8, rot=R)
    # fluff under belly
    p.ellipsoid(v3(0, -2.25, 0.25), (1.65, 0.75, 1.95), "feather_shade", nu=12, nv=6)

    # neck: from shoulders up to the head
    p.tube(v3(0, 1.35, 1.35), v3(0, 2.85, 1.75), 1.28, "feather_white", sides=12, caps=True, r1=1.02)
    p.tube(v3(0, 2.55, 1.68), v3(0, 3.2, 1.95), 1.0, "feather_white", sides=12, caps=True, r1=0.95)

    # tail fan: four feathers rising behind
    pivot = v3(0, 1.0, -3.0)
    for k, yaw in enumerate((-26, -9, 9, 26)):
        Rf = qmul(qy(yaw), qx(-10))
        dirv = qrot(Rf, v3(0, 0, -1))
        length = 3.9 if k in (1, 2) else 3.4
        base = pivot + qrot(qy(yaw), v3(0.0, 0.1, 0.0))
        c_white = base + dirv * (length * 0.45)
        c_tip = base + dirv * (length * 0.92)
        p.ellipsoid(c_white, (0.62, 0.26, length * 0.52), "feather_white", nu=10, nv=6, rot=qrot_matrix(Rf))
        p.ellipsoid(c_tip, (0.5, 0.2, length * 0.26), "feather_dark", nu=8, nv=5, rot=qrot_matrix(Rf))
    # rump feathers
    p.ellipsoid(v3(0, 0.55, -3.05), (1.55, 0.95, 1.35), "feather_shade", nu=12, nv=6)


def build_head(part: Part):
    """Head, upper beak, eyes, crest. Local origin = head joint (0, 14.7, 0.85)."""
    p = part
    R = qrot_matrix(qx(10))
    p.ellipsoid(v3(0, 0.65, 0.3), (1.32, 1.36, 1.52), "feather_white", nu=18, nv=11, rot=R)
    # cheeks
    for s in (-1, 1):
        p.ellipsoid(v3(0.86 * s, 0.25, 0.85), (0.62, 0.72, 0.85), "feather_cream", nu=10, nv=6)
    # crest tuft
    for s, yaw, tilt in ((0, 0, -48), (-0.25, -12, -55), (0.25, 12, -55)):
        Rc = qmul(qy(yaw), qx(tilt))
        p.ellipsoid(v3(0.3 * s, 1.72, -1.05), (0.26, 0.62, 0.95), "feather_cream", nu=8, nv=5, rot=qrot_matrix(Rc))
        p.ellipsoid(v3(0.3 * s, 1.95, -1.72), (0.2, 0.36, 0.5), "feather_dark", nu=8, nv=5, rot=qrot_matrix(Rc))

    # eyes (white sclera + dark pupil + glint)
    for s in (-1, 1):
        p.ellipsoid(v3(1.0 * s, 1.02, 0.92), (0.46, 0.52, 0.52), "eye_white", nu=12, nv=7)
        p.ellipsoid(v3(1.3 * s, 1.04, 1.04), (0.26, 0.34, 0.34), "eye_black", nu=10, nv=6)
        p.ellipsoid(v3(1.44 * s, 1.2, 1.2), (0.08, 0.1, 0.1), "eye_white", nu=6, nv=4)
        # brow feather tuft
        p.ellipsoid(v3(1.1 * s, 1.42, 0.75), (0.36, 0.16, 0.6), "feather_cream", nu=8, nv=5, rot=qrot_matrix(qy(-10 * s)))

    # upper beak
    secs = [
        (1.15, 1.08, 0.92, -0.05),
        (1.95, 0.92, 0.92, 0.12),
        (3.35, 0.8, 0.82, 0.2),
        (4.8, 0.7, 0.68, 0.18),
        (5.75, 0.62, 0.52, 0.08),
        (6.3, 0.42, 0.26, -0.16),
        (6.35, 0.26, 0.0, -0.5),
    ]
    rings = [rrect_ring(z, w, yt + 0.42, yb + 0.42, corner=0.3) for z, w, yt, yb in secs]
    p.loft(rings, "beak_orange", caps=True, cap_tile="beak_orange")
    # ridge highlight along the culmen
    for k in range(len(secs) - 1):
        z0, w0, t0, _ = secs[k]
        z1, w1, t1, _ = secs[k + 1]
        c0 = v3(0, t0 + 0.42 + 0.02, z0)
        c1 = v3(0, t1 + 0.42 + 0.02, z1)
        p.beam(c0, c1, w0 * 0.62, 0.07, "beak_light")
    # hooked tip
    p.ellipsoid(v3(0, -0.28, 6.32), (0.28, 0.42, 0.3), "beak_orange", nu=10, nv=6, rot=qrot_matrix(qx(18)))


def build_pouch(part: Part):
    """Lower mandible + gular pouch. Local origin = pouch hinge (0, 14.75, 1.75)."""
    p = part
    # lower mandible (thin slab)
    secs = [
        (0.0, 1.0, 0.02, -0.42),
        (1.2, 0.92, -0.02, -0.4),
        (2.8, 0.84, -0.06, -0.42),
        (4.1, 0.66, -0.1, -0.46),
        (4.55, 0.46, -0.14, -0.46),
    ]
    rings = [rrect_ring(z, w, yt, yb, corner=0.35) for z, w, yt, yb in secs]
    p.loft(rings, "beak_light", caps=True)

    # gular pouch: big sagging ellipsoid + front taper
    p.ellipsoid(v3(0, -1.42, 2.05), (1.2, 1.34, 2.5), "pouch_orange", nu=16, nv=10)
    p.ellipsoid(v3(0, -1.0, 3.25), (0.82, 0.92, 1.25), "pouch_orange", nu=12, nv=8)
    p.ellipsoid(v3(0, -2.15, 1.55), (0.86, 0.72, 1.6), "pouch_dark", nu=12, nv=7)
    # pouch ribs (subtle highlight folds)
    for k in (-1, 0, 1):
        p.ellipsoid(v3(0.55 * k, -1.35, 2.35 - abs(k) * 0.25), (0.12, 1.0, 1.55), "pouch_orange",
                    nu=8, nv=6, rot=qrot_matrix(qx(8)))


def build_wing(part: Part, side: int):
    """Wing in shoulder-local coords. side=+1 right (+X), -1 left (-X)."""
    p = part
    sx = side

    def E(c, r, tile, yaw=0, roll=0, pitch=0, nu=12, nv=6):
        R = qrot_matrix(qmul(qy(yaw * sx), qmul(qz(roll * sx), qx(pitch))))
        p.ellipsoid(v3(c[0] * sx, c[1], c[2]), r, tile, nu=nu, nv=nv, rot=R)

    E((0.85, 0.0, -0.2), (1.55, 0.58, 1.3), "feather_white", nu=14, nv=7)
    E((2.35, -0.02, -0.42), (1.75, 0.36, 0.95), "feather_white", yaw=5)
    E((2.55, -0.08, -1.08), (1.85, 0.32, 0.8), "wing_grey", yaw=14)
    E((2.3, -0.14, -1.65), (1.6, 0.28, 0.66), "wing_grey", yaw=24)
    # dark primary tips
    E((4.05, -0.03, -0.78), (1.3, 0.22, 0.42), "feather_dark", yaw=5)
    E((4.15, -0.09, -1.38), (1.35, 0.2, 0.4), "feather_dark", yaw=14)
    E((3.72, -0.15, -1.98), (1.22, 0.2, 0.38), "feather_dark", yaw=24)
    # leading-edge covert highlight
    E((2.0, 0.18, 0.12), (1.55, 0.24, 0.45), "feather_white", yaw=2, nu=10, nv=5)


def build_leg_thigh(part: Part):
    """Feathered thigh pointing down -Y from the hip joint, length L1."""
    p = part
    p.ellipsoid(v3(0, -L1 * 0.45, 0.0), (0.98, L1 * 0.55 + 0.25, 1.0), "feather_white", nu=12, nv=8)
    p.ellipsoid(v3(0, -L1 * 0.82, 0.05), (0.66, 0.62, 0.68), "feather_cream", nu=10, nv=6)
    p.disc(v3(0, -L1, 0), 0.38, 0.5, "leg_orange", axis="x", sides=10)


def build_leg_shin(part: Part):
    """Orange shin + webbed foot, local origin = knee joint."""
    p = part
    ankle_y = -L2 + 0.28
    p.tube(v3(0, 0.15, 0), v3(0, ankle_y, 0), 0.3, "leg_orange", sides=8, r1=0.25)
    p.ellipsoid(v3(0, 0, 0), (0.42, 0.42, 0.42), "leg_orange", nu=10, nv=6)
    # webbed foot resting on the pedal (toes forward +Z)
    fy = -L2 + 0.14
    # heel to toes: three toe strips + web
    p.ellipsoid(v3(0, fy + 0.02, 0.25), (0.5, 0.13, 0.8), "leg_orange", nu=10, nv=5)
    for tx, yaw in ((0, 0), (-0.38, 24), (0.38, -24)):
        R = qrot_matrix(qy(yaw))
        c = v3(tx, fy - 0.02, 0.98)
        p.ellipsoid(c, (0.22, 0.1, 0.78), "leg_orange", nu=8, nv=5, rot=R)
    # webbing membrane between toes
    p.ellipsoid(v3(0, fy - 0.02, 0.92), (0.64, 0.06, 0.62), "pouch_orange", nu=10, nv=4)
    # small claws
    for tx, yaw in ((0, 0), (-0.38, 24), (0.38, -24)):
        R = qrot_matrix(qy(yaw))
        p.ellipsoid(v3(tx, fy - 0.04, 1.62), (0.1, 0.08, 0.24), "beak_light", nu=6, nv=4, rot=R)


# ------------------------------------------------------------------ IK ------

def leg_ik(hip_yz, target_yz, l1=L1, l2=L2):
    """2-bone IK in the YZ plane. Returns (thigh_angle, shin_angle) in degrees
    where positive rotates (0,-1,0) towards -Z (qx rotation)."""
    H = np.array(hip_yz, float)
    F = np.array(target_yz, float)
    dvec = F - H
    d = float(np.linalg.norm(dvec))
    d = max(abs(l1 - l2) + 0.05, min(l1 + l2 - 0.04, d))
    u = dvec / np.linalg.norm(dvec)
    # perpendicular pointing forward (+Z)
    perp = np.array([-u[1], u[0]])
    if perp[1] < 0:
        perp = -perp
    cos_a = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
    cos_a = max(-1.0, min(1.0, cos_a))
    sin_a = math.sqrt(max(0.0, 1 - cos_a * cos_a))
    thigh_dir = u * cos_a + perp * sin_a
    knee = H + thigh_dir * l1
    shin_dir = F - knee
    shin_dir = shin_dir / np.linalg.norm(shin_dir)
    thigh_ang = math.degrees(math.atan2(-thigh_dir[1], -thigh_dir[0]))
    shin_ang = math.degrees(math.atan2(-shin_dir[1], -shin_dir[0]))
    return thigh_ang, shin_ang


def crank_angle_world_offset(angle_deg, r=CRANK_R):
    """World YZ offset of the right pedal for a crank rotation qx(angle)."""
    a = math.radians(angle_deg)
    return (-r * math.sin(a), r * math.cos(a))


# ------------------------------------------------------------------ poses ---

WING_FOLD_R = -68.0
WING_FOLD_L = 68.0
WING_SWEEP = 26.0


def smooth01(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def pose_at(frame):
    """Return {joint: {"rot": quat(w,x,y,z) or None, "pos": vec3 or None}} for frame 0..52."""
    pose = {}

    def setrot(name, q):
        pose.setdefault(name, {})["rot"] = qnorm(q)

    def setpos(name, p):
        pose.setdefault(name, {})["pos"] = np.asarray(p, float)

    neutral = dict(
        wheel_front=0.0, wheel_rear=0.0, crank=0.0,
        body_pitch=0.0, body_roll=0.0, body_dy=0.0,
        head_pitch=0.0, head_yaw=0.0,
        pouch=0.0,
        wing_roll_r=WING_FOLD_R, wing_sweep_r=WING_SWEEP,
        wing_roll_l=WING_FOLD_L, wing_sweep_l=-WING_SWEEP,
    )

    def apply(p):
        wheel = p["wheel_front"]
        setrot("wheel_front", qx(wheel))
        setrot("wheel_rear", qx(p["wheel_rear"]))
        setrot("crank", qx(p["crank"]))
        # body: translate + rotate (pitch about X, roll about Z)
        setrot("body", qmul(qz(p["body_roll"]), qx(p["body_pitch"])))
        setpos("body", v3(0, 11.5 + p["body_dy"], -1.3))
        # head
        setrot("head", qmul(qy(p["head_yaw"]), qx(p["head_pitch"])))
        setrot("pouch", qx(p["pouch"]))
        setrot("wing_R", qmul(qz(p["wing_roll_r"]), qy(p["wing_sweep_r"])))
        setrot("wing_L", qmul(qz(p["wing_roll_l"]), qy(p["wing_sweep_l"])))

        # legs IK from the crank angle
        ang = p["crank"]
        for side, x, phase in ((1, HIP_X, 0.0), (-1, -HIP_X, 180.0)):
            dy, dz = crank_angle_world_offset(ang + phase)
            # pedal centre at (BB.y + dy, BB.z + dz); ankle sits slightly above
            target = (BB[1] + dy + ANKLE_LIFT, BB[2] + dz)
            ta, sa = leg_ik((HIP_Y, HIP_Z), target)
            if side > 0:
                setrot("leg_R", qx(ta))
                setrot("knee_R", qx(sa))
            else:
                setrot("leg_L", qx(ta))
                setrot("knee_L", qx(sa))

    if F_IDLE[0] <= frame < F_IDLE[1]:
        t = (frame - F_IDLE[0]) / (F_IDLE[1] - F_IDLE[0])
        w = 2 * math.pi * t
        p = dict(neutral)
        breath = 0.5 - 0.5 * math.cos(w)          # 0 at t=0,1
        p["body_dy"] = -0.28 * breath
        p["body_pitch"] = 2.4 * math.sin(w)
        p["body_roll"] = 2.6 * math.sin(w)
        p["head_yaw"] = 24.0 * math.sin(w) + 7.0 * math.sin(2 * w)
        p["head_pitch"] = 6.0 * math.sin(2 * w)
        p["pouch"] = 9.0 * breath + 3.0 * math.sin(3 * w) * breath
        p["wing_roll_r"] = WING_FOLD_R - 7.0 * breath - 2.0 * math.sin(2 * w) * breath
        p["wing_roll_l"] = WING_FOLD_L + 7.0 * breath + 2.0 * math.sin(2 * w) * breath
        apply(p)

    elif F_RIDE[0] <= frame < F_RIDE[1]:
        t = (frame - F_RIDE[0]) / (F_RIDE[1] - F_RIDE[0])
        w = 2 * math.pi * t
        open_ = math.sin(math.pi * t) ** 2       # 0 at t=0,1
        p = dict(neutral)
        p["crank"] = 360.0 * t
        p["wheel_front"] = 720.0 * t
        p["wheel_rear"] = 720.0 * t
        p["body_dy"] = -0.16 * (0.5 - 0.5 * math.cos(2 * w))
        p["body_roll"] = 2.6 * math.sin(w)
        p["body_pitch"] = 2.2 * math.sin(2 * w)
        p["head_yaw"] = 3.0 * math.sin(w)
        p["head_pitch"] = -3.5 * math.sin(2 * w)
        p["pouch"] = (4.0 + 3.0 * math.sin(2 * w)) * open_
        p["wing_roll_r"] = WING_FOLD_R + 38.0 * open_ + 3.0 * math.sin(6 * math.pi * t) * open_
        p["wing_roll_l"] = WING_FOLD_L - 38.0 * open_ - 3.0 * math.sin(6 * math.pi * t) * open_
        p["wing_sweep_r"] = WING_SWEEP - 10.0 * open_
        p["wing_sweep_l"] = -WING_SWEEP + 10.0 * open_
        apply(p)

    else:
        t = (frame - F_RING[0]) / (F_RING[1] - F_RING[0])
        t = max(0.0, min(1.0, t))
        # bell/hop gesture: quick crouch, then up with spread wings & open beak
        s1 = math.sin(math.pi * max(0.0, min(1.0, (t - 0.02) / 0.24))) ** 2 if 0.02 < t < 0.26 else 0.0
        s2 = math.sin(math.pi * max(0.0, min(1.0, (t - 0.22) / 0.62))) ** 2 if 0.22 < t < 0.84 else 0.0
        flap = math.sin(6 * math.pi * t) * s2
        p = dict(neutral)
        p["body_dy"] = 0.5 * s2 - 0.22 * s1
        p["body_pitch"] = -7.0 * s2 + 3.0 * s1
        p["body_roll"] = 2.0 * math.sin(2 * math.pi * t) * s2
        p["head_pitch"] = -20.0 * s2 + 4.0 * s1
        p["head_yaw"] = 5.0 * math.sin(2 * math.pi * t) * s2
        p["pouch"] = (26.0 + 3.0 * math.sin(8 * math.pi * t)) * s2 + 3.0 * s1
        p["wing_roll_r"] = WING_FOLD_R + 100.0 * s2 + 9.0 * flap
        p["wing_roll_l"] = WING_FOLD_L - 100.0 * s2 - 9.0 * flap
        p["wing_sweep_r"] = WING_SWEEP - 22.0 * s2
        p["wing_sweep_l"] = -WING_SWEEP + 22.0 * s2
        # tiny wheel spin while hopping (forward then keeps going? keep subtle)
        apply(p)

    return pose


# ------------------------------------------------------------------ joints --

def build_joints():
    """Returns an ordered list of joint dicts: name, parent, pos, part."""
    joints = []

    def J(name, parent=None, pos=(0, 0, 0)):
        part = Part(name)
        joints.append({"name": name, "parent": parent, "pos": np.array(pos, float), "part": part})
        return part

    J("root")
    build_frame(J("frame", "root"))
    build_wheel(J("wheel_front", "root", (0, WHEEL_R, ZF)))
    build_wheel(J("wheel_rear", "root", (0, WHEEL_R, ZR)), with_cog=True)
    build_crank(J("crank", "root", BB))
    build_body(J("body", "root", (0, 11.5, -1.3)))
    build_head(J("head", "root", (0, 14.7, 0.85)))
    build_pouch(J("pouch", "root", (0, 14.75, 1.75)))
    build_wing(J("wing_R", "root", (2.15, 11.9, 0.4)), 1)
    build_wing(J("wing_L", "root", (-2.15, 11.9, 0.4)), -1)
    build_leg_thigh(J("leg_R", "root", (HIP_X, HIP_Y, HIP_Z)))
    build_leg_shin(J("knee_R", "leg_R", (0, -L1, 0)))
    build_leg_thigh(J("leg_L", "root", (-HIP_X, HIP_Y, HIP_Z)))
    build_leg_shin(J("knee_L", "leg_L", (0, -L1, 0)))
    return joints


# ------------------------------------------------------------ B3D export ----

def _chunk(tag: bytes, payload: bytes) -> bytes:
    return tag + struct.pack("<i", len(payload)) + payload


def _read_cstr(s: str) -> bytes:
    return s.encode("ascii") + b"\x00"


def export_b3d(joints, path: Path):
    # header data
    texs = _read_cstr("pelican_bike_entity.png") + struct.pack("<ii", 1, 0) + struct.pack("<5f", 0, 0, 1, 1, 0)
    brus = struct.pack("<I", 1)
    brus += _read_cstr("pelican_mat") + struct.pack("<5f", 1, 1, 1, 1, 0.0)
    brus += struct.pack("<iii", 0, 16, 0)  # blend=0, fx=16 (no backface culling), texture id 0

    children = {}
    for j in joints:
        children.setdefault(j["parent"], []).append(j["name"])
    by_name = {j["name"]: j for j in joints}
    animated = ("wheel_front", "wheel_rear", "crank", "body", "head", "pouch", "wing_R", "wing_L",
                "leg_R", "leg_L", "knee_R", "knee_L")
    poses = [pose_at(f) for f in range(F_TOTAL + 1)]

    def node_chunk(name):
        j = by_name[name]
        part: Part = j["part"]
        payload = _read_cstr(name)
        payload += struct.pack("<3f", *j["pos"]) + struct.pack("<3f", 1, 1, 1) + struct.pack("<4f", 1, 0, 0, 0)
        # mesh
        if part.verts:
            vrts = struct.pack("<iii", 1, 1, 2)
            for v in part.verts:
                vrts += struct.pack("<8f", *v)
            tris = struct.pack("<i", 0)
            for t in part.tris:
                tris += struct.pack("<3i", *t)
            bone = b""
            for i in range(len(part.verts)):
                bone += struct.pack("<If", i, 1.0)
            mesh = struct.pack("<i", 0) + _chunk(b"VRTS", vrts) + _chunk(b"TRIS", tris) + _chunk(b"BONE", bone)
            payload += _chunk(b"MESH", mesh)
        # keys
        if name in animated:
            rot_keys, pos_keys = [], []
            for f in range(F_TOTAL + 1):
                d = poses[f].get(name, {})
                if "rot" in d:
                    rot_keys.append((f + 1, d["rot"]))
                if "pos" in d:
                    pos_keys.append((f + 1, d["pos"]))
            if rot_keys and pos_keys:
                body = struct.pack("<i", 1 | 4)
                pd = {f: p for f, p in pos_keys}
                for f, q in rot_keys:
                    body += struct.pack("<i3f4f", f, *pd[f], *q)
                payload += _chunk(b"KEYS", body)
            elif rot_keys:
                body = struct.pack("<i", 4)
                for f, q in rot_keys:
                    body += struct.pack("<i4f", f, *q)
                payload += _chunk(b"KEYS", body)
        for cname in children.get(name, []):
            payload += node_chunk(cname)
        return _chunk(b"NODE", payload)

    anim = _chunk(b"ANIM", struct.pack("<iif", 0, F_TOTAL + 1, 24.0))
    body = struct.pack("<i", 1)  # version
    body += _chunk(b"TEXS", texs)
    body += _chunk(b"BRUS", brus)
    body += node_chunk("root")
    body += anim
    data = _chunk(b"BB3D", body)
    path.write_bytes(data)
    return len(data)


def summary(joints):
    total_v = sum(len(j["part"].verts) for j in joints)
    total_t = sum(len(j["part"].tris) for j in joints)
    bounds_min = np.array([1e9, 1e9, 1e9])
    bounds_max = -bounds_min
    for j in joints:
        P = j["part"]
        if not P.verts:
            continue
        V = np.array([v[:3] for v in P.verts]) + j["pos"]
        bounds_min = np.minimum(bounds_min, V.min(axis=0))
        bounds_max = np.maximum(bounds_max, V.max(axis=0))
    print(f"verts={total_v} tris={total_t}")
    print("bbox min", np.round(bounds_min, 2), "max", np.round(bounds_max, 2),
          "=> size", np.round(bounds_max - bounds_min, 2))


def main():
    root = Path(__file__).resolve().parent.parent
    joints = build_joints()
    summary(joints)
    out = root / "models" / "pelican_bike.b3d"
    size = export_b3d(joints, out)
    print(f"wrote {out} ({size} bytes)")
    # sanity: IK poses
    for name, f in (("idle0", 0), ("ride0", 24), ("ride_mid", 32), ("ride_end", 39), ("ring_mid", 46)):
        p = pose_at(f)
        print(name, "leg_R", np.round(p["leg_R"]["rot"], 3), "knee_R", np.round(p["knee_R"]["rot"], 3))


if __name__ == "__main__":
    main()