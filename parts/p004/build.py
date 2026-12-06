"""Procedural Blender generator for p004: Sutro Baths Conservatory (1896).

Run headless in Blender 5.3+:
  blender --background --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 \
    --python parts/p004/build.py -- --out parts/p004/part.gltf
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


def make_stone_maps(prefix: str, base_rgb, mortar_rgb, rows: int, cols: int, rough_base: float, seed: int, size: int = 160):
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


def make_surface_maps(prefix: str, base_rgb, tint_rgb, metallic: float, rough_base: float, seed: int, size: int = 128):
    alb = [0.0] * (size * size * 4)
    mr = [0.0] * (size * size * 4)
    nrm = [0.0] * (size * size * 4)
    heights = [0.0] * (size * size)
    for y in range(size):
        v = y / size
        for x in range(size):
            u = x / size
            n1 = fbm(u, v, 6, seed, 3)
            streak = value_noise((u * 5.0) % 1.0, (v * 0.5) % 1.0, 10, seed + 41)
            mix = max(0.0, min(1.0, (n1 - 0.5) * 2.0))
            idx = (y * size + x) * 4
            alb[idx] = max(0.02, min(0.98, base_rgb[0] * (1.0 - mix) + tint_rgb[0] * mix + (streak - 0.5) * 0.04))
            alb[idx + 1] = max(0.02, min(0.98, base_rgb[1] * (1.0 - mix) + tint_rgb[1] * mix + (streak - 0.5) * 0.04))
            alb[idx + 2] = max(0.02, min(0.98, base_rgb[2] * (1.0 - mix) + tint_rgb[2] * mix + (streak - 0.5) * 0.04))
            alb[idx + 3] = 1.0
            mr[idx] = 0.0
            mr[idx + 1] = max(0.05, min(0.94, rough_base + mix * 0.16))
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


def build_pbr_mat(name: str, imgs, clearcoat: float = 0.0, coat_rough: float = 0.06):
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
    nmap.inputs["Strength"].default_value = 0.45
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


def add_cyl(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, z1: float, r0: float, r1: float | None = None, segs: int = 10, rot_x: float = 0.0):
    if r1 is None:
        r1 = r0
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=z1 - z0)
    mat = Matrix.Translation((cx, cy, (z0 + z1) * 0.5))
    if abs(rot_x) > 1e-6:
        mat = mat @ Matrix.Rotation(rot_x, 4, "X")
    bmesh.ops.transform(bm, matrix=mat, verts=ret["verts"])


def add_beam(bm: bmesh.types.BMesh, p0: tuple[float, float, float], p1: tuple[float, float, float], w: float, h: float):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return
    mid = (v0 + v1) * 0.5
    q = Vector((1.0, 0.0, 0.0)).rotation_difference(dv.normalized())
    ret = bmesh.ops.create_cube(bm, size=1.0)
    mat = Matrix.Translation(mid) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((length + 0.05, w, h, 1.0))
    bmesh.ops.transform(bm, matrix=mat, verts=ret["verts"])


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


def add_pyramid_cap(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, z1: float, half_w: float):
    v0 = bm.verts.new((cx - half_w, cy - half_w, z0))
    v1 = bm.verts.new((cx + half_w, cy - half_w, z0))
    v2 = bm.verts.new((cx + half_w, cy + half_w, z0))
    v3 = bm.verts.new((cx - half_w, cy + half_w, z0))
    vt = bm.verts.new((cx, cy, z1))
    bm.faces.new((v3, v2, v1, v0))
    bm.faces.new((v0, v1, vt))
    bm.faces.new((v1, v2, vt))
    bm.faces.new((v2, v3, vt))
    bm.faces.new((v3, v0, vt))


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    mat_basalt = build_pbr_mat(
        "CoastalBasaltGranite",
        make_stone_maps("basalt", (0.24, 0.25, 0.27), (0.16, 0.17, 0.18), 8, 5, 0.68, 131, 160),
    )
    mat_water = build_pbr_mat(
        "PacificSaltwaterBasin",
        make_surface_maps("water", (0.06, 0.34, 0.42), (0.10, 0.45, 0.52), 0.05, 0.08, 232, 128),
        clearcoat=0.92,
        coat_rough=0.04,
    )
    mat_sandstone = build_pbr_mat(
        "SanFranciscoSandstone",
        make_stone_maps("sandstone", (0.80, 0.73, 0.62), (0.60, 0.54, 0.45), 10, 5, 0.66, 333, 192),
    )
    mat_redwood = build_pbr_mat(
        "CaliforniaRedwoodTimber",
        make_surface_maps("redwood", (0.46, 0.24, 0.12), (0.34, 0.16, 0.08), 0.0, 0.58, 434, 128),
    )
    mat_iron = build_pbr_mat(
        "VictorianWroughtIron",
        make_surface_maps("iron", (0.16, 0.17, 0.19), (0.22, 0.24, 0.26), 0.80, 0.40, 535, 128),
    )
    mat_glass = build_pbr_mat(
        "ConservatoryPlateGlass",
        make_surface_maps("glass", (0.28, 0.42, 0.48), (0.18, 0.30, 0.36), 0.18, 0.10, 636, 128),
        clearcoat=0.80,
        coat_rough=0.06,
    )
    mat_bronze = build_pbr_mat(
        "AgedCoastalBronze",
        make_surface_maps("bronze", (0.42, 0.46, 0.32), (0.58, 0.48, 0.26), 0.74, 0.36, 737, 160),
    )

    bm_basalt = bmesh.new()
    bm_water = bmesh.new()
    bm_sandstone = bmesh.new()
    bm_redwood = bmesh.new()
    bm_iron = bmesh.new()
    bm_glass = bmesh.new()
    bm_bronze = bmesh.new()

    # 1. Coastal Basalt Seawall Plinth, Buttresses, Entrance Stair & Saltwater Pools (Z = 0.0 .. 2.90 m)
    add_box_bounds(bm_basalt, -13.45, 13.45, -11.60, 11.80, 0.00, 1.42)
    add_box_bounds(bm_basalt, -13.30, 13.30, -6.50, 11.70, 1.38, 2.48)
    # Central front entrance stair & cheek walls (X in [-3.8..3.8], Y in [-11.8..-6.3])
    for step in range(6):
        z0 = 0.00 + step * 0.40
        z1 = z0 + 0.44
        y0 = -11.80 + step * 0.55
        add_box_bounds(bm_basalt, -3.70, 3.70, y0, -6.20, max(0.0, z0 - 0.04), z1)
    for sx in (-1.0, 1.0):
        add_box_bounds(bm_basalt, sx * 3.65, sx * 4.45, -11.70, -6.30, 0.00, 2.88)
        # Outer front seawall enclosing saltwater pool basins
        add_box_bounds(bm_basalt, min(sx * 4.35, sx * 13.45), max(sx * 4.35, sx * 13.45), -11.60, -10.80, 1.35, 2.55)
        add_box_bounds(bm_basalt, sx * 12.60 - 0.55, sx * 12.60 + 0.55, -11.50, -6.40, 1.35, 2.55)
        # Terraced saltwater pool water surfaces
        add_box_bounds(bm_water, min(sx * 4.50, sx * 12.50), max(sx * 4.50, sx * 12.50), -10.90, -6.50, 1.36, 2.05)
        # Coastal basalt buttress piers along East & West flanks
        for by in [-4.5 + k * 3.80 for k in range(5)]:
            add_box(bm_basalt, sx * 12.90, by, 1.55, 0.90, 0.85, 2.70, rot_y=-sx * 0.14)
        # Bronze terrace safety railings & 4 coastal lamp standards
        add_box_bounds(bm_bronze, min(sx * 4.40, sx * 12.80), max(sx * 4.40, sx * 12.80), -11.20, -11.06, 2.75, 2.86)
        for rx in (sx * 4.55, sx * 7.20, sx * 9.85, sx * 12.40):
            add_box(bm_bronze, rx, -11.13, 2.66, 0.10, 0.10, 0.34)
        for lx in (sx * 4.10, sx * 12.65):
            add_cyl(bm_bronze, lx, -11.15, 2.48, 4.35, 0.22, 0.10, 8)
            add_cyl(bm_bronze, lx, -11.15, 4.30, 5.10, 0.24, 0.04, 8)

    # Interior bath pool basin floor
    add_box_bounds(bm_water, -7.20, 7.20, -5.80, 10.20, 2.38, 2.81)

    # 2. Front Classical Sandstone Entrance Pavilion & Corner Towers (Z = 1.76 .. 16.59 m)
    # Central portico plinth & back wall with 3 arched entrances
    add_box_bounds(bm_sandstone, -8.50, 8.50, -8.80, -6.00, 1.76, 2.48)
    add_box_bounds(bm_sandstone, -8.40, 8.40, -6.90, -6.10, 2.35, 11.40)
    # Recessed entrance arches + glass
    for ax in (-4.4, 0.0, 4.4):
        add_box_bounds(bm_glass, ax - 1.25, ax + 1.25, -7.05, -6.05, 2.45, 7.60)
        add_box(bm_iron, ax, -7.02, 5.05, 0.12, 0.12, 5.10)
        add_box(bm_iron, ax, -7.02, 5.80, 2.50, 0.12, 0.12)
    # 6 Fluted Sandstone Columns across front portico
    for cx in (-7.20, -4.32, -1.44, 1.44, 4.32, 7.20):
        add_box(bm_sandstone, cx, -8.15, 2.65, 1.15, 1.15, 0.42)
        add_cyl(bm_sandstone, cx, -8.15, 2.82, 10.65, 0.42, 0.35, 12)
        add_box(bm_sandstone, cx, -8.15, 10.80, 1.08, 1.08, 0.36)
    # Entablature & Front Triangular Pediment + Bronze Medallion (Z = 10.90 .. 16.59 m)
    add_box_bounds(bm_sandstone, -8.75, 8.75, -8.70, -6.00, 10.90, 12.15)
    add_triangular_prism_y(bm_sandstone, 8.75, -8.65, -6.05, 12.10, 16.59)
    add_box(bm_bronze, 0.0, -8.70, 13.75, 3.60, 0.22, 0.56)
    add_cyl(bm_bronze, 0.0, -8.74, 13.75 - 0.18, 13.75 + 0.18, 1.02, 0.92, 14, rot_x=math.pi * 0.5)
    # Pediment bronze flashing & apex finial
    slope_p = math.atan2(4.49, 8.75)
    len_p = math.hypot(8.75, 4.49) + 0.15
    for sx in (-1.0, 1.0):
        add_box(bm_bronze, sx * 4.38, -7.35, 14.38, len_p, 2.75, 0.18, rot_y=sx * slope_p)
    add_cyl(bm_bronze, 0.0, -8.40, 16.50, 18.05, 0.24, 0.03, 8)

    # Flanking Square Sandstone Corner Pavilion Towers (X = +-10.85, Y = -11.4..-6.2)
    for sx in (-1.0, 1.0):
        tx0, tx1 = min(sx * 8.40, sx * 13.34), max(sx * 8.40, sx * 13.34)
        tc = (tx0 + tx1) * 0.5
        add_box_bounds(bm_sandstone, tx0, tx1, -11.65, -6.15, 1.76, 12.95)
        add_box_bounds(bm_sandstone, tx0 - 0.18, tx1 + 0.18, -11.75, -6.05, 12.40, 13.10)
        # Tall arched tower windows on front & outer flank
        add_box_bounds(bm_glass, tc - 1.05, tc + 1.05, -11.72, -11.52, 4.20, 9.60)
        add_box(bm_iron, tc, -11.68, 6.90, 0.12, 0.12, 5.40)
        add_box(bm_iron, tc, -11.68, 7.60, 2.10, 0.12, 0.12)
        xw_out = sx * 13.35
        add_box_bounds(bm_glass, xw_out - 0.10, xw_out + 0.10, -10.05, -7.75, 4.20, 9.60)
        add_box(bm_iron, xw_out + sx * 0.04, -8.90, 6.90, 0.12, 0.12, 5.40)
        # Patinated bronze pyramidal roof & spire finial
        add_pyramid_cap(bm_bronze, tc, -8.90, 13.02, 16.70, 2.55)
        add_cyl(bm_bronze, tc, -8.90, 16.55, 18.45, 0.22, 0.025, 8)

    # Rear Sandstone End Wall & Balustrade (Y = 10.6 .. 12.1)
    add_box_bounds(bm_sandstone, -13.20, 13.20, 10.55, 12.10, 2.20, 12.80)
    add_box_bounds(bm_sandstone, -13.20, 13.20, 10.70, 12.00, 12.75, 13.85)

    # 3. Two-Story California Redwood Viewing Galleries Along Both Flanks (Z = 2.43 .. 7.45 m)
    for sx in (-1.0, 1.0):
        gx0, gx1 = min(sx * 7.20, sx * 12.20), max(sx * 7.20, sx * 12.20)
        x_rail = sx * 12.05
        # Ground & upper gallery deck floors
        add_box_bounds(bm_redwood, gx0, gx1, -6.30, 10.65, 2.43, 2.75)
        add_box_bounds(bm_redwood, gx0, gx1, -6.30, 10.65, 5.10, 5.42)
        # Continuous outer gallery balustrades (lower + upper)
        for z_r in (3.65, 6.35):
            add_box_bounds(bm_redwood, x_rail - 0.12, x_rail + 0.12, -6.25, 10.60, z_r - 0.08, z_r + 0.08)
            add_box_bounds(bm_redwood, x_rail - 0.10, x_rail + 0.10, -6.25, 10.60, z_r - 0.55, z_r - 0.42)
        # Vertical redwood posts & intermediate rail balusters
        for py in [-5.8 + k * 2.72 for k in range(7)]:
            add_box(bm_redwood, x_rail, py, 5.05, 0.24, 0.24, 5.30)
            add_box(bm_redwood, sx * 7.45, py, 5.05, 0.24, 0.24, 5.30)
            if py < 10.0:
                add_box(bm_redwood, x_rail, py + 1.36, 3.20, 0.14, 0.14, 1.05)
                add_box(bm_redwood, x_rail, py + 1.36, 5.90, 0.14, 0.14, 1.05)

    # 4. Pitched Glazed Side-Aisle Roofs & Victorian Wrought-Iron Nave Conservatory (Z = 7.2 .. 22.41 m)
    # Side-aisle pitched roofs spanning X = +-12.35 -> +-6.85, Z = 7.35 -> 13.05
    aisle_dx = 5.55
    aisle_dz = 5.65
    aisle_ang = math.atan2(aisle_dz, aisle_dx)
    aisle_len = math.hypot(aisle_dx, aisle_dz) + 0.20
    for sx in (-1.0, 1.0):
        add_box(bm_glass, sx * 9.60, 2.15, 10.20, aisle_len, 16.90, 0.12, rot_y=sx * aisle_ang)
        for ry in [-6.0 + k * 2.72 for k in range(7)]:
            add_box(bm_iron, sx * 9.60, ry, 10.22, aisle_len + 0.10, 0.18, 0.24, rot_y=sx * aisle_ang)
            add_box(bm_bronze, sx * 12.25, ry, 7.55, 0.18, 0.18, 0.45)
        for px_f in (0.33, 0.67):
            px = sx * (12.35 - px_f * aisle_dx)
            pz = 7.35 + px_f * aisle_dz
            add_box(bm_iron, px, 2.15, pz, 0.14, 17.00, 0.14, rot_y=sx * aisle_ang)

    # Grand Barrel-Vault Conservatory Nave (X in [-6.85..6.85], Y in [-6.35..11.45], Z_spring=13.0, R=6.85 -> crown Z=19.85, ridge Z=22.41)
    r_nave = 6.85
    z_sp = 13.00
    segs_n = 14
    for i in range(segs_n):
        am = math.pi * (i + 0.5) / segs_n
        seg_l = r_nave * (math.pi / segs_n) * 1.12
        cx = -r_nave * math.cos(am)
        cz = z_sp + r_nave * math.sin(am)
        add_box(bm_glass, cx, 2.55, cz, seg_l, 17.70, 0.12, rot_y=-(am - math.pi * 0.5))
        if i in (2, 4, 6, 8, 10, 12):
            a0 = math.pi * i / segs_n
            add_box(bm_iron, -r_nave * math.cos(a0), 2.55, z_sp + r_nave * math.sin(a0), 0.16, 17.90, 0.18, rot_y=-(a0 - math.pi * 0.5))
    # 7 Arched Iron Nave Ribs + Side Nave Springing Columns
    for ry in [-6.1 + k * 2.90 for k in range(7)]:
        for i in range(segs_n):
            am = math.pi * (i + 0.5) / segs_n
            seg_l = (r_nave + 0.08) * (math.pi / segs_n) * 1.14
            add_box(bm_iron, -(r_nave + 0.06) * math.cos(am), ry, z_sp + (r_nave + 0.06) * math.sin(am), seg_l, 0.24, 0.30, rot_y=-(am - math.pi * 0.5))
        for sx in (-1.0, 1.0):
            add_box(bm_iron, sx * 6.85, ry, 7.60, 0.26, 0.26, 10.90)

    # Radial Sunburst End-Fanlights (Y = -6.15 and Y = 11.35)
    for yg in (-6.15, 11.35):
        pts = [(math.cos(math.pi * i / segs_n), math.sin(math.pi * i / segs_n)) for i in range(segs_n + 1)]
        f_v = [bm_glass.verts.new((-r_nave * ca, yg - 0.06, z_sp + r_nave * sa)) for ca, sa in pts]
        b_v = [bm_glass.verts.new((-r_nave * ca, yg + 0.06, z_sp + r_nave * sa)) for ca, sa in pts]
        cf = bm_glass.verts.new((0.0, yg - 0.06, z_sp))
        cb = bm_glass.verts.new((0.0, yg + 0.06, z_sp))
        for i in range(segs_n):
            bm_glass.faces.new((cf, f_v[i], f_v[i + 1]))
            bm_glass.faces.new((cb, b_v[i + 1], b_v[i]))
            bm_glass.faces.new((f_v[i], b_v[i], b_v[i + 1], f_v[i + 1]))
        bm_glass.faces.new((f_v[-1], b_v[-1], cb, cf))
        bm_glass.faces.new((b_v[0], f_v[0], cf, cb))
        for si in range(1, 10):
            ang = math.pi * si / 10.0
            add_beam(bm_iron, (0.0, yg, z_sp), (-r_nave * math.cos(ang), yg, z_sp + r_nave * math.sin(ang)), 0.14, 0.14)
        for i in range(segs_n):
            a0 = math.pi * i / segs_n
            a1 = math.pi * (i + 1) / segs_n
            add_beam(
                bm_iron,
                (-r_nave * 0.56 * math.cos(a0), yg, z_sp + r_nave * 0.56 * math.sin(a0)),
                (-r_nave * 0.56 * math.cos(a1), yg, z_sp + r_nave * 0.56 * math.sin(a1)),
                0.14,
                0.14,
            )

    # Ridge Lantern Monitor & 5 Bronze Ridge Crest Finials (Z up to 22.41 m)
    add_box_bounds(bm_iron, -0.75, 0.75, -6.25, 11.45, 19.70, 20.54)
    add_box_bounds(bm_bronze, -0.88, 0.88, -6.30, 11.50, 20.42, 20.82)
    for fy in [-5.6 + k * 4.15 for k in range(5)]:
        add_box(bm_bronze, 0.0, fy, 20.92, 0.34, 0.34, 0.30)
        add_cyl(bm_bronze, 0.0, fy, 21.02, 22.41, 0.15, 0.02, 8)

    finalize_bm("Aged_Bronze_Lanterns_Trim", bm_bronze, mat_bronze, 0.30)
    finalize_bm("Classical_Sandstone_Pavilion", bm_sandstone, mat_sandstone, 0.25)
    finalize_bm("Coastal_Basalt_Seawall", bm_basalt, mat_basalt, 0.25)
    finalize_bm("Conservatory_Plate_Glazing", bm_glass, mat_glass, 0.25)
    finalize_bm("Redwood_Viewing_Galleries", bm_redwood, mat_redwood, 0.30)
    finalize_bm("Terraced_Saltwater_Pools", bm_water, mat_water, 0.25)
    finalize_bm("Victorian_Iron_Trusses", bm_iron, mat_iron, 0.25)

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
