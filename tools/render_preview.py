#!/usr/bin/env python3
"""Tiny software rasteriser to preview the generated model without the game engine.

Usage:
  python3 tools/render_preview.py                 # contact sheet -> preview/model_views.png
  python3 tools/render_preview.py --icon out.png  # item icon (transparent background)
  python3 tools/render_preview.py --hero out.png  # 1280x720 store screenshot (screenshot.png)
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_model as gm  # noqa: E402


def world_mesh(joints, frame):
    """Flatten all parts into world space for a given animation frame."""
    pose = gm.pose_at(frame)
    by_name = {j["name"]: j for j in joints}
    cache = {}

    def global_mat(name):
        if name in cache:
            return cache[name]
        j = by_name[name]
        pos = j["pos"].copy()
        rot = np.array([1.0, 0, 0, 0])
        d = pose.get(name, {})
        if "pos" in d:
            pos = d["pos"].copy()
        if "rot" in d:
            rot = d["rot"].copy()
        R = gm.qrot_matrix(rot)
        M = np.eye(4)
        M[:3, :3] = R
        M[:3, 3] = pos
        if j["parent"]:
            M = global_mat(j["parent"]) @ M
        cache[name] = M
        return M

    verts, tris, tiles = [], [], []
    offset = 0
    for j in joints:
        P: gm.Part = j["part"]
        if not P.verts:
            continue
        M = global_mat(j["name"])
        V = np.array([v[:3] for v in P.verts], float)
        N = np.array([v[3:6] for v in P.verts], float)
        UV = np.array([v[6:8] for v in P.verts], float)
        V = V @ M[:3, :3].T + M[:3, 3]
        N = N @ M[:3, :3].T
        N /= np.maximum(1e-9, np.linalg.norm(N, axis=1, keepdims=True))
        verts.append(np.hstack([V, N, UV]))
        tris.append(np.array(P.tris, int) + offset)
        offset += len(P.verts)
    return np.vstack(verts), np.vstack(tris)


def render(mesh, atlas, target=(0, 7.5, 0), az=35.0, el=12.0, scale=38.0, size=(900, 900),
           bg=None, ss=2, light=(-0.35, 0.75, 0.55)):
    """Orthographic rasteriser. Returns RGBA PIL image."""
    V, T = mesh
    W, H = size[0] * ss, size[1] * ss
    sc = scale * ss
    az_r, el_r = math.radians(az), math.radians(el)
    cam = np.array([math.sin(az_r) * math.cos(el_r), math.sin(el_r), math.cos(az_r) * math.cos(el_r)])
    right = np.cross(np.array([0.0, 1.0, 0.0]), cam)
    right /= np.linalg.norm(right)
    up = np.cross(cam, right)
    P = V[:, :3] - np.array(target)
    sx = (P @ right) * sc + W / 2
    sy = -(P @ up) * sc + H / 2
    depth = P @ cam
    N = V[:, 3:6]
    UV = V[:, 6:8]
    L = np.array(light, float)
    L = L / np.linalg.norm(L)
    shade = 0.62 + 0.42 * np.maximum(0, N @ L)
    # slight frontal fill
    shade += 0.10 * np.maximum(0, N @ cam)
    shade = np.clip(shade, 0, 1.25)

    atlas_np = np.asarray(atlas.convert("RGB"), dtype=np.float32) / 255.0
    AH, AW = atlas_np.shape[:2]

    color = np.zeros((H, W, 3), np.float32)
    alpha = np.zeros((H, W), bool)
    zbuf = np.full((H, W), -1e9, np.float32)

    # backface culling in screen space (orthographic): only draw faces facing camera
    for tri in T:
        i0, i1, i2 = tri
        x0, y0, d0 = sx[i0], sy[i0], depth[i0]
        x1, y1, d1 = sx[i1], sy[i1], depth[i1]
        x2, y2, d2 = sx[i2], sy[i2], depth[i2]
        minx = max(0, int(math.floor(min(x0, x1, x2))))
        maxx = min(W - 1, int(math.ceil(max(x0, x1, x2))))
        miny = max(0, int(math.floor(min(y0, y1, y2))))
        maxy = min(H - 1, int(math.ceil(max(y0, y1, y2))))
        if minx > maxx or miny > maxy:
            continue
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if area >= -1e-6:  # our meshes are double sided; screen-space winding is ambiguous
            # keep both, winding not reliable for double-sided geometry
            pass
        if abs(area) < 1e-9:
            continue
        xs = np.arange(minx, maxx + 1) + 0.5
        ys = np.arange(miny, maxy + 1) + 0.5
        gx, gy = np.meshgrid(xs, ys)
        w0 = ((x1 - gx) * (y2 - gy) - (x2 - gx) * (y1 - gy)) / area
        w1 = ((x2 - gx) * (y0 - gy) - (x0 - gx) * (y2 - gy)) / area
        w2 = 1.0 - w0 - w1
        mask = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not mask.any():
            continue
        d = w0 * d0 + w1 * d1 + w2 * d2
        sub_z = zbuf[miny:maxy + 1, minx:maxx + 1]
        upd = mask & (d > sub_z)
        if not upd.any():
            continue
        u = w0 * UV[i0, 0] + w1 * UV[i1, 0] + w2 * UV[i2, 0]
        v = w0 * UV[i0, 1] + w1 * UV[i1, 1] + w2 * UV[i2, 1]
        sh = w0 * shade[i0] + w1 * shade[i1] + w2 * shade[i2]
        tx = np.clip((u * AW).astype(np.int32), 0, AW - 1)
        ty = np.clip((v * AH).astype(np.int32), 0, AH - 1)
        col = atlas_np[ty, tx] * sh[..., None]
        sub_z[upd] = d[upd]
        color[miny:maxy + 1, minx:maxx + 1][upd] = np.clip(col[upd], 0, 1)
        alpha[miny:maxy + 1, minx:maxx + 1][upd] = True

    rgba = np.zeros((H, W, 4), np.float32)
    rgba[..., :3] = color
    rgba[..., 3] = alpha.astype(np.float32)
    # downsample (box)
    rgba = rgba.reshape(size[1], ss, size[0], ss, 4)
    rgb = rgba[..., :3].mean(axis=(1, 3))
    a = rgba[..., 3].mean(axis=(1, 3))
    out = np.zeros((size[1], size[0], 4), np.float32)
    out[..., :3] = np.where(a[..., None] > 0, rgb / np.maximum(a[..., None], 1e-6), 0)
    out[..., 3] = a
    if bg is not None:
        b = np.array(bg, float) / 255.0
        out[..., :3] = out[..., :3] * out[..., 3:4] + b * (1 - out[..., 3:4])
        out[..., 3] = 1.0
    return Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8), "RGBA")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--icon", default=None)
    ap.add_argument("--hero", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    root = Path(__file__).resolve().parent.parent
    atlas = Image.open(root / "textures" / "pelican_bike_entity.png")
    joints = gm.build_joints()

    if args.icon:
        mesh = world_mesh(joints, 0)
        img = render(mesh, atlas, target=(0, 8.6, 0.4), az=-36, el=9, scale=12.2,
                     size=(256, 256), ss=3, light=(-0.3, 0.8, 0.5))
        img.save(args.icon)
        print("wrote", args.icon)
        return

    if args.hero:
        # 1280x720 store screenshot: mid-pedal 3/4 view on a soft sky background
        mesh = world_mesh(joints, 32)
        img = render(mesh, atlas, target=(0, 8.2, 0.2), az=-40, el=9, scale=38.0,
                     size=(1280, 720), bg=(126, 168, 196), ss=3, light=(-0.35, 0.75, 0.55))
        # gentle vertical sky gradient so it reads as a scene rather than a flat card
        from PIL import ImageDraw
        out = Image.new("RGB", img.size)
        dr = ImageDraw.Draw(out)
        w, h = img.size
        for y in range(h):
            t = y / h
            k = t / 0.78 if t < 0.78 else 1.0
            dr.line([(0, y), (w, y)], fill=(int(112 + 55 * k), int(165 + 35 * k), int(226 - 12 * k)) if t < 0.78
                    else (int(96 - 40 * (t - 0.78) / 0.22), int(152 - 45 * (t - 0.78) / 0.22), int(84 - 25 * (t - 0.78) / 0.22)))
        a = img.convert("RGBA")
        # only keep pixels that differ from the flat render background as the subject
        import numpy as _np
        arr = _np.asarray(a).astype(_np.int16)
        diff = _np.abs(arr[:, :, :3] - _np.array([126, 168, 196])).sum(axis=2)
        mask = (diff > 14).astype(_np.uint8) * 255
        from PIL import ImageFilter
        m = Image.fromarray(mask, "L").filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
        out.paste(a.convert("RGB"), (0, 0), m)
        out.save(args.hero)
        print("wrote", args.hero)
        return

    views = [
        ("idle 3/4 front", 0, -38, 10),
        ("idle side", 0, -90, 4),
        ("ride mid 3/4", 32, -38, 10),
        ("ride mid side", 32, -90, 4),
        ("ring mid 3/4", 46, -38, 10),
        ("rear 3/4", 0, 142, 14),
    ]
    tile = 520
    cols = 3
    rows = (len(views) + cols - 1) // cols
    sheet = Image.new("RGB", (tile * cols, tile * rows), (126, 168, 196))
    for i, (label, frame, az, el) in enumerate(views):
        mesh = world_mesh(joints, frame)
        img = render(mesh, atlas, target=(0, 8.3, 0), az=az, el=el, scale=27.0,
                     size=(tile, tile), bg=(126, 168, 196), ss=2)
        sheet.paste(img.convert("RGB"), ((i % cols) * tile, (i // cols) * tile))
    out = args.out or str(root.parent / "preview" / "model_views.png")
    sheet.save(out)
    print("wrote", out)


if __name__ == "__main__":
    main()