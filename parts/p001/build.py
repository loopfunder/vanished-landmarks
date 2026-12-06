"""Procedural Blender generator for p001: Original Penn Station Main Waiting Room (1910).

Run headless in Blender 5.3+:
  blender --background --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 \
    --python parts/p001/build.py -- --out parts/p001/part.gltf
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


def make_stone_maps(prefix: str, base_rgb, mortar_rgb, rows: int, cols: int, rough_base: float, seed: int, size: int = 256):
    alb = [0.0] * (size * size * 4)
    mr = [0.0] * (size * size * 4)
    nrm = [0.0] * (size * size * 4)
    heights = [0.0] * (size * size)
    for y in range(size):
        v = y / size
        row_idx = int(v * rows)
        row_f = (v * rows) - row_idx
        u_shift = 0.5 / cols if (row_idx % 2 == 1) else 0.0
        for x in range(size):
            u = (x / size + u_shift) % 1.0
            col_idx = int(u * cols)
            col_f = (u * cols) - col_idx
            mortar = 1.0 if (row_f < 0.055 or row_f > 0.945 or col_f < 0.032 or col_f > 0.968) else 0.0
            n1 = fbm(u, v, 8, seed + row_idx * 7 + col_idx * 13, 3)
            block_tint = (hash2(col_idx, row_idx, seed + 5) - 0.5) * 0.08
            grain = (n1 - 0.5) * 0.12 + block_tint
            idx = (y * size + x) * 4
            if mortar > 0.5:
                r, g, b = mortar_rgb
                rg = min(0.95, rough_base + 0.14)
                ht = 0.25 + n1 * 0.1
            else:
                r = max(0.02, min(0.98, base_rgb[0] + grain))
                g = max(0.02, min(0.98, base_rgb[1] + grain * 0.92))
                b = max(0.02, min(0.98, base_rgb[2] + grain * 0.85))
                rg = max(0.12, min(0.95, rough_base + (n1 - 0.5) * 0.14))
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
            dx = (heights[y * size + xp] - heights[y * size + xm]) * 2.2
            dy = (heights[yp * size + x] - heights[ym * size + x]) * 2.2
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


def make_metal_maps(prefix: str, base_rgb, patina_rgb, metallic: float, rough_base: float, seed: int, size: int = 192):
    alb = [0.0] * (size * size * 4)
    mr = [0.0] * (size * size * 4)
    nrm = [0.0] * (size * size * 4)
    heights = [0.0] * (size * size)
    for y in range(size):
        v = y / size
        for x in range(size):
            u = x / size
            n1 = fbm(u, v, 6, seed, 3)
            streak = value_noise(u * 3.0 % 1.0, v * 0.5 % 1.0, 12, seed + 99)
            pat = max(0.0, min(1.0, (n1 - 0.52) * 2.4))
            idx = (y * size + x) * 4
            alb[idx] = base_rgb[0] * (1.0 - pat) + patina_rgb[0] * pat + (streak - 0.5) * 0.05
            alb[idx + 1] = base_rgb[1] * (1.0 - pat) + patina_rgb[1] * pat + (streak - 0.5) * 0.05
            alb[idx + 2] = base_rgb[2] * (1.0 - pat) + patina_rgb[2] * pat + (streak - 0.5) * 0.04
            alb[idx + 3] = 1.0
            rg = max(0.08, min(0.92, rough_base + pat * 0.22 + (streak - 0.5) * 0.08))
            met = max(0.0, min(1.0, metallic * (1.0 - pat * 0.35)))
            mr[idx] = 0.0
            mr[idx + 1] = rg
            mr[idx + 2] = met
            mr[idx + 3] = 1.0
            heights[y * size + x] = n1 * 0.6 + streak * 0.4
    for y in range(size):
        ym = (y - 1) % size
        yp = (y + 1) % size
        for x in range(size):
            xm = (x - 1) % size
            xp = (x + 1) % size
            dx = (heights[y * size + xp] - heights[y * size + xm]) * 1.4
            dy = (heights[yp * size + x] - heights[ym * size + x]) * 1.4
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


def build_pbr_mat(name: str, imgs, clearcoat: float = 0.0, coat_rough: float = 0.08):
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
    nmap.inputs["Strength"].default_value = 0.55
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


def add_box(bm: bmesh.types.BMesh, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, bevel: float = 0.0, rot_z: float = 0.0):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    mat_s = Matrix.Diagonal((sx, sy, sz, 1.0))
    mat_r = Matrix.Rotation(rot_z, 4, "Z") if abs(rot_z) > 1e-6 else Matrix.Identity(4)
    mat_t = Matrix.Translation((cx, cy, cz))
    bmesh.ops.transform(bm, matrix=mat_t @ mat_r @ mat_s, verts=verts)
    if bevel > 0.0:
        edges = list({e for v in verts for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)


def add_box_bounds(bm: bmesh.types.BMesh, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, bevel: float = 0.0):
    add_box(bm, (x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5, x1 - x0, y1 - y0, z1 - z0, bevel=bevel)


def add_cyl(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, z1: float, r0: float, r1: float | None = None, segs: int = 16, rot_x: float = 0.0, rot_y: float = 0.0):
    if r1 is None:
        r1 = r0
    h = z1 - z0
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=h)
    verts = ret["verts"]
    mat = Matrix.Translation((cx, cy, (z0 + z1) * 0.5))
    if abs(rot_y) > 1e-6:
        mat = mat @ Matrix.Rotation(rot_y, 4, "Y")
    if abs(rot_x) > 1e-6:
        mat = mat @ Matrix.Rotation(rot_x, 4, "X")
    bmesh.ops.transform(bm, matrix=mat, verts=verts)


def add_fluted_corinthian_column(bm: bmesh.types.BMesh, cx: float, cy: float, z_bot: float, z_top: float, r_base: float = 0.56):
    # Plinth & Attic base
    add_box(bm, cx, cy, z_bot + 0.16, r_base * 2.55, r_base * 2.55, 0.32)
    add_cyl(bm, cx, cy, z_bot + 0.30, z_bot + 0.55, r_base * 1.24, r_base * 1.12, 12)
    add_cyl(bm, cx, cy, z_bot + 0.53, z_bot + 0.88, r_base * 1.12, r_base * 0.98, 12)

    # Fluted shaft built procedurally as an alternating ridge/flute ring cylinder
    z0 = z_bot + 0.86
    z1 = z_top - 1.28
    flutes = 12
    n_ring = flutes * 2
    rings = 2
    ring_verts = []
    for ri in range(rings + 1):
        t = ri / rings
        z = z0 + (z1 - z0) * t
        entasis = 1.0 - 0.14 * (t ** 1.25)
        r_outer = r_base * entasis
        r_inner = r_outer * 0.92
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

    # Astragal + Corinthian acanthus bell + corner volutes + abacus
    add_cyl(bm, cx, cy, z1 - 0.04, z1 + 0.14, r_base * 0.96, r_base * 0.98, 12)
    add_cyl(bm, cx, cy, z1 + 0.12, z_top - 0.24, r_base * 0.88, r_base * 1.22, 12)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_box(bm, cx + sx * r_base * 0.98, cy + sy * r_base * 0.98, z_top - 0.36, 0.26, 0.26, 0.34)
    add_box(bm, cx, cy, z_top - 0.14, r_base * 2.65, r_base * 2.65, 0.28)


def add_arch_opening_wall(bm: bmesh.types.BMesh, axis: str, pos: float, thick: float, span_min: float, span_max: float, z_bot: float, z_spring: float, z_top: float, arch_r: float, segs: int = 12):
    """Build a wall panel along X or Y with a semicircular arched portal opening."""
    mid = (span_min + span_max) * 0.5
    p_l = mid - arch_r
    p_r = mid + arch_r
    # Left & right piers
    if axis == "Y":
        if p_l > span_min:
            add_box_bounds(bm, span_min, p_l, pos - thick * 0.5, pos + thick * 0.5, z_bot, z_top)
        if span_max > p_r:
            add_box_bounds(bm, p_r, span_max, pos - thick * 0.5, pos + thick * 0.5, z_bot, z_top)
        # Spandrel header above arch top
        z_arch_top = z_spring + arch_r
        if z_top > z_arch_top:
            add_box_bounds(bm, p_l - 0.02, p_r + 0.02, pos - thick * 0.5, pos + thick * 0.5, z_arch_top, z_top)
        # Spandrel arch blocks filling between semicircle and z_arch_top
        for i in range(segs):
            a0 = math.pi * i / segs
            a1 = math.pi * (i + 1) / segs
            x0 = mid - arch_r * math.cos(a0)
            x1 = mid - arch_r * math.cos(a1)
            za0 = z_spring + arch_r * math.sin(a0)
            za1 = z_spring + arch_r * math.sin(a1)
            y0, y1 = pos - thick * 0.5, pos + thick * 0.5
            zt = z_arch_top + 0.02
            v0 = bm.verts.new((x0, y0, za0))
            v1 = bm.verts.new((x1, y0, za1))
            v2 = bm.verts.new((x1, y0, zt))
            v3 = bm.verts.new((x0, y0, zt))
            v4 = bm.verts.new((x0, y1, za0))
            v5 = bm.verts.new((x1, y1, za1))
            v6 = bm.verts.new((x1, y1, zt))
            v7 = bm.verts.new((x0, y1, zt))
            bm.faces.new((v0, v1, v2, v3))
            bm.faces.new((v5, v4, v7, v6))
            bm.faces.new((v3, v2, v6, v7))
            bm.faces.new((v4, v5, v1, v0))
            bm.faces.new((v0, v3, v7, v4))
            bm.faces.new((v1, v5, v6, v2))
            # Archivolt trim ring
            am = 0.5 * (a0 + a1)
            r_mid = arch_r + 0.14
            cx_r = mid - r_mid * math.cos(am)
            cz_r = z_spring + r_mid * math.sin(am)
            seg_len = arch_r * (a1 - a0) * 1.15
            ret = bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.transform(
                bm,
                matrix=Matrix.Translation((cx_r, pos, cz_r))
                @ Matrix.Rotation(am - math.pi * 0.5, 4, "Y")
                @ Matrix.Diagonal((seg_len, thick + 0.22, 0.28, 1.0)),
                verts=ret["verts"],
            )
    else:
        if p_l > span_min:
            add_box_bounds(bm, pos - thick * 0.5, pos + thick * 0.5, span_min, p_l, z_bot, z_top)
        if span_max > p_r:
            add_box_bounds(bm, pos - thick * 0.5, pos + thick * 0.5, p_r, span_max, z_bot, z_top)
        z_arch_top = z_spring + arch_r
        if z_top > z_arch_top:
            add_box_bounds(bm, pos - thick * 0.5, pos + thick * 0.5, p_l - 0.02, p_r + 0.02, z_arch_top, z_top)
        for i in range(segs):
            a0 = math.pi * i / segs
            a1 = math.pi * (i + 1) / segs
            y_a0 = mid - arch_r * math.cos(a0)
            y_a1 = mid - arch_r * math.cos(a1)
            za0 = z_spring + arch_r * math.sin(a0)
            za1 = z_spring + arch_r * math.sin(a1)
            x0, x1 = pos - thick * 0.5, pos + thick * 0.5
            zt = z_arch_top + 0.02
            v0 = bm.verts.new((x0, y_a0, za0))
            v1 = bm.verts.new((x0, y_a1, za1))
            v2 = bm.verts.new((x0, y_a1, zt))
            v3 = bm.verts.new((x0, y_a0, zt))
            v4 = bm.verts.new((x1, y_a0, za0))
            v5 = bm.verts.new((x1, y_a1, za1))
            v6 = bm.verts.new((x1, y_a1, zt))
            v7 = bm.verts.new((x1, y_a0, zt))
            bm.faces.new((v1, v0, v3, v2))
            bm.faces.new((v4, v5, v6, v7))
            bm.faces.new((v3, v7, v6, v2))
            bm.faces.new((v4, v0, v1, v5))
            bm.faces.new((v0, v4, v7, v3))
            bm.faces.new((v5, v1, v2, v6))
            am = 0.5 * (a0 + a1)
            r_mid = arch_r + 0.14
            cy_r = mid - r_mid * math.cos(am)
            cz_r = z_spring + r_mid * math.sin(am)
            seg_len = arch_r * (a1 - a0) * 1.15
            ret = bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.transform(
                bm,
                matrix=Matrix.Translation((pos, cy_r, cz_r))
                @ Matrix.Rotation(-(am - math.pi * 0.5), 4, "X")
                @ Matrix.Diagonal((thick + 0.22, seg_len, 0.28, 1.0)),
                verts=ret["verts"],
            )


def build_exact_lunette(bm_glass: bmesh.types.BMesh, bm_steel: bmesh.types.BMesh, axis: str, pos: float, span_c: float, z_base: float, r: float, radial_spokes: int = 5):
    # Clean semicircular glass slab
    segs = 10
    half_t = 0.08
    pts = [(math.cos(math.pi * i / segs), math.sin(math.pi * i / segs)) for i in range(segs + 1)]
    if axis == "Y":
        f_verts = [bm_glass.verts.new((span_c - r * ca, pos - half_t, z_base + r * sa)) for ca, sa in pts]
        b_verts = [bm_glass.verts.new((span_c - r * ca, pos + half_t, z_base + r * sa)) for ca, sa in pts]
        cf = bm_glass.verts.new((span_c, pos - half_t, z_base))
        cb = bm_glass.verts.new((span_c, pos + half_t, z_base))
        for i in range(segs):
            bm_glass.faces.new((cf, f_verts[i], f_verts[i + 1]))
            bm_glass.faces.new((cb, b_verts[i + 1], b_verts[i]))
            bm_glass.faces.new((f_verts[i], b_verts[i], b_verts[i + 1], f_verts[i + 1]))
        bm_glass.faces.new((f_verts[-1], b_verts[-1], cb, cf))
        bm_glass.faces.new((b_verts[0], f_verts[0], cf, cb))
    else:
        f_verts = [bm_glass.verts.new((pos - half_t, span_c - r * ca, z_base + r * sa)) for ca, sa in pts]
        b_verts = [bm_glass.verts.new((pos + half_t, span_c - r * ca, z_base + r * sa)) for ca, sa in pts]
        cf = bm_glass.verts.new((pos - half_t, span_c, z_base))
        cb = bm_glass.verts.new((pos + half_t, span_c, z_base))
        for i in range(segs):
            bm_glass.faces.new((cf, f_verts[i + 1], f_verts[i]))
            bm_glass.faces.new((cb, b_verts[i], b_verts[i + 1]))
            bm_glass.faces.new((f_verts[i + 1], b_verts[i + 1], b_verts[i], f_verts[i]))
        bm_glass.faces.new((b_verts[-1], f_verts[-1], cf, cb))
        bm_glass.faces.new((f_verts[0], b_verts[0], cb, cf))

    # Steel sill bar + vertical/radial mullions + concentric inner ring + outer arch rim
    m_thick = 0.24
    if axis == "Y":
        add_box(bm_steel, span_c, pos, z_base + 0.08, r * 2.04, m_thick, 0.20)
        for v_off in (-r * 0.45, 0.0, r * 0.45):
            h_col = math.sqrt(max(0.05, r * r - v_off * v_off))
            add_box(bm_steel, span_c + v_off, pos, z_base + h_col * 0.5, 0.14, m_thick, h_col + 0.06)
        add_box(bm_steel, span_c, pos, z_base + r * 0.48, r * 1.72, m_thick, 0.14)
        for si in range(1, radial_spokes):
            ang = math.pi * si / radial_spokes
            mx = span_c - (r * 0.5) * math.cos(ang)
            mz = z_base + (r * 0.5) * math.sin(ang)
            ret = bmesh.ops.create_cube(bm_steel, size=1.0)
            bmesh.ops.transform(
                bm_steel,
                matrix=Matrix.Translation((mx, pos, mz))
                @ Matrix.Rotation(ang - math.pi * 0.5, 4, "Y")
                @ Matrix.Diagonal((0.11, m_thick, r + 0.08, 1.0)),
                verts=ret["verts"],
            )
        for i in range(segs):
            am = math.pi * (i + 0.5) / segs
            seg_l = (r * 0.96) * (math.pi / segs) * 1.15
            ret = bmesh.ops.create_cube(bm_steel, size=1.0)
            bmesh.ops.transform(
                bm_steel,
                matrix=Matrix.Translation((span_c - r * 0.96 * math.cos(am), pos, z_base + r * 0.96 * math.sin(am)))
                @ Matrix.Rotation(am - math.pi * 0.5, 4, "Y")
                @ Matrix.Diagonal((seg_l, m_thick, 0.14, 1.0)),
                verts=ret["verts"],
            )
    else:
        add_box(bm_steel, pos, span_c, z_base + 0.08, m_thick, r * 2.04, 0.20)
        for v_off in (-r * 0.45, 0.0, r * 0.45):
            h_col = math.sqrt(max(0.05, r * r - v_off * v_off))
            add_box(bm_steel, pos, span_c + v_off, z_base + h_col * 0.5, m_thick, 0.14, h_col + 0.06)
        add_box(bm_steel, pos, span_c, z_base + r * 0.48, m_thick, r * 1.72, 0.14)
        for si in range(1, radial_spokes):
            ang = math.pi * si / radial_spokes
            my = span_c - (r * 0.5) * math.cos(ang)
            mz = z_base + (r * 0.5) * math.sin(ang)
            ret = bmesh.ops.create_cube(bm_steel, size=1.0)
            bmesh.ops.transform(
                bm_steel,
                matrix=Matrix.Translation((pos, my, mz))
                @ Matrix.Rotation(-(ang - math.pi * 0.5), 4, "X")
                @ Matrix.Diagonal((m_thick, 0.11, r + 0.08, 1.0)),
                verts=ret["verts"],
            )
        for i in range(segs):
            am = math.pi * (i + 0.5) / segs
            seg_l = (r * 0.96) * (math.pi / segs) * 1.15
            ret = bmesh.ops.create_cube(bm_steel, size=1.0)
            bmesh.ops.transform(
                bm_steel,
                matrix=Matrix.Translation((pos, span_c - r * 0.96 * math.cos(am), z_base + r * 0.96 * math.sin(am)))
                @ Matrix.Rotation(-(am - math.pi * 0.5), 4, "X")
                @ Matrix.Diagonal((m_thick, seg_l, 0.14, 1.0)),
                verts=ret["verts"],
            )


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    mat_granite = build_pbr_mat(
        "HonedGranite",
        make_stone_maps("granite", (0.31, 0.32, 0.33), (0.21, 0.22, 0.23), 8, 5, 0.58, 101, 192),
    )
    mat_travertine = build_pbr_mat(
        "PinkTravertine",
        make_stone_maps("travertine", (0.84, 0.72, 0.65), (0.64, 0.54, 0.48), 10, 5, 0.66, 202, 256),
    )
    mat_bronze = build_pbr_mat(
        "BeauxArtsBronze",
        make_metal_maps("bronze", (0.35, 0.28, 0.16), (0.22, 0.33, 0.26), 0.84, 0.36, 303, 192),
    )
    mat_steel = build_pbr_mat(
        "ClerestorySteel",
        make_metal_maps("steel", (0.18, 0.20, 0.22), (0.22, 0.25, 0.28), 0.78, 0.40, 404, 128),
    )
    mat_glass = build_pbr_mat(
        "LunetteGlazing",
        make_metal_maps("glass", (0.14, 0.24, 0.31), (0.22, 0.34, 0.42), 0.18, 0.10, 505, 128),
        clearcoat=0.85,
        coat_rough=0.08,
    )

    bm_granite = bmesh.new()
    bm_walls = bmesh.new()
    bm_cols = bmesh.new()
    bm_vaults = bmesh.new()
    bm_steel = bmesh.new()
    bm_glass = bmesh.new()
    bm_bronze = bmesh.new()

    # 1. Granite plinth & grand stepped approaches (Z = 0.0 .. 2.55 m)
    add_box_bounds(bm_granite, -13.10, 13.10, -10.20, 10.20, 0.00, 0.65)
    add_box_bounds(bm_granite, -12.75, 12.75, -9.85, 9.85, 0.60, 1.30)
    add_box_bounds(bm_granite, -12.45, 12.45, -9.55, 9.55, 1.25, 1.90)
    add_box_bounds(bm_granite, -12.25, 12.25, -9.35, 9.35, 1.85, 2.30)

    # Front & rear grand stair flights + cheek blocks for lamp standards
    for sy in (-1.0, 1.0):
        for step in range(6):
            z0 = step * 0.37
            z1 = (step + 1) * 0.37 + 0.05
            y_outer = sy * (12.10 - step * 0.42)
            y_inner = sy * 9.30
            add_box_bounds(bm_granite, -9.20, 9.20, min(y_outer, y_inner), max(y_outer, y_inner), max(0.0, z0 - 0.04), z1)
        for sx in (-1.0, 1.0):
            add_box_bounds(bm_granite, sx * 9.15, sx * 10.45, sy * 9.30, sy * 11.95, 0.0, 1.45)
            add_box_bounds(bm_granite, sx * 9.10, sx * 10.50, sy * 9.30, sy * 12.00, 1.40, 2.55)

    # East & West side stair flights
    for sx in (-1.0, 1.0):
        for step in range(6):
            z0 = step * 0.37
            z1 = (step + 1) * 0.37 + 0.05
            x_outer = sx * (13.955 - step * 0.32)
            x_inner = sx * 12.15
            add_box_bounds(bm_granite, min(x_outer, x_inner), max(x_outer, x_inner), -4.60, 4.60, max(0.0, z0 - 0.04), z1)
        for sy in (-1.0, 1.0):
            add_box_bounds(bm_granite, sx * 12.15, sx * 13.85, sy * 4.55, sy * 5.45, 0.0, 2.35)

    # 2. Main Travertine Hall Walls & Arched Portals (Z = 2.20 .. 14.0 m)
    # Recessed inner masonry core backing the portals (so portals have real 0.85m depth)
    add_box_bounds(bm_walls, -11.40, 11.40, -8.35, 8.35, 2.15, 14.10)
    # Solid corner piers
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_box_bounds(bm_walls, sx * 10.20, sx * 12.35, sy * 7.20, sy * 9.25, 2.15, 14.10, bevel=0.03)

    # Front & Back 3-portal walls (Y = +-8.75)
    for sy in (-1.0, 1.0):
        y_wall = sy * 8.75
        for bx in (-6.0, 0.0, 6.0):
            add_arch_opening_wall(bm_walls, "Y", y_wall, 1.05, bx - 3.05, bx + 3.05, 2.15, 7.10, 14.05, 1.65, segs=8)
            # Portal glazing + mullions inside arch
            build_exact_lunette(bm_glass, bm_steel, "Y", sy * 8.42, bx, 7.10, 1.66, radial_spokes=3)
            add_box_bounds(bm_glass, bx - 1.64, bx + 1.64, sy * 8.42 - 0.07, sy * 8.42 + 0.07, 2.25, 7.14)
            for mx in (bx - 0.82, bx, bx + 0.82):
                add_box(bm_steel, mx, sy * 8.42, 4.70, 0.14, 0.22, 4.90)
            add_box(bm_steel, bx, sy * 8.42, 5.20, 3.30, 0.22, 0.16)

    # Side single-portal walls (X = +-11.80)
    for sx in (-1.0, 1.0):
        x_wall = sx * 11.80
        add_box_bounds(bm_walls, x_wall - 0.55, x_wall + 0.55, -7.25, -2.95, 2.15, 14.05)
        add_box_bounds(bm_walls, x_wall - 0.55, x_wall + 0.55, 2.95, 7.25, 2.15, 14.05)
        add_arch_opening_wall(bm_walls, "X", x_wall, 1.10, -3.00, 3.00, 2.15, 7.10, 14.05, 1.75, segs=8)
        build_exact_lunette(bm_glass, bm_steel, "X", sx * 11.45, 0.0, 7.10, 1.76, radial_spokes=3)
        add_box_bounds(bm_glass, sx * 11.45 - 0.07, sx * 11.45 + 0.07, -1.74, 1.74, 2.25, 7.14)
        for my in (-0.86, 0.0, 0.86):
            add_box(bm_steel, sx * 11.45, my, 4.70, 0.22, 0.14, 4.90)
        add_box(bm_steel, sx * 11.45, 0.0, 5.20, 0.22, 3.50, 0.16)

    # 3. Colossal Fluted Corinthian Columns (12 columns)
    for sy in (-1.0, 1.0):
        for cx in (-9.0, -3.0, 3.0, 9.0):
            add_fluted_corinthian_column(bm_cols, cx, sy * 9.35, 2.22, 13.80, r_base=0.56)
    for sx in (-1.0, 1.0):
        for cy in (-3.35, 3.35):
            add_fluted_corinthian_column(bm_cols, sx * 12.18, cy, 2.22, 13.80, r_base=0.54)

    # 4. Continuous Entablature, Modillioned Cornice & Upper Balustrade (Z = 13.75 .. 17.15 m)
    add_box_bounds(bm_walls, -12.55, 12.55, -9.55, 9.55, 13.75, 14.40)
    add_box_bounds(bm_walls, -12.68, 12.68, -9.68, 9.68, 14.35, 15.10)
    add_box_bounds(bm_walls, -12.90, 12.90, -9.80, 9.80, 15.05, 15.72)
    # Modillion brackets under cornice
    for x in [-11.0 + i * 2.20 for i in range(11)]:
        for sy in (-1.0, 1.0):
            add_box(bm_walls, x, sy * 9.62, 14.95, 0.30, 0.42, 0.26)
    for y in [-7.5 + i * 2.50 for i in range(7)]:
        for sx in (-1.0, 1.0):
            add_box(bm_walls, sx * 12.68, y, 14.95, 0.42, 0.30, 0.26)

    # Parapet Balustrade around setback terrace (Z = 15.65 .. 17.15 m)
    for sy in (-1.0, 1.0):
        y_bal = sy * 9.25
        add_box_bounds(bm_walls, -12.40, 12.40, y_bal - 0.24, y_bal + 0.24, 15.65, 16.00)
        add_box_bounds(bm_walls, -12.45, 12.45, y_bal - 0.28, y_bal + 0.28, 16.82, 17.15)
        for px in (-12.10, -9.0, -3.0, 3.0, 9.0, 12.10):
            add_box(bm_walls, px, y_bal, 16.40, 0.62, 0.62, 1.48)
        for bx in [-11.0 + i * 1.10 for i in range(21)]:
            if min(abs(bx - p) for p in (-12.10, -9.0, -3.0, 3.0, 9.0, 12.10)) > 0.42:
                add_box(bm_walls, bx, y_bal, 16.40, 0.22, 0.22, 0.90)
    for sx in (-1.0, 1.0):
        x_bal = sx * 12.10
        add_box_bounds(bm_walls, x_bal - 0.24, x_bal + 0.24, -9.05, 9.05, 15.65, 16.00)
        add_box_bounds(bm_walls, x_bal - 0.28, x_bal + 0.28, -9.10, 9.10, 16.82, 17.15)
        for py in (-3.35, 3.35):
            add_box(bm_walls, x_bal, py, 16.40, 0.62, 0.62, 1.48)
        for by in [-7.8 + i * 1.20 for i in range(14)]:
            if min(abs(by - p) for p in (-9.25, -3.35, 3.35, 9.25)) > 0.42:
                add_box(bm_walls, x_bal, by, 16.40, 0.22, 0.22, 0.90)

    # 5. Attic Clerestory Level (Z = 15.65 .. 21.55 m) & Thermal Lunettes
    add_box_bounds(bm_walls, -10.30, 10.30, -6.30, 6.30, 15.65, 20.60)
    # Side long attic walls (Y = +-6.55) with 3 semicircular thermal lunettes per side
    for sy in (-1.0, 1.0):
        y_att = sy * 6.55
        add_box_bounds(bm_walls, -10.80, -8.85, y_att - 0.42, y_att + 0.42, 15.65, 21.35)
        add_box_bounds(bm_walls, 8.85, 10.80, y_att - 0.42, y_att + 0.42, 15.65, 21.35)
        for lx in (-6.0, 0.0, 6.0):
            add_arch_opening_wall(bm_walls, "Y", y_att, 0.84, lx - 2.95, lx + 2.95, 15.65, 17.45, 21.35, 2.25, segs=8)
            build_exact_lunette(bm_glass, bm_steel, "Y", sy * 6.42, lx, 17.42, 2.26, radial_spokes=4)
        add_box_bounds(bm_walls, -10.95, 10.95, y_att - 0.58, y_att + 0.58, 21.10, 21.55)

    # End gable attic walls (X = +-10.50) with giant semicircular thermal lunettes & vaulted gable top
    for sx in (-1.0, 1.0):
        x_end = sx * 10.50
        add_arch_opening_wall(bm_walls, "X", x_end, 0.84, -6.55, 6.55, 15.65, 18.00, 22.85, 4.35, segs=10)
        build_exact_lunette(bm_glass, bm_steel, "X", sx * 10.35, 0.0, 17.95, 4.36, radial_spokes=6)
        # Semicircular travertine gable crown up to Z=25.03
        segs_g = 12
        r_g = 6.75
        for i in range(segs_g):
            a0 = math.pi * i / segs_g
            a1 = math.pi * (i + 1) / segs_g
            am = 0.5 * (a0 + a1)
            seg_l = r_g * (math.pi / segs_g) * 1.15
            # Outer arch molding
            ret = bmesh.ops.create_cube(bm_walls, size=1.0)
            bmesh.ops.transform(
                bm_walls,
                matrix=Matrix.Translation((x_end, -r_g * math.cos(am), 18.28 + r_g * math.sin(am)))
                @ Matrix.Rotation(-(am - math.pi * 0.5), 4, "X")
                @ Matrix.Diagonal((1.02, seg_l, 0.60, 1.0)),
                verts=ret["verts"],
            )
            # Tympanum infill slice above z=22.4
            y_a = -r_g * math.cos(am)
            z_a = 18.28 + r_g * math.sin(am)
            if z_a > 22.4:
                add_box_bounds(bm_walls, x_end - 0.38, x_end + 0.38, min(0.0, y_a), max(0.0, y_a), 22.30, z_a)

    # 6. Coffered Vault Core & 4 Transverse Travertine Barrel-Vault Ribs (Z = 17.84 .. 25.07 m)
    segs_v = 14
    r_vault = 6.55
    z_spring = 18.50
    for i in range(segs_v):
        a0 = math.pi * i / segs_v
        a1 = math.pi * (i + 1) / segs_v
        am = 0.5 * (a0 + a1)
        seg_l = r_vault * (math.pi / segs_v) * 1.12
        cy = -r_vault * math.cos(am)
        cz = z_spring + r_vault * math.sin(am)
        # Coffered inner vault shell
        ret = bmesh.ops.create_cube(bm_vaults, size=1.0)
        bmesh.ops.transform(
            bm_vaults,
            matrix=Matrix.Translation((0.0, cy, cz))
            @ Matrix.Rotation(-(am - math.pi * 0.5), 4, "X")
            @ Matrix.Diagonal((20.60, seg_l, 0.32, 1.0)),
            verts=ret["verts"],
        )
        # Bronze outer barrel roof cladding
        ret_b = bmesh.ops.create_cube(bm_bronze, size=1.0)
        bmesh.ops.transform(
            bm_bronze,
            matrix=Matrix.Translation((0.0, cy * 1.015, cz + 0.16))
            @ Matrix.Rotation(-(am - math.pi * 0.5), 4, "X")
            @ Matrix.Diagonal((20.15, seg_l * 1.02, 0.22, 1.0)),
            verts=ret_b["verts"],
        )
    # Standing-seam bronze ribs across the barrel vault
    for rx in (-6.60, -1.65, 1.65, 6.60):
        for i in range(segs_v):
            am = math.pi * (i + 0.5) / segs_v
            seg_l = (r_vault + 0.22) * (math.pi / segs_v) * 1.12
            ret = bmesh.ops.create_cube(bm_bronze, size=1.0)
            bmesh.ops.transform(
                bm_bronze,
                matrix=Matrix.Translation((rx, -(r_vault + 0.16) * math.cos(am), z_spring + (r_vault + 0.16) * math.sin(am)))
                @ Matrix.Rotation(-(am - math.pi * 0.5), 4, "X")
                @ Matrix.Diagonal((0.12, seg_l, 0.16, 1.0)),
                verts=ret["verts"],
            )
    # 4 Travertine transverse barrel-vault ribs
    for tx in (-9.9, -3.3, 3.3, 9.9):
        for i in range(segs_v):
            am = math.pi * (i + 0.5) / segs_v
            seg_l = (r_vault + 0.28) * (math.pi / segs_v) * 1.15
            ret = bmesh.ops.create_cube(bm_walls, size=1.0)
            bmesh.ops.transform(
                bm_walls,
                matrix=Matrix.Translation((tx, -(r_vault + 0.22) * math.cos(am), z_spring + (r_vault + 0.22) * math.sin(am)))
                @ Matrix.Rotation(-(am - math.pi * 0.5), 4, "X")
                @ Matrix.Diagonal((0.72, seg_l, 0.44, 1.0)),
                verts=ret["verts"],
            )

    # 7. Bronze Clerestory Monitor Ridge, Beaux-Arts Clock & Lamp Standards
    # Monitor ridge (Z = 24.7 .. 26.22 m)
    add_box_bounds(bm_bronze, -10.10, 10.10, -1.25, 1.25, 24.65, 25.05)
    add_box_bounds(bm_glass, -9.85, 9.85, -1.05, 1.05, 24.95, 25.60)
    for mx in [-9.6 + k * 1.60 for k in range(13)]:
        add_box(bm_steel, mx, 0.0, 25.30, 0.14, 2.26, 0.72)
    # Monitor pitched bronze cap peaking at Z = 26.22 m
    for sy in (-1.0, 1.0):
        ret = bmesh.ops.create_cube(bm_bronze, size=1.0)
        bmesh.ops.transform(
            bm_bronze,
            matrix=Matrix.Translation((0.0, sy * 0.68, 25.82))
            @ Matrix.Rotation(-sy * 0.34, 4, "X")
            @ Matrix.Diagonal((20.20, 1.56, 0.24, 1.0)),
            verts=ret["verts"],
        )
    add_box_bounds(bm_bronze, -10.10, 10.10, -0.20, 0.20, 25.82, 26.22, bevel=0.03)

    # Monumental Beaux-Arts Station Clock above center front & back portals
    for sy in (-1.0, 1.0):
        cy_clk = sy * 9.35
        add_box(bm_bronze, 0.0, cy_clk - sy * 0.10, 10.95, 2.50, 0.38, 1.85, bevel=0.04)
        add_cyl(bm_bronze, 0.0, cy_clk, 10.95 - 0.15, 10.95 + 0.15, 1.02, 1.02, 24, rot_x=math.pi * 0.5)
        # Dial face & clock hands
        add_box(bm_walls, 0.0, cy_clk + sy * 0.12, 10.95, 1.42, 0.10, 1.42)
        add_box(bm_bronze, 0.0, cy_clk + sy * 0.17, 11.18, 0.09, 0.08, 0.56)
        add_box(bm_bronze, 0.22, cy_clk + sy * 0.17, 10.95, 0.48, 0.08, 0.09)

    # 4 Turned Beaux-Arts Bronze Lamp Standards on stair cheeks
    for sy in (-1.0, 1.0):
        for sx in (-1.0, 1.0):
            lx, ly = sx * 9.80, sy * 11.40
            add_box(bm_bronze, lx, ly, 2.65, 0.62, 0.62, 0.24, bevel=0.03)
            add_cyl(bm_bronze, lx, ly, 2.75, 3.40, 0.26, 0.18, 12)
            add_cyl(bm_bronze, lx, ly, 3.38, 4.45, 0.15, 0.11, 12)
            add_cyl(bm_bronze, lx, ly, 4.42, 4.62, 0.24, 0.28, 12)
            add_cyl(bm_bronze, lx, ly, 4.60, 5.15, 0.26, 0.05, 10)

    finalize_bm("Bronze_Roof_Ornaments", bm_bronze, mat_bronze, 0.25)
    finalize_bm("Clerestory_Arch_Glazing", bm_glass, mat_glass, 0.30)
    finalize_bm("Clerestory_Steel_Mullions", bm_steel, mat_steel, 0.35)
    finalize_bm("Coffered_Vaults", bm_vaults, mat_travertine, 0.25)
    finalize_bm("Corinthian_Columns", bm_cols, mat_travertine, 0.25)
    finalize_bm("Granite_Plinth_Steps", bm_granite, mat_granite, 0.25)
    finalize_bm("Travertine_Walls_Entablature", bm_walls, mat_travertine, 0.25)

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
