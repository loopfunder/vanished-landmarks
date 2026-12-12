"""Procedural Blender build for p006: Temple of Artemis at Ephesus (c. 350 BCE).

Late Classical / Hellenistic Artemision rebuilt after the fire of 356 BCE, shown as a
1:4 scale museum reconstruction on a dark basalt display plinth:
  - 13-step marble crepidoma with chamfered treads
  - dipteral Ionic peristyle, 8 x 21 outer ring plus a 6 x 19 inner ring
    (widened central intercolumniation on the fronts, as excavated)
  - 24-flute Ionic shafts on Ephesian (spira + torus) bases, volute capitals with
    spiral ridges, baluster bolsters and egg-moulded echinus
  - columnae caelatae: sculpted lower drums on both front rows
  - deep pronaos with two rows of four columns, distyle in-antis opisthodomos
  - three-fascia architrave, dentil course, corona and sima
  - pediment with the three openings known from Roman coins of Ephesus,
    raking cornices, palmette akroteria, terracotta tiled roof with imbrices and antefixes
  - bronze-leaf cella doors

Kit refinement. Original public model SHA-256 9cc3d4fe46a1c21e2089b5845ff9396a8df53030063f85c2ebc1e84df53605a9.
Keep this file with the original slot metadata and creator credit.
The draped figures and palette interpret surviving sculptured marble and Greek
architectural colour. Pedimental bees draw on Ephesian coinage. These are
visual hypotheses, and the scale and massing follow the original kit.

Run headless with Blender 5.3:
  blender --background --factory-startup --python-exit-code 1 \
    --python parts/p006/build.py -- --out parts/p006/part.gltf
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
import numpy as np
from mathutils import Matrix, Vector

SEED = 356


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def cli():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = Path(__file__).resolve().parent / "part.gltf"
    blend = None
    for i, tok in enumerate(argv):
        if tok == "--out" and i + 1 < len(argv):
            out = Path(argv[i + 1])
        if tok == "--blend" and i + 1 < len(argv):
            blend = Path(argv[i + 1])
    return out, blend


# ---------------------------------------------------------------------------
# Tileable texture fields (numpy, periodic so every map repeats seamlessly)
# ---------------------------------------------------------------------------
def pnoise(size, period, rng):
    g = rng.random((period, period)).astype(np.float32)
    t = np.arange(size, dtype=np.float32) * period / size
    i0 = np.floor(t).astype(np.int64) % period
    i1 = (i0 + 1) % period
    f = t - np.floor(t)
    f = f * f * (3.0 - 2.0 * f)
    fx = f[None, :]
    fy = f[:, None]
    a = g[np.ix_(i0, i0)]
    b = g[np.ix_(i0, i1)]
    c = g[np.ix_(i1, i0)]
    d = g[np.ix_(i1, i1)]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fbm(size, base, octaves, rng, gain=0.5):
    out = np.zeros((size, size), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        p = base * (2 ** o)
        if p > size // 2:
            break
        out += amp * pnoise(size, p, rng)
        tot += amp
        amp *= gain
    return out / tot


def blur(a, r):
    out = a.copy()
    for axis in (0, 1):
        acc = np.zeros_like(out)
        for d in range(-r, r + 1):
            acc += np.roll(out, d, axis=axis)
        out = acc / (2 * r + 1)
    return out


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def uv_grid(size):
    u = (np.arange(size, dtype=np.float32) + 0.5) / size
    return np.meshgrid(u, u)  # U (x, columns), V (y, rows)


def cell_hash(a, b, seed):
    n = (a.astype(np.int64) * 374761393 + b.astype(np.int64) * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF).astype(np.float32) / 65535.0


def rgb(c):
    return np.array(c, np.float32) / 255.0


def mix(a, b, t):
    t = t[..., None]
    return a * (1 - t) + b * t


def cavity(height, r=3):
    return np.clip((blur(height, r) - height) * 6.0, 0.0, 1.0)


def marble_fields(size):
    rng = np.random.default_rng(SEED + 1)
    U, V = uv_grid(size)
    warp = fbm(size, 4, 5, rng)
    warp2 = fbm(size, 8, 4, rng)
    v1 = np.abs(np.sin(2 * np.pi * (2 * U + 1 * V) + 7.0 * warp))
    v2 = np.abs(np.sin(2 * np.pi * (5 * U - 3 * V) + 9.0 * warp2))
    veins = np.exp(-(v1 / 0.06) ** 2) * (0.35 + 0.65 * fbm(size, 8, 3, rng))
    veins2 = np.exp(-(v2 / 0.04) ** 2) * 0.45
    cloud = fbm(size, 4, 6, rng)
    grain = fbm(size, 64, 3, rng)
    pits = (pnoise(size, 256, rng) > 0.93).astype(np.float32)
    chisel = np.abs(np.sin(2 * np.pi * 48 * (U + 0.15 * warp))) * 0.04
    height = 0.55 * grain + 0.25 * cloud + chisel - 0.35 * veins - 0.6 * pits
    cav = cavity(height, 3)
    base = mix(rgb((196, 186, 168)), rgb((178, 168, 150)), cloud)
    base = mix(base, rgb((168, 150, 120)), smoothstep(0.55, 0.8, fbm(size, 4, 4, rng)) * 0.55)
    base = mix(base, rgb((128, 126, 120)), np.clip(veins + veins2, 0, 1) * 0.5)
    grime = smoothstep(0.45, 0.85, fbm(size, 8, 5, rng))
    base = mix(base, rgb((122, 112, 96)), grime * 0.35)
    base = base * (1.0 - 0.3 * cav)[..., None] * (0.94 + 0.08 * grain)[..., None]
    rough = 0.62 + 0.12 * grain + 0.1 * grime + 0.1 * cav - 0.06 * veins
    return base, rough, np.zeros_like(rough), height


def ashlar_fields(size, rows=8, cols=2):
    rng = np.random.default_rng(SEED + 2)
    U, V = uv_grid(size)
    row = np.floor(V * rows)
    offs = (row % 2) * 0.5
    cu = U * cols + offs
    col = np.floor(cu) % cols
    fu = cu - np.floor(cu)
    fv = V * rows - row
    bw = size / cols
    bh = size / rows
    du = np.minimum(fu, 1 - fu) * bw
    dv = np.minimum(fv, 1 - fv) * bh
    d = np.minimum(du, dv)
    joint = 1.0 - smoothstep(1.5, 5.0, d)
    bevel = smoothstep(1.5, 9.0, d)
    hv = cell_hash(row, col, 11)
    grain = fbm(size, 32, 4, rng)
    cloud = fbm(size, 4, 5, rng)
    chips = (pnoise(size, 128, rng) > 0.9).astype(np.float32) * (1 - bevel)
    height = 0.7 * bevel + 0.25 * grain + 0.05 * hv - 0.5 * chips
    cav = cavity(height, 4)
    base = mix(rgb((174, 161, 139)), rgb((156, 136, 114)), hv * 0.8 + 0.2 * cloud)
    base = mix(base, rgb((150, 128, 96)), smoothstep(0.55, 0.85, fbm(size, 4, 4, rng)) * 0.5)
    streak = smoothstep(0.5, 0.9, fbm(size, 16, 3, rng) * (0.6 + 0.4 * np.abs(np.sin(2 * np.pi * 6 * U))))
    base = mix(base, rgb((110, 102, 90)), streak * 0.3)
    base = mix(base, rgb((92, 86, 78)), joint)
    base = base * (1.0 - 0.5 * cav)[..., None] * (0.93 + 0.1 * grain)[..., None]
    rough = 0.74 + 0.12 * grain + 0.1 * joint
    return base, rough, np.zeros_like(rough), height


def terracotta_fields(size, courses=6, pans=3):
    rng = np.random.default_rng(SEED + 3)
    U, V = uv_grid(size)
    # V runs down the slope, U along the ridge.
    crs = np.floor(V * courses)
    fv = V * courses - crs
    pan = np.floor(U * pans + (crs % 2) * 0.5) % pans
    fu = U * pans + (crs % 2) * 0.5
    fu = fu - np.floor(fu)
    hv = cell_hash(crs, pan, 23)
    grain = fbm(size, 32, 4, rng)
    ledge = smoothstep(0.0, 0.08, fv) * (1 - 0.35 * fv)
    side = smoothstep(0.0, 0.04, np.minimum(fu, 1 - fu))
    height = 0.6 * ledge + 0.25 * side + 0.2 * grain
    cav = cavity(height, 3)
    base = mix(rgb((152, 58, 27)), rgb((94, 32, 17)), hv)
    base = mix(base, rgb((150, 92, 62)), smoothstep(0.6, 0.9, fbm(size, 8, 4, rng)) * 0.5)
    soot = smoothstep(0.55, 0.85, fbm(size, 4, 5, rng))
    base = mix(base, rgb((72, 48, 38)), soot * 0.45)
    lichen = smoothstep(0.72, 0.9, fbm(size, 16, 4, rng))
    base = mix(base, rgb((104, 104, 82)), lichen * 0.35)
    base = base * (1.0 - 0.55 * cav)[..., None] * (0.92 + 0.12 * grain)[..., None]
    rough = 0.72 + 0.12 * grain + 0.08 * soot
    return base, rough, np.zeros_like(rough), height


def basalt_fields(size, slabs=2):
    rng = np.random.default_rng(SEED + 4)
    U, V = uv_grid(size)
    fu = U * slabs - np.floor(U * slabs)
    fv = V * slabs - np.floor(V * slabs)
    d = np.minimum(np.minimum(fu, 1 - fu), np.minimum(fv, 1 - fv)) * size / slabs
    joint = 1.0 - smoothstep(1.0, 3.5, d)
    hv = cell_hash(np.floor(U * slabs), np.floor(V * slabs), 31)
    grain = fbm(size, 64, 3, rng)
    speck = pnoise(size, 256, rng)
    cloud = fbm(size, 4, 5, rng)
    height = 0.4 * grain + 0.2 * speck - 0.8 * joint
    base = mix(rgb((46, 53, 61)), rgb((29, 32, 42)), hv * 0.6 + 0.4 * cloud)
    base = mix(base, rgb((104, 100, 94)), smoothstep(0.82, 0.95, speck) * 0.6)
    base = mix(base, rgb((34, 33, 31)), smoothstep(0.0, 0.12, 0.12 - speck * 0.12 + 0.0) * 0.0 + joint * 0.8)
    rough = 0.62 + 0.15 * grain + 0.15 * joint - 0.1 * smoothstep(0.85, 0.97, speck)
    return base, rough, np.zeros_like(rough), height


def bronze_fields(size):
    rng = np.random.default_rng(SEED + 5)
    hammer = fbm(size, 32, 3, rng)
    patina = smoothstep(0.45, 0.8, fbm(size, 8, 4, rng)) * 0.6
    grime = smoothstep(0.55, 0.85, fbm(size, 8, 3, rng))
    height = 0.6 * hammer + 0.3 * patina
    base = mix(rgb((128, 90, 52)), rgb((98, 70, 42)), hammer)
    base = mix(base, rgb((64, 98, 84)), patina * 0.8)
    base = mix(base, rgb((48, 40, 32)), grime * 0.35)
    rough = 0.24 + 0.1 * hammer + 0.38 * patina + 0.1 * grime
    metal = 1.0 - 0.75 * patina
    return base, rough, metal, height


# ---------------------------------------------------------------------------
# Images and Cycles baking of tangent-space normal maps from height fields
# ---------------------------------------------------------------------------
def np_to_image(name, arr, colorspace):
    h, w = arr.shape[:2]
    img = bpy.data.images.new(name, width=w, height=h, alpha=False)
    # Colour space first: changing it afterwards regenerates a generated image blank.
    img.colorspace_settings.name = colorspace
    if arr.ndim == 2:
        arr = np.stack([arr, arr, arr], axis=-1)
    rgba = np.concatenate([np.clip(arr, 0, 1), np.ones((h, w, 1), np.float32)], axis=-1)
    img.pixels.foreach_set(rgba.astype(np.float32).ravel())
    img.update()
    # Pack immediately: an unpacked generated image is regenerated blank when its buffer is freed.
    img.pack()
    return img


def downsample(a, size):
    f = a.shape[0] // size
    if f <= 1:
        return a
    if a.ndim == 2:
        return a.reshape(size, f, size, f).mean(axis=(1, 3))
    return a.reshape(size, f, size, f, a.shape[2]).mean(axis=(1, 3))


def bake_normal(name, height, size, strength, distance):
    """Bake a tangent-space normal map in Cycles from a tileable height field."""
    hmin, hmax = float(height.min()), float(height.max())
    hn = (height - hmin) / max(1e-6, hmax - hmin)
    himg = np_to_image(name + "_height", hn, "Non-Color")
    target = bpy.data.images.new(name, width=size, height=size, alpha=False)
    target.colorspace_settings.name = "Non-Color"

    me = bpy.data.meshes.new("bake_plane")
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in ((-0.5, -0.5, 0), (0.5, -0.5, 0), (0.5, 0.5, 0), (-0.5, 0.5, 0))]
    f = bm.faces.new(vs)
    uvl = bm.loops.layers.uv.new("UVMap")
    for loop, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop[uvl].uv = uv
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("bake_plane", me)
    bpy.context.scene.collection.objects.link(ob)

    mat = bpy.data.materials.new("bake_mat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    ht = nt.nodes.new("ShaderNodeTexImage")
    ht.image = himg
    ht.interpolation = "Cubic"
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    nt.links.new(ht.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    tgt = nt.nodes.new("ShaderNodeTexImage")
    tgt.image = target
    nt.nodes.active = tgt
    me.materials.append(mat)

    for o in bpy.context.scene.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    scn.cycles.device = "CPU"
    scn.cycles.samples = 4
    scn.render.bake.margin = 0
    scn.render.bake.normal_space = "TANGENT"
    bpy.ops.object.bake(type="NORMAL")
    target.pack()

    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.meshes.remove(me)
    bpy.data.materials.remove(mat)
    bpy.data.images.remove(himg)
    return target


def build_texture_set(prefix, fields, size_alb, size_nrm, size_mr, strength, distance):
    base, rough, metal, height = fields
    alb = np_to_image(prefix + "_albedo", np.flipud(downsample(base, size_alb)), "sRGB")
    mr = np.stack([np.ones_like(rough), np.clip(rough, 0.04, 1.0), np.clip(metal, 0, 1)], axis=-1)
    mri = np_to_image(prefix + "_rough_metal", np.flipud(downsample(mr, size_mr)), "Non-Color")
    nrm = bake_normal(prefix + "_normal", np.flipud(downsample(height, size_nrm)), size_nrm, strength, distance)
    return alb, mri, nrm


def pbr_material(name, imgs, color_factor=(1, 1, 1), normal_strength=1.0):
    alb, mr, nrm = imgs
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    ta = nt.nodes.new("ShaderNodeTexImage")
    ta.image = alb
    if color_factor != (1, 1, 1):
        mixn = nt.nodes.new("ShaderNodeMix")
        mixn.data_type = "RGBA"
        mixn.blend_type = "MULTIPLY"
        mixn.inputs["Factor"].default_value = 1.0
        nt.links.new(ta.outputs["Color"], mixn.inputs["A"])
        mixn.inputs["B"].default_value = (*color_factor, 1.0)
        nt.links.new(mixn.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])
    tm = nt.nodes.new("ShaderNodeTexImage")
    tm.image = mr
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = nrm
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = normal_strength
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


# ---------------------------------------------------------------------------
# Mesh construction helpers
# ---------------------------------------------------------------------------
class Builder:
    """Accumulates geometry for one mesh with per-face UV projection rules."""

    def __init__(self):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")

    def face(self, pts, uvs=None, smooth=False):
        vs = [self.bm.verts.new(p) for p in pts]
        f = self.bm.faces.new(vs)
        f.normal_update()
        f.smooth = smooth
        if uvs is not None:
            for loop, uv in zip(f.loops, uvs):
                loop[self.uv].uv = uv
        else:
            f.tag = True  # box-project later
        return f

    def box(self, x0, x1, y0, y1, z0, z1, bottom=False, top=True, chamfer=0.0):
        c = chamfer
        if c > 0:
            lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
            mid = [(x0, y0, z1 - c), (x1, y0, z1 - c), (x1, y1, z1 - c), (x0, y1, z1 - c)]
            hi = [(x0 + c, y0 + c, z1), (x1 - c, y0 + c, z1), (x1 - c, y1 - c, z1), (x0 + c, y1 - c, z1)]
            for i in range(4):
                j = (i + 1) % 4
                self.face([lo[i], lo[j], mid[j], mid[i]])
                self.face([mid[i], mid[j], hi[j], hi[i]])
            if top:
                self.face(hi)
            if bottom:
                self.face(list(reversed(lo)))
            return
        lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
        hi = [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        for i in range(4):
            j = (i + 1) % 4
            self.face([lo[i], lo[j], hi[j], hi[i]])
        if top:
            self.face(hi)
        if bottom:
            self.face(list(reversed(lo)))

    def lathe(self, profile, segs, center=(0.0, 0.0), radial=None, tile=1.0, smooth=True,
              phase=0.0, cap_top=False, cap_bottom=False):
        """profile: [(r, z)] ordered bottom->outside->top so faces point outward."""
        cx, cy = center
        rings = []
        for j, (r, z) in enumerate(profile):
            ring = []
            for i in range(segs):
                a = phase + 2 * math.pi * i / segs
                rr = r * (radial(j, i, a) if radial else 1.0)
                ring.append((cx + rr * math.cos(a), cy + rr * math.sin(a), z))
            rings.append(ring)
        rep = max(1, round(2 * math.pi * max(p[0] for p in profile) / tile))
        for j in range(len(profile) - 1):
            za, zb = profile[j][1], profile[j + 1][1]
            for i in range(segs):
                k = (i + 1) % segs
                u0 = rep * i / segs
                u1 = rep * (i + 1) / segs
                self.face([rings[j][i], rings[j][k], rings[j + 1][k], rings[j + 1][i]],
                          [(u0, za / tile), (u1, za / tile), (u1, zb / tile), (u0, zb / tile)], smooth)
        if cap_top:
            r, z = profile[-1]
            self.face(list(rings[-1]))
        if cap_bottom:
            self.face(list(reversed(rings[0])))

    def finish(self, name, mat, tile=1.0, sharp_deg=50.0):
        bm = self.bm
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bm.normal_update()
        for f in bm.faces:
            if f.tag:
                n = f.normal
                ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
                for loop in f.loops:
                    co = loop.vert.co
                    if az >= ax and az >= ay:
                        uv = (co.x / tile, co.y / tile)
                    elif ax >= ay:
                        uv = (co.y / tile, co.z / tile)
                    else:
                        uv = (co.x / tile, co.z / tile)
                    loop[self.uv].uv = uv
                f.tag = False
        lim = math.cos(math.radians(sharp_deg))
        for e in bm.edges:
            if len(e.link_faces) == 2:
                a, b = e.link_faces
                e.smooth = a.normal.dot(b.normal) > lim and a.smooth and b.smooth
            else:
                e.smooth = False
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat)
        return me


def place(name, mesh, loc=(0, 0, 0), rot_z=0.0):
    ob = bpy.data.objects.new(name, mesh)
    ob.location = loc
    ob.rotation_euler = (0, 0, rot_z)
    bpy.context.scene.collection.objects.link(ob)
    return ob


# ---------------------------------------------------------------------------
# Dimensions (metres, 1:4 of the excavated Hellenistic plan)
# ---------------------------------------------------------------------------
Z_PLINTH = 0.16
STEP_RISE, STEP_TREAD, N_STEPS = 0.065, 0.1, 13
Z_STYL = Z_PLINTH + N_STEPS * STEP_RISE           # stylobate top
SX, SY = 6.2, 12.8                                # stylobate half extents
FRONT_X = [-5.75, -4.30, -2.75, -1.10, 1.10, 2.75, 4.30, 5.75]
FLANK_N = 21
Y_OUT = 12.35
FLANK_DY = 2 * Y_OUT / (FLANK_N - 1)
X_IN = 4.30
Y_IN = Y_OUT - FLANK_DY
COL_H = 4.2
R_BOT, R_TOP = 0.215, 0.182
Z_ARCH = Z_STYL + COL_H                            # architrave soffit
CELLA_X = 3.4
WALL_T = 0.35
ANTA_Y = 9.75
DOOR_WALL_Y = 6.4
REAR_WALL_Y = -7.9
PITCH = math.radians(14.0)
OPENINGS = ((0.0, 0.46, 0.72), (-2.2, 0.26, 0.40), (2.2, 0.26, 0.40))   # (centre x, half width, height)


def spiral_ridge(b, cx, cz, face_y, outward, r0, turns, segs, hand):
    """Raised spiral (volute) ridge on a plane y = face_y facing `outward` (+1/-1)."""
    k = math.log(5.0) / (turns * 2 * math.pi)
    pts = []
    for i in range(segs + 1):
        t = i / segs * turns * 2 * math.pi
        r = r0 * math.exp(-k * t)
        a = hand * (t + math.pi * 0.5)
        dx, dz = math.cos(a), math.sin(a)
        w = 0.22 * r
        h = 0.018 * (r / r0) + 0.006
        pts.append(((cx + (r + w) * dx, cz + (r + w) * dz),
                    (cx + r * dx, cz + r * dz, h),
                    (cx + (r - w) * dx, cz + (r - w) * dz)))
    ys = face_y - outward * 0.003
    for i in range(segs):
        o0, c0, n0 = pts[i]
        o1, c1, n1 = pts[i + 1]
        yc0 = face_y + outward * c0[2]
        yc1 = face_y + outward * c1[2]
        faces = [
            [(o0[0], ys, o0[1]), (o1[0], ys, o1[1]), (c1[0], yc1, c1[1]), (c0[0], yc0, c0[1])],
            [(c0[0], yc0, c0[1]), (c1[0], yc1, c1[1]), (n1[0], ys, n1[1]), (n0[0], ys, n0[1])],
        ]
        for q in faces:
            f = b.face(q, smooth=True)
            if f.normal.y * outward < 0:
                f.normal_flip()


def column_mesh(name, mat, gold, glaze, relief, full=True, caelata=False, segs_shaft=48):
    b = Builder()
    tile = 0.9
    # square plinth of the Ephesian base
    b.box(-0.30, 0.30, -0.30, 0.30, -0.012, 0.07)
    # spira + torus
    b.lathe([(0.285, 0.06), (0.290, 0.115), (0.262, 0.175), (0.205, 0.225)], 10,
            tile=tile, phase=math.pi / 10)
    z_shaft0 = 0.21
    z_shaft1 = 3.88
    if caelata:
        # Eight radiating sectors for the procession on the lower drums.
        # Relief varies at the hip and shoulder. Bake the smaller folds and
        # gestures in tangent space at one continuous turn per drum.
        courses=[(.212,.20),(.254,.274),(.245,.506),(.256,.812),(.205,.99)]
        start=len(b.bm.faces)
        b.lathe(courses,24,tile=1.58,radial=lambda j,i,a:
                1.0+(.068*math.cos(a*8+math.pi) if j in (1,2,3) else 0.))
        for f in list(b.bm.faces)[start:]:
            f.material_index=3
            for loop in f.loops:
                loop[b.uv].uv.y=(loop.vert.co.z-.20)/.79
        z_shaft0 = 0.95
    # fluted shaft (24 flutes; alternate fillet/flute vertices, smooth shaded)
    ring0, ring1 = [], []
    r0 = R_BOT - (R_BOT - R_TOP) * (z_shaft0 - 0.21) / (z_shaft1 - 0.21)
    for i in range(segs_shaft):
        a = 2 * math.pi * i / segs_shaft
        d = 1.0 if i % 2 == 0 else 0.905
        ring0.append((r0 * d * math.cos(a), r0 * d * math.sin(a), z_shaft0))
        ring1.append((R_TOP * d * math.cos(a), R_TOP * d * math.sin(a), z_shaft1))
    rep = 1
    for i in range(segs_shaft):
        k = (i + 1) % segs_shaft
        u0, u1 = rep * i / segs_shaft, rep * (i + 1) / segs_shaft
        b.face([ring0[i], ring0[k], ring1[k], ring1[i]],
               [(u0, z_shaft0 / 1.4), (u1, z_shaft0 / 1.4), (u1, z_shaft1 / 1.4), (u0, z_shaft1 / 1.4)], smooth=True)
    # echinus with egg moulding
    b.lathe([(0.170, 3.86), (0.222, 3.93), (0.208, 3.985)], 12, tile=tile,
            radial=lambda j, i, a: (1.06 if (i % 2 == 0 and j == 1) else 1.0), phase=math.pi / 12, cap_top=True)
    # volute band (canalis)
    b.box(-0.30, 0.30, -0.15, 0.15, 3.93, 4.10)
    # bolsters (pulvini), lathe about the Y axis, with spiral volutes on each face
    for sx in (-1, 1):
        cxv = sx * 0.30
        czv = 4.00
        if full:
            prof = [(0.100, -0.16), (0.076, 0.0), (0.100, 0.16)]
            segs = 10
        else:
            prof = [(0.100, -0.16), (0.080, 0.0), (0.100, 0.16)]
            segs = 8
        sub = Builder()
        sub.lathe(prof, segs, tile=tile, cap_top=True, cap_bottom=True)
        bm2 = sub.bm
        bmesh.ops.rotate(bm2, verts=bm2.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(-math.pi / 2, 3, "X"))
        bmesh.ops.translate(bm2, verts=bm2.verts, vec=(cxv, 0.0, czv))
        # copy faces into the main builder
        for f in bm2.faces:
            nf = b.face([tuple(v.co) for v in f.verts],
                        [tuple(l[sub.uv].uv) for l in f.loops], smooth=f.smooth)
        bm2.free()
        if full:
            for outward in (-1, 1):
                spiral_ridge(b, cxv, czv, outward * 0.16, outward, 0.080, 1.6, 10, -sx * outward)
    # abacus
    b.box(-0.30, 0.30, -0.20, 0.20, 4.09, 4.212, chamfer=0.015, top=False)
    # Gilded edges stand proud of a deep blue volute band.
    for f in b.bm.faces:
        x,y,z=f.calc_center_median()
        if z>4.093 or .114<z<.171 or 3.854<z<3.943:
            f.material_index=1
        if 3.892<z<4.092 and abs(x)>.231:
            f.material_index=1 if abs(y)>.16 else 2
    mesh=b.finish(name, mat, tile=tile)
    for m in (gold,glaze,relief):
        mesh.materials.append(m)
    return mesh


def sweep_rect(b, hx, hy, profile, tile):
    """Sweep a closed (d, z) profile around a rectangle of half extents hx, hy with mitred corners."""
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    rings = []
    for d, z in profile:
        rings.append([(sx * (hx + d), sy * (hy + d), z) for sx, sy in corners])
    n = len(profile)
    for j in range(n):
        jn = (j + 1) % n
        for i in range(4):
            k = (i + 1) % 4
            b.face([rings[j][i], rings[j][k], rings[jn][k], rings[jn][i]])


def drapery_fields(size):
    """Wrapped drapery and individually posed figures carved into one drum."""
    u,v=uv_grid(size)
    x=u*8-np.floor(u*8)-.5
    i=np.floor(u*8)
    y=(1.-v)*3.65
    bias=np.sin(i*1.71+.28)
    stance=(i%2)*2-1
    # Knees flex toward the next figure in the procession.
    def stroke(x0,y0,x1,y1,r):
        dx,dy=x1-x0,y1-y0
        t=np.clip(((x-x0)*dx+(y-y0)*dy)/(dx*dx+dy*dy+1e-7),0.,1.)
        return np.sqrt(np.maximum(0.,1.-((x-x0-dx*t)**2+(y-y0-dy*t)**2)/(r*r)))
    def oval(x0,y0,rx,ry):
        return np.sqrt(np.maximum(0.,1.-((x-x0)/rx)**2-((y-y0)/ry)**2))
    centre=.082*bias*np.cos(1.681*y)
    hip=.052*bias
    feet=.106*stance
    leg=stroke(hip,1.628,.176*stance,.985,.137)
    leg=np.maximum(leg,stroke(.176*stance,.985,feet,.553,.106))
    leg=np.maximum(leg,stroke(hip,1.648,-.11*stance,.55,.109))
    feet=np.maximum(stroke(feet,.536,.238*stance,.524,.058),stroke(-.11*stance,.523,-.226*stance,.503,.053))
    head=oval(.048*stance,2.921,.166,.215)
    locks=oval(-.009*stance,3.027,.196,.119)
    curls=oval(-.113*stance,2.971,.087,.102)
    locks=np.maximum(locks,np.maximum(curls,oval(-.194*stance,3.046,.089,.073)))
    locks*=.99+.155*np.sin(83.*x+31.*y+np.sin(83.*y))
    throat=stroke(.06*stance,2.841,0.,2.559,.116)
    head=np.maximum.reduce((head,1.014*locks,throat*.821,stroke(.17*stance,2.972,.216*stance,2.906,.031)))
    head+=.131*oval(.147*stance,2.961,.067,.023)-.237*oval(.131*stance,2.924,.049,.021)
    head+=.168*oval(.165*stance,2.857,.041,.021)
    head-=.138*oval(.171*stance,2.833,.042,.012)
    head=np.maximum(head,.751*oval(.118*stance,2.807,.063,.077))
    head+=.287*oval(-.066*stance,2.916,.024,.044)
    head+=.198*oval(.015*stance,3.069,.178,.023)
    arms=np.zeros_like(x)
    mantle=np.zeros_like(x)
    for side in (-1.,1.):
        # Wrist and elbow displacements distinguish adjacent figures.
        ey=2.197+.243*np.cos(i*3.8+side)
        wy=ey+.34*np.sin(i*2.65+side)
        wx=side*(.321+.091*np.cos(i*2.13+side))
        arms=np.maximum(arms,stroke(side*.163,2.52,side*.327,ey,.078))
        arms=np.maximum(arms,stroke(side*.324,ey,wx,wy,.044))
        arms=np.maximum(arms,stroke(side*.324,ey,side*.189+.421*wx,.584*ey+.416*wy,.059))
        hands=oval(wx,wy,.044,.077)
        hands+=.217*oval(wx-side*.045,wy+.011,.017,.036)
        arms=np.maximum(arms,hands)
        sleeve=oval(side*.198,2.426,.144,.191)
        sleeve=np.maximum(sleeve,.851*stroke(side*.194,2.491,side*.304,ey+.052,.099))
        mantle=np.maximum(mantle,sleeve*(.991+.132*np.sin(47.*(x+.383*y))))
    bodice=oval(.028*bias,2.344,.235,.323)
    seam=2.43-.27*x*stance+.165*x*x
    bodice*=1.+.127*np.sin(42.*(y-seam))
    bodice=np.maximum(bodice,oval(.024*bias,2.081,.194,.249))
    bodice=np.maximum(bodice,.914*mantle)
    cloak=oval(centre,1.704,.257,.593)
    cloak*=.951+.183*np.sin(36.*(y+.393*x*stance-.611*x*x))
    folds=x-.078*stance*np.sin(1.73*y)-.052*bias*np.sin(4.11*y)
    skirt_width=.218+.134*smoothstep(1.73,.55,y)
    folds_width=(1.-smoothstep(skirt_width-.078,skirt_width+.018,abs(folds)))
    folds_wave=.167*np.sin(43.*folds+1.75*y)+.047*np.cos(81.*folds-1.481*y)
    skirt=folds_width*(.847+folds_wave)*smoothstep(.536,.626,y+.033*np.cos(22.*x))*(1.-smoothstep(1.584,1.989,y))
    robe=np.maximum.reduce((bodice,cloak,skirt,.733*leg,.895*feet))
    sash=stroke(-.205*stance,2.547,.204*stance,1.669,.063)
    robe+=.216*sash+.144*np.cos(38.*(y+.181*x*x-.179*x*stance))*sash
    robe+=.152*folds_width*np.exp(-((y-.689+.033*np.cos(22.*x))/.027)**2)
    robe+=.196*oval(.014*bias,1.956,.224,.026)
    relief=np.maximum.reduce((head,.9*arms,robe))
    shelf=np.maximum(smoothstep(.436,.406,y),smoothstep(3.221,3.254,y))
    edge=np.maximum(np.exp(-((y-.344)/.043)**2),np.exp(-((y-3.315)/.045)**2))
    grain=fbm(size,27,4,np.random.default_rng(SEED+14))
    h=np.maximum(.88*relief,.542*shelf+.33*edge)+.043*grain
    tone=np.clip(.124+relief*.99+shelf*.836+.055*grain,0.,1.)
    base=mix(rgb((115,95,78)),rgb((218,200,173)),tone)
    base*=.89+.128*grain[...,None]
    base*=1.-.52*cavity(h,2)[...,None]
    rough=.597+.124*grain-.061*h
    return base,rough,np.zeros_like(h),h


def key_fields(size):
    """A continuous fret following the four fascias, with a raised ochre border."""
    u,v=uv_grid(size)
    path=[(-.25,.146),(.805,.146),(.805,.664),(.388,.664),(.388,.491),
          (.583,.491),(.583,.326),(.185,.326),(.185,.852),(1.25,.852)]
    field=np.ones_like(u)
    for (x0,y0),(x1,y1) in zip(path,path[1:]):
        uu=np.clip(u,min(x0,x1),max(x0,x1))
        vv=np.clip(v,min(y0,y1),max(y0,y1))
        field=np.minimum(field,np.hypot(u-uu,v-vv))
    paint=1.-smoothstep(.036,.051,field)
    rim=smoothstep(.46,.477,abs(v-.5))
    grain=fbm(size,15,3,np.random.default_rng(SEED+21))
    h=.314*paint+.58*rim+.07*grain
    base=mix(rgb((15,46,66)),rgb((218,171,93)),paint)
    base=mix(base,rgb((145,48,18)),rim)
    base*=.779+.29*grain[...,None]
    return base,.469+.17*grain-.073*paint,.295*paint,h


def polychromy(marble):
    glaze=pbr_material("Egyptian blue on lime",marble,(.014,.107,.21),.68)
    glaze.node_tree.nodes["Principled BSDF"].inputs["Coat Weight"].default_value=.107
    colour,rough,metal,height=bronze_fields(256)
    colour=.73*colour+.27*rgb((154,117,66))
    gold_maps=build_texture_set("gilding",(colour*rgb((255,209,131))*1.836,
                rough*.71,metal*.978,height),256,256,128,.483,.0037)
    gold=pbr_material("Fire gilt bronze",gold_maps)
    gold.node_tree.nodes["Principled BSDF"].inputs["Coat Weight"].default_value=.262
    carving=pbr_material("Marble procession",build_texture_set("procession",drapery_fields(768),
                  768,768,256,.877,.0145))
    wave=pbr_material("Painted Greek key",build_texture_set("fret",key_fields(256),
                  256,256,128,.82,.004))
    return glaze,gold,carving,wave


def color_entablature(mesh,glaze,gold,red,wave):
    for mat in (glaze,gold,red,wave):
        mesh.materials.append(mat)
    uv=mesh.uv_layers.active
    for f in mesh.polygons:
        x,y,z=f.center
        t=z-Z_ARCH
        if max(abs(x)-FRONT_X[-1],abs(y)-Y_OUT)<.15:
            continue
        if .12<t<.38 and abs(f.normal.z)<.23:
            f.material_index=4
            hx,hy=FRONT_X[-1]+.25,Y_OUT+.25
            for li in f.loop_indices:
                p=mesh.vertices[mesh.loops[li].vertex_index].co
                # Whole repeats along each side. V follows both stepped levels.
                a=(p.x+hx)*round(2*hx/.382)/(2*hx) if abs(f.normal.y)>.7 else (p.y+hy)*round(2*hy/.382)/(2*hy)
                uv.data[li].uv=(a,(p.z-Z_ARCH-.12)/.26)
        elif .445<t<.61 or t<.12:
            f.material_index=1
        elif .609<t<.764:
            f.material_index=3
        elif .772<t<.895 or .38<t<.43:
            f.material_index=2


def bees(gold,red,base):
    # Two contrasting lips along the marble raking cornice.
    for material,offset,height in ((gold,.046,.046),(red,.137,.042)):
        rock=Builder()
        x_end=FRONT_X[-1]+.642
        for sx in (-1,1):
            for sy in (-1,1):
                y0=sy*(Y_OUT+.653)
                y1=sy*(Y_OUT+.715)
                ridge=Z_ARCH+.88+x_end*math.tan(PITCH)-offset
                zz=Z_ARCH+.88-offset
                pts=[(0,ridge),(sx*x_end,zz)]
                rows=[[(x,y,z+h) for y,h in ((y0,0),(y1,0),(y1,height),(y0,height))] for x,z in pts]
                for j in range(4):
                    k=(j+1)%4
                    face=rock.face([rows[0][j],rows[1][j],rows[1][k],rows[0][k]])
                    if sx*sy>0:
                        face.normal_flip()
                end=rock.face(rows[1])
                if end.normal.x*sx<0:
                    end.normal_flip()
        place("Raking fillet",rock.finish("raking fillet",material,tile=.764))
    # Coin-inspired bees on the tympana, raised in faceted relief.
    b=Builder()
    for sy in (-1.,1.):
        for sx in (-1.,1.):
            cx=sx*1.273
            cy=sy*(Y_OUT+.266)
            z=base+.42
            def emboss(ring):
                centre=(sum(x for x,y in ring)/len(ring),sum(y for x,y in ring)/len(ring))
                for p,q in zip(ring,ring[1:]+ring[:1]):
                    f=b.face([(cx+p[0],cy,z+p[1]),(cx+q[0],cy,z+q[1]),
                            (cx+centre[0],cy+sy*.118,z+centre[1])])
                    if f.normal.y*sy<0:
                        f.normal_flip()
            emboss([(-.101,.155),(.101,.155),(.113,.03),(.07,-.178),(0.,-.269),(-.07,-.178),(-.113,.03)])
            emboss([(-.11,.132),(.11,.132),(.105,.233),(0.,.301),(-.105,.233)])
            for s in (-1.,1.):
                emboss([(s*x,h) for x,h in ((.06,.076),(.267,.267),(.415,.295),(.486,.225),(.38,.12),(.165,.021))])
                emboss([(s*x,h) for x,h in ((.068,.041),(.33,.071),(.384,.018),(.253,-.093),(.14,-.074))])
            for s in (-1,1):
                emboss([(s*x,h) for x,h in ((.025,.226),(.147,.338),(.198,.344),(.061,.21))])
    place("Ephesian bees",b.finish("bees",gold,tile=.527))


def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.unit_settings.system = "METRIC"

    # ----- materials (procedural tileable fields, Cycles-baked normal relief)
    marble_imgs = build_texture_set("marble", marble_fields(1024), 1024, 512, 256, 1.0, 0.004)
    ashlar_imgs = build_texture_set("ashlar", ashlar_fields(1024), 512, 512, 256, 1.0, 0.006)
    terra_imgs = build_texture_set("terracotta", terracotta_fields(768,18,9), 768, 768, 256, 1.0, 0.008)
    basalt_imgs = build_texture_set("basalt", basalt_fields(512), 512, 256, 128, 1.0, 0.004)
    bronze_imgs = build_texture_set("bronze", bronze_fields(256), 256, 256, 128, 0.8, 0.003)
    M_MARBLE = pbr_material("Weathered Marble", marble_imgs)
    M_ASHLAR = pbr_material("Marble Ashlar", ashlar_imgs)
    M_TERRA = pbr_material("Terracotta Tiles", terra_imgs)
    M_BASALT = pbr_material("Dark Basalt", basalt_imgs)
    M_BRONZE = pbr_material("Aged Bronze", bronze_imgs)
    M_VOID = pbr_material("Shadowed Recess", basalt_imgs, color_factor=(0.22, 0.21, 0.2), normal_strength=0.3)

    M_GLAZE,M_GOLD,M_CARVING,M_WAVE=polychromy(marble_imgs)
    M_BRONZE.node_tree.nodes["Principled BSDF"].inputs["Coat Weight"].default_value=.121

    # ----- display plinth (dark basalt) with chamfered top edge
    b = Builder()
    b.box(-7.8, 7.8, -14.4, 14.4, 0.0, Z_PLINTH, bottom=True, chamfer=0.04)
    place("Basalt Plinth", b.finish("plinth", M_BASALT, tile=2.0))

    # ----- 13-step crepidoma (nested chamfered courses, bottoms sunk into the plinth)
    b = Builder()
    ch = 0.012
    for i in range(N_STEPS):
        ext = (N_STEPS - 1 - i) * STEP_TREAD
        ztop = Z_PLINTH + (i + 1) * STEP_RISE
        last = i == N_STEPS - 1
        b.box(-(SX + ext), SX + ext, -(SY + ext), SY + ext, Z_PLINTH - 0.04 + i * STEP_RISE, ztop,
              chamfer=ch, top=last)
        if not last:
            # exposed tread only: annulus from the chamfer edge in to just under the next riser
            ox, oy = SX + ext - ch, SY + ext - ch
            ix, iy = SX + ext - STEP_TREAD - 0.01, SY + ext - STEP_TREAD - 0.01
            o = [(-ox, -oy, ztop), (ox, -oy, ztop), (ox, oy, ztop), (-ox, oy, ztop)]
            n_ = [(-ix, -iy, ztop), (ix, -iy, ztop), (ix, iy, ztop), (-ix, iy, ztop)]
            for k in range(4):
                kk = (k + 1) % 4
                b.face([o[k], o[kk], n_[kk], n_[k]])
    place("Crepidoma", b.finish("crepidoma", M_ASHLAR, tile=1.2))

    # ----- columns (shared meshes, instanced)
    col_full = column_mesh("ionic_column", M_MARBLE, M_GOLD, M_GLAZE, M_CARVING, full=True)
    col_simple = column_mesh("ionic_column_inner", M_MARBLE, M_GOLD, M_GLAZE, M_CARVING, full=False)
    col_cael = column_mesh("ionic_column_caelata", M_MARBLE, M_GOLD, M_GLAZE, M_CARVING, full=True, caelata=True)
    z0 = Z_STYL
    n = 0

    def col(mesh, x, y):
        nonlocal n
        n += 1
        # Turn flank capitals so that the scrolls face out into the light.
        side = abs(x) in (FRONT_X[-1], X_IN) and abs(y)<(Y_OUT if abs(x)==FRONT_X[-1] else Y_IN)-.03
        place(f"Column {n:03d}",mesh,(x,y,z0),rot_z=math.pi*.5 if side else 0.)

    flank_y = [-Y_OUT + i * FLANK_DY for i in range(FLANK_N)]
    for x in FRONT_X:                      # outer fronts (east sculpted, west sculpted)
        col(col_cael, x, Y_OUT)
        col(col_cael, x, -Y_OUT)
    for y in flank_y[1:-1]:                # outer flanks
        col(col_full, -FRONT_X[-1], y)
        col(col_full, FRONT_X[-1], y)
    for x in FRONT_X[1:-1]:                # inner front rows
        col(col_cael if abs(x) < 5 else col_full, x, Y_IN)
        col(col_full, x, -Y_IN)
    for y in flank_y[2:-2]:                # inner flanks
        col(col_simple, -X_IN, y)
        col(col_simple, X_IN, y)
    for y in (9.3, 7.85):                  # deep pronaos, two rows of four
        for x in (-2.75, -1.10, 1.10, 2.75):
            col(col_full, x, y)
    for x in (-1.10, 1.10):                # opisthodomos, distyle in antis
        col(col_full, x, -9.3)

    # ----- cella walls, antae, door wall, rear wall
    b = Builder()
    zb, zt = Z_STYL - 0.02, Z_ARCH + 0.42
    for sx in (-1, 1):
        x0, x1 = sorted((sx * CELLA_X, sx * (CELLA_X - WALL_T)))
        b.box(x0, x1, -ANTA_Y, ANTA_Y, zb, zt)
    # front door wall with a 1.4 x 3.0 m opening
    dw, dh = 0.70, 3.0
    yb0, yb1 = DOOR_WALL_Y - WALL_T, DOOR_WALL_Y
    b.box(-(CELLA_X - WALL_T) - 0.01, -dw, yb0, yb1, zb, zt)
    b.box(dw, CELLA_X - WALL_T + 0.01, yb0, yb1, zb, zt)
    b.box(-dw - 0.01, dw + 0.01, yb0, yb1, Z_STYL + dh, zt)
    b.box(-(CELLA_X - WALL_T) - 0.01, CELLA_X - WALL_T + 0.01, REAR_WALL_Y, REAR_WALL_Y + WALL_T, zb, zt)
    place("Cella Walls", b.finish("cella", M_ASHLAR, tile=1.2))

    # antae capitals, door frame, threshold (marble)
    b = Builder()
    for sx in (-1, 1):
        for sy in (-1, 1):
            xo = sx * CELLA_X
            xi = sx * (CELLA_X - WALL_T)
            x0, x1 = sorted((xo + sx * 0.04, xi - sx * 0.04))
            y0, y1 = sorted((sy * (ANTA_Y + 0.04), sy * (ANTA_Y - 0.55)))
            b.box(x0, x1, y0, y1, Z_STYL - 0.01, Z_STYL + 0.16, chamfer=0.02)
            b.box(x0, x1, y0, y1, Z_ARCH - 0.28, Z_ARCH + 0.01, chamfer=0.03)
    # door frame (moulded architrave around the doorway)
    fy0, fy1 = DOOR_WALL_Y - 0.02, DOOR_WALL_Y + 0.07
    b.box(-dw - 0.16, -dw + 0.02, fy0, fy1, Z_STYL - 0.01, Z_STYL + dh + 0.02)
    b.box(dw - 0.02, dw + 0.16, fy0, fy1, Z_STYL - 0.01, Z_STYL + dh + 0.02)
    b.box(-dw - 0.22, dw + 0.22, fy0, fy1 + 0.03, Z_STYL + dh - 0.02, Z_STYL + dh + 0.2, chamfer=0.02)
    b.box(-dw - 0.3, dw + 0.3, fy0 - 0.02, fy1 + 0.1, Z_STYL + dh + 0.2, Z_STYL + dh + 0.3, chamfer=0.03)
    b.box(-dw - 0.02, dw + 0.02, DOOR_WALL_Y - WALL_T - 0.01, fy1 + 0.04, Z_STYL - 0.01, Z_STYL + 0.04)
    place("Antae and Door Frame", b.finish("antae", M_MARBLE, tile=0.9))

    # bronze door leaves with raised panels
    b = Builder()
    ydoor = DOOR_WALL_Y - 0.17
    b.box(-dw - 0.01, dw + 0.01, ydoor - 0.06, ydoor, Z_STYL + 0.03, Z_STYL + dh + 0.01)
    for sx in (-1, 1):
        for zr in (0.25, 1.15, 2.05):
            x0, x1 = sorted((sx * 0.08, sx * 0.62))
            b.box(x0, x1, ydoor - 0.02, ydoor + 0.035, Z_STYL + zr, Z_STYL + zr + 0.75, chamfer=0.02)
        for zr in (0.2, 0.95, 1.85, 2.75):   # studs bands
            x0, x1 = sorted((sx * 0.06, sx * 0.66))
            b.box(x0, x1, ydoor - 0.02, ydoor + 0.02, Z_STYL + zr, Z_STYL + zr + 0.05)
    b.box(-0.03, 0.03, ydoor - 0.02, ydoor + 0.05, Z_STYL + 0.05, Z_STYL + dh - 0.02)
    place("Bronze Doors", b.finish("doors", M_BRONZE, tile=0.8))

    # ----- outer entablature: three-fascia architrave, frieze with dentils, corona, sima
    prof = [(-0.25, Z_ARCH), (0.22, Z_ARCH), (0.22, Z_ARCH + 0.12), (0.24, Z_ARCH + 0.12),
            (0.24, Z_ARCH + 0.25), (0.26, Z_ARCH + 0.25), (0.26, Z_ARCH + 0.38), (0.31, Z_ARCH + 0.44),
            (0.27, Z_ARCH + 0.46), (0.27, Z_ARCH + 0.60), (0.55, Z_ARCH + 0.60), (0.55, Z_ARCH + 0.75),
            (0.58, Z_ARCH + 0.78), (0.62, Z_ARCH + 0.86), (0.62, Z_ARCH + 0.90), (-0.40, Z_ARCH + 0.90)]
    b = Builder()
    sweep_rect(b, FRONT_X[-1], Y_OUT, prof, 1.0)
    # inner architrave on the inner ring and pronaos / opisthodomos beams
    b.box(-X_IN - 0.22, X_IN + 0.22, Y_IN - 0.22, Y_IN + 0.22, Z_ARCH, Z_ARCH + 0.42, bottom=True)
    b.box(-X_IN - 0.22, X_IN + 0.22, -Y_IN - 0.22, -Y_IN + 0.22, Z_ARCH, Z_ARCH + 0.42, bottom=True)
    for sx in (-1, 1):
        x0, x1 = sorted((sx * (X_IN - 0.22), sx * (X_IN + 0.22)))
        b.box(x0, x1, -Y_IN + 0.2, Y_IN - 0.2, Z_ARCH, Z_ARCH + 0.42, bottom=True)
    for y in (9.3, 7.85, -9.3):
        b.box(-CELLA_X + 0.02, CELLA_X - 0.02, y - 0.2, y + 0.2, Z_ARCH, Z_ARCH + 0.42, bottom=True)
    fascia=b.finish("entablature",M_MARBLE,tile=1.4)
    color_entablature(fascia,M_GLAZE,M_GOLD,M_TERRA,M_WAVE)
    place("Entablature",fascia)

    # dentil course
    b = Builder()
    zd0, zd1 = Z_ARCH + 0.475, Z_ARCH + 0.61
    step = 0.24
    hx, hy = FRONT_X[-1] + 0.27, Y_OUT + 0.27
    for axis_len, fixed, along_x in ((hx, hy, True), (hy, hx, False)):
        nd = int(2 * axis_len / step)
        for i in range(nd + 1):
            c = -axis_len + 0.06 + i * (2 * axis_len - 0.12) / nd
            for s in (-1, 1):
                if along_x:
                    x0, x1 = c - 0.045, c + 0.045
                    y0, y1 = sorted((s * (fixed - 0.01), s * (fixed + 0.07)))
                else:
                    y0, y1 = c - 0.045, c + 0.045
                    x0, x1 = sorted((s * (fixed - 0.01), s * (fixed + 0.07)))
                b.box(x0, x1, y0, y1, zd0, zd1, top=False, bottom=True)
    # Omit the hidden rear faces where dentils meet the wall.
    hidden=[f for f in b.bm.faces if abs(f.normal.z)<.1 and
        (abs(f.normal.x)>.9 and abs(abs(f.calc_center_median().x)-hx+.01)<1e-4 or
         abs(f.normal.y)>.9 and abs(abs(f.calc_center_median().y)-hy+.01)<1e-4)]
    bmesh.ops.delete(b.bm,geom=hidden,context="FACES")
    place("Dentils", b.finish("dentils", M_GOLD, tile=0.8))

    # pteron ceiling (coffered slabs read through the ashlar map)
    b = Builder()
    b.box(-FRONT_X[-1] - 0.2, FRONT_X[-1] + 0.2, -Y_OUT - 0.2, Y_OUT + 0.2, Z_ARCH + 0.38, Z_ARCH + 0.52, bottom=True,
          top=False)
    place("Ceiling", b.finish("ceiling", M_ASHLAR, tile=1.2))

    # ----- roof
    z_eave = Z_ARCH + 0.88
    x_eave = FRONT_X[-1] + 0.64
    z_ridge = z_eave + x_eave * math.tan(PITCH)
    y_roof = Y_OUT + 0.24
    b = Builder()
    slope_len = math.hypot(x_eave, z_ridge - z_eave)
    for sx in (-1, 1):
        pts = [(sx * x_eave, -y_roof, z_eave), (sx * x_eave, y_roof, z_eave), (0, y_roof, z_ridge), (0, -y_roof, z_ridge)]
        uvs = [(-y_roof / 3.15, slope_len / 3.15), (y_roof / 3.15, slope_len / 3.15), (y_roof / 3.15, 0), (-y_roof / 3.15, 0)]
        if sx < 0:
            pts = list(reversed(pts))
            uvs = list(reversed(uvs))
        b.face(pts, uvs)
    # imbrices (cover tiles) running down the slope
    imb_step = 0.35
    n_imb = int(2 * y_roof / imb_step)
    nx = math.sin(PITCH)
    nz = math.cos(PITCH)
    for sx in (-1, 1):
        for i in range(n_imb):
            yc = -y_roof + imb_step * (i + 0.5) + (2 * y_roof - n_imb * imb_step) / 2
            w = 0.055
            hgt = 0.06
            e = (sx * (x_eave + 0.02), z_eave - 0.005 - 0.005)
            r = (sx * 0.05, z_ridge - 0.004 - 0.05 * math.tan(PITCH))
            off = (sx * nx * hgt, nz * hgt)
            ec = (e[0] + off[0], e[1] + off[1])
            rc = (r[0] + off[0], r[1] + off[1])
            for side in (-1, 1):
                q = [(e[0], yc + side * w, e[1]), (r[0], yc + side * w, r[1]), (rc[0], yc, rc[1]), (ec[0], yc, ec[1])]
                f = b.face(q, [(0, 0), (slope_len / 3.15, 0), (slope_len / 3.15, 0.1), (0, 0.1)], smooth=True)
                if f.normal.y * side < 0:
                    f.normal_flip()
    # ridge cap
    rc_w, rc_h = 0.13, 0.11
    b.box(-rc_w, rc_w, -y_roof, y_roof, z_ridge - 0.06, z_ridge + rc_h, chamfer=0.05)
    place("Tiled Roof", b.finish("roof", M_TERRA, tile=1.05, sharp_deg=30))

    # antefixes along both eaves (terracotta palmette plates)
    b = Builder()
    for sx in (-1, 1):
        for i in range(n_imb):
            yc = -y_roof + imb_step * (i + 0.5) + (2 * y_roof - n_imb * imb_step) / 2
            x0, x1 = sorted((sx * (x_eave - 0.04), sx * (x_eave + 0.03)))
            pts_l = [(-0.06, 0.0), (0.06, 0.0), (0.07, 0.11), (0.0, 0.18), (-0.07, 0.11)]
            # palmette outline extruded across x
            ring_a = [(x0, yc + py, z_eave - 0.02 + pz) for py, pz in pts_l]
            ring_b = [(x1, yc + py, z_eave - 0.02 + pz) for py, pz in pts_l]
            fa = b.face(list(reversed(ring_a)))
            fb = b.face(ring_b)
            for k in range(len(pts_l)):
                kk = (k + 1) % len(pts_l)
                b.face([ring_a[k], ring_a[kk], ring_b[kk], ring_b[k]])
    bm = b.bm
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    place("Antefixes", b.finish("antefixes", M_GOLD, tile=0.6))

    # ----- pediments: tympanum, raking cornices, three openings, akroteria
    t_half = FRONT_X[-1] + 0.27
    z_tb = Z_ARCH + 0.86
    z_ta = z_tb + t_half * math.tan(PITCH)
    b = Builder()
    for sy in (-1, 1):
        yo = sy * (Y_OUT + 0.27)
        yi = sy * (Y_OUT + 0.02)
        tri_o = [(-t_half, yo, z_tb), (t_half, yo, z_tb), (0, yo, z_ta)]
        tri_i = [(-t_half, yi, z_tb), (t_half, yi, z_tb), (0, yi, z_ta)]
        b.face(tri_o)
        b.face(list(reversed(tri_i)))
        for k in range(3):
            kk = (k + 1) % 3
            b.face([tri_o[k], tri_i[k], tri_i[kk], tri_o[kk]])
    bm = b.bm
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    tymp = place("Tympana", b.finish("tympana", M_GLAZE, tile=1.2))
    cut = Builder()
    for sy in (-1, 1):
        for cx, w, h in OPENINGS:
            zc0 = z_tb + 0.12
            y_a, y_b = sorted((sy * (Y_OUT - 0.1), sy * (Y_OUT + 0.4)))
            cut.box(cx - w, cx + w, y_a, y_b, zc0, zc0 + h, bottom=True)
    cutter = place("cutter", cut.finish("cutter", M_ASHLAR, tile=1.2))
    mod = tymp.modifiers.new("openings", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"
    mod.object = cutter
    dg = bpy.context.evaluated_depsgraph_get()
    cut_mesh = bpy.data.meshes.new_from_object(tymp.evaluated_get(dg))
    tymp.modifiers.remove(mod)
    tymp.data = cut_mesh
    bpy.data.objects.remove(cutter, do_unlink=True)

    b = Builder()   # raking cornices + window frames (marble)
    for sy in (-1, 1):
        y0, y1 = sorted((sy * (Y_OUT + 0.05), sy * (Y_OUT + 0.68)))
        for sx in (-1, 1):
            # beam in the slope plane from the eave corner up to the apex
            ex = sx * (x_eave + 0.02)
            ez = z_eave - 0.12
            ax_ = 0.0
            az = z_ridge - 0.12
            nrm = (sx * math.sin(PITCH), math.cos(PITCH))
            depth_lo, depth_hi = -0.06, 0.24
            p_lo_e = (ex + nrm[0] * depth_lo, ez + nrm[1] * depth_lo)
            p_hi_e = (ex + nrm[0] * depth_hi, ez + nrm[1] * depth_hi)
            p_lo_a = (ax_ + nrm[0] * depth_lo, az + nrm[1] * depth_lo)
            p_hi_a = (ax_ + nrm[0] * depth_hi, az + nrm[1] * depth_hi)
            # mitre both beams exactly on the vertical apex plane x = 0 (no overlapping coplanar faces)
            p_lo_a = (0.0, p_lo_a[1] + p_lo_a[0] * sx * math.tan(PITCH))
            p_hi_a = (0.0, p_hi_a[1] + p_hi_a[0] * sx * math.tan(PITCH))
            quads = [
                [(p_lo_e[0], y0, p_lo_e[1]), (p_lo_a[0], y0, p_lo_a[1]), (p_hi_a[0], y0, p_hi_a[1]), (p_hi_e[0], y0, p_hi_e[1])],
                [(p_lo_e[0], y1, p_lo_e[1]), (p_hi_e[0], y1, p_hi_e[1]), (p_hi_a[0], y1, p_hi_a[1]), (p_lo_a[0], y1, p_lo_a[1])],
                [(p_hi_e[0], y0, p_hi_e[1]), (p_hi_a[0], y0, p_hi_a[1]), (p_hi_a[0], y1, p_hi_a[1]), (p_hi_e[0], y1, p_hi_e[1])],
                [(p_lo_e[0], y0, p_lo_e[1]), (p_lo_e[0], y1, p_lo_e[1]), (p_lo_a[0], y1, p_lo_a[1]), (p_lo_a[0], y0, p_lo_a[1])],
                [(p_lo_e[0], y0, p_lo_e[1]), (p_hi_e[0], y0, p_hi_e[1]), (p_hi_e[0], y1, p_hi_e[1]), (p_lo_e[0], y1, p_lo_e[1])],
            ]
            centre = Vector(((p_lo_e[0] + p_hi_a[0]) / 2, (y0 + y1) / 2, (p_lo_e[1] + p_hi_a[1]) / 2))
            for q in quads:
                f = b.face(q)
                fc = sum((Vector(p) for p in q), Vector()) / 4
                if f.normal.dot(fc - centre) < 0:
                    f.normal_flip()
        # framed openings (three, the central one tallest)
        yface = sy * (Y_OUT + 0.27)
        for cx, w, h in OPENINGS:
            zc0 = z_tb + 0.12
            y_a, y_b = sorted((yface - sy * 0.03, yface + sy * 0.05))
            # staggered depths so no two frame members share a coplanar front face
            yl_a, yl_b = sorted((yface - sy * 0.03, yface + sy * 0.075))
            ys_a, ys_b = sorted((yface - sy * 0.03, yface + sy * 0.065))
            b.box(cx - w - 0.08, cx - w, y_a, y_b, zc0 - 0.02, zc0 + h + 0.04)
            b.box(cx + w, cx + w + 0.08, y_a, y_b, zc0 - 0.02, zc0 + h + 0.04)
            b.box(cx - w - 0.12, cx + w + 0.12, yl_a, yl_b, zc0 + h, zc0 + h + 0.1, chamfer=0.02)
            b.box(cx - w - 0.1, cx + w + 0.1, ys_a, ys_b, zc0 - 0.06, zc0 + 0.005)
    raking = b.finish("raking", M_MARBLE, tile=1.0)
    raking.materials.append(M_GOLD)
    for f in raking.polygons:
        if abs(f.center.y)<Y_OUT+.48 and abs(f.center.x)<2.92:
            f.material_index=1
    place("Raking Cornices",raking)

    b = Builder()   # dark recesses of the pediment openings
    for sy in (-1, 1):
        yface = sy * (Y_OUT + 0.27)
        for cx, w, h in OPENINGS:
            zc0 = z_tb + 0.12
            # dark back panel deep inside the roof space, seen through the cut openings
            y_a, y_b = sorted((sy * (Y_OUT - 0.12), sy * (Y_OUT + 0.035)))
            b.box(cx - w - 0.08, cx + w + 0.08, y_a, y_b, zc0 - 0.08, zc0 + h + 0.08, bottom=True)
    place("Pediment Openings", b.finish("openings", M_VOID, tile=0.6))

    # palmette akroteria (apex and corners)
    def palmette(scale):
        pb = Builder()
        pb.box(-0.16 * scale, 0.16 * scale, -0.07 * scale, 0.07 * scale, -0.05, 0.16 * scale, chamfer=0.02 * scale)
        petals = 7
        for p in range(petals):
            a = math.radians(-60 + 120 * p / (petals - 1))
            ln = (0.62 if p == petals // 2 else 0.5 - 0.03 * abs(p - petals // 2)) * scale
            wdt = 0.055 * scale
            base_z = 0.14 * scale
            d = (math.sin(a), math.cos(a))
            perp = (math.cos(a), -math.sin(a))
            pts2 = [(-perp[0] * wdt * 0.5, base_z - perp[1] * wdt * 0.5),
                    (perp[0] * wdt * 0.5, base_z + perp[1] * wdt * 0.5),
                    (d[0] * ln + perp[0] * wdt, base_z + d[1] * ln + perp[1] * wdt),
                    (d[0] * (ln + 0.06 * scale), base_z + d[1] * (ln + 0.06 * scale)),
                    (d[0] * ln - perp[0] * wdt, base_z + d[1] * ln - perp[1] * wdt)]
            th = 0.035 * scale
            fr = [(x, -th, z) for x, z in pts2]
            bk = [(x, th, z) for x, z in pts2]
            pb.face(fr)
            pb.face(list(reversed(bk)))
            for k in range(5):
                kk = (k + 1) % 5
                pb.face([fr[k], bk[k], bk[kk], fr[kk]])
        bmesh.ops.recalc_face_normals(pb.bm, faces=pb.bm.faces)
        return pb.finish("palmette", M_GOLD, tile=0.5)

    bees(M_GOLD,M_TERRA,z_tb)
    big = palmette(1.25)
    small = palmette(0.85)
    for sy in (-1, 1):
        place("Akroterion Apex", big, (0.0, sy * (Y_OUT + 0.38), z_ridge + 0.05), rot_z=0 if sy > 0 else math.pi)
        for sx in (-1, 1):
            place("Akroterion Corner", small, (sx * (x_eave - 0.1), sy * (Y_OUT + 0.38), z_eave + 0.10),
                  rot_z=0 if sy > 0 else math.pi)


# ---------------------------------------------------------------------------
# Export (embedded glTF, base64 buffer)
# ---------------------------------------------------------------------------
def glb_to_embedded(glb):
    magic, version, total = struct.unpack_from("<III", glb, 0)
    assert magic == 0x46546C67 and version == 2 and total == len(glb)
    jlen, jtype = struct.unpack_from("<II", glb, 12)
    doc = json.loads(glb[20:20 + jlen].decode("utf-8"))
    off = 20 + jlen
    blen, btype = struct.unpack_from("<II", glb, off)
    data = glb[off + 8: off + 8 + blen]
    for k in ("cameras", "lights", "skins", "animations"):
        doc.pop(k, None)
    # The tinted limestone, the recesses and their base materials each point
    # to the same three images with the same sampler. Reuse those references.
    textures=[]
    shared={}
    for ix,entry in enumerate(doc["textures"]):
        if entry not in textures:
            textures.append(entry)
        shared[ix]=textures.index(entry)

    def reindex(material):
        for key,value in material.items():
            if isinstance(value,dict):
                if key.endswith("Texture"):
                    value["index"]=shared[value["index"]]
                else:
                    reindex(value)
    for material in doc["materials"]:
        reindex(material)
    doc["textures"]=textures
    n = int(doc["buffers"][0]["byteLength"])
    doc["buffers"][0] = {"byteLength": n,
                         "uri": "data:application/octet-stream;base64," + base64.b64encode(data[:n]).decode("ascii")}
    doc.get("asset", {}).pop("extras", None)
    doc["asset"]["generator"] = "Blender procedural build (parts/p006/build.py)"
    return json.dumps(doc, separators=(",", ":"), ensure_ascii=True) + "\n"


def export(out_path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        glb_path = Path(tmp) / "p006.glb"
        bpy.ops.export_scene.gltf(
            filepath=str(glb_path), export_format="GLB", export_yup=True, export_apply=True,
            export_materials="EXPORT", export_normals=True, export_texcoords=True,
            export_cameras=False, export_lights=False, export_animations=False,
            export_skins=False, export_morph=False, export_extras=False,
            export_image_format="JPEG", export_jpeg_quality=83,
        )
        text = glb_to_embedded(glb_path.read_bytes())
    out_path.write_text(text, encoding="utf-8")
    print(f"EXPORTED {out_path} ({len(text.encode('utf-8'))} bytes)")


if __name__ == "__main__":
    out, blend = cli()
    build_scene()
    if blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    export(out)
