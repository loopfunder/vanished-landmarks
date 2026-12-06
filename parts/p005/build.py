"""Procedural Blender generator for p005: Old London Bridge Gatehouse Span (c. 1600).

Run headless in Blender 5.3+:
  blender --background --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 \
    --python parts/p005/build.py -- --out parts/p005/part.gltf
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


def make_masonry_maps(prefix: str, base_rgb, mortar_rgb, rows: int, cols: int, rough_base: float, seed: int, size: int = 160):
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
            mortar = 1.0 if (rf < 0.06 or rf > 0.94 or cf < 0.035 or cf > 0.965) else 0.0
            n1 = fbm(u, v, 8, seed + ri * 7 + ci * 13, 3)
            grain = (n1 - 0.5) * 0.14 + (hash2(ci, ri, seed + 5) - 0.5) * 0.09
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
                ht = 0.72 + (n1 - 0.5) * 0.22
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
            alb[idx] = max(0.02, min(0.98, base_rgb[0] * (1.0 - mix) + tint_rgb[0] * mix + (streak - 0.5) * 0.05))
            alb[idx + 1] = max(0.02, min(0.98, base_rgb[1] * (1.0 - mix) + tint_rgb[1] * mix + (streak - 0.5) * 0.05))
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


def add_cyl(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, z1: float, r0: float, r1: float | None = None, segs: int = 8):
    if r1 is None:
        r1 = r0
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=z1 - z0)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((cx, cy, (z0 + z1) * 0.5)), verts=ret["verts"])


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
    mat = Matrix.Translation(mid) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((length + 0.04, w, h, 1.0))
    bmesh.ops.transform(bm, matrix=mat, verts=ret["verts"])


def add_starling_pier(bm_stone: bmesh.types.BMesh, bm_oak: bmesh.types.BMesh, cx: float):
    """Build a pointed cutwater stone starling pier along Y with oak timber fender piles."""
    # Core pier shaft + pointed triangular prows at Y = +-6.8..9.6
    pts = [
        (cx - 1.35, -6.20),
        (cx + 1.35, -6.20),
        (cx + 1.35, 6.20),
        (cx - 1.35, 6.20),
        (cx, -8.85),
        (cx, 8.85),
    ]
    # Build hexagonal prism from Z=0.0 to Z=5.65
    hex_xy = [
        (cx - 1.35, -6.20),
        (cx, -8.85),
        (cx + 1.35, -6.20),
        (cx + 1.35, 6.20),
        (cx, 8.85),
        (cx - 1.35, 6.20),
    ]
    bot_v = [bm_stone.verts.new((x, y, 0.0)) for x, y in hex_xy]
    top_v = [bm_stone.verts.new((x, y, 5.65)) for x, y in hex_xy]
    bm_stone.faces.new(list(reversed(bot_v)))
    bm_stone.faces.new(top_v)
    for i in range(6):
        ni = (i + 1) % 6
        bm_stone.faces.new((bot_v[i], bot_v[ni], top_v[ni], top_v[i]))
    # Sloped cutwater stone caps at both prows (Z = 5.55 .. 7.15)
    for sy in (-1.0, 1.0):
        v0 = bm_stone.verts.new((cx - 1.40, sy * 6.00, 5.55))
        v1 = bm_stone.verts.new((cx + 1.40, sy * 6.00, 5.55))
        v2 = bm_stone.verts.new((cx, sy * 8.95, 5.55))
        vt = bm_stone.verts.new((cx, sy * 6.00, 7.15))
        if sy < 0:
            bm_stone.faces.new((v0, v1, v2))
            bm_stone.faces.new((v0, v2, vt))
            bm_stone.faces.new((v2, v1, vt))
            bm_stone.faces.new((v1, v0, vt))
        else:
            bm_stone.faces.new((v1, v0, v2))
            bm_stone.faces.new((v2, v0, vt))
            bm_stone.faces.new((v1, v2, vt))
            bm_stone.faces.new((v0, v1, vt))
    # Oak timber fender piles & horizontal waling beams around the starling water-line
    fender_xy = [
        (cx - 1.68, -6.30), (cx - 0.90, -8.10), (cx, -9.35), (cx + 0.90, -8.10), (cx + 1.68, -6.30),
        (cx + 1.68, 6.30), (cx + 0.90, 8.10), (cx, 9.35), (cx - 0.90, 8.10), (cx - 1.68, 6.30),
    ]
    for fx, fy in fender_xy:
        add_cyl(bm_oak, fx, fy, 0.0, 3.35, 0.16, 0.15, 6)
    for i in range(4):
        add_beam(bm_oak, (*fender_xy[i], 2.15), (*fender_xy[i + 1], 2.15), 0.14, 0.18)
        add_beam(bm_oak, (*fender_xy[i], 2.95), (*fender_xy[i + 1], 2.95), 0.14, 0.18)
    for i in range(5, 9):
        add_beam(bm_oak, (*fender_xy[i], 2.15), (*fender_xy[i + 1], 2.15), 0.14, 0.18)
        add_beam(bm_oak, (*fender_xy[i], 2.95), (*fender_xy[i + 1], 2.95), 0.14, 0.18)
    # Connect fenders straight into stone pier for 0 floating islands
    for sy in (-1.0, 1.0):
        add_box(bm_oak, cx, sy * 6.30, 2.55, 3.40, 0.22, 0.22)
        add_box(bm_oak, cx, sy * 8.10, 2.55, 1.90, 0.22, 0.22)


def add_tudor_house(
    bm_daub: bmesh.types.BMesh,
    bm_oak: bmesh.types.BMesh,
    bm_tile: bmesh.types.BMesh,
    bm_glass: bmesh.types.BMesh,
    bm_iron: bmesh.types.BMesh,
    cx: float,
    y_road: float,
    side_sign: float,
    width_x: float = 4.25,
    depth_y: float = 4.50,
):
    """Build a 3-story overhanging half-timbered Tudor jetty house flanking the bridge roadway."""
    hw = width_x * 0.5
    # Story 1 (Z = 7.57..10.50), Story 2 cantilevered outward over river & roadway (+0.32m), Story 3 (+0.32m)
    stories = [
        (7.57, 10.45, 0.00),
        (10.35, 13.40, 0.30),
        (13.30, 16.45, 0.60),
    ]
    for si, (z0, z1, cant) in enumerate(stories):
        y_in = y_road - side_sign * (cant * 0.35)
        y_out = y_road + side_sign * (depth_y + cant)
        y0, y1 = min(y_in, y_out), max(y_in, y_out)
        yc = (y0 + y1) * 0.5
        sy = y1 - y0
        x0, x1 = cx - hw - cant * 0.25, cx + hw + cant * 0.25
        sx = x1 - x0
        # Daub body
        add_box_bounds(bm_daub, x0, x1, y0, y1, z0, z1)
        # Oak corner posts, horizontal sill & plate beams, vertical studs, and diagonal braces
        for px in (x0, x1):
            for py in (y0, y1):
                add_box(bm_oak, px, py, (z0 + z1) * 0.5, 0.22, 0.22, z1 - z0 + 0.08)
        for z_beam in (z0 + 0.10, z1 - 0.10):
            for py in (y0, y1):
                add_box(bm_oak, cx, py, z_beam, sx + 0.18, 0.22, 0.22)
            for px in (x0, x1):
                add_box(bm_oak, px, yc, z_beam, 0.22, sy + 0.18, 0.22)
        # Outer river face studs & projecting leaded casement window bay
        y_face = y_out + side_sign * 0.04
        for sx_stud in (-0.34, 0.34):
            add_box(bm_oak, cx + sx_stud * sx, y_face, (z0 + z1) * 0.5, 0.16, 0.16, z1 - z0)
        # Diagonal oak braces on outer corner bays
        add_beam(bm_oak, (x0 + 0.1, y_face, z0 + 0.15), (cx - sx * 0.34, y_face, z1 - 0.15), 0.14, 0.14)
        add_beam(bm_oak, (x1 - 0.1, y_face, z0 + 0.15), (cx + sx * 0.34, y_face, z1 - 0.15), 0.14, 0.14)
        # Projecting leaded casement window on outer river facade (overlaps wall by 0.09 m)
        add_box(bm_oak, cx, y_out + side_sign * 0.12, (z0 + z1) * 0.5, sx * 0.58, 0.42, 1.55)
        add_box(bm_glass, cx, y_out + side_sign * 0.18, (z0 + z1) * 0.5, sx * 0.48, 0.34, 1.32)
        add_box(bm_oak, cx, y_out + side_sign * 0.34, (z0 + z1) * 0.5, 0.10, 0.12, 1.34)
        # Cantilevered oak jetty corbel brackets under overhangs
        if si > 0:
            for bx in (x0 + 0.35, cx, x1 - 0.35):
                add_beam(bm_oak, (bx, y_out - side_sign * 0.35, z0 - 0.45), (bx, y_out - side_sign * 0.05, z0 + 0.05), 0.16, 0.16)

    # Steep Gable End Wall (Daub + Oak framing) & Clay-Tile Pitched Roof (Z = 16.35 .. 22.30 m)
    y_in_top = y_road - side_sign * 0.21
    y_out_top = y_road + side_sign * (depth_y + 0.60)
    y0_t, y1_t = min(y_in_top, y_out_top), max(y_in_top, y_out_top)
    x0_t, x1_t = cx - hw - 0.12, cx + hw + 0.12
    hx_t = (x1_t - x0_t) * 0.5
    z_eave = 16.40
    z_ridge = 22.10
    # Triangular gable prism
    v0 = bm_daub.verts.new((x0_t, y0_t, z_eave))
    v1 = bm_daub.verts.new((x1_t, y0_t, z_eave))
    v2 = bm_daub.verts.new((cx, y0_t, z_ridge))
    v3 = bm_daub.verts.new((x0_t, y1_t, z_eave))
    v4 = bm_daub.verts.new((x1_t, y1_t, z_eave))
    v5 = bm_daub.verts.new((cx, y1_t, z_ridge))
    bm_daub.faces.new((v0, v1, v2))
    bm_daub.faces.new((v4, v3, v5))
    bm_daub.faces.new((v0, v3, v4, v1))
    bm_daub.faces.new((v1, v4, v5, v2))
    bm_daub.faces.new((v2, v5, v3, v0))
    # Oak gable bargeboards + king post + window
    for py in (y0_t - side_sign * 0.03, y1_t + side_sign * 0.03):
        add_beam(bm_oak, (x0_t - 0.10, py, z_eave - 0.10), (cx, py, z_ridge + 0.08), 0.22, 0.20)
        add_beam(bm_oak, (x1_t + 0.10, py, z_eave - 0.10), (cx, py, z_ridge + 0.08), 0.22, 0.20)
        add_box(bm_oak, cx, py, (z_eave + z_ridge) * 0.5, 0.18, 0.22, z_ridge - z_eave)
    add_box(bm_glass, cx, y_out_top + side_sign * 0.05, 18.20, 1.10, 0.16, 1.30)

    # Steep Clay-Tile Pitched Roof Slopes
    roof_dx = hx_t + 0.14
    roof_dz = z_ridge - z_eave + 0.16
    r_ang = math.atan2(roof_dz, roof_dx)
    r_len = math.hypot(roof_dx, roof_dz) + 0.18
    yc_t = (y0_t + y1_t) * 0.5
    sy_t = (y1_t - y0_t) + 0.45
    for sx_r in (-1.0, 1.0):
        add_box(bm_tile, cx + sx_r * roof_dx * 0.5, yc_t, (z_eave + z_ridge) * 0.5 + 0.12, r_len, sy_t, 0.22, rot_y=sx_r * r_ang)
    add_box(bm_tile, cx, yc_t, z_ridge + 0.14, 0.36, sy_t + 0.04, 0.32)
    # Iron ridge finial spike on outer gable apex
    add_cyl(bm_iron, cx, y_out_top, z_ridge + 0.10, z_ridge + 1.35, 0.06, 0.015, 6)
    # Tall Tudor Brick/Clay-Tile Chimney Stack & Pots
    chim_y = y_road + side_sign * (depth_y * 0.42)
    add_box_bounds(bm_tile, cx + 0.70, cx + 1.65, chim_y - 0.48, chim_y + 0.48, 17.50, 22.80)
    add_box_bounds(bm_tile, cx + 0.60, cx + 1.75, chim_y - 0.56, chim_y + 0.56, 22.55, 22.90)
    for py_off in (-0.22, 0.22):
        add_cyl(bm_tile, cx + 1.18, chim_y + py_off, 22.80, 23.45, 0.15, 0.13, 6)


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    mat_water = build_pbr_mat(
        "ThamesRiverWater",
        make_surface_maps("thames", (0.10, 0.20, 0.25), (0.06, 0.14, 0.19), 0.05, 0.09, 141, 128),
        clearcoat=0.90,
        coat_rough=0.05,
    )
    mat_stone = build_pbr_mat(
        "KentishRagstone",
        make_masonry_maps("ragstone", (0.64, 0.60, 0.52), (0.44, 0.41, 0.36), 10, 5, 0.72, 242, 192),
    )
    mat_daub = build_pbr_mat(
        "AgedLimeDaub",
        make_surface_maps("daub", (0.80, 0.74, 0.60), (0.68, 0.62, 0.48), 0.0, 0.78, 343, 128),
    )
    mat_oak = build_pbr_mat(
        "WeatheredEnglishOak",
        make_surface_maps("oak", (0.24, 0.17, 0.11), (0.16, 0.11, 0.07), 0.0, 0.68, 444, 128),
    )
    mat_tile = build_pbr_mat(
        "MedievalClayTile",
        make_masonry_maps("claytile", (0.66, 0.34, 0.22), (0.48, 0.24, 0.15), 14, 8, 0.60, 545, 160),
    )
    mat_slate = build_pbr_mat(
        "LeadedGlassSlate",
        make_masonry_maps("slate", (0.25, 0.31, 0.37), (0.16, 0.20, 0.25), 10, 6, 0.18, 646, 160),
        clearcoat=0.78,
        coat_rough=0.07,
    )
    mat_iron = build_pbr_mat(
        "ForgedWroughtIron",
        make_surface_maps("iron", (0.12, 0.13, 0.14), (0.18, 0.19, 0.20), 0.85, 0.42, 747, 128),
    )

    bm_water = bmesh.new()
    bm_stone = bmesh.new()
    bm_oak = bmesh.new()
    bm_daub = bmesh.new()
    bm_tile = bmesh.new()
    bm_slate = bmesh.new()
    bm_iron = bmesh.new()

    # 1. Thames River Water Basin & Ragstone River Embankment Tray (Z = 0.0 .. 1.70 m)
    add_box_bounds(bm_stone, -13.99, 13.99, -11.70, 11.70, 0.00, 0.90)
    add_box_bounds(bm_water, -13.10, 13.10, -11.40, 11.40, 0.85, 1.25)
    # Perimeter river tray curb walls (inset slightly to avoid coplanar outer faces)
    for sy in (-1.0, 1.0):
        add_box_bounds(bm_stone, -13.95, 13.95, sy * 11.15 - 0.52, sy * 11.15 + 0.52, 0.85, 1.75)
    for sx in (-1.0, 1.0):
        add_box_bounds(bm_stone, sx * 13.44 - 0.52, sx * 13.44 + 0.52, -10.65, 10.65, 0.85, 1.75)

    # 2. Four Cutwater Starling Piers, 3 Pointed Gothic Bridge Arches & Roadway Deck (Z = 0.0 .. 7.80 m)
    pier_xs = (-9.45, -3.15, 3.15, 9.45)
    for px in pier_xs:
        add_starling_pier(bm_stone, bm_oak, px)

    # End abutments + crenellated roadway approach parapets at X = +-12.10..13.90
    for sx in (-1.0, 1.0):
        ax0, ax1 = min(sx * 12.10, sx * 13.90), max(sx * 12.10, sx * 13.90)
        add_box_bounds(bm_stone, ax0, ax1, -6.20, 6.20, 0.85, 7.55)
        for sy in (-1.0, 1.0):
            add_box_bounds(bm_stone, ax0 + 0.04, ax1 - 0.04, sy * 5.45 - 0.45, sy * 5.45 + 0.45, 7.50, 9.20)
            add_box(bm_stone, sx * 13.00, sy * 5.45, 9.55, 0.72, 0.86, 0.75)

    # 3 Pointed Gothic Arches spanning between the 4 starling piers + continuous roadway deck
    arch_centers = (-6.30, 0.00, 6.30)
    for ac in arch_centers:
        # Left & right pointed voussoir slopes meeting at Z = 6.75
        for side in (-1.0, 1.0):
            add_beam(bm_stone, (ac + side * 2.30, 0.0, 3.30), (ac, 0.0, 6.65), 11.40, 0.85)
    add_box_bounds(bm_stone, -13.86, 13.86, -5.80, 5.80, 6.50, 7.68)

    # 3. Central Fortified Stone Gatehouse, Corner Turrets, Slate Spires & Portcullis (Z = 7.50 .. 28.05 m)
    # Main gatehouse walls flanking the central roadway passage (Y in [-2.1..2.1])
    for sy in (-1.0, 1.0):
        add_box_bounds(bm_stone, -3.16, 3.16, sy * 3.45 - 1.12, sy * 3.45 + 1.12, 7.55, 12.50)
    # Upper gatehouse chamber bridging over the roadway passage (Z = 12.40 .. 18.20 m)
    add_box_bounds(bm_stone, -3.16, 3.16, -4.57, 4.57, 12.40, 18.20)
    # Machicolated corbel overhang & crenellated battlements (Z = 17.80 .. 19.35 m)
    add_box_bounds(bm_stone, -3.45, 3.45, -4.85, 4.85, 17.80, 18.55)
    for sy in (-1.0, 1.0):
        for mx in (-2.0, -0.68, 0.68, 2.0):
            add_box(bm_stone, mx, sy * 4.60, 18.92, 0.72, 0.50, 0.82)
    for sx in (-1.0, 1.0):
        for my in (-2.2, 0.0, 2.2):
            add_box(bm_stone, sx * 3.20, my, 18.92, 0.50, 0.82, 0.82)

    # Lancet windows & raised wrought-iron portcullis on front/back gatehouse facades
    for sy in (-1.0, 1.0):
        for wx in (-1.35, 0.0, 1.35):
            add_box(bm_slate, wx, sy * 4.62, 15.20, 0.56, 0.14, 1.65)
        # Raised iron portcullis grille in archway
        yp = sy * 4.45
        for px in (-1.40, -0.70, 0.0, 0.70, 1.40):
            add_box(bm_iron, px, yp, 11.40, 0.11, 0.12, 2.30)
        for pz in (10.50, 11.20, 11.90):
            add_box(bm_iron, 0.0, yp, pz, 3.20, 0.12, 0.11)
        # Hanging forged-iron gatehouse lanterns
        for lx in (-2.35, 2.35):
            add_box(bm_iron, lx, sy * 4.95, 10.60, 0.10, 0.65, 0.10)
            add_box(bm_iron, lx, sy * 5.20, 10.20, 0.28, 0.28, 0.55)

    # 4 Octagonal Corner Turrets & Conical Welsh-Slate Spires (Z = 7.50 .. 27.35 m)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            tx, ty = sx * 3.05, sy * 4.35
            add_cyl(bm_stone, tx, ty, 7.50, 21.75, 1.02, 0.98, 8)
            add_cyl(bm_stone, tx, ty, 21.50, 21.95, 1.12, 1.12, 8)
            add_cyl(bm_slate, tx, ty, 21.85, 26.65, 1.08, 0.04, 8)
            add_cyl(bm_iron, tx, ty, 26.55, 27.45, 0.06, 0.015, 6)

    # Central Watchtower Core, Pyramidal Slate Roof, Louvered Oak Cupola & Weathervane (Z = 18.20 .. 28.05 m)
    add_box_bounds(bm_stone, -2.55, 2.55, -3.25, 3.25, 18.20, 22.36)
    # Pyramidal slate roof (Z = 22.25 .. 24.85)
    v0 = bm_slate.verts.new((-2.72, -3.42, 22.25))
    v1 = bm_slate.verts.new((2.72, -3.42, 22.25))
    v2 = bm_slate.verts.new((2.72, 3.42, 22.25))
    v3 = bm_slate.verts.new((-2.72, 3.42, 22.25))
    vt = bm_slate.verts.new((0.0, 0.0, 25.00))
    bm_slate.faces.new((v3, v2, v1, v0))
    bm_slate.faces.new((v0, v1, vt))
    bm_slate.faces.new((v1, v2, vt))
    bm_slate.faces.new((v2, v3, vt))
    bm_slate.faces.new((v3, v0, vt))
    # Louvered oak cupola & slate cap + wrought-iron weathervane flag (Z up to 28.05 m)
    add_cyl(bm_oak, 0.0, 0.0, 24.45, 25.75, 0.78, 0.75, 8)
    add_cyl(bm_slate, 0.0, 0.0, 25.65, 26.75, 0.88, 0.04, 8)
    add_cyl(bm_iron, 0.0, 0.0, 26.65, 28.05, 0.05, 0.02, 6)
    add_box(bm_iron, 0.28, 0.0, 27.78, 0.56, 0.05, 0.28)

    # 4. Four Overhanging 3-Story Tudor Half-Timbered Jetty Houses Flanking Both Sides of the Bridge
    for hx in (-10.35, -5.85, 5.85, 10.35):
        add_tudor_house(bm_daub, bm_oak, bm_tile, bm_slate, bm_iron, hx, -1.95, -1.0, width_x=4.00)
        add_tudor_house(bm_daub, bm_oak, bm_tile, bm_slate, bm_iron, hx, 1.95, 1.0, width_x=4.00)

    finalize_bm("Leaded_Casements_Slate_Spires", bm_slate, mat_slate, 0.30)
    finalize_bm("Oak_Timber_Framing_Braces", bm_oak, mat_oak, 0.30)
    finalize_bm("Stone_Starlings_Arches_Gatehouse", bm_stone, mat_stone, 0.25)
    finalize_bm("Thames_River_Base", bm_water, mat_water, 0.25)
    finalize_bm("Tudor_ClayTile_Roofs_Chimneys", bm_tile, mat_tile, 0.30)
    finalize_bm("Tudor_HalfTimber_Houses", bm_daub, mat_daub, 0.25)
    finalize_bm("WroughtIron_Portcullis_Lanterns", bm_iron, mat_iron, 0.35)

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
