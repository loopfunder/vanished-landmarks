"""Procedural Blender generator for p003: Great Library of Alexandria Portico (c. 250 BCE).

Run headless in Blender 5.3+:
  blender --background --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 \
    --python parts/p003/build.py -- --out parts/p003/part.gltf
"""
import base64
import json
import math
import struct
import sys
import tempfile
from pathlib import Path

import bpy
import bmesh
from mathutils import Matrix, Vector


def parse_out_path() -> Path:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    for i, tok in enumerate(args):
        if tok == "--out" and i + 1 < len(args):
            return Path(args[i + 1])
    return Path(__file__).resolve().parent / "part.gltf"


def hash2(ix: int, iy: int, seed: int) -> float:
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def value_noise(u: float, v: float, period: int, seed: int) -> float:
    x = u * period
    y = v * period
    x0 = int(math.floor(x)) % period
    y0 = int(math.floor(y)) % period
    x1 = (x0 + 1) % period
    y1 = (y0 + 1) % period
    fx = x - math.floor(x)
    fy = y - math.floor(y)
    sx = fx * fx * (3.0 - 2.0 * fx)
    sy = fy * fy * (3.0 - 2.0 * fy)
    a = hash2(x0, y0, seed)
    b = hash2(x1, y0, seed)
    c = hash2(x0, y1, seed)
    d = hash2(x1, y1, seed)
    return (a * (1.0 - sx) + b * sx) * (1.0 - sy) + (c * (1.0 - sx) + d * sx) * sy


def fbm(u: float, v: float, base_p: int, seed: int, octaves: int = 3) -> float:
    tot = 0.0
    amp = 0.5
    norm = 0.0
    p = base_p
    for i in range(octaves):
        tot += amp * value_noise(u, v, p, seed + i * 31)
        norm += amp
        amp *= 0.5
        p *= 2
    return tot / norm


def make_image(name: str, w: int, h: int, rgba_flat: list[float], colorspace: str = "sRGB"):
    img = bpy.data.images.new(name=name, width=w, height=h, alpha=False)
    img.colorspace_settings.name = colorspace
    img.pixels.foreach_set(rgba_flat)
    img.pack()
    return img


def make_stone_maps(prefix: str, base_rgb, mortar_rgb, rows: int, cols: int, rough_base: float, seed: int, size: int = 192):
    alb = [0.0] * (size * size * 4)
    mr = [0.0] * (size * size * 4)
    nrm = [0.0] * (size * size * 4)
    heights = [0.0] * (size * size)
    for y in range(size):
        v = y / size
        ri = int(v * rows)
        rf = (v * rows) - ri
        u_shift = 0.5 / cols if (ri % 2 == 1) else 0.0
        for x in range(size):
            u = (x / size + u_shift) % 1.0
            ci = int(u * cols)
            cf = (u * cols) - ci
            mortar = 1.0 if (rf < 0.055 or rf > 0.945 or cf < 0.032 or cf > 0.968) else 0.0
            n1 = fbm(u, v, 8, seed + ri * 7 + ci * 13, 3)
            grain = (n1 - 0.5) * 0.12 + (hash2(ci, ri, seed + 5) - 0.5) * 0.07
            idx = (y * size + x) * 4
            if mortar > 0.5:
                r, g, b = mortar_rgb
                rg = min(0.95, rough_base + 0.14)
                ht = 0.25
            else:
                r = max(0.02, min(0.98, base_rgb[0] + grain))
                g = max(0.02, min(0.98, base_rgb[1] + grain * 0.92))
                b = max(0.02, min(0.98, base_rgb[2] + grain * 0.85))
                rg = max(0.10, min(0.95, rough_base + (n1 - 0.5) * 0.14))
                ht = 0.72 + (n1 - 0.5) * 0.20
            alb[idx] = r
            alb[idx + 1] = g
            alb[idx + 2] = b
            alb[idx + 3] = 1.0
            mr[idx] = 0.0
            mr[idx + 1] = rg
            mr[idx + 2] = 0.02
            mr[idx + 3] = 1.0
            heights[y * size + x] = ht
    for y in range(size):
        ym = (y - 1) % size
        yp = (y + 1) % size
        for x in range(size):
            xm = (x - 1) % size
            xp = (x + 1) % size
            dx = (heights[y * size + xp] - heights[y * size + xm]) * 2.0
            dy = (heights[yp * size + x] - heights[ym * size + x]) * 2.0
            nx, ny, nz = -dx, -dy, 1.0
            inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            idx = (y * size + x) * 4
            nrm[idx] = nx * inv * 0.5 + 0.5
            nrm[idx + 1] = ny * inv * 0.5 + 0.5
            nrm[idx + 2] = nz * inv * 0.5 + 0.5
            nrm[idx + 3] = 1.0
    return (
        make_image(f"{prefix}_alb", size, size, alb, "sRGB"),
        make_image(f"{prefix}_mr", size, size, mr, "Non-Color"),
        make_image(f"{prefix}_nrm", size, size, nrm, "Non-Color"),
    )


def make_surface_maps(prefix: str, base_rgb, tint_rgb, metallic: float, rough_base: float, seed: int, size: int = 160):
    alb = [0.0] * (size * size * 4)
    mr = [0.0] * (size * size * 4)
    nrm = [0.0] * (size * size * 4)
    heights = [0.0] * (size * size)
    for y in range(size):
        v = y / size
        for x in range(size):
            u = x / size
            n1 = fbm(u, v, 6, seed, 3)
            streak = value_noise((u * 6.0) % 1.0, (v * 0.5) % 1.0, 10, seed + 41)
            mix = max(0.0, min(1.0, (n1 - 0.5) * 2.0))
            idx = (y * size + x) * 4
            alb[idx] = max(0.02, min(0.98, base_rgb[0] * (1.0 - mix) + tint_rgb[0] * mix + (streak - 0.5) * 0.05))
            alb[idx + 1] = max(0.02, min(0.98, base_rgb[1] * (1.0 - mix) + tint_rgb[1] * mix + (streak - 0.5) * 0.05))
            alb[idx + 2] = max(0.02, min(0.98, base_rgb[2] * (1.0 - mix) + tint_rgb[2] * mix + (streak - 0.5) * 0.04))
            alb[idx + 3] = 1.0
            mr[idx] = 0.0
            mr[idx + 1] = max(0.08, min(0.94, rough_base + mix * 0.16))
            mr[idx + 2] = metallic
            mr[idx + 3] = 1.0
            heights[y * size + x] = n1 * 0.6 + streak * 0.4
    for y in range(size):
        ym = (y - 1) % size
        yp = (y + 1) % size
        for x in range(size):
            xm = (x - 1) % size
            xp = (x + 1) % size
            dx = (heights[y * size + xp] - heights[y * size + xm]) * 1.5
            dy = (heights[yp * size + x] - heights[ym * size + x]) * 1.5
            nx, ny, nz = -dx, -dy, 1.0
            inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            idx = (y * size + x) * 4
            nrm[idx] = nx * inv * 0.5 + 0.5
            nrm[idx + 1] = ny * inv * 0.5 + 0.5
            nrm[idx + 2] = nz * inv * 0.5 + 0.5
            nrm[idx + 3] = 1.0
    return (
        make_image(f"{prefix}_alb", size, size, alb, "sRGB"),
        make_image(f"{prefix}_mr", size, size, mr, "Non-Color"),
        make_image(f"{prefix}_nrm", size, size, nrm, "Non-Color"),
    )


def build_pbr_mat(name: str, imgs, clearcoat: float = 0.0, coat_rough: float = 0.18):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    bsdf = nodes.get("Principled BSDF")
    alb_img, mr_img, nrm_img = imgs

    tex_alb = nodes.new("ShaderNodeTexImage")
    tex_alb.image = alb_img
    links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_mr = nodes.new("ShaderNodeTexImage")
    tex_mr.image = mr_img
    sep = nodes.new("ShaderNodeSeparateColor")
    links.new(tex_mr.outputs["Color"], sep.inputs["Color"])
    links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    tex_nrm = nodes.new("ShaderNodeTexImage")
    tex_nrm.image = nrm_img
    nmap = nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.50
    links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
    links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if clearcoat > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = clearcoat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    return mat


def apply_box_uv(bm: bmesh.types.BMesh, scale: float = 0.25):
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)


def finalize_bm(name: str, bm: bmesh.types.BMesh, mat, uv_scale: float = 0.25):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uv(bm, uv_scale)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def add_box(bm: bmesh.types.BMesh, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, rot_x: float = 0.0, rot_y: float = 0.0, rot_z: float = 0.0):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    mat = Matrix.Translation((cx, cy, cz))
    if abs(rot_z) > 1e-6:
        mat = mat @ Matrix.Rotation(rot_z, 4, "Z")
    if abs(rot_y) > 1e-6:
        mat = mat @ Matrix.Rotation(rot_y, 4, "Y")
    if abs(rot_x) > 1e-6:
        mat = mat @ Matrix.Rotation(rot_x, 4, "X")
    mat = mat @ Matrix.Diagonal((sx, sy, sz, 1.0))
    bmesh.ops.transform(bm, matrix=mat, verts=verts)


def add_box_bounds(bm: bmesh.types.BMesh, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float):
    add_box(bm, (x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5, x1 - x0, y1 - y0, z1 - z0)


def add_cyl(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, z1: float, r0: float, r1: float | None = None, segs: int = 12, rot_x: float = 0.0, rot_y: float = 0.0):
    if r1 is None:
        r1 = r0
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=z1 - z0)
    mat = Matrix.Translation((cx, cy, (z0 + z1) * 0.5))
    if abs(rot_y) > 1e-6:
        mat = mat @ Matrix.Rotation(rot_y, 4, "Y")
    if abs(rot_x) > 1e-6:
        mat = mat @ Matrix.Rotation(rot_x, 4, "X")
    bmesh.ops.transform(bm, matrix=mat, verts=ret["verts"])


def add_ionic_column(bm: bmesh.types.BMesh, cx: float, cy: float, z_bot: float, z_top: float, r_base: float = 0.48, side_orient: bool = False):
    # Plinth + Attic torus/scotia base
    add_box(bm, cx, cy, z_bot + 0.14, r_base * 2.50, r_base * 2.50, 0.28)
    add_cyl(bm, cx, cy, z_bot + 0.26, z_bot + 0.48, r_base * 1.24, r_base * 1.12, 12)
    add_cyl(bm, cx, cy, z_bot + 0.46, z_bot + 0.72, r_base * 1.12, r_base * 0.98, 12)

    # 12-flute tapered Ionic shaft
    z0 = z_bot + 0.70
    z1 = z_top - 0.85
    flutes = 12
    n_ring = flutes * 2
    rings = 2
    ring_verts = []
    for ri in range(rings + 1):
        t = ri / rings
        z = z0 + (z1 - z0) * t
        entasis = 1.0 - 0.15 * (t ** 1.2)
        r_outer = r_base * entasis
        r_inner = r_outer * 0.91
        rv = []
        for k in range(n_ring):
            ang = 2.0 * math.pi * k / n_ring
            r = r_outer if (k % 2 == 0) else r_inner
            rv.append(bm.verts.new((cx + r * math.cos(ang), cy + r * math.sin(ang), z)))
        ring_verts.append(rv)
    for ri in range(rings):
        rA = ring_verts[ri]
        rB = ring_verts[ri + 1]
        for k in range(n_ring):
            kn = (k + 1) % n_ring
            bm.faces.new((rA[k], rA[kn], rB[kn], rB[k]))
    bm.faces.new(list(reversed(ring_verts[0])))
    bm.faces.new(ring_verts[-1])

    # Ionic double-scroll volute capital + echinus + abacus
    add_cyl(bm, cx, cy, z1 - 0.04, z1 + 0.24, r_base * 0.94, r_base * 1.08, 12)
    add_box(bm, cx, cy, z_top - 0.40, r_base * 2.25, r_base * 1.95, 0.36)
    for s in (-1.0, 1.0):
        if side_orient:
            # Scroll drums oriented facing E/W sides
            add_cyl(bm, cx, cy + s * r_base * 0.98, z_top - 0.44 - 0.32, z_top - 0.44 + 0.32, 0.34, 0.34, 10, rot_y=math.pi * 0.5)
        else:
            add_cyl(bm, cx + s * r_base * 0.98, cy, z_top - 0.44 - 0.32, z_top - 0.44 + 0.32, 0.34, 0.34, 10, rot_x=math.pi * 0.5)
    add_box(bm, cx, cy, z_top - 0.14, r_base * 2.48, r_base * 2.28, 0.28)


def add_triangular_prism_y(bm: bmesh.types.BMesh, x_half: float, y0: float, y1: float, z_base: float, z_peak: float):
    v0 = bm.verts.new((-x_half, y0, z_base))
    v1 = bm.verts.new((x_half, y0, z_base))
    v2 = bm.verts.new((0.0, y0, z_peak))
    v3 = bm.verts.new((-x_half, y1, z_base))
    v4 = bm.verts.new((x_half, y1, z_base))
    v5 = bm.verts.new((0.0, y1, z_peak))
    bm.faces.new((v0, v1, v2))
    bm.faces.new((v4, v3, v5))
    bm.faces.new((v0, v3, v4, v1))
    bm.faces.new((v1, v4, v5, v2))
    bm.faces.new((v2, v5, v3, v0))


def add_brazier(bm_bronze: bmesh.types.BMesh, cx: float, cy: float, z_base: float):
    add_box(bm_bronze, cx, cy, z_base + 0.10, 0.92, 0.92, 0.22)
    add_cyl(bm_bronze, cx, cy, z_base + 0.18, z_base + 0.62, 0.36, 0.22, 10)
    add_cyl(bm_bronze, cx, cy, z_base + 0.60, z_base + 1.05, 0.22, 0.62, 12)
    add_cyl(bm_bronze, cx, cy, z_base + 1.02, z_base + 1.32, 0.66, 0.72, 12)
    add_cyl(bm_bronze, cx, cy, z_base + 1.30, z_base + 1.68, 0.62, 0.18, 12)


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    mat_granite = build_pbr_mat(
        "AswanGranite",
        make_stone_maps("aswan", (0.42, 0.39, 0.37), (0.28, 0.26, 0.25), 8, 5, 0.62, 121, 192),
    )
    mat_limestone = build_pbr_mat(
        "PtolemaicLimestone",
        make_stone_maps("limestone", (0.86, 0.78, 0.62), (0.65, 0.58, 0.45), 10, 5, 0.66, 222, 224),
    )
    mat_cedar = build_pbr_mat(
        "BibliothecaCedar",
        make_surface_maps("cedar", (0.34, 0.19, 0.10), (0.24, 0.13, 0.06), 0.0, 0.54, 323, 160),
    )
    mat_bronze = build_pbr_mat(
        "PtolemaicBronze",
        make_surface_maps("bronze", (0.48, 0.38, 0.20), (0.28, 0.36, 0.24), 0.85, 0.34, 424, 160),
        clearcoat=0.50,
        coat_rough=0.18,
    )
    mat_terracotta = build_pbr_mat(
        "GreekTerracotta",
        make_stone_maps("terracotta", (0.68, 0.36, 0.22), (0.50, 0.25, 0.14), 12, 8, 0.58, 525, 192),
    )

    bm_granite = bmesh.new()
    bm_limestone = bmesh.new()
    bm_cols = bmesh.new()
    bm_cedar = bmesh.new()
    bm_bronze = bmesh.new()
    bm_roof = bmesh.new()

    # 1. Granite Crepidoma Base & 4-Step Limestone Podium (Z = 0.0 .. 3.42 m)
    add_box_bounds(bm_granite, -13.40, 13.40, -11.65, 11.65, 0.00, 0.50)
    # 4 limestone crepidoma steps
    for step in range(4):
        z0 = 0.44 + step * 0.60
        z1 = z0 + 0.65
        dx = 12.60 - step * 0.62
        dy = 10.90 - step * 0.62
        add_box_bounds(bm_limestone, -dx, dx, -dy, dy, z0, z1)

    # 4 Projecting Corner Brazier Pedestal Wings
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            px0, px1 = min(sx * 10.40, sx * 12.90), max(sx * 10.40, sx * 12.90)
            py0, py1 = min(sy * 9.10, sy * 11.575), max(sy * 9.10, sy * 11.575)
            add_box_bounds(bm_limestone, px0, px1, py0, py1, 0.44, 3.22)
            add_box_bounds(bm_granite, px0 - 0.12, px1 + 0.12, py0 - 0.12, py1 + 0.12, 3.16, 3.42)
            add_brazier(bm_bronze, sx * 11.65, sy * 10.35, 3.38)

    # 2. Peripteral Fluted Ionic Colonnade (18 columns: 6 front, 6 back, 5 per side sharing corners)
    col_xs = [-10.00 + k * 4.00 for k in range(6)]
    col_ys = [-8.00 + k * 4.00 for k in range(5)]
    for cx in col_xs:
        for cy in (-8.00, 8.00):
            add_ionic_column(bm_cols, cx, cy, 2.74, 12.10, r_base=0.52, side_orient=False)
    for cy in col_ys[1:-1]:
        for cx in (-10.00, 10.00):
            add_ionic_column(bm_cols, cx, cy, 2.74, 12.10, r_base=0.52, side_orient=True)

    # 3. Inner Cella Sanctuary, Cedar Doors & Bronze-Grilled Scroll-Hall Alcoves (Z = 2.80 .. 12.25 m)
    add_box_bounds(bm_limestone, -7.25, 7.25, -4.65, 4.65, 2.80, 12.25)
    # Corner anta pilasters & stone molding around cella
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_box(bm_limestone, sx * 7.10, sy * 4.50, 7.50, 0.65, 0.65, 9.40)
    # Monumental front & back cedar double doors + recessed stone surrounds + bronze studs
    for sy in (-1.0, 1.0):
        yd = sy * 4.66
        add_box_bounds(bm_limestone, -2.10, 2.10, yd - 0.18, yd + 0.18, 2.80, 9.55)
        add_box_bounds(bm_cedar, -1.68, 1.68, yd - 0.24, yd + 0.24, 2.85, 8.95)
        add_box(bm_bronze, 0.0, yd + sy * 0.23, 5.90, 0.12, 0.08, 6.00)
        for dx in (-1.10, -0.50, 0.50, 1.10):
            for dz in (3.6, 5.0, 6.4, 7.8):
                add_box(bm_bronze, dx, yd + sy * 0.25, dz, 0.14, 0.08, 0.14)
        # Flanking scroll-hall alcove windows on front & back cella walls
        for wx in (-4.80, 4.80):
            add_box_bounds(bm_limestone, wx - 1.05, wx + 1.05, yd - 0.16, yd + 0.16, 4.10, 8.35)
            add_box_bounds(bm_cedar, wx - 0.78, wx + 0.78, yd - 0.20, yd + 0.20, 4.30, 8.10)
            for gx in (-0.42, 0.0, 0.42):
                add_box(bm_bronze, wx + gx, yd + sy * 0.22, 6.20, 0.09, 0.08, 3.75)
            for gz in (5.10, 6.20, 7.30):
                add_box(bm_bronze, wx, yd + sy * 0.22, gz, 1.54, 0.08, 0.09)
    # Side cella scroll-hall alcove windows (3 per side)
    for sx in (-1.0, 1.0):
        xw = sx * 7.26
        for wy in (-2.60, 0.0, 2.60):
            add_box_bounds(bm_limestone, xw - 0.16, xw + 0.16, wy - 0.92, wy + 0.92, 4.10, 8.35)
            add_box_bounds(bm_cedar, xw - 0.20, xw + 0.20, wy - 0.68, wy + 0.68, 4.30, 8.10)
            for gy in (-0.36, 0.0, 0.36):
                add_box(bm_bronze, xw + sx * 0.22, wy + gy, 6.20, 0.08, 0.09, 3.75)
            for gz in (5.10, 6.20, 7.30):
                add_box(bm_bronze, xw + sx * 0.22, wy, gz, 0.08, 1.34, 0.09)

    # 4. Classical Entablature, Triglyphs, Bronze Metope Rosettes & Cornice (Z = 12.00 .. 14.55 m)
    add_box_bounds(bm_limestone, -10.85, 10.85, -8.65, 8.65, 12.00, 12.80)
    add_box_bounds(bm_limestone, -10.95, 10.95, -8.75, 8.75, 12.75, 13.75)
    add_box_bounds(bm_limestone, -11.30, 11.30, -9.05, 9.05, 13.70, 14.50)

    # Frieze triglyphs & bronze rosette medallions around all 4 sides
    for sy in (-1.0, 1.0):
        for tx in [-10.0 + k * 2.00 for k in range(11)]:
            add_box(bm_limestone, tx, sy * 8.78, 13.25, 0.42, 0.18, 0.90)
        for rx in [-9.0 + k * 2.00 for k in range(10)]:
            add_cyl(bm_bronze, rx, sy * 8.80, 13.25 - 0.10, 13.25 + 0.10, 0.26, 0.20, 8, rot_x=math.pi * 0.5)
    for sx in (-1.0, 1.0):
        for ty in [-8.0 + k * 2.00 for k in range(9)]:
            add_box(bm_limestone, sx * 10.98, ty, 13.25, 0.18, 0.42, 0.90)
        for ry in [-7.0 + k * 2.00 for k in range(8)]:
            add_cyl(bm_bronze, sx * 11.00, ry, 13.25 - 0.10, 13.25 + 0.10, 0.26, 0.20, 8, rot_y=math.pi * 0.5)

    # 5. Triangular Pediments, Bronze Shield/Wing Relief, Acroteria & Terracotta Roof (Z = 14.28 .. 20.40 m)
    # Recessed tympanum core
    add_triangular_prism_y(bm_limestone, 10.80, -8.65, 8.65, 14.40, 19.60)
    # Projecting front & back pediment raking cornices + bronze medallions
    for sy in (-1.0, 1.0):
        yp = sy * 8.82
        add_triangular_prism_y(bm_limestone, 11.20, yp - 0.24, yp + 0.24, 14.40, 19.80)
        # Bronze central shield-medallion & flanking wing reliefs
        add_box(bm_bronze, 0.0, yp + sy * 0.24, 16.55, 3.90, 0.26, 0.68)
        add_cyl(bm_bronze, 0.0, yp + sy * 0.28, 16.55 - 0.22, 16.55 + 0.22, 0.95, 0.85, 14, rot_x=math.pi * 0.5)
        add_cyl(bm_bronze, 0.0, yp + sy * 0.34, 16.55 - 0.16, 16.55 + 0.16, 0.55, 0.55, 12, rot_x=math.pi * 0.5)
        # Apex & corner acroteria pedestals + bronze palmette finials
        add_box(bm_limestone, 0.0, yp, 19.75, 0.85, 0.65, 0.72)
        add_cyl(bm_bronze, 0.0, yp, 19.95, 20.40, 0.28, 0.04, 8)
        for sx in (-1.0, 1.0):
            add_box(bm_limestone, sx * 10.85, yp, 14.85, 0.72, 0.60, 0.82)
            add_cyl(bm_bronze, sx * 10.85, yp, 15.20, 15.75, 0.22, 0.03, 8)

    # Ribbed Greek Terracotta Tile Roof (Z = 14.28 .. 19.80 m)
    slope_ang = math.atan2(5.35, 11.20)
    slope_len = math.hypot(11.20, 5.35) + 0.15
    for sx in (-1.0, 1.0):
        add_box(bm_roof, sx * 5.60, 0.0, 16.95, slope_len, 17.65, 0.26, rot_y=sx * slope_ang)
        # 17 cylindrical terracotta imbrex ridge tiles running down each roof slope
        for ry in [-8.2 + k * (16.4 / 16.0) for k in range(17)]:
            ret_t = bmesh.ops.create_cone(bm_roof, cap_ends=True, cap_tris=False, segments=6, radius1=0.19, radius2=0.19, depth=slope_len)
            bmesh.ops.transform(
                bm_roof,
                matrix=Matrix.Translation((sx * 5.60, ry, 17.12)) @ Matrix.Rotation(sx * slope_ang, 4, "Y") @ Matrix.Rotation(math.pi * 0.5, 4, "Y"),
                verts=ret_t["verts"],
            )
            # Bronze eaves antefixae at bottom of each tile rib
            add_box(bm_bronze, sx * 11.20, ry, 14.58, 0.22, 0.28, 0.34)
    # Terracotta cylindrical ridge spine cap
    ret_r = bmesh.ops.create_cone(bm_roof, cap_ends=True, cap_tris=False, segments=8, radius1=0.34, radius2=0.34, depth=17.70)
    bmesh.ops.transform(bm_roof, matrix=Matrix.Translation((0.0, 0.0, 19.65)) @ Matrix.Rotation(math.pi * 0.5, 4, "X"), verts=ret_r["verts"])

    finalize_bm("Cedar_Doors_Scroll_Shelves", bm_cedar, mat_cedar, 0.30)
    finalize_bm("Crepidoma_Granite_Base", bm_granite, mat_granite, 0.25)
    finalize_bm("Ionic_Fluted_Colonnade", bm_cols, mat_limestone, 0.25)
    finalize_bm("Limestone_Podium_Cella_Pediment", bm_limestone, mat_limestone, 0.25)
    finalize_bm("Ptolemaic_Bronze_Braziers_Trim", bm_bronze, mat_bronze, 0.30)
    finalize_bm("Terracotta_Tile_Roof", bm_roof, mat_terracotta, 0.25)

    out_path = parse_out_path()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_glb = Path(tmp) / "out.glb"
        bpy.ops.export_scene.gltf(
            filepath=str(tmp_glb),
            export_format="GLB",
            export_yup=True,
            export_apply=True,
            export_materials="EXPORT",
            export_normals=True,
            export_texcoords=True,
            export_cameras=False,
            export_lights=False,
            export_animations=False,
            export_skins=False,
            export_morph=False,
            export_image_format="JPEG",
            export_jpeg_quality=75,
        )
        glb = tmp_glb.read_bytes()

    json_len, _ = struct.unpack_from("<II", glb, 12)
    doc = json.loads(glb[20 : 20 + json_len].decode("utf-8"))
    bin_off = 20 + json_len
    bin_len, _ = struct.unpack_from("<II", glb, bin_off)
    bin_data = glb[bin_off + 8 : bin_off + 8 + bin_len]
    for k in ("cameras", "lights", "skins", "animations"):
        doc.pop(k, None)
    if doc.get("buffers"):
        exact_len = int(doc["buffers"][0]["byteLength"])
        b64 = base64.b64encode(bin_data[:exact_len]).decode("ascii")
        doc["buffers"][0] = {"byteLength": exact_len, "uri": f"data:application/octet-stream;base64,{b64}"}
    out_path.write_text(json.dumps(doc, separators=(",", ":"), ensure_ascii=True) + "\n", encoding="utf-8")
    print(f"BUILT {out_path} ({out_path.stat().st_size} B)")


if __name__ == "__main__":
    build()
