"""
Old St Paul's Cathedral, the crossing about 1550. Blender study in metres, 0.43 of full size.
Run build() in an empty scene, then export with tools/blender/export_part.py.

Read from: W. Hollar's plates for Dugdale (1657-58), above all the south prospect "before its spire
was consumed by lightning"; W. Benham, Old St Paul's Cathedral (1902), whose table gives the tower as
285 ft, the spire as 204 ft above the parapet and the church as 104 ft broad.
At 0.43 those become 37.4 m, 26.7 m and 13.6 m.
Choir (east) faces -Y, north transept +X, nave +Y, south transept -X.
Interpretive: the four arms are cut to three bays, so the east rose and its seven lancets stand
close to the tower; colours, the nave end, small carving and Paul's Cross are inferred.
"""
import bpy
import numpy as np
from math import sin, cos, pi, tau, sqrt, hypot, acos

A = 6.5      # outer face of the aisle walls
V = 3.0      # outer face of the clerestory
E = 13.35    # end wall of each arm
T = 3.5      # outer face of the tower
BAY = (E - A) / 3
MATS, TILE = {}, {}


# ---------------------------------------------------------------- surfaces
def field(n, seed, octaves=((2, 1.), (5, .6), (11, .35), (23, .2))):
    """Tileable noise made from random plane waves, about -1 to 1."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:n, 0:n] / n
    out = np.zeros((n, n))
    for freq, amp in octaves:
        for _ in range(7):
            a, b = rng.integers(-freq, freq + 1, 2)
            out += amp * np.sin(tau * (a * x + b * y) + rng.uniform(0, tau)) / 3.2
    return out / 1.4


def blocks(n, rows, cols, seed, joint):
    """Running-bond masonry: joint depth 0-1 and one random value for each stone."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:n, 0:n] / n
    r = np.floor(y * rows).astype(int)
    u = x * cols + .5 * (r % 2)
    c = np.floor(u).astype(int) % cols
    tone = rng.uniform(-1, 1, (rows, cols))[r % rows, c]
    fy, fx = y * rows - r, u - np.floor(u)
    dist = np.minimum(np.minimum(fy, 1 - fy) * n / rows, np.minimum(fx, 1 - fx) * n / cols)
    return np.clip(1 - dist / joint, 0, 1), tone


def bake_ao(height, relief):
    """Bake ambient occlusion in Cycles from the displaced tile itself."""
    n = height.shape[0]
    pad = 6
    idx = np.arange(-pad, n + pad + 1)
    gx, gy = np.meshgrid(idx, idx)
    co = np.stack([gx / n, gy / n, height[gy % n, gx % n] * relief], -1).reshape(-1, 3)
    m = len(idx)
    k = (np.arange(m - 1)[:, None] * m + np.arange(m - 1)).ravel()
    me = bpy.data.meshes.new('relief')
    me.from_pydata(co.tolist(), [], np.stack([k, k + 1, k + 1 + m, k + m], -1).tolist())
    uv = me.uv_layers.new(name='bake')
    li = np.empty(len(me.loops), int)
    me.loops.foreach_get('vertex_index', li)
    uv.data.foreach_set('uv', co[li, :2].ravel())
    ob = bpy.data.objects.new('relief', me)
    bpy.context.collection.objects.link(ob)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    img = bpy.data.images.new('ao', n, n, float_buffer=True)
    mat = bpy.data.materials.new('ao')
    mat.use_nodes = True
    node = mat.node_tree.nodes.new('ShaderNodeTexImage')
    node.image = img
    mat.node_tree.nodes.active = node
    me.materials.append(mat)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 24
    bpy.ops.object.bake(type='AO', margin=0)
    px = np.array(img.pixels[:]).reshape(n, n, 4)[..., 0]
    bpy.data.objects.remove(ob)
    bpy.data.meshes.remove(me)
    bpy.data.materials.remove(mat)
    bpy.data.images.remove(img)
    return np.clip(px / max(px.max(), .01), 0, 1)


def rgb(h):
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def material(key, name, tile, colour, rough, metal, height=None, relief=4., coat=0., glow=0.):
    # A plain number for rough means one value for the whole surface, with no map.
    """Pack albedo, roughness/metal and normal maps into one glTF-ready material."""
    n = colour.shape[0]

    def image(tag, arr, data, step):
        arr = np.round(np.clip(arr, 0, 1) * 255 / step) * step / 255
        img = bpy.data.images.new(f'{name} {tag}', n, n, alpha=False)
        if data:
            img.colorspace_settings.name = 'Non-Color'
        img.pixels.foreach_set(np.dstack([arr, np.ones((n, n))]).astype(np.float32).ravel())
        img.update()
        img.pack()
        node = nt.nodes.new('ShaderNodeTexImage')
        node.image = img
        return node.outputs['Color']

    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    bs = nt.nodes['Principled BSDF']
    base = image('albedo', colour, False, 3)
    nt.links.new(base, bs.inputs['Base Color'])
    if np.ndim(rough):
        sep = nt.nodes.new('ShaderNodeSeparateColor')
        maps = np.dstack([np.ones((n, n)), rough, np.full((n, n), metal)])
        nt.links.new(image('roughness-metal', maps, True, 8), sep.inputs[0])
        nt.links.new(sep.outputs[1], bs.inputs['Roughness'])
        nt.links.new(sep.outputs[2], bs.inputs['Metallic'])
    else:
        bs.inputs['Roughness'].default_value, bs.inputs['Metallic'].default_value = rough, metal
    if height is not None:
        dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * relief / 2
        dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * relief / 2
        l = np.sqrt(dx * dx + dy * dy + 1)
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nt.links.new(image('normal', np.dstack([.5 - .5 * dx / l, .5 - .5 * dy / l, .5 + .5 / l]), True, 6),
                     nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], bs.inputs['Normal'])
    if coat:
        bs.inputs['Coat Weight'].default_value = coat
        bs.inputs['Coat Roughness'].default_value = .12
    if glow:
        nt.links.new(base, bs.inputs['Emission Color'])
        bs.inputs['Emission Strength'].default_value = glow
    MATS[key], TILE[key] = mat, tile


def masonry(key, name, tile, n, rows, cols, hexes, seed, rough, joint=1.4, grime=.45):
    j, tone = blocks(n, rows, cols, seed, joint)
    soft, grit = field(n, seed + 1), np.random.default_rng(seed + 2).uniform(-1, 1, (n, n))
    h = -.9 * j + .16 * tone + .12 * soft + .06 * grit
    ao = bake_ao(h, 1.6 / n)
    a, b, dirt = (rgb(x) for x in hexes)
    mix = np.clip(.5 + .38 * tone + .3 * soft, 0, 1)[..., None]
    col = a * (1 - mix) + b * mix
    stain = np.clip(.5 * field(n, seed + 5, ((2, .8), (5, .8), (9, .6))) + .22, 0, .5)[..., None]
    col = col * (1 - stain) + dirt * stain
    col = col * (1 + .035 * grit)[..., None] * (1 - grime * (1 - ao))[..., None] * (1 - .17 * j)[..., None]
    material(key, name, tile, col, np.clip(rough + .1 * j - .06 * tone, 0, 1), 0., h, 2.6)


def surfaces():
    masonry('wall', 'Weathered ragstone and Caen ashlar', 2.1, 192, 8, 4, ('a39379', 'b8a88c', '6a6256'), 11, .84, 1.25, .34)
    masonry('dress', 'Dressed limestone', 1.8, 112, 3, 2, ('b5a486', 'c4b596', '6f6758'), 23, .74, 1., .4)
    masonry('plinth', 'Dark weathered footings', 2.0, 112, 5, 3, ('5c564c', '6b6458', '37342f'), 37, .88)
    masonry('flag', 'Worn churchyard flags', 3.2, 128, 4, 4, ('716a5e', '847c6d', '45413a'), 41, .82)
    n = 128
    y, x = np.mgrid[0:n, 0:n] / n
    soft, grit = field(n, 51), np.random.default_rng(52).uniform(-1, 1, (n, n))
    run = field(n, 53, ((1, .4),)) * .3 + np.sin(tau * (7 * x + .1 * np.sin(tau * y))) * .3
    lap = np.clip(1 - np.abs(3 * y - np.round(3 * y)) * n / 3 / 1.6, 0, 1)
    pale = np.clip(.42 + .3 * soft + .3 * run, 0, 1)[..., None]
    col = (rgb('4f5353') * (1 - pale) + rgb('8c8f8a') * pale) * (1 + .03 * grit - .32 * lap)[..., None]
    material('lead', 'Cast sheet lead', 1.7, col, np.clip(.52 + .1 * soft + .05 * run, 0, 1), .5,
             .1 * soft - .7 * lap + .03 * grit, 2.2)
    ring = np.sin(tau * (9 * x + .5 * np.sin(tau * y) + .35 * np.sin(tau * 2 * y)))
    gap = np.clip(1 - np.abs(4 * x - np.round(4 * x)) * n / 4 / 1.5, 0, 1)
    col = (rgb('4f3722') + (rgb('735236') - rgb('4f3722')) * (.5 + .4 * ring[..., None])) * (1 - .6 * gap)[..., None]
    material('oak', 'Tarred oak boards', 1.1, col, .74, 0., .15 * ring - .8 * gap, 2.)
    blade = np.random.default_rng(61).uniform(-1, 1, (n, n))
    turf = np.clip(.5 + .45 * soft, 0, 1)[..., None]
    material('turf', 'Trodden churchyard turf', 3.1,
             (rgb('3d4127') * turf + rgb('5b5137') * (1 - turf)) * (1 + .16 * blade)[..., None],
             .93, 0.)
    wear = np.clip(.5 + .5 * soft, 0, 1)[..., None]
    material('gilt', 'Worn copper gilt', .9, rgb('7a5424') * (1 - wear) + rgb('c1923f') * wear,
             .36, .92)
    # Leaded quarries: diamond panes, mostly smoky grisaille with a few pot-metal pieces.
    p, q = 8 * (x + y), 8 * (x - y)
    came = np.maximum(1 - np.abs(p - np.round(p)) * n / 11.4 / 1.0, 1 - np.abs(q - np.round(q)) * n / 11.4 / 1.0)
    came = np.clip(came, 0, 1)
    pick = np.random.default_rng(71).uniform(0, 1, (8, 8))[np.floor(p).astype(int) % 8, np.floor(q).astype(int) % 8]
    glass = np.empty((n, n, 3))
    for lo, h in ((0, '2f3d42'), (.35, '3a494a'), (.65, '4b5549'), (.88, '2b3a52'), (.94, '562c2c'), (.98, '755d36')):
        glass[pick >= lo] = rgb(h)
    material('glass', 'Leaded quarry glass', 1.3, glass * (1 - .82 * came)[..., None] * (1 + .12 * soft)[..., None],
             .2 + .45 * came, 0., None, 1., .35, .22)
    # The rose has its own disc: twelve wedges of ruby, blue and amber between leads.
    n = 224
    y, x = (np.mgrid[0:n, 0:n] + .5) / n * 2 - 1
    r, a = np.hypot(x, y), np.arctan2(y, x) / tau % 1
    ringid = np.digitize(r, (.17, .34, .52, .7, .85))
    rose = np.empty((n, n, 3))
    lead = np.zeros((n, n))
    pots = ('75592f', '2a3d5c', '652630', '40535a', '2c3b5e', '692e2c', '87744c')
    for k, count in enumerate((12, 12, 24, 24, 48, 48)):
        s = a * count
        sel = ringid == k
        which = (np.floor(s).astype(int) * (3 if k % 2 else 2) + k * 2) % 7
        for i, h in enumerate(pots):
            rose[sel & (which == i)] = rgb(h)
        lead = np.maximum(lead, sel * (np.abs(s - np.round(s)) / count * tau * r * n / 2 < 1.1))
    for edge in (.17, .34, .52, .7, .85, .985):
        lead = np.maximum(lead, np.abs(r - edge) * n / 2 < 1.1)
    material('rose', 'Rose window glass', 1., rose * (1 - .85 * lead)[..., None] * (1 + .14 * field(n, 81))[..., None],
             .22, 0., None, 1., .4, .4)


# ---------------------------------------------------------------- mesh kit
class Kit:
    def __init__(self, name):
        self.name, self.v, self.f, self.m, self.s, self.uv = name, [], [], [], [], []

    def add(self, mat, pts, faces, smooth=False, uv=None):
        base, t = len(self.v), TILE[mat]
        self.v += [tuple(map(float, p)) for p in pts]
        for k, face in enumerate(faces):
            self.f.append([i + base for i in face])
            self.m.append(mat)
            self.s.append(smooth)
            if uv:
                self.uv += uv[k]
                continue
            nx = ny = nz = 0.
            for i, j in zip(face, face[1:] + face[:1]):
                (ax, ay, az), (bx, by, bz) = pts[i], pts[j]
                nx += (ay - by) * (az + bz)
                ny += (az - bz) * (ax + bx)
                nz += (ax - bx) * (ay + by)
            l = sqrt(nx * nx + ny * ny + nz * nz) or 1.
            h = hypot(nx, ny) / l
            if h < .5:
                self.uv += [(pts[i][0] / t, pts[i][1] / t) for i in face]
            else:
                ux, uy = -ny / l / h, nx / l / h
                self.uv += [((pts[i][0] * ux + pts[i][1] * uy) / t, pts[i][2] / h / t) for i in face]

    def solid(self, mat, pts, faces, smooth=False, keep=None, uv=None):
        """Turn a closed shell outward before adding it. keep selects the visible faces."""
        c = np.array(pts, float)
        c = c - c.mean(0)
        vol = sum(np.dot(c[f[0]], np.cross(c[f[i]], c[f[i + 1]])) for f in faces for i in range(1, len(f) - 1))
        if keep:
            uv = uv and [u for i, u in enumerate(uv) if keep(i)]
            faces = [f for i, f in enumerate(faces) if keep(i)]
        if vol < 0:
            faces, uv = [f[::-1] for f in faces], uv and [u[::-1] for u in uv]
        self.add(mat, pts, faces, smooth, uv)

    def loft(self, mat, rings, smooth=False, caps=True, keep=None):
        n = len(rings[0])
        pts = [p for r in rings for p in r]
        faces = [[k * n + i, k * n + (i + 1) % n, k * n + n + (i + 1) % n, k * n + n + i]
                 for k in range(len(rings) - 1) for i in range(n)]
        if smooth or not caps:     # rounded and open: one continuous unwrap along the sweep
            t = TILE[mat]
            mid = rings[len(rings) // 2]
            us, vs = [0.], [0.]
            for i in range(n):
                us.append(us[-1] + np.linalg.norm(np.subtract(mid[i], mid[(i + 1) % n])) / t)
            for a, b in zip(rings, rings[1:]):
                vs.append(vs[-1] + np.linalg.norm(np.mean(a, 0) - np.mean(b, 0)) / t)
            uv = [[(us[i], vs[k]), (us[i + 1], vs[k]), (us[i + 1], vs[k + 1]), (us[i], vs[k + 1])]
                  for k in range(len(rings) - 1) for i in range(n)]
            return self.solid(mat, pts, faces, True, keep, uv)
        ends = [list(range(n))[::-1], [len(pts) - n + i for i in range(n)]]
        self.solid(mat, pts, faces + ends)

    def box(self, mat, x0, x1, y0, y1, z0, z1):
        self.stack(mat, [(z0, x0, x1, y0, y1), (z1, x0, x1, y0, y1)])

    def stack(self, mat, levels):
        self.loft(mat, [[(a, c, z), (b, c, z), (b, d, z), (a, d, z)] for z, a, b, c, d in levels])

    def turn(self, mat, x, y, prof, n=8, smooth=False, phase=None):
        ph = pi / n if phase is None else phase
        self.loft(mat, [[(x + r * cos(ph + tau * i / n), y + r * sin(ph + tau * i / n), z) for i in range(n)]
                        for r, z in prof], smooth)

    def bar(self, mat, path, r, n=4, closed=False, smooth=False):
        P = [np.array(p, float) for p in path]
        rings, ref = [], None
        for i, p in enumerate(P):
            a = P[i - 1] if (i or closed) else p
            b = P[(i + 1) % len(P)] if (i < len(P) - 1 or closed) else p
            t = (b - a) / np.linalg.norm(b - a)
            if ref is None:
                ref = np.array((0, 1., 0)) if abs(t[1]) < .9 else np.array((0, 0, 1.))
            u = ref - t * ref.dot(t)
            u /= np.linalg.norm(u)
            w = np.cross(t, u)
            rings.append([tuple(p + r * (cos(tau * k / n) * u + sin(tau * k / n) * w)) for k in range(n)])
        if closed:
            rings.append(rings[0])
        self.loft(mat, rings, smooth, False)

    def mould(self, mat, path, r, closed=False):
        """Chamfered moulding planted on a wall facing -Y. Its two buried faces are left out."""
        P = [np.array(p, float) for p in path]
        rings = []
        for i, p in enumerate(P):
            a = P[i - 1] if (i or closed) else p
            b = P[(i + 1) % len(P)] if (i < len(P) - 1 or closed) else p
            t = (b - a) / np.linalg.norm(b - a)
            w = np.array((-t[2], 0, t[0])) * r
            back = np.array((0, r * .9, 0))
            rings.append([tuple(q) for q in (p + back - w, p + back + w, p - back * .9 + w * .45, p - back * .9 - w * .45)])
        if closed:
            rings.append(rings[0])
        self.loft(mat, rings, False, False, lambda i: i % 4)

    def string(self, x0, x1, y, z, h=.16, p=.1, mat='dress'):
        """Weathered string course on a wall facing -Y."""
        prof = [(y + .06, z), (y - p * .5, z), (y - p, z + h * .35), (y - p, z + h * .6), (y + .06, z + h)]
        self.loft(mat, [[(x, a, b) for a, b in prof] for x in (x0, x1)])

    def crocket(self, mat, px, py, pz, sx, sy, g):
        self.solid(mat, [(px - sx * g, py + sy * g * .5, pz), (px + sx * g * .5, py - sy * g, pz),
                         (px - sx * g * .5, py - sy * g * .5, pz - g), (px + sx * g, py + sy * g, pz + g)],
                   [[0, 1, 2], [0, 3, 1], [1, 3, 2], [0, 2, 3]])

    def pinnacle(self, x, y, z, w, h, mat='dress'):
        a = w / 2
        self.stack(mat, [(z, x - a, x + a, y - a, y + a), (z + h * .34, x - a, x + a, y - a, y + a)])
        for i in range(4):   # gablets
            c, s = cos(i * pi / 2), sin(i * pi / 2)
            tri = [(-a * 1.08, z + h * .3), (a * 1.08, z + h * .3), (0, z + h * .3 + w * 1.05)]
            self.loft(mat, [[(x + u * c + d * s, y + u * s - d * c, q) for u, q in tri] for d in (a * .4, a * 1.2)])
        b = a * .84
        self.stack(mat, [(z + h * .33, x - b, x + b, y - b, y + b),
                         (z + h * .95, x - .025, x + .025, y - .025, y + .025)])
        for k in (.5, .66, .8):   # crockets
            e = b * (1 - (k - .33) / .62)
            g = .1 * w + .015
            for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
                self.crocket(mat, x + sx * e, y + sy * e, z + h * k, sx, sy, g)
        self.turn(mat, x, y, [(.02, z + h * .9), (.085 * w + .03, z + h * .95), (.02, z + h)], 5)

    def place(self, spots=((0, 0, 0),), arms=(0,)):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(self.v, [], self.f)
        keys = list(dict.fromkeys(self.m))
        for k in keys:
            me.materials.append(MATS[k])
        me.polygons.foreach_set('material_index', [keys.index(k) for k in self.m])
        me.polygons.foreach_set('use_smooth', self.s)
        me.uv_layers.new(name='Metres').data.foreach_set('uv', [c for p in self.uv for c in p])
        me.update()
        total = 0
        for arm in arms:
            g = arm * pi / 2
            for x, y, rot in spots:
                ob = bpy.data.objects.new(self.name, me)
                ob.location = (x * cos(g) - y * sin(g), x * sin(g) + y * cos(g), 0)
                ob.rotation_euler[2] = rot * pi / 2 + g
                bpy.context.collection.objects.link(ob)
                total += sum(len(f) - 2 for f in self.f)
        print(f'{self.name}: {total} triangles')


# ---------------------------------------------------------------- openings
def head(w, spring, kind, n=7, f=1.0):
    """Arch from left springing to right springing. f is the arc radius over the width."""
    if kind == 'round':
        return [(-w / 2 * cos(pi * i / (2 * n)), spring + w / 2 * sin(pi * i / (2 * n))) for i in range(2 * n + 1)]
    r = f * w
    end = acos((r - w / 2) / r)
    left = [(-w / 2 + r - r * cos(end * i / n), spring + r * sin(end * i / n)) for i in range(n + 1)]
    return left + [(-x, z) for x, z in left[-2::-1]]


def outline(o, grow=0.):
    pts = head(o['w'] + 2 * grow, o['spring'], o.get('kind', 'point'), o.get('n', 5), o.get('f', 1.))
    s = o['sill'] - grow
    return [(o['c'] + x, z) for x, z in [(pts[0][0], s)] + pts + [(pts[-1][0], s)]]


def panel(k, x0, x1, z0, z1, ops, y=0., depth=.3, mat='wall'):
    """A wall facing -Y with real splayed openings, glazing, hood moulds and tracery."""
    def quad(m, *p):
        k.add(m, [(a, y, b) for a, b in p], [list(range(len(p)))])
    cuts = [x0] + [(a['c'] + a['w'] / 2 + b['c'] - b['w'] / 2) / 2 for a, b in zip(ops, ops[1:])] + [x1]
    for o, a, b in zip(ops, cuts, cuts[1:]):
        l, r, s = o['c'] - o['w'] / 2, o['c'] + o['w'] / 2, o['sill']
        quad(mat, (a, z0), (l, z0), (l, z1), (a, z1))
        quad(mat, (r, z0), (b, z0), (b, z1), (r, z1))
        quad(mat, (l, z0), (r, z0), (r, s), (l, s))
        front, back = outline(o), outline(o, -.05)
        arc = front[1:-1]
        k.add(mat, [(x, y, z) for x, z in arc] + [(x, y, z1) for x, _ in arc],
              [[i, i + 1, i + 1 + len(arc), i + len(arc)] for i in range(len(arc) - 1)])
        m = len(front)
        k.add('dress', [(x, y, z) for x, z in front] + [(x, y + depth, z) for x, z in back],
              [[i, i + m, (i + 1) % m + m, (i + 1) % m] for i in range(m)])
        k.add(o.get('glass', 'glass'), [(x, y + depth - .01, z) for x, z in back[::-1]], [list(range(m))])
        hood = outline(o, .1)[1:-1]
        k.mould('dress', [(x, y - .015, z) for x, z in hood], o.get('hood', .065))
        if o.get('shaft'):
            for s_ in (-1, 1):
                sx = o['c'] + s_ * (o['w'] / 2 + .02)
                k.turn('dress', sx, y - .01, [(.085, s), (.055, s + .12), (.055, o['spring'] - .16),
                                              (.1, o['spring'] + .03)], 5, True)
        tracery(k, o, y + depth - .07)


def tracery(k, o, y, r=.036):
    n = o.get('lights', 1)
    if n < 2:
        return
    w, c, sp = o['w'] - .08, o['c'], o['spring']
    lw = w / n
    low = sp - .12 * w
    for i in range(1, n):
        k.mould('dress', [(c - w / 2 + i * lw, y, o['sill']), (c - w / 2 + i * lw, y, low)], r)
    for i in range(n):
        k.mould('dress', [(c - w / 2 + (i + .5) * lw + a, y, b) for a, b in head(lw, low, 'point', 2)], r)
    if o.get('kind') == 'round' or o['w'] < 1.05:
        return
    ring = w * (.225 if n == 2 else .23)
    zc = sp + .42 * w
    if n > 3:                 # wide windows gather their lights under two larger arches
        for s in (-1, 1):
            k.mould('dress', [(c + s * w / 4 + a, y, b) for a, b in head(w / 2, low, 'point', 4)], r * 1.2)
    k.mould('dress', [(c + ring * cos(tau * i / 8), y, zc + ring * sin(tau * i / 8)) for i in range(8)], r, True)
    for i in range(3 if w > 1.4 else 0):
        a = pi / 2 + tau * i / 3
        k.mould('dress', [(c, y, zc), (c + ring * cos(a), y, zc + ring * sin(a))], r * .7)
    if o['spring'] - o['sill'] > 2.2:
        z = (o['sill'] + low) / 2
        k.mould('dress', [(c - w / 2, y, z), (c + w / 2, y, z)], r * .8)


def roundel(k, c, z, r, y, mat='glass', n=16):
    k.add(mat, [(c + r * cos(tau * i / n), y - .02, z + r * sin(tau * i / n)) for i in range(n)], [list(range(n))])
    k.mould('dress', [(c + r * cos(tau * i / n), y - .015, z + r * sin(tau * i / n)) for i in range(n)], .075, True)


# ---------------------------------------------------------------- the building
def churchyard():
    k = Kit('01 Churchyard')
    s = 14.4
    k.stack('flag', [(0, -s, s, -s, s), (.16, -s, s, -s, s), (.22, -s + .06, s - .06, -s + .06, s - .06)])
    k.place()
    k = Kit('02 Turf and ledger stones')
    k.stack('turf', [(.15, 7.75, 14., -14., -7.75), (.27, 7.75, 14., -14., -7.75), (.32, 7.85, 13.9, -13.9, -7.85)])
    k.place(arms=(0, 1, 3))
    k = Kit('03 Footings')     # one stepped plinth round each arm
    k.stack('plinth', [(.15, -A - .3, A + .3, -E - .3, -A + 1), (.52, -A - .3, A + .3, -E - .3, -A + 1),
                       (.62, -A - .2, A + .2, -E - .2, -A + 1), (.95, -A - .2, A + .2, -E - .2, -A + 1),
                       (1.08, -A + .1, A - .1, -E + .1, -A + 1)])
    k.place(arms=range(4))
    k = Kit('04 Chest tombs and headstones')
    rng = np.random.default_rng(5)
    for i in range(9):
        x, y = 8.7 + (i % 3) * 1.9 + rng.uniform(-.3, .3), 8.7 + (i // 3) * 1.9 + rng.uniform(-.3, .3)
        if i % 4 == 0:
            k.stack('dress', [(.25, x - .3, x + .3, y - .55, y + .55), (.72, x - .3, x + .3, y - .55, y + .55)])
            k.stack('plinth', [(.7, x - .38, x + .38, y - .63, y + .63), (.8, x - .38, x + .38, y - .63, y + .63)])
        else:
            pts = [(-.24, .25), (.24, .25), (.24, .78), (.12, .95), (-.12, .95), (-.24, .78)]
            k.loft('plinth', [[(x + u, y + d, z) for u, z in pts] for d in (-.06, .06)])
    k.place([(0, 0, 0), (0, 0, 2)])


def bays():
    b = BAY / 2
    spots = [(s * A, -A - (i + .5) * BAY, s) for i in range(3) for s in (1, -1)]
    k = Kit('05 Choir aisle bay')
    panel(k, -b, b, .5, 6.95, [dict(c=0, w=1.3, sill=2.75, spring=4.75, lights=3, shaft=1)])
    k.string(-b, b, 0, 2.3)
    k.string(-b, b, 0, 6.72, .22, .16)
    for x in (-.42, .42):           # windows of St Faith's in the undercroft
        k.add('glass', [(x + u, -.02, z) for u, z in head(.42, 1.65, 'point', 4)[::-1] + [(-.21, 1.25), (.21, 1.25)]],
              [list(range(11))])
        k.mould('dress', [(x + u, -.02, z) for u, z in [(-.21, 1.25)] + head(.42, 1.65, 'point', 4) + [(.21, 1.25)]], .045)
    for i in range(8):              # pierced parapet
        x = -b + (i + .5) * BAY / 8
        k.box('dress', x - .04, x + .04, -.1, .04, 6.88, 7.38)
    k.box('dress', -b, b, -.14, .08, 7.35, 7.47)
    k.place(spots)

    k = Kit('06 Nave and transept aisle bay')
    panel(k, -b, b, .5, 6.95, [dict(c=0, w=1.05, sill=2.75, spring=4.45, kind='round', lights=2, shaft=1, n=4)])
    roundel(k, 0, 5.98, .3, 0, n=12)
    k.string(-b, b, 0, 2.3)
    k.string(-b, b, 0, 6.72, .26, .2)
    k.place(spots, arms=(1, 2, 3))

    inner = (T + A) / 2 - .05
    for name, w, pos, arms in (
            ('07 Choir clerestory', BAY, [(s * V, -A - (i + .5) * BAY, s) for i in range(3) for s in (1, -1)], (0,)),
            ('08 Choir clerestory, tower bay', A - T + .2, [(s * V, -inner, s) for s in (1, -1)], (0,))):
        k = Kit(name)
        panel(k, -w / 2, w / 2, 8.5, 13.5, [dict(c=0, w=1.45, sill=9.6, spring=11.35, lights=3)])
        cornice(k, w)
        k.place(pos, arms)
    for name, w, pos, arms in (
            ('09 Nave clerestory', BAY, [(s * V, -A - (i + .5) * BAY, s) for i in range(3) for s in (1, -1)], (1, 2, 3)),
            ('10 Nave clerestory, tower bay', A - T + .2, [(s * V, -inner, s) for s in (1, -1)], (1, 2, 3))):
        k = Kit(name)
        panel(k, -w / 2, w / 2, 8.5, 13.5, [dict(c=0, w=.78, sill=9.9, spring=11.3, n=4)])
        cornice(k, w)
        k.place(pos, arms)


def cornice(k, w):
    k.string(-w / 2, w / 2, 0, 9.12)
    n = round(w / .62)
    for i in range(n):
        x = -w / 2 + (i + .5) * w / n
        k.stack('dress', [(12.85, x - .05, x + .05, -.05, .05), (13.06, x - .08, x + .08, -.15, .05)])
    k.string(-w / 2, w / 2, 0, 13.04, .2, .2)
    k.box('dress', -w / 2, w / 2, -.12, .1, 13.2, 13.62)


def flyer(k, x0, z0, x1, z1, half, drop, thick=.34, n=9):
    """Raking arch in the XZ plane: straight coping above a quarter-ellipse soffit."""
    rings, cope = [], []
    for i in range(n + 1):
        t = i / n
        x, top = x0 + (x1 - x0) * t, z0 + (z1 - z0) * t
        low = min(z1 - drop + (z0 - thick - z1 + drop) * sqrt(max(0, 1 - t * t)), top - thick)
        rings.append([(x, -half, low), (x, half, low), (x, half, top), (x, -half, top)])
    k.loft('dress', rings)
    for x, z in ((x0, z0), (x1, z1)):
        cope.append([(x, -half - .07, z - .03), (x, half + .07, z - .03), (x, half + .07, z + .07), (x, 0, z + .17),
                     (x, -half - .07, z + .07)])
    k.loft('dress', cope)


def buttresses():
    lines = [-A - i * BAY for i in (1, 2)]
    k = Kit('11 Choir flying buttresses')
    h = .27
    k.stack('wall', [(.15, A - .2, A + 1.2, -h - .06, h + .06), (.9, A - .2, A + 1.2, -h - .06, h + .06),
                     (1.02, A - .2, A + 1.08, -h, h), (4.35, A - .2, A + 1.08, -h, h),
                     (4.75, A - .2, A + .82, -h, h), (6.75, A - .2, A + .82, -h, h),
                     (7.1, A - .2, A + .6, -h, h), (9.5, A - .2, A + .6, -h, h)])
    for z in (4.3, 6.7):
        k.box('dress', A - .1, A + (1.15 if z < 5 else .89), -h - .06, h + .06, z - .1, z + .03)
    k.pinnacle(A + .2, 0, 9.4, .66, 2.9)
    flyer(k, V - .05, 12.75, A, 9.75, .15, 1.75)
    k.box('dress', V - .05, V + .22, -.2, .2, 8.6, 12.9)
    k.place([(0, y, r) for y in lines for r in (0, 2)])

    k = Kit('12 Flat Norman buttresses')
    k.stack('wall', [(.15, -.26, .26, -.45, .1), (4.2, -.26, .26, -.45, .1), (4.5, -.26, .26, -.27, .1),
                     (6.6, -.26, .26, -.27, .1), (6.85, -.26, .26, -.02, .1)])
    k.place([(s * A, y, s) for y in lines for s in (1, -1)], arms=(1, 2, 3))
    k = Kit('13 Nave clerestory pilasters')
    k.stack('wall', [(8.6, -.17, .17, -.17, .1), (12.7, -.17, .17, -.17, .1), (12.9, -.17, .17, -.02, .1)])
    k.place([(s * V, y, s) for y in lines + [-A] for s in (1, -1)], arms=(1, 2, 3))

    # Two great flyers brace each corner of the tower, parallel to its faces as Hollar drew them.
    k = Kit('14 Flying buttresses to the tower')
    x1 = 7.15
    flyer(k, T - .05, 25.4, x1, 18.9, .23, 3.1, .5, 9)
    k.stack('wall', [(12.8, x1 - .1, x1 + .95, -.42, .42), (16.4, x1 - .1, x1 + .95, -.42, .42),
                     (16.8, x1 - .1, x1 + .78, -.36, .36), (19.4, x1 - .1, x1 + .78, -.36, .36)])
    k.box('dress', x1 - .16, x1 + 1.0, -.48, .48, 16.3, 16.42)
    k.pinnacle(x1 + .34, 0, 19.3, .86, 3.9)
    for i in range(1, 6):
        x = T + (x1 - T) * i / 6
        t = (x - T) / (x1 - T)
        z = 15.8 + (24.9 - 15.8) * sqrt(1 - t * t)
        k.bar('dress', [(x, 0, 13.4), (x, 0, min(z, 25.4 - 6.5 * t - .3))], .065, 4)
    for z in (15.7, 18.2):
        far = T + (x1 - T) * sqrt(max(0, 1 - ((z - 15.8) / 9.1) ** 2 if z > 15.8 else 1))
        k.bar('dress', [(T - .02, 0, z), (min(far, x1), 0, z)], .06, 4)
    k.place([(s * (V - .12), 0, -1) for s in (1, -1)], arms=range(4))


def roofs():
    ridge, eave, half = 18.3, 13.35, V - .06
    k = Kit('15 High lead roof')
    k.loft('lead', [[(-half, y, eave), (half, y, eave), (0, y, ridge)] for y in (-E + .12, -T + .3)])
    n = 17
    for i in range(n):
        y = -E + .45 + i * (E - T - .5) / (n - 1)
        for s in (1, -1):
            k.bar('lead', [(s * half, y, eave + .02), (0, y, ridge + .02)], .06, 3)
    k.bar('lead', [(0, -E + .1, ridge + .03), (0, -T + .3, ridge + .03)], .12, 6)
    k.place(arms=range(4))
    k = Kit('16 Lean-to aisle roof')
    lo, hi = 7.05, 9.05
    a0, a1 = A - .04, V - .05
    k.solid('lead', [(a0, -A, lo), (a0, -E + .1, lo), (a1, -E + .1, hi), (a1, -A, hi),
                     (a0, -A, lo - .3), (a0, -E + .1, lo - .3), (a1, -E + .1, lo - .3), (a1, -A, lo - .3)],
            [[0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1], [2, 6, 7, 3], [1, 5, 6, 2], [0, 3, 7, 4]])
    for i in range(12):
        y = -A - .3 - i * (E - A - .55) / 11
        k.bar('lead', [(a0, y, lo + .02), (a1, y, hi + .02)], .05, 3)
    # rotate for the opposite aisle, the section is the same either way round
    k.place([(0, 0, 0)], arms=range(4))
    m = Kit('17 Lean-to aisle roof, left')
    for mat, f, s in zip(k.m, k.f, k.s):
        m.add(mat, [(-k.v[i][0], k.v[i][1], k.v[i][2]) for i in f[::-1]], [list(range(len(f)))], s)
    m.place(arms=range(4))
    k = Kit('18 Valley where two aisles meet')
    k.solid('lead', [(a1, -a1, hi), (a0, -a0, lo), (a1, -a0, hi), (a0, -a1, hi),
                     (a1, -a1, lo - .3), (a0, -a0, lo - .3), (a1, -a0, lo - .3), (a0, -a1, lo - .3)],
            [[0, 2, 1], [0, 1, 3], [4, 5, 6], [4, 7, 5], [0, 4, 6, 2], [2, 6, 5, 1], [1, 5, 7, 3], [3, 7, 4, 0]])
    k.bar('lead', [(a1, -a1, hi + .01), (a0, -a0, lo + .01)], .07, 5)
    k.place(arms=range(4))


def gable(k, z0, z1, half, y):
    k.loft('wall', [[(-half, d, z0), (half, d, z0), (0, d, z1)] for d in (y, y + .35)])
    for s in (1, -1):
        k.bar('dress', [(s * (half + .1), y + .1, z0 - .05), (0, y + .1, z1 + .12)], .17, 6)
        for i in range(1, 6):
            t = i / 6
            k.turn('dress', s * half * (1 - t), y + .1, [(.05, z0 + (z1 - z0) * t + .14), (.12, z0 + (z1 - z0) * t + .3),
                                                       (.03, z0 + (z1 - z0) * t + .42)], 5)
    k.stack('dress', [(z1, -.13, .13, y - .02, y + .24), (z1 + .5, -.09, .09, y + .02, y + .2)])
    k.box('dress', -.055, .055, y + .06, y + .16, z1 + .45, z1 + 1.5)
    k.box('dress', -.34, .34, y + .065, y + .155, z1 + 1.02, z1 + 1.13)


def ends():
    aisle = (A - V) / 2
    for arm, name in ((0, '19 East front with rose and seven lancets'), (1, '20 Transept front'), (2, '21 Nave end')):
        k = Kit(name)
        y = -E
        for s in (1, -1):
            o = dict(c=s * (V + aisle), w=1.55, sill=2.75, spring=4.7, lights=3, shaft=1)
            if arm:
                o = dict(c=s * (V + aisle), w=.95, sill=2.75, spring=4.5, lights=2, kind='round', shaft=1, n=5)
            panel(k, min(s * V, s * A), max(s * V, s * A), .5, 6.95, [o], y)
            tri = [(s * V, y, 6.95), (s * A, y, 6.95), (s * V, y, 9.1)]
            k.add('wall', tri, [[0, 1, 2] if s > 0 else [0, 2, 1]])
            k.bar('dress', [(s * A, y + .05, 7.08), (s * V, y + .05, 9.24)], .14, 5)
            k.string(min(s * V, s * A), max(s * V, s * A), y, 6.62, .22, .14)
            k.string(min(s * V, s * A), max(s * V, s * A), y, 2.3)
            if arm:
                roundel(k, s * (V + aisle), 5.85, .33, y, n=12)
            # angle buttresses at the outer corners, stair turrets beside the gable
            x = s * (A - .12)
            k.stack('wall', [(.15, x - .5, x + .5, y - .85, y + .6), (4.3, x - .5, x + .5, y - .85, y + .6),
                             (4.65, x - .42, x + .42, y - .55, y + .5), (7.75, x - .42, x + .42, y - .55, y + .5)])
            k.box('dress', x - .56, x + .56, y - .9, y + .62, 4.22, 4.33)
            k.pinnacle(x, y - .03, 7.7, 1.12, 3.4)
            x = s * (V + .08)
            k.stack('wall', [(.15, x - .44, x + .44, y - .9, y + .3), (5.9, x - .44, x + .44, y - .9, y + .3),
                             (6.3, x - .4, x + .4, y - .55, y + .3), (12.2, x - .4, x + .4, y - .5, y + .3),
                             (12.6, x - .36, x + .36, y - .36, y + .34)])
            for z in (5.85, 9.6):
                k.box('dress', x - .5, x + .5, y - (.96 if z < 7 else .6), y + .1, z - .06, z + .07)
            k.turn('dress', x, y, [(.5, 12.4), (.5, 15.2), (.58, 15.28), (.58, 15.42), (.44, 15.5), (.04, 18.6)], 8)
            for i in range(8):
                a = pi / 8 + tau * i / 8
                k.bar('dress', [(x + .5 * cos(a), y + .5 * sin(a), 12.6), (x + .5 * cos(a), y + .5 * sin(a), 15.25)], .05, 4)
            k.turn('dress', x, y, [(.03, 18.45), (.1, 18.65), (.03, 18.9)], 6)
        if arm == 0:
            panel(k, -V, V, .5, 6.75, [dict(c=.69 * i, w=.52, sill=1.75, spring=5.6, hood=.05, shaft=1, n=4, f=1.2)
                                       for i in range(-3, 4)], y, .34)
            rose(k, y, 9.55, 2.28)
        else:
            top = dict(c=0, w=2.7, sill=5.9, spring=9.5, lights=5, shaft=1, n=9)
            if arm == 2:
                panel(k, -V, V, 5.2, 13.5, [dict(c=1.45 * i, w=1.0, sill=6.2, spring=10.6, lights=2, kind='round', shaft=1, n=6)
                                            for i in (-1, 0, 1)], y, .4)
            else:
                panel(k, -V, V, 5.2, 13.5, [top], y, .42)
            panel(k, -V, V, .5, 5.2, [dict(c=0, w=1.5, sill=.95, spring=2.7, glass='oak', shaft=1, n=8,
                                          kind='round' if arm == 2 else 'point')], y, .5)
            for g, r in ((.24, .06), (.38, .08)):     # receding orders of the portal
                o = dict(c=0, w=1.5, sill=.95, spring=2.7, n=8, kind='round' if arm == 2 else 'point')
                k.mould('dress', [(a, y - .04, b) for a, b in outline(o, g)[1:-1]], r)
            for i in range(4):
                k.box('dress', -1.35 + .1 * i, 1.35 - .1 * i, y - .85 + .15 * i, y + .1, .15 + .2 * i, .36 + .2 * i)
            k.string(-V, V, y, 5.2, .22, .16)
        k.string(-V, V, y, 13.3, .24, .18)
        gable(k, 13.45, 18.75, V - .1, y)
        if arm:
            roundel(k, 0, 15.2, .62, y, n=20)
            for i in range(4):
                a = pi / 4 + pi / 2 * i
                k.bar('dress', [(0, y - .03, 15.2), (.6 * cos(a), y - .03, 15.2 + .6 * sin(a))], .035, 4)
        else:
            o = dict(c=0, w=1.25, sill=14.05, spring=14.95, lights=3, n=6)
            k.add('glass', [(a, y - .02, b) for a, b in outline(o)[::-1]], [list(range(len(outline(o))))])
            k.mould('dress', [(a, y - .02, b) for a, b in outline(o)], .07)
            tracery(k, o, y - .03)
            k.string(-.75, .75, y, 13.95, .1, .1)
        k.place(arms=(1, 3) if arm == 1 else (arm,))


def rose(k, y, zc, R):
    """Wheel of twelve petals in a square frame, after Hollar's east prospect and Ferrey's drawing."""
    n, d, h = 48, .32, 2.85
    c = [(cos(tau * i / n), sin(tau * i / n)) for i in range(n)]
    box = []
    for a, b in c:
        m = max(abs(a) / V, abs(b) / h)
        box.append((a / m, zc + b / m))
    k.add('wall', [(R * a, y, zc + R * b) for a, b in c] + [(a, y, b) for a, b in box],
          [[(i + 1) % n, i, i + n, (i + 1) % n + n] for i in range(n)])
    # square corners missed by the radial fan
    k.add('wall', [(-V, y, 6.7), (V, y, 6.7), (V, y, 6.75), (-V, y, 6.75)], [[0, 1, 2, 3]])
    k.box('wall', -V, V, y + .02, y + .1, 12.38, 13.5)
    k.add('dress', [(R * a, y, zc + R * b) for a, b in c] + [((R - .08) * a, y + d, zc + (R - .08) * b) for a, b in c],
          [[(i + 1) % n, (i + 1) % n + n, i + n, i] for i in range(n)])
    k.add('rose', [((R - .06) * a, y + d - .02, zc + (R - .06) * b) for a, b in c], [list(range(n))],
          uv=[[(.5 + .49 * a, .5 + .49 * b) for a, b in c]])
    g = y + d - .1

    def circle(cx, cz, r, t, yy, m=n):
        k.mould('dress', [(cx + r * cos(tau * i / m), yy, cz + r * sin(tau * i / m)) for i in range(m)], t, True)
    circle(0, zc, R + .09, .1, y - .02)
    circle(0, zc, R - .1, .075, g)
    circle(0, zc, .38, .06, g, 20)
    circle(0, zc, 1.42, .045, g, 36)
    for i in range(12):
        a = tau * i / 12
        k.mould('dress', [(.38 * cos(a), g, zc + .38 * sin(a)), (R * .93 * cos(a), g, zc + R * .93 * sin(a))], .047)
        b = a + pi / 12
        for r0, w, rise in ((1.0, .24, .36), (1.72, .4, .42)):   # pointed heads of petals and outer lights
            pts = [(-w, 0), (-w * .8, rise * .5), (0, rise), (w * .8, rise * .5), (w, 0)]
            k.mould('dress', [((r0 + v) * cos(b) - u * sin(b), g, zc + (r0 + v) * sin(b) + u * cos(b)) for u, v in pts], .034)
        circle(1.76 * cos(b), zc + 1.76 * sin(b), .3, .032, g, 9)
    for sx in (1, -1):
        for sz in (1, -1):
            circle(sx * 2.1, zc + sz * 2.08, .36, .055, y - .01, 14)
            k.add('glass', [(sx * 2.1 + .35 * cos(tau * i / 14), y - .015, zc + sz * 2.08 + .35 * sin(tau * i / 14))
                            for i in range(14)], [list(range(14))])
    k.string(-V, V, y, 6.62, .16, .12)


def tower():
    k = Kit('22 Tower: two tiers of triple lancets')
    y = -T
    panel(k, -T, T, 19.6, 28.2, [dict(c=1.62 * i, w=1.12, sill=20.4, spring=25.7, lights=2, shaft=1, n=6, f=1.25)
                                for i in (-1, 0, 1)], y, .5)
    panel(k, -T, T, 28.2, 34.5, [dict(c=1.62 * i, w=1.02, sill=29.2, spring=32.2, lights=2, n=5, f=1.25)
                                for i in (-1, 0, 1)], y, .5)
    k.add('wall', [(-T, y, 8.5), (T, y, 8.5), (T, y, 19.6), (-T, y, 19.6)], [[0, 1, 2, 3]])
    k.add('wall', [(-T, y, 34.5), (T, y, 34.5), (T, y, 36.3), (-T, y, 36.3)], [[0, 1, 2, 3]])
    for s in (1, -1):      # weathering that throws rain clear of the abutting roof
        k.mould('dress', [(s * (V + .1), y - .02, 13.9), (0, y - .02, 18.75)], .09)
    for z, h, p in ((19.45, .24, .18), (28.05, .26, .2), (28.7, .14, .1), (34.4, .26, .22)):
        k.string(-T, T, y, z, h, p)
    for i in range(13):    # blind arcade below the parapet
        x = -2.94 + i * .49
        if i < 12:
            k.mould('dress', [(x + .245 + a, y - .03, b) for a, b in head(.42, 35.55, 'point', 2)], .035)
        k.box('dress', x - .04, x + .04, y - .09, y + .04, 34.62, 35.6)
    for i in range(11):
        x = -3.2 + i * .64
        k.stack('dress', [(35.98, x - .06, x + .06, y - .05, y + .05), (36.24, x - .1, x + .1, y - .22, y + .05)])
    k.string(-T - .2, T + .2, y, 36.2, .3, .3)
    k.box('dress', -T - .2, T + .2, y - .2, y + .06, 36.45, 36.85)
    for i in range(7):
        x = -2.31 + i * .77
        k.stack('dress', [(36.8, x - .23, x + .23, y - .2, y + .05), (37.28, x - .23, x + .23, y - .2, y + .05),
                          (37.38, x - .23, x + .23, y - .12, y - .03)])
    for s in (1, -1):      # angle buttresses with set-offs
        x = s * (T - .42)
        k.stack('wall', [(8.2, x - .42, x + .42, y - .62, y + .1), (19.3, x - .42, x + .42, y - .62, y + .1),
                         (19.8, x - .4, x + .4, y - .5, y + .1), (28.0, x - .4, x + .4, y - .5, y + .1),
                         (28.6, x - .37, x + .37, y - .36, y + .1), (34.3, x - .37, x + .37, y - .36, y + .1),
                         (34.9, x - .34, x + .34, y - .2, y + .1), (36.3, x - .34, x + .34, y - .2, y + .1)])
        for z in (22.2, 25.2, 31.4):
            k.box('dress', x - .47, x + .47, y - (.56 if z < 28 else .43), y + .05, z, z + .12)
        for z0, z1, p in ((22.6, 24.9, .5), (28.9, 31.2, .36)):    # shallow niches
            k.mould('dress', [(x - .2, y - p, z0), (x - .2, y - p, z1 - .5)] + [(x + a, y - p, b) for a, b in
                            head(.4, z1 - .5, 'point', 3)[1:]] + [(x + .2, y - p, z0)], .045)
    k.place(arms=range(4))

    k = Kit('23 Tower roof gutter and corner pinnacles')
    k.box('lead', -T + .02, T - .02, -T + .02, T - .02, 36.1, 36.55)
    for sx, sy in ((1, 1), (1, -1), (-1, -1), (-1, 1)):
        x, y = sx * (T - .12), sy * (T - .12)
        k.turn('dress', x, y, [(.56, 35.9), (.68, 36.4), (.68, 36.85), (.52, 36.95), (.52, 39.4), (.63, 39.52),
                               (.63, 39.68), (.46, 39.78), (.05, 43.3)], 8)
        for i in range(8):
            a = pi / 8 + tau * i / 8
            c, s = cos(a), sin(a)
            k.bar('dress', [(x + .53 * c, y + .53 * s, 36.9), (x + .53 * c, y + .53 * s, 39.5)], .055, 4)
            for z in (40.6, 41.5, 42.3):
                r = .46 + (.05 - .46) * (z - 39.78) / 3.52
                k.crocket('dress', x + r * c, y + r * s, z, c * 1.2, s * 1.2, .08)
        k.turn('gilt', x, y, [(.04, 43.2), (.12, 43.38), (.12, 43.46), (.04, 43.6), (.018, 44.5)], 6)
        k.solid('gilt', [(x, y - .012, 44.12), (x + .42, y - .012, 44.27), (x, y - .012, 44.42),
                         (x, y + .012, 44.12), (x + .42, y + .012, 44.27), (x, y + .012, 44.42)],
                [[0, 1, 2], [5, 4, 3], [0, 3, 4, 1], [1, 4, 5, 2], [2, 5, 3, 0]])
    k.place()


def spire():
    k = Kit('24 Lead-covered timber spire')
    z0, z1 = 36.4, 61.4
    q = 1 / cos(pi / 8)

    def ap(z):
        return .1 + (2.62 - .1) * (z1 - z) / (z1 - 38.2)
    prof = [(3.0 * q, z0), (2.98 * q, 36.9), (2.72 * q, 37.6)] + [(ap(z) * q, z) for z in (38.2, 43, 48, 53, 57.5, z1)]
    k.turn('lead', 0, 0, prof, 8)
    for i in range(8):
        a = pi / 8 + tau * i / 8
        k.bar('lead', [(r * cos(a), r * sin(a), z) for r, z in prof], .1, 6)
        b = tau * i / 8                        # rolls between the lead sheets, up each face
        for off, top in ((-.62, 50.), (0., 59.), (.62, 50.)):
            k.bar('lead', [(ap(z) * cos(b) - off * sin(b) * (ap(z) / 2.6), ap(z) * sin(b) + off * cos(b) * (ap(z) / 2.6), z)
                           for z in (38.2, top)], .045, 4)
    for z in (38.15, 40.2, 42.4, 44.7, 47.1, 49.6, 52.2, 54.9, 57.6):
        r = ap(z) * q
        k.turn('lead', 0, 0, [(r - .02, z - .07), (r + .045, z - .02), (r + .045, z + .03), (r - .02, z + .08)], 8)
    k.place()

    def lucarne(name, z, w, h, spots):
        k = Kit(name)
        y = -ap(z)
        f, b = y - .32, -ap(z + h) + .3
        k.loft('oak', [[(-w / 2, d, z), (w / 2, d, z), (w / 2, d, z + h * .62), (0, d, z + h), (-w / 2, d, z + h * .62)]
                       for d in (f, b)])
        for s in (1, -1):
            k.loft('lead', [[(s * (w / 2 + .1), d, z + h * .55), (s * (w / 2 + .1), d, z + h * .55 + .1), (0, d, z + h + .14),
                             (0, d, z + h + .02)] for d in (f - .1, b)])
            k.box('oak', s * w / 2 - .05, s * w / 2 + .05, f - .06, f + .05, z - .02, z + h * .64)
        k.box('lead', -w / 2 - .1, w / 2 + .1, f - .12, b, z - .08, z + .03)
        for i in range(4):                    # louvre boards
            zz = z + .12 + i * h * .52 / 4
            k.solid('oak', [(-w / 2, f - .07, zz), (w / 2, f - .07, zz), (w / 2, f + .03, zz + .12), (-w / 2, f + .03, zz + .12),
                            (-w / 2, f - .07, zz + .03), (w / 2, f - .07, zz + .03), (w / 2, f + .03, zz + .15), (-w / 2, f + .03, zz + .15)],
                    [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [2, 3, 7, 6], [1, 2, 6, 5], [3, 0, 4, 7]])
        k.turn('gilt', 0, f + .02, [(.03, z + h + .05), (.07, z + h + .22), (.015, z + h + .5)], 6)
        k.place(spots)
    lucarne('25 Lower lucarnes', 40.9, .95, 1.75, [(0, 0, i) for i in range(4)])
    lucarne('26 Middle lucarnes', 45.6, .75, 1.4, [(0, 0, i + .5) for i in range(4)])
    lucarne('27 Upper lucarnes', 50.6, .55, 1.1, [(0, 0, i) for i in range(4)])

    k = Kit('28 Clock on the spire')      # Hollar shows the dial just above the parapet
    y, z, r = -2.86, 38.95, .92
    k.loft('oak', [[(-1.02, d, z - 1.02), (1.02, d, z - 1.02), (1.02, d, z + 1.02), (-1.02, d, z + 1.02)] for d in (y, y + .8)])
    k.bar('gilt', [(r * cos(tau * i / 24), y - .02, z + r * sin(tau * i / 24)) for i in range(24)], .05, 5, True)
    k.bar('gilt', [(.6 * cos(tau * i / 20), y - .02, z + .6 * sin(tau * i / 20)) for i in range(20)], .03, 4, True)
    for i in range(12):
        a = tau * i / 12
        k.bar('gilt', [(.63 * cos(a), y - .02, z + .63 * sin(a)), (.86 * cos(a), y - .02, z + .86 * sin(a))], .03, 4)
    k.bar('gilt', [(-.12, y - .06, z - .16), (.3, y - .06, z + .42)], .035, 4)
    k.turn('gilt', 0, y - .04, [(.05, z - .06), (.09, z), (.05, z + .06)], 6)
    k.place(arms=(3,))

    k = Kit('29 Pommel, cross and weathercock')
    k.turn('gilt', 0, 0, [(.13, 61.3), (.2, 61.42), (.12, 61.5)] +
           [(.36 * sin(pi * i / 8) + .03, 61.84 - .36 * cos(pi * i / 8)) for i in range(1, 8)] + [(.07, 62.25)], 14, True)
    k.box('gilt', -.055, .055, -.055, .055, 62.1, 64.0)
    k.box('gilt', -.52, .52, -.05, .05, 63.05, 63.16)
    for x, z in ((-.54, 63.1), (.54, 63.1)):
        k.turn('gilt', x, 0, [(.03, z - .13), (.11, z), (.03, z + .13)], 6)
    k.loft('gilt', [[(x, s * w, zz) for s, zz in ((0, z - h), (1, z), (0, z + h), (-1, z))] for x, w, h, z in
                    ((-.52, .1, .02, 64.2), (-.3, .05, .05, 64.12), (0, .12, .14, 64.1), (.24, .07, .09, 64.24), (.4, .015, .02, 64.2))])
    for s in (1, -1):
        k.solid('gilt', [(.14, s * .06, 64.14), (-.16, s * .06, 64.14), (-.2, s * .5, 64.42), (0., s * .06, 64.2)],
                [[0, 1, 2], [0, 2, 3], [1, 3, 2], [0, 3, 1]])
    k.place()


def chapter_house():
    """Two-storey cloister round a small octagon, in the angle of nave and south transept (1332)."""
    cx, cy, h = -10.55, 10.55, 3.3
    k = Kit('30 Cloister range')
    w = 2 * h / 4
    ops = []
    for i in range(4):
        ops.append(dict(c=-h + (i + .5) * w, w=1.0, sill=.95, spring=1.55, lights=2, n=3, hood=.045))
    panel(k, -h, h, .2, 2.65, ops, -h, .22)
    panel(k, -h, h, 2.65, 4.5, [dict(o, w=.8, sill=3.0, spring=3.55, lights=1) for o in ops], -h, .2)
    k.string(-h, h, -h, 2.55)
    k.string(-h - .08, h + .08, -h, 4.4, .2, .12)
    for i in range(8):
        x = -h + (i + .5) * h / 4
        k.box('dress', x - .23, x + .23, -h - .09, -h + .08, 4.5, 4.85)
    for i in range(5):
        x = -h + i * w
        k.stack('wall', [(.15, x - .13, x + .13, -h - .34, -h + .08), (2.4, x - .13, x + .13, -h - .34, -h + .08),
                         (2.65, x - .13, x + .13, -h - .2, -h + .08), (4.0, x - .13, x + .13, -h - .2, -h + .08),
                         (4.3, x - .13, x + .13, -h - .03, -h + .08)])
    k.solid('lead', [(-h, -h + .05, 4.45), (h, -h + .05, 4.45), (h - 1.15, -h + 1.15, 4.75), (-h + 1.15, -h + 1.15, 4.75),
                     (-h + 1.15, -h + 1.15, .3), (h - 1.15, -h + 1.15, .3)], [[0, 1, 2, 3], [3, 2, 5, 4], [0, 3, 4], [1, 5, 2], [0, 4, 5, 1]])
    k.place([(cx, cy, r) for r in range(4)])
    k = Kit('31 Octagonal chapter house')
    R = 1.75
    q = 1 / cos(pi / 8)
    k.turn('wall', 0, 0, [(R * q, .2), (R * q, 7.3)], 8)
    k.turn('dress', 0, 0, [(R * q, 7.2), ((R + .14) * q, 7.35), ((R + .14) * q, 7.7), ((R - .1) * q, 7.75)], 8)
    k.turn('lead', 0, 0, [((R - .06) * q, 7.6), (.75, 9.6), (.05, 11.9)], 8)
    k.turn('gilt', 0, 0, [(.05, 11.7), (.13, 11.95), (.03, 12.15), (.015, 12.6)], 6)
    for i in range(8):
        a = pi / 8 + tau * i / 8
        c, s = cos(a), sin(a)
        r = R * q
        k.bar('lead', [((R - .06) * q * c, (R - .06) * q * s, 7.62), (.75 * c, .75 * s, 9.62), (.05 * c, .05 * s, 11.9)], .05, 4)
        ring = lambda e, z: [((r + u) * c - v * s, (r + u) * s + v * c, z) for u, v in ((-.1, -.12), (e, -.12), (e, .12), (-.1, .12))]
        k.loft('wall', [ring(.42, .2), ring(.42, 4.9), ring(.26, 5.2), ring(.26, 7.9)])
        k.pinnacle(r * c + .08 * c, r * s + .08 * s, 7.8, .3, 1.5)
    k.place([(cx, cy, 0)])
    k = Kit('32 Chapter house windows')
    o = dict(c=0, w=.85, sill=4.95, spring=6.1, lights=2, n=4)
    pts = outline(o)
    k.add('glass', [(a, -R - .02, b) for a, b in pts[::-1]], [list(range(len(pts)))])
    k.mould('dress', [(a, -R - .02, b) for a, b in pts], .055)
    tracery(k, o, -R - .035, .03)
    k.place([(cx, cy, i / 2) for i in range(8)])


def pauls_cross():
    """The open-air pulpit north-east of the crossing, rebuilt by Bishop Kempe about 1449."""
    k = Kit("33 Paul's Cross")
    x, y = 10.75, -10.75
    for i in range(4):
        k.turn('plinth', x, y, [(2.15 - .32 * i, .2 + .19 * i), (2.15 - .32 * i, .44 + .19 * i)], 8)
    k.turn('dress', x, y, [(1.0, .95), (1.0, 1.1), (.86, 1.2), (.86, 1.75), (1.02, 1.87), (1.02, 2.0)], 8)
    k.turn('oak', x, y, [(.84, 1.9), (.84, 2.02)], 8)
    for i in range(8):
        a = pi / 8 + tau * i / 8
        c, s = cos(a), sin(a)
        k.turn('oak', x + .9 * c, y + .9 * s, [(.075, 1.95), (.055, 2.1), (.055, 3.75), (.085, 3.95)], 6)
        b = a + pi / 8
        if i != 2:
            for u in (-.2, 0, .2):
                k.box('oak', x + .84 * cos(b) - u * sin(b) - .03, x + .84 * cos(b) - u * sin(b) + .03,
                      y + .84 * sin(b) + u * cos(b) - .03, y + .84 * sin(b) + u * cos(b) + .03, 1.95, 2.6)
            k.bar('oak', [(x + .9 * c, y + .9 * s, 2.6), (x + .9 * cos(a + pi / 4), y + .9 * sin(a + pi / 4), 2.6)], .05, 4)
        pts = [(x + .9 * c, y + .9 * s, 3.5), (x + .85 * cos(b), y + .85 * sin(b), 3.86), (x + .9 * cos(a + pi / 4), y + .9 * sin(a + pi / 4), 3.5)]
        k.bar('oak', pts, .045, 4)
        prof = [(1.2, 3.95), (1.12, 4.25), (.92, 4.6), (.6, 4.88), (.3, 5.15), (.14, 5.55)]
        k.bar('lead', [(x + r * c, y + r * s, z) for r, z in prof], .045, 4)
    k.turn('lead', x, y, [(1.0, 3.84), (1.24, 3.88), (1.2, 3.95), (1.12, 4.25), (.92, 4.6), (.6, 4.88), (.3, 5.15), (.14, 5.55), (.06, 5.8)], 8)
    k.box('gilt', x - .035, x + .035, y - .035, y + .035, 5.7, 6.7)
    k.box('gilt', x - .24, x + .24, y - .03, y + .03, 6.3, 6.37)
    k.place()


def build():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    MATS.clear()
    TILE.clear()
    surfaces()
    churchyard()
    bays()
    buttresses()
    roofs()
    ends()
    tower()
    spire()
    chapter_house()
    pauls_cross()


if __name__ == '__main__':
    build()
