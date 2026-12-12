"""
Great Library of Alexandria Portico (c. 250 BCE). Blender kit refinement.
Original public model SHA-256 40cff6493857d30f316a91a3136c853bf322bd01b67efd5b4147ecbf8053408b.
Keep this model with the original slot metadata and creator credit.
Call build() in an empty scene, then use the kit embedded glTF exporter.
"""
import bmesh
import math
import bpy
from math import atan2, cos, sin, pi, tau, sqrt, floor, hypot, radians, ceil, exp
from mathutils import Vector, Matrix


# Dimensions in metres. Floors rise on +Z, the visitor approaches from -Y.
# Each swatch has a scale in metres so neighbouring courses meet at the same height.
_MATS, _TILES = {}, {}


def clamp(v):
    return min(1., max(0., v))


def speck(x, y):
    k = (x * 982451653 + y * 104729 + 73309) & 0xffffffff
    k = ((k ^ (k >> 16)) * 2246822519) & 0xffffffff
    return ((k ^ (k >> 13)) & 65535) / 65535. - .5


def weatherfield(u, v, nx, ny):
    # Periodic value noise, smoothly interpolated across both texture seams.
    i,j=floor(nx*u),floor(ny*v)
    x,y=nx*u-i,ny*v-j
    x,y=x*x*(3.-2.*x), y*y*(3.-2.*y)
    a=speck(i%nx,j%ny)*(1-x)+speck((i+1)%nx,j%ny)*x
    b=speck(i%nx,(j+1)%ny)*(1-x)+speck((i+1)%nx,(j+1)%ny)*x
    return a*(1-y)+b*y


def wall_occlusion(heights, n):
    """Bake shadow into the recessed joints of an actual displaced masonry sample."""
    # Surround the tile with a few extra courses to prevent a seam at either edge.
    pad = 5
    pitch = n + 2 * pad + 1
    coords = [(i / n, j / n, heights[j % n][i % n] / n)
              for j in range(-pad, n + pad + 1) for i in range(-pad, n + pad + 1)]
    faces = [(k, k + 1, k + 1 + pitch, k + pitch) for k in range(pitch * (pitch - 1))
             if k % pitch != pitch - 1]
    mesh = bpy.data.meshes.new('Masonry relief sample')
    mesh.from_pydata(coords, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name='Baking')
    uv.data.foreach_set('uv', [a for loop in mesh.loops for a in coords[loop.vertex_index][:2]])
    obj = bpy.data.objects.new('Mortar bed', mesh)
    ctx = bpy.context
    ctx.collection.objects.link(obj)
    ctx.view_layer.objects.active = obj
    obj.select_set(True)
    img = bpy.data.images.new('Baked joints', width=n, height=n, alpha=False, float_buffer=True)
    img.colorspace_settings.name = 'Non-Color'
    mat = bpy.data.materials.new('Baking card')
    if not mat.node_tree:
        mat.use_nodes = True
    target = mat.node_tree.nodes.new('ShaderNodeTexImage')
    target.image = img
    mat.node_tree.nodes.active = target
    mesh.materials.append(mat)
    scene = ctx.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 12
    scene.cycles.seed = 17
    scene.cycles.use_denoising = False
    bpy.ops.object.bake(type='AO', margin=0)
    pixels = list(img.pixels)[::4]
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(mesh)
    bpy.data.materials.remove(mat)
    bpy.data.images.remove(img)
    return pixels


def finish(key, name, hexcolour, rough, metal, kind, metres, n=96, glaze=0., glow=None):
    """Build a periodic material swatch and pack the three PBR maps in memory."""
    rgb = tuple(int(hexcolour[k:k+2], 16) / 255 for k in (0, 2, 4))
    joints = kind in ('block', 'brick', 'faience', 'english', 'flagstone')
    colour, orm, normal, heights = [], [], [], []
    for j in range(n):
        row = []
        v = j / n
        for i in range(n):
            u = i / n
            grit = speck(i, j)
            a, b = u*tau, v*tau
            stain = (.36 * sin(3*a + 2*b + .9*sin(a - 2*b)) +
                     .31 * cos(5*a - 4*b + 1.7*sin(b)) + .18 * sin(11*a + 3*b) +
                     .15 * sin(13*b - 9*a + 2.*sin(3*b)))
            streak = .55*cos(9*a+sin(2*b)) + .45*sin(25*a+1.5*sin(b))
            chisel = .1*stain + .04*grit
            delta = .12*stain + .11*grit + .04*streak
            weather = 0.
            colour_bias=(0.,0.,0.)
            if joints:
                courses = 12 if kind in ('brick','english') else 8
                y = v * courses
                # Alternate rows of stretchers and headers in English brickwork.
                across = courses if kind == 'english' and floor(y)%2 else courses//2
                x = u * across + .5 * (floor(y) % 2)
                bed = min(abs(x-round(x)) * n / across, abs(y-round(y)) * n / courses)
                recess = clamp(1.-bed*.64)
                face = speck(floor(x) % across, floor(y))
                chisel += .18*face - .91*recess
                delta += .22*face - .26*recess
                weather = .11*recess
            elif kind == 'timber':
                vein = sin(23*a + 4*sin(4*a + .5*sin(2*b)) + .7*stain)
                chisel = .06*vein + .035*stain
                delta += .17*vein + .12*streak
            elif kind == 'sheet':
                seam = max(0., 1.-abs(4*u-round(4*u))*n/5)
                chisel = .015*stain + .42*seam
                delta += .08*streak-.18*seam
                weather = .06*stain
            elif kind in ('marble','tuff'):
                field=weatherfield(u,v,6,5)+.5*weatherfield(u,v,17,21)
                if kind == 'marble':
                    vein=.19*exp(-19*abs(sin(a+1.49*sin(b)+2.3*field)))
                    delta=.079*field+.097*grit-vein
                    chisel=.022*field+.011*grit
                    colour_bias=(.025*field,.011*field,0.)
                else:
                    delta=.249*field+.153*grit
                    chisel=.057*field+.124*grit
            elif kind == 'water':
                wave=sin(6.*b+1.37*sin(3*a-.34*b)+.357*stain)
                delta=.097*wave+.066*stain+.013*grit
                chisel=.061*wave+.093*stain
                weather=.042*stain
            elif kind == 'canvas':
                seam=max(0.,1.-abs(2.*u-round(2.*u))*n/4)
                grain=weatherfield(u,v,7,9)
                delta=.115*grain+.077*grit-.147*seam
                chisel=.053*grit+.097*seam
            elif kind == 'render':
                # Rain tracks start at the slab edges and leach into older cement.
                broad=weatherfield(u,v,5,7)+.38*weatherfield(u,v,11,16)
                tracks=weatherfield(u+.003*stain,v,39,5)+.5*weatherfield(u,v,77,8)
                damp=clamp(.064+.826*tracks-.773*broad+.258*grit)
                scale=clamp(1.32*broad+.7*tracks+.73*grit-.17)
                delta=.33*broad+.137*grit-.55*damp+.043*tracks-.131*scale
                chisel=.132*grit+.117*broad-.51*scale
                colour_bias=(.022*scale,.034*damp,-.042*scale)
                weather=-.07*damp
            elif kind == 'lapis':
                line = 11*sin(a+.63*sin(2*b)) + 3.43*sin(5*b+a) + 1.7*stain
                delta = .21*stain + .083*grit + .37*exp(-9*abs(sin(line)))
                chisel = .021*stain + .016*grit
                weather = .17*stain
            elif kind == 'verdigris':
                warp=.066*weatherfield(u,v,6,4)+.01*stain
                oxide=weatherfield(u+warp,v,5,5)+.57*weatherfield(u,v,13,11)
                rain=weatherfield(u+.12*warp,v,43,5)+.28*weatherfield(u,v,18,4)
                bloom=.11*clamp((oxide-.213)*4.)
                delta = .23*oxide+.13*rain+.068*grit
                chisel=.053*oxide+.041*rain+.029*grit
                weather=.112*oxide+.121*rain
                colour_bias=(bloom,.32*bloom,.15*bloom)
            elif kind == 'rolled':
                grain=weatherfield(u,v,5,6)+.317*weatherfield(u,v,11,14)
                streaks=weatherfield(u,v,33,6)
                delta=.16*grain+.101*streaks+.063*grit
                chisel=.035*grain+.015*grit
                weather=.079*grain+.084*streaks
                colour_bias=(.042*grain,.023*streaks,.036*streaks)
            elif kind == 'bronze':
                chisel *= .35
                delta = .12*stain + .04*grit + .05*sin(32*b + .1*streak)
                weather = .14*max(0., -stain)
            elif kind == 'glass':
                delta = .06*stain-.033*streak+.02*grit
                chisel = .002*sin(4*a+3*b)
            elif kind == 'slate':
                lip = max(0.,1.-abs(6*v-round(6*v))*n/8)
                delta += .11*streak - .27*lip
                chisel += .045*sin(12*a) - .55*lip
            row.append(chisel)
            colour.extend([clamp(c*(1+delta)+t) for c,t in zip(rgb,colour_bias)] + [1.])
            orm.extend((1., clamp(rough + weather - delta*.24), metal, 1.))
        heights.append(row)
    if joints:
        occlusion = wall_occlusion(heights, n)
        for i, ao in enumerate(occlusion):
            for k in range(3):
                colour[4*i+k] *= .5 + .5*clamp(ao)
    for j in range(n):
        for i in range(n):
            dx = .5*(heights[j][i-1] - heights[j][(i+1)%n])
            dy = .5*(heights[j-1][i] - heights[(j+1)%n][i])
            fac = .5 / sqrt(1. + dx*dx + dy*dy)
            normal.extend((.5 + fac*dx, .5 + fac*dy, .5 + fac, 1.))

    mat = bpy.data.materials.new(name)
    if not mat.node_tree:
        mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    bs = nt.nodes.get('Principled BSDF')

    def image(label, values, data=True):
        img = bpy.data.images.new(name+' '+label, width=n, height=n, alpha=False)
        if data:
            img.colorspace_settings.name = 'Non-Color'
        img.pixels.foreach_set(values)
        img.update()
        img.pack()
        node = nt.nodes.new('ShaderNodeTexImage')
        node.image = img
        node.label = label
        return node.outputs['Color']

    nt.links.new(image('albedo', colour, False), bs.inputs['Base Color'])
    if kind == 'flagstone':
        bs.inputs['Roughness'].default_value=rough
        bs.inputs['Metallic'].default_value=metal
    else:
        channels = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(image('surface', orm), channels.inputs[0])
        nt.links.new(channels.outputs[1], bs.inputs['Roughness'])
        nt.links.new(channels.outputs[2], bs.inputs['Metallic'])
    if kind not in ('glass','satin','marble','rolled','lapis'):
        bump = nt.nodes.new('ShaderNodeNormalMap')
        nt.links.new(image('relief', normal), bump.inputs['Color'])
        nt.links.new(bump.outputs['Normal'], bs.inputs['Normal'])
    if glaze:
        bs.inputs['Coat Weight'].default_value = glaze
        bs.inputs['Coat Roughness'].default_value = .13
    if glow:
        bs.inputs['Emission Color'].default_value = (*glow[:3], 1.)
        bs.inputs['Emission Strength'].default_value = glow[3]
    _MATS[key] = mat
    _TILES[key] = metres


def prepare():
    _MATS.clear()
    _TILES.clear()
    for obj in list(bpy.context.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def group(name):
    global _title, _points, _faces, _surfaces, _uv, _smooth
    _title = name
    _points, _faces, _surfaces, _uv, _smooth = [], [], [], [], []


def place(positions=((0.,0.,0.,0.),)):
    """Reuse a mesh for each matching bay, including all its joinery and glass."""
    mesh = bpy.data.meshes.new(_title)
    mesh.from_pydata(_points, [], _faces)
    mesh.update()
    for key in dict.fromkeys(_surfaces):
        mesh.materials.append(_MATS[key])
    keys = list(dict.fromkeys(_surfaces))
    mesh.polygons.foreach_set('material_index', [keys.index(k) for k in _surfaces])
    mesh.polygons.foreach_set('use_smooth', _smooth)
    uv = mesh.uv_layers.new(name='Surface')
    uv.data.foreach_set('uv', _uv)
    mesh.update()
    count = 0
    for x, y, z, angle, *scale in positions:
        obj = bpy.data.objects.new(_title, mesh)
        obj.location = (x,y,z)
        obj.rotation_euler[2] = angle
        if scale:
            obj.scale = scale
        bpy.context.collection.objects.link(obj)
        count += 1
    print(_title, len(mesh.loop_triangles)*count, 'triangles')


def add(key, pts, faces, smooth=0, uv=None):
    offset = len(_points)
    _points.extend(pts)
    tile = _TILES[key]
    for k, face in enumerate(faces):
        _faces.append(tuple(i+offset for i in face))
        _surfaces.append(key)
        _smooth.append(k < smooth)
        if uv and k < len(uv):
            coords = uv[k]
        else:
            # Project vertical faces on their own horizontal tangent, keeping
            # all mortar beds level. Use planar mapping on paving and soffits.
            a, b, c = [Vector(pts[i]) for i in face[:3]]
            normal = (b-a).cross(c-a).normalized()
            if abs(normal.z) > .8:
                coords = [(pts[i][0], pts[i][1]) for i in face]
            else:
                axis = Vector((-normal.y, normal.x, 0)).normalized()
                up = normal.cross(axis)
                coords = [(axis.dot(Vector(pts[i])), up.dot(Vector(pts[i]))) for i in face]
        _uv.extend(a/tile for pair in coords for a in pair)


def loft(key, rings, rounded=False, unwrap=False, close=True):
    """Solid from CCW sections. Continuous arc-length UVs for turned surfaces."""
    n = len(rings[0])
    pts = [p for ring in rings for p in ring]
    faces, uv = [], []
    if unwrap:
        u = [0.]
        ref = max(rings, key=lambda r: (Vector(r[0])-Vector(r[1])).length)
        for i in range(n):
            u.append(u[-1] + (Vector(ref[i]) - Vector(ref[(i+1)%n])).length)
        v = [rings[0][0][2]]
    for k in range(len(rings)-1):
        if unwrap:
            v.append(v[-1]+(Vector(rings[k+1][0])-Vector(rings[k][0])).length)
        for i in range(n):
            a = k*n+i
            b = k*n+(i+1)%n
            faces.append((a,b,b+n,a+n))
            if unwrap:
                uv.append(((u[i],v[k]),(u[i+1],v[k]),(u[i+1],v[k+1]),(u[i],v[k+1])))
    smooth = len(faces) if rounded else 0
    if close:
        faces.extend([tuple(reversed(range(n))), tuple(range(len(pts)-n,len(pts)))])
    add(key, pts, faces, smooth, uv)


def rect(x, y, z, w, d, cut=0., angle=0.):
    a, b = w*.5, d*.5
    c = min(cut,a*.99,b*.99)
    poly = [(-a,-b),(a,-b),(a,b),(-a,b)] if c <= 0 else [
        (-a+c,-b),(a-c,-b),(a,-b+c),(a,b-c),(a-c,b),(-a+c,b),(-a,b-c),(-a,-b+c)]
    ca,sa = cos(angle),sin(angle)
    return [(x+i*ca-j*sa, y+i*sa+j*ca, z) for i,j in poly]


def block(key, x,y,z, w,d,h, cut=0., angle=0., bevel=0.):
    b = min(bevel, min(w,d,h)*.49)
    if b:
        rings = [rect(x,y,z+t,w-2*q,d-2*q, max(cut,b)-.55*q,angle)
                 for t,q in ((0,b),(b,0),(h-b,0),(h,b))]
    else:
        rings = [rect(x,y,z+t,w,d,cut,angle) for t in (0,h)]
    loft(key, rings)


def turn(key,x,y,profile,n=24,phase=0.,smooth=True):
    loft(key,[[(x+r*cos(phase+tau*i/n), y+r*sin(phase+tau*i/n),z)
               for i in range(n)] for r,z in profile],smooth,True)


def drum(key,x,y,z,r,h,n=24,phase=0.,smooth=True):
    turn(key,x,y,[(r,z),(r,z+h)],n,phase,smooth)


def sheet(key, xz, y, depth):
    """Extrude a CCW elevation toward the rear."""
    rings = [[(x, y+t, z) for x,z in reversed(xz)] for t in (0,depth)]
    loft(key, rings)


def sweep(key, path, r, n=6, smooth=True, axis=None):
    """Parallel-transport a circular section along a centreline."""
    pts = [Vector(p) for p in path]
    rings = []
    for i,p in enumerate(pts):
        tangent = (pts[min(len(pts)-1,i+1)]-pts[max(0,i-1)]).normalized()
        if not i:
            ref = Vector(axis) if axis else Vector((1,0,0) if abs(tangent.x)<.8 else (0,1,0))
        ref = (ref - tangent*ref.dot(tangent)).normalized()
        side = tangent.cross(ref)
        rings.append([tuple(p+r*(cos(tau*k/n)*ref+sin(tau*k/n)*side)) for k in range(n)])
    loft(key, rings, smooth, True)


def rod(key, start, end, r, n=6):
    sweep(key,[start,end],r,n,n>4)


def arch(key,x,y,z,rx,rz,t,d,n=20,start=0.,end=pi):
    # Rectangular archivolt section with a continuously modelled intrados.
    rings = []
    for j in range(n+1):
        a = start+(end-start)*j/n
        rings.append([(x+(rx+s)*cos(a), y+b, z+(rz+s)*sin(a))
                      for s,b in ((0,0),(t,0),(t,d),(0,d))])
    loft(key,rings,close=abs(end-start)<tau-.0001)


def ring(key,x,y,z,r,t,n=32,m=6):
    rings = []
    for i in range(n+1):
        a = tau*i/n
        rings.append([(x+(r+t*cos(-tau*k/m))*cos(a), y+(r+t*cos(-tau*k/m))*sin(a),
                       z+t*sin(-tau*k/m)) for k in range(m)])
    loft(key,rings,True,True,False)

def map_courses(bm,material):
    # Project in metres. A steep wall shares the same course level with its
    # neighbour. The cap and plinth get a separate planar projection.
    uv=bm.loops.layers.uv.verify()
    bm.normal_update()
    m=next(_TILES[key] for key,value in _MATS.items() if value==material)
    for face in bm.faces:
        nx,ny,nz=face.normal
        for loop in face.loops:
            x,y,z=loop.vert.co
            if abs(nz)>.774:
                u,v=x,y
            elif abs(nx)>abs(ny):
                u,v=y,z
            else:
                u,v=x,z
            loop[uv].uv=(u/m,v/m)


def finalize_bm(name: str, bm: bmesh.types.BMesh, mat, uv_scale: float = 0.25):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    map_courses(bm,mat)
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
    prepare()
    finishes()

    mat_granite = _MATS['granite']
    mat_limestone = _MATS['limestone']
    mat_cedar = _MATS['cedar']
    mat_bronze = _MATS['bronze']
    mat_terracotta = _MATS['terracotta']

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

    # 2. One fluted column copied across the sixteen foundations.
    add_ionic_column(bm_cols,0.,0.,2.74,12.10,r_base=.52)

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
    master=finalize_bm("Ionic_Fluted_Colonnade",bm_cols,_MATS['paper'],.25)
    for k,(x,y,z,a) in enumerate(colonnade()):
        obj=master
        if k:
            obj=bpy.data.objects.new('Ionic_Fluted_Colonnade',master.data)
            bpy.context.collection.objects.link(obj)
        obj.location=(x,y,z)
        obj.rotation_euler.z=a
    finalize_bm("Limestone_Podium_Cella_Pediment", bm_limestone, mat_limestone, 0.25)
    finalize_bm("Ptolemaic_Bronze_Braziers_Trim", bm_bronze, mat_bronze, 0.30)
    finalize_bm("Terracotta_Tile_Roof", bm_roof, mat_terracotta, 0.25)
    details()

def finishes():
    finish('granite','AswanGranite','946653',.655,.029,'tuff',3.884,96)
    finish('limestone','PtolemaicLimestone','e4cd99',.737,.016,'block',3.381,142)
    finish('cedar','BibliothecaCedar','6a341e',.51,.017,'timber',2.418,94)
    finish('bronze','PtolemaicBronze','cc8c35',.293,.646,'bronze',2.178,96,.247)
    finish('terracotta','GreekTerracotta','b04b26',.717,.018,'slate',4.458,129)
    finish('blue','Egyptian blue','1a5170',.414,.118,'verdigris',1.846,126,.251)
    finish('paper','Cream marble and pale papyrus','f2dfad',.688,.015,'marble',3.561,113)
    finish('fire','Brazier coals','ed872a',.342,.0,'glass',1.551,87,.026,(1.,.243,.02,1.54))


def colonnade():
    return ([(x,y,0.,a) for x in (-10,-6,-2,2,6,10) for y,a in ((-8,0.),(8,pi))]+
        [(x,y,0.,a) for y in (-8/3,8/3) for x,a in ((-10,-pi/2),(10,pi/2))])


def details():
    group('Double Ionic scrolls')
    for s in (-1,1):
        x=s*.511
        rod('blue',(x,-.222,11.663),(x,-.403,11.663),.316,14)
        path=[]
        for j in range(21):
            t=j/20
            a=pi*(1.417-2.976*t)
            r=.302-.248*t
            path.append((x+s*r*cos(a),-.421,11.663+r*sin(a)))
        sweep('bronze',path,.037,5)
        rod('bronze',(x,-.395,11.663),(x,-.493,11.663),.058,7)
    turn('blue',0.,0.,[(.542,3.218),(.575,3.279),(.529,3.363)],14,smooth=False)
    drum('bronze',0.,0.,11.237,.516,.077,14)
    place(colonnade())

    group('Painted metope fields')
    block('blue',0.,0.,12.822,1.571,.14,.874)
    for x in (-.672,.672):
        for z in (12.938,13.527):
            rod('bronze',(x,0.,z),(x,-.121,z),.064,6)
    for k in range(6):
        a=k*pi/3
        petal=[(u*cos(a)-v*sin(a),13.249+u*sin(a)+v*cos(a)) for u,v in
               ((.107,-.061),(.279,-.095),(.396,0),(.279,.095),(.107,.061))]
        sheet('paper',petal,-.127,.094)
    rod('bronze',(0,-.074,13.25),(0,-.145,13.25),.181,10)
    place([(x,y,0.,a) for x in range(-9,10,2) for y,a in ((-8.784,0.),(8.784,pi))]+
          [(x,y,0.,a) for y in range(-7,8,2) for x,a in ((-10.989,-pi/2),(10.989,pi/2))])

    group('Winged sun and the painted pediment')
    sheet('blue',[(-9.64,14.767),(9.64,14.767),(0.,19.338)],-9.117,.149)
    for s in (-1,1):
        rod('bronze',(0.,-9.142,19.433),(s*9.993,-9.142,14.651),.102,6)
        # Long primary feathers below a line of shorter overlapping coverts.
        for j in range(9):
            x=.721+.529*j
            z=15.979+.254*sin(.57*j)-.037*j
            a=.056*j
            blade=[(s*x,z+.522),(s*(x+.753),z+.743),(s*(x+1.673-.081*j),z-.424),
                   (s*(x+1.237-.058*j),z-.441)]
            blade=blade[::-1] if s>0 else blade
            sheet('bronze' if j%3 else 'paper',blade,-9.19-.011*j,.164+.011*j)
            vane=[(s*(x-.043),z+.411),(s*(x+.668),z+.626),(s*(x+.967),z+.098),(s*(x+.376),z-.047)]
            sheet('terracotta' if j%2 else 'bronze',vane[::-1] if s>0 else vane,-9.352,.217)
    rod('bronze',(0.,-9.093,16.542),(0.,-9.43,16.542),1.14,24)
    rod('terracotta',(0.,-9.353,16.542),(0.,-9.502,16.542),.923,24)
    rod('bronze',(0.,-9.429,16.542),(0.,-9.56,16.542),.713,18)
    block('blue',0,-9.017,14.375,21.36,.26,.132)
    place([(0.,0.,0.,0.),(0.,0.,0.,pi)])

    group('Palm-leaf acroteria')
    for j in range(7):
        a=pi*(.085+.83*j/6)
        r=1.044+.716*sin(a)
        tip=[(u*cos(a)-v*sin(a),u*sin(a)+v*cos(a)) for u,v in
             ((.037,-.058),(.77*r,-.178),(r,0),(.77*r,.178),(.037,.058))]
        sheet('bronze' if j%2 else 'blue',tip,-.161,.26)
    rod('bronze',(0.,-.286,.198),(0.,.138,.198),.346,12)
    place([(0.,y,19.934,a) for y,a in ((-8.833,0.),(8.833,pi))]+
          [(x,y,15.254,a,.457,.648,.453) for y,a in ((-8.82,0.),(8.82,pi)) for x in (-10.85,10.85)])

    positions=[(x,y,0.,a) for x in (-4.8,4.8) for y,a in ((-4.841,0.),(4.841,pi))]+[
        (x,y,0.,a) for y in (-2.6,0.,2.6) for x,a in ((-7.453,-pi/2),(7.453,pi/2))]
    group('Papyri in cedar pigeonholes')
    for h in (4.402,5.239,6.076,6.913,7.75):
        block('cedar',0.,-.147,h,1.631,.454,.081)
        for i in range(4):
            x=(i-1.5)*.363
            z=h+.249
            y=.312+.059*sin(i*3.71+h*5)
            rod('paper',(x,.153,z),(x,-y,z),.154,8)
            rod('cedar',(x,-y+.018,z),(x,-y-.052,z),.051,6)
    for s in (-1,1):
        block('blue',s*.772,-.195,4.18,.137,.398,4.039)
    place(positions)

    group('Door hinges and ring pulls')
    for s in (-1,1):
        for z in (3.612,7.813):
            block('bronze',s*.982,-4.95,z,1.324,.167,.147)
        block('bronze',s*1.671,-4.902,2.859,.144,.156,6.227)
        rod('bronze',(s*.573,-4.794,5.521),(s*.573,-5.114,5.521),.181,11)
        arch('bronze',s*.573,-5.164,5.311,.258,.258,.087,.198,14,0.,tau)
    block('blue',0.,-4.921,9.031,4.172,.332,.353)
    block('bronze',0.,-5.028,9.376,4.657,.367,.142)
    place([(0.,0.,0.,0.),(0.,0.,0.,pi)])

    group('Offerings of light')
    for i in range(8):
        a=2.399*i
        x=.376*cos(a)
        y=.376*sin(a)
        h=.265+.617*sin(2.217*i)**2
        rows=[]
        for r,t in ((.194,0.),(.265,.21),(.191,.481),(.119,.794),(.025,1.)):
            u=x+.132*sin(5*t+a)+.16*t
            v=y+.072*cos(5*t+2*a)
            rows.append([(u+r*cos(j*tau/7),v+r*sin(j*tau/7),4.702+t*h) for j in range(7)])
        loft('fire',rows,True)
    place([(x,y,0.,a) for x in (-11.65,11.65) for y,a in ((-10.35,0.),(10.35,pi))])


if __name__ == "__main__":
    build()
