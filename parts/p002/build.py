"""
The Crystal Palace Transept (1851). Blender kit refinement.
Original public model SHA-256 75f7e7ef63f16f39ad698d3308ac5f7b0e13716fb88e8e76deae6b67aeb7dc62.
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
    if kind not in ('glass','satin','marble','rolled'):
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


def add_cyl(bm: bmesh.types.BMesh, cx: float, cy: float, z0: float, z1: float, r0: float, r1: float | None = None, segs: int = 10):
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


def add_arched_bay_row(bm_iron: bmesh.types.BMesh, bm_glass: bmesh.types.BMesh, axis: str, pos: float, start: float, end: float, count: int, z0: float, z1: float, skip_ends: bool = False):
    """Build a row of Paxton cast-iron arched bays with columns, arch spandrels, and plate glass."""
    step = (end - start) / count
    arch_r = step * 0.44
    z_spring = z1 - arch_r - 0.55
    thick = 0.24
    # Columns at each bay boundary (skip ends on side walls so corners are not duplicated)
    col_range = range(1, count) if skip_ends else range(count + 1)
    for i in col_range:
        c = start + i * step
        if axis == "Y":
            add_cyl(bm_iron, c, pos, z0 - 0.05, z1 + 0.05, 0.143, 0.133, segs=6)
            add_box(bm_iron, c, pos, z0 + 0.18, 0.38, 0.38, 0.42)
            add_box(bm_iron, c, pos, z1 - 0.14, 0.38, 0.38, 0.30)
        else:
            add_cyl(bm_iron, pos, c, z0 - 0.05, z1 + 0.05, 0.143, 0.133, segs=6)
            add_box(bm_iron, pos, c, z0 + 0.18, 0.38, 0.38, 0.42)
            add_box(bm_iron, pos, c, z1 - 0.14, 0.38, 0.38, 0.30)
    # Continuous glass backing & sill/header + arch ribs per bay
    if axis == "Y":
        add_box_bounds(bm_glass, start + 0.08, end - 0.08, pos - 0.06, pos + 0.06, z0 + 0.15, z1 - 0.15)
        add_box_bounds(bm_iron, start - 0.20, end + 0.20, pos - 0.20, pos + 0.20, z0 - 0.04, z0 + 0.28)
        add_box_bounds(bm_iron, start - 0.22, end + 0.22, pos - 0.22, pos + 0.22, z1 - 0.28, z1 + 0.06)
    else:
        add_box_bounds(bm_glass, pos - 0.06, pos + 0.06, start + 0.08, end - 0.08, z0 + 0.15, z1 - 0.15)
        add_box_bounds(bm_iron, pos - 0.20, pos + 0.20, start - 0.20, end + 0.20, z0 - 0.04, z0 + 0.28)
        add_box_bounds(bm_iron, pos - 0.22, pos + 0.22, start - 0.22, end + 0.22, z1 - 0.28, z1 + 0.06)

    segs = 6
    for i in range(count):
        mid = start + (i + 0.5) * step
        # Center vertical glazing mullion + transom
        if axis == "Y":
            add_box(bm_iron, mid, pos, (z0 + z_spring) * 0.5, 0.10, thick, z_spring - z0 + 0.10)
            add_box(bm_iron, mid, pos, z_spring, step * 0.92, thick, 0.14)
        else:
            add_box(bm_iron, pos, mid, (z0 + z_spring) * 0.5, thick, 0.10, z_spring - z0 + 0.10)
            add_box(bm_iron, pos, mid, z_spring, thick, step * 0.92, 0.14)
        # Semicircular iron arch rib
        for s in range(segs):
            a0 = math.pi * s / segs
            a1 = math.pi * (s + 1) / segs
            if axis == "Y":
                p0 = (mid - arch_r * math.cos(a0), pos, z_spring + arch_r * math.sin(a0))
                p1 = (mid - arch_r * math.cos(a1), pos, z_spring + arch_r * math.sin(a1))
            else:
                p0 = (pos, mid - arch_r * math.cos(a0), z_spring + arch_r * math.sin(a0))
                p1 = (pos, mid - arch_r * math.cos(a1), z_spring + arch_r * math.sin(a1))
            add_beam(bm_iron, p0, p1, 0.22, 0.14)


def add_lattice_band(bm_steel: bmesh.types.BMesh, axis: str, pos: float, start: float, end: float, count: int, z0: float, z1: float):
    step = (end - start) / count
    for i in range(count):
        a = start + i * step
        b = a + step
        if axis == "Y":
            add_beam(bm_steel, (a, pos, z0), (b, pos, z1), 0.10, 0.08)
            add_beam(bm_steel, (a, pos, z1), (b, pos, z0), 0.10, 0.08)
        else:
            add_beam(bm_steel, (pos, a, z0), (pos, b, z1), 0.10, 0.08)
            add_beam(bm_steel, (pos, a, z1), (pos, b, z0), 0.10, 0.08)


def add_finial(bm_bronze: bmesh.types.BMesh, cx: float, cy: float, z0: float, height: float = 1.90):
    add_box(bm_bronze, cx, cy, z0 + 0.14, 0.36, 0.36, 0.32)
    add_cyl(bm_bronze, cx, cy, z0 + 0.28, z0 + height * 0.42, 0.15, 0.10, segs=8)
    add_cyl(bm_bronze, cx, cy, z0 + height * 0.40, z0 + height, 0.13, 0.015, segs=8)


def build():
    prepare()
    finishes()

    mat_granite = _MATS['granite']
    mat_iron = _MATS['iron']
    mat_steel = _MATS['steel']
    mat_glass = _MATS['glass']
    mat_oak = _MATS['oak']
    mat_bronze = _MATS['bronze']

    bm_granite = bmesh.new()
    bm_oak = bmesh.new()
    bm_iron = bmesh.new()
    bm_steel = bmesh.new()
    bm_glass = bmesh.new()
    bm_bronze = bmesh.new()

    # 1. Hyde Park Granite Plinth & Entrance Staircase (Z = 0.0 .. 1.85 m)
    add_box_bounds(bm_granite, -13.40, 13.40, -10.80, 10.80, 0.00, 0.52)
    add_box_bounds(bm_granite, -12.95, 12.95, -10.35, 10.35, 0.48, 0.96)
    add_box_bounds(bm_granite, -12.50, 12.50, -9.95, 9.95, 0.92, 1.38)
    # Front & rear entrance staircases extending to Y = +-12.74
    for sy in (-1.0, 1.0):
        for step in range(5):
            z0 = step * 0.27
            z1 = (step + 1) * 0.27 + 0.04
            y_out = sy * (12.74 - step * 0.48)
            y_in = sy * 9.85
            add_box_bounds(bm_granite, -5.00, 5.00, min(y_out, y_in), max(y_out, y_in), max(0.0, z0 - 0.04), z1)
        for sx in (-1.0, 1.0):
            add_box_bounds(bm_granite, sx * 4.95, sx * 5.85, sy * 9.85, sy * 12.60, 0.00, 1.85)

    # 2. Interior Oak Exhibition Gallery Decks (Z = 1.15 .. 15.35 m)
    add_box_bounds(bm_oak, -12.20, 12.20, -9.60, 9.60, 1.15, 1.48)
    # Leave an open centre through the decks for the trees under the vault.
    for z,hw,hd in ((5.75,12.,7.75),(10.55,11.90,5.55),(15.05,11.80,5.45)):
        for sign in (-1,1):
            add_box(bm_oak,0.,sign*(hd+4.21)/2,z+.163,hw*2,hd-4.21,.326)
            add_box(bm_oak,sign*(hw+9.42)/2,0.,z+.163,hw-9.42,8.419,.326)

    # 3. Three Setback Tiers of Paxton Cast-Iron Arched Bays & Steel Lattice Bracing
    # Tier 1: X [-12.15..12.15] (7 bays), Y [-9.75..9.75] (5 bays), Z [1.28..5.95]
    for sy in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "Y", sy * 9.75, -12.15, 12.15, 7, 1.28, 5.95)
        add_lattice_band(bm_steel, "Y", sy * 9.97, -12.09, 12.09, 14, 5.25, 5.90)
        add_box_bounds(bm_bronze, -12.26, 12.26, sy * 9.75 - 0.16, sy * 9.75 + 0.16, 5.92, 6.18)
    for sx in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "X", sx * 12.15, -9.75, 9.75, 5, 1.28, 5.95, skip_ends=True)
        add_lattice_band(bm_steel, "X", sx * 12.39, -9.69, 9.69, 10, 5.25, 5.90)
        add_box_bounds(bm_bronze, sx * 12.15 - 0.16, sx * 12.15 + 0.16, -9.90, 9.90, 5.92, 6.18)

    # Tier 1 setback ridge-and-furrow side aisle roofs (Y = +-7.8..9.7, Z = 5.95..7.10)
    for sy in (-1.0, 1.0):
        yc = sy * 8.75
        for rx in [-10.4 + k * 3.46 for k in range(7)]:
            for slope in (-1.0, 1.0):
                add_box(bm_glass, rx + slope * 0.85, yc, 6.45, 1.78, 1.95, 0.10, rot_y=slope * 0.42)
                add_box(bm_iron, rx + slope * 0.85, yc - sy * 0.92, 6.48, 1.78, 0.12, 0.14, rot_y=slope * 0.42)
            add_box(bm_iron, rx, yc, 6.88, 0.16, 2.00, 0.18)

    # Tier 2: X [-12.05..12.05] (7 bays), Y [-7.75..7.75] (4 bays), Z [5.85..10.75]
    for sy in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "Y", sy * 7.75, -12.05, 12.05, 7, 5.85, 10.75)
        add_lattice_band(bm_steel, "Y", sy * 7.99, -11.99, 11.99, 14, 10.05, 10.70)
        add_box_bounds(bm_bronze, -12.16, 12.16, sy * 7.75 - 0.16, sy * 7.75 + 0.16, 10.72, 10.98)
    for sx in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "X", sx * 12.05, -7.75, 7.75, 4, 5.85, 10.75, skip_ends=True)
        add_lattice_band(bm_steel, "X", sx * 12.29, -7.69, 7.69, 8, 10.05, 10.70)
        add_box_bounds(bm_bronze, sx * 12.05 - 0.16, sx * 12.05 + 0.16, -7.90, 7.90, 10.72, 10.98)

    # Tier 2 setback ridge-and-furrow side aisle roofs (Y = +-5.65..7.70, Z = 10.75..11.90)
    for sy in (-1.0, 1.0):
        yc = sy * 6.65
        for rx in [-10.3 + k * 3.43 for k in range(7)]:
            for slope in (-1.0, 1.0):
                add_box(bm_glass, rx + slope * 0.85, yc, 11.25, 1.78, 2.10, 0.10, rot_y=slope * 0.42)
                add_box(bm_iron, rx + slope * 0.85, yc - sy * 0.98, 11.28, 1.78, 0.12, 0.14, rot_y=slope * 0.42)
            add_box(bm_iron, rx, yc, 11.68, 0.16, 2.15, 0.18)

    # Tier 3 Nave Clerestory: X [-11.95..11.95] (7 bays), Y [-5.55..5.55] (3 bays), Z [10.65..15.35]
    for sy in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "Y", sy * 5.55, -11.95, 11.95, 7, 10.65, 15.35)
        add_lattice_band(bm_steel, "Y", sy * 5.79, -11.89, 11.89, 14, 14.65, 15.30)
        add_box_bounds(bm_bronze, -12.06, 12.06, sy * 5.55 - 0.16, sy * 5.55 + 0.16, 15.32, 15.58)
    for sx in (-1.0, 1.0):
        add_arched_bay_row(bm_iron, bm_glass, "X", sx * 11.95, -5.55, 5.55, 3, 10.65, 15.35, skip_ends=True)
        add_lattice_band(bm_steel, "X", sx * 12.19, -5.49, 5.49, 6, 14.65, 15.30)
        add_box_bounds(bm_bronze, sx * 11.95 - 0.16, sx * 11.95 + 0.16, -5.70, 5.70, 15.32, 15.58)

    # 4. Soaring Semicircular Barrel-Vault Transept Roof (Z = 15.35 .. 22.30 m)
    r_vault = 5.55
    z_spring = 15.35
    segs_v = 12
    for i in range(segs_v):
        a0 = math.pi * i / segs_v
        a1 = math.pi * (i + 1) / segs_v
        am = 0.5 * (a0 + a1)
        seg_l = r_vault * (math.pi / segs_v) * 1.10
        cy = -r_vault * math.cos(am)
        cz = z_spring + r_vault * math.sin(am)
        add_box(bm_glass, 0.0, cy, cz, 23.75, seg_l, 0.12, rot_x=-(am - math.pi * 0.5))
        # Longitudinal glazing purlins along the vault
        if i in (2, 4, 6, 8, 10, 12):
            add_box(bm_iron, 0.0, -r_vault * math.cos(a0), z_spring + r_vault * math.sin(a0), 23.95, 0.14, 0.18, rot_x=-(a0 - math.pi * 0.5))

    # 5. Sunburst Radial Fanlights on Both Transept Gable Ends (X = +-11.95 m)
    for sx in (-1.0, 1.0):
        xg = sx * 11.95
        # Semicircular glass disc
        pts = [(math.cos(math.pi * i / segs_v), math.sin(math.pi * i / segs_v)) for i in range(segs_v + 1)]
        f_v = [bm_glass.verts.new((xg - 0.06, -r_vault * ca, z_spring + r_vault * sa)) for ca, sa in pts]
        b_v = [bm_glass.verts.new((xg + 0.06, -r_vault * ca, z_spring + r_vault * sa)) for ca, sa in pts]
        cf = bm_glass.verts.new((xg - 0.06, 0.0, z_spring))
        cb = bm_glass.verts.new((xg + 0.06, 0.0, z_spring))
        for i in range(segs_v):
            bm_glass.faces.new((cf, f_v[i + 1], f_v[i]))
            bm_glass.faces.new((cb, b_v[i], b_v[i + 1]))
            bm_glass.faces.new((f_v[i + 1], b_v[i + 1], b_v[i], f_v[i]))
        bm_glass.faces.new((b_v[-1], f_v[-1], cf, cb))
        bm_glass.faces.new((f_v[0], b_v[0], cb, cf))
        # Radial sunburst spokes + inner concentric iron ring + bronze archivolt rim
        for si in range(1, 10):
            ang = math.pi * si / 10.0
            add_beam(bm_iron, (xg, 0.0, z_spring), (xg, -r_vault * math.cos(ang), z_spring + r_vault * math.sin(ang)), 0.14, 0.14)
        for ring_r, target_bm, w_r in ((r_vault * 0.56, bm_iron, 0.16), (r_vault + 0.18, bm_bronze, 0.36)):
            for i in range(segs_v):
                a0 = math.pi * i / segs_v
                a1 = math.pi * (i + 1) / segs_v
                add_beam(
                    target_bm,
                    (xg + sx * 0.08, -ring_r * math.cos(a0), z_spring + ring_r * math.sin(a0)),
                    (xg + sx * 0.08, -ring_r * math.cos(a1), z_spring + ring_r * math.sin(a1)),
                    w_r,
                    0.26,
                )
        # Bronze sunburst rosette hub
        add_box(bm_bronze, xg + sx * 0.08, 0.0, z_spring + 0.35, 0.34, 1.25, 0.72)

    # 6. Bronze Entrance Canopy, Ridge Cresting, Lamp Posts & Finials (Z up to 24.15 m)
    # Front entrance bronze canopy
    add_box_bounds(bm_bronze, -4.40, 4.40, -10.85, -9.70, 4.75, 5.15)
    for cx in (-4.1, -2.05, 0.0, 2.05, 4.1):
        add_box(bm_bronze, cx, -10.75, 5.25, 0.18, 0.18, 0.35)
    # 2 Bronze lamp posts on front stair cheeks
    for sx in (-1.0, 1.0):
        lx, ly = sx * 5.40, -11.93
        add_cyl(bm_bronze, lx, ly, 1.80, 3.55, 0.18, 0.10, segs=8)
        add_cyl(bm_bronze, lx, ly, 3.50, 4.20, 0.22, 0.04, segs=8)
    # Transept ridge crest beam & 4 bronze ridge finials (peaking at Z = 24.15 m)
    add_box_bounds(bm_iron, -12.05, 12.05, -.75, .75, 20.80, 21.12)
    add_box_bounds(bm_glass,-11.90,11.90,-.60,.60,21.05,22.12)
    add_box_bounds(bm_bronze, -12.12, 12.12, -0.88, 0.88, 22.05, 22.42)
    for fx in (-11.65, -3.88, 3.88, 11.65):
        add_finial(bm_bronze, fx, 0.0, 22.35, height=1.80)
    # Tier 1 & Tier 2 corner bronze finials
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_finial(bm_bronze, sx * 12.12, sy * 9.75, 6.12, height=1.55)
            add_finial(bm_bronze, sx * 12.02, sy * 7.75, 10.92, height=1.50)

    finalize_bm("Bronze_Victorian_Trim_Fountain", bm_bronze, mat_bronze, 0.25)
    finalize_bm("Crystal_Plate_Glazing", bm_glass, mat_glass, 0.25)
    finalize_bm("HydePark_Granite_Plinth", bm_granite, mat_granite, 0.25)
    finalize_bm("Oak_Exhibition_Galleries", bm_oak, mat_oak, 0.25)
    finalize_bm("Paxton_CastIron_Structure", bm_iron, mat_iron, 0.25)
    finalize_bm("Steel_Lattice_Bracing", bm_steel, mat_steel, 0.30)
    details()

def finishes():
    finish('granite','HydeParkGranite','87847a',.637,.051,'tuff',3.456,82)
    finish('iron','PaxtonCastIron','d6d8c4',.342,.29,'bronze',2.84,71,.187)
    finish('steel','VictorianWroughtSteel','243f66',.369,.527,'bronze',2.22,76)
    finish('glass','CrystalPlateGlass','588da2',.173,.276,'glass',4.247,84,.449)
    finish('oak','GalleryOak','834728',.533,.014,'timber',3.244,84)
    finish('bronze','ExhibitionBronze','dca84b',.289,.621,'bronze',2.767,80)
    finish('red','Crimson bunting','b92829',.654,.022,'canvas',1.789,86)
    finish('elm','Hyde Park elms','4f773a',.737,.024,'tuff',2.952,83)
    glass=_MATS['glass']
    glass.surface_render_method='BLENDED'
    bs=glass.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Alpha'].default_value=.238


def details():
    group('Gable vents and folding casements')
    for level,hw,hd,z,h in ((1,12.15,9.75,1.28,5.95),(2,12.05,7.75,5.85,10.75),(3,11.95,5.55,10.65,15.35)):
        dx=hw*2/7
        mid=h-dx*.44-.55
        block('steel',0,-hd-.153,z+.194,dx+.025,.157,.167)
        for s in (-1,1):
            block('steel',s*.833,-hd-.091,z+.157,.073,.087,mid-z-.122)
        for j in range(1,6):
            a=j*pi/6
            rod('iron',(0,-hd-.133,mid),(.44*dx*cos(a),-hd-.133,mid+.44*dx*sin(a)),.047,4)
        if level<3:
            sheet('steel',[(-1.659,h+.108),(1.659,h+.108),(0,h+.896)],-hd-.094,.151)
            for j in (-1,0,1):
                x=j*.514
                block('iron',x,-hd-.131,h+.119,.087,.172,.723-abs(x)*.47)
            for s in (-1,1):
                rod('iron',(s*1.711,-hd-.134,h+.111),(0,-hd-.134,h+.916),.087,4)
    place([(x,0.,0.,a) for x in (-10.33,-6.883,-3.448,0.,3.448,6.883,10.33) for a in (0.,pi)])

    group('Conservatory ribs and ridge ironwork')
    for k in range(21):
        x=-11.81+1.181*k
        block('steel',x,0.,21.052,.115,1.397,1.122)
    for k in range(12):
        a=(k+.5)*pi/12
        block('iron',0.,-5.614*cos(a),15.35+5.614*sin(a),23.963,.094,.094)
    place()
    group('The oak doors under the exhibition canopy')
    for s in (-1,1):
        block('oak',s*.69,-9.884,1.421,1.313,.287,2.729)
        block('glass',s*.69,-10.089,2.27,1.079,.157,1.673)
        block('steel',s*.69,-10.114,2.207,1.18,.14,.112)
        rod('bronze',(s*.194,-10.033,2.143),(s*.194,-10.243,2.143),.095,6)
    block('bronze',0,-9.98,4.172,2.914,.42,.178)
    place([(x,0,0,a) for x in (-3.433,0.,3.433) for a in (0.,pi)])

    group('The crystal fountain beneath the central crossing')
    turn('granite',0,0,[(2.573,1.416),(2.772,1.759),(2.762,1.964)],20)
    turn('glass',0,0,[(2.617,1.924),(2.568,2.087),(.636,2.341),(.366,4.087),
        (1.771,4.748),(1.782,4.941),(.426,5.105),(.312,6.434),(.938,6.917),(.962,7.019),(.194,7.173),(.192,8.194)],16)
    place()
    group('Elms through the open galleries')
    for j in range(8):
        a=j*2.399
        r=2.166-.183*j
        x,y=r*cos(a),r*sin(a)
        h=10.415+.968*j
        rod('oak',(0,0,6.017+.633*j),(x,y,h),.206,6)
        turn('elm',x,y,[(.513,h-1.754),(1.679,h-.944),(1.558,h+.421),(.413,h+1.277)],7,a,False)
    turn('oak',0,0,[(.751,1.422),(.465,5.941),(.213,13.814)],9)
    place([(-5.649,0.,0.,.0),(5.649,0.,0.,1.583)])
    group('Folded bunting at the ridge')
    for i in range(3):
        rows=[]
        for j in range(7):
            t=j/6
            x=1.976*t
            y=.237*sin(t*9.)
            z=.854-.352*t+.127*cos(t*4)
            h=.489-.424*t
            lo=z+.412*t+(i-1)*h
            rows.append([(x,y-.022,lo),(x,y+.022,lo),(x,y+.022,lo+h-.004),(x,y-.022,lo+h-.004)])
        loft(('red','iron','steel')[i],rows,True)
    drum('bronze',0,0,-.188,.056,2.386,6)
    place([(x,0.,22.714,.321) for x in (-11.65,-3.88,3.88,11.65)])

    group('Cast arched ribs at each vaulted bay')
    arch('iron',0.,-.119,15.35,5.498,5.498,.249,.238,18)
    place([(-11.95+j*23.9/6,0.,0.,pi/2) for j in range(7)])
    group('Crossed tension bars beneath the glass')
    for i in range(6):
        a,b=i*pi/6,(i+1)*pi/6
        ya,za=-5.511*cos(a),15.35+5.511*sin(a)
        yb,zb=-5.511*cos(b),15.35+5.511*sin(b)
        rod('steel',(0.,ya,za),(23.9/6,yb,zb),.045,4)
        rod('steel',(0.,yb,zb),(23.9/6,ya,za),.045,4)
    place([(-11.95+j*23.9/6,0.,0.,0.) for j in range(6)])


    for z,step,count in ((5.95,19.5/5,5),(10.75,15.5/4,4),(15.35,11.1/3,3)):
        group('East and west radial glazing bars '+str(count))
        hw=12.15-.1*(5-count)
        r=step*.44
        h=z-.55-r
        for j in range(1,5):
            a=j*pi/5
            rod('iron',(0,-hw-.134,h),(r*cos(a),-hw-.134,h+r*sin(a)),.051,4)
        place([(0.,(k-(count-1)/2)*step,0.,a) for a in (pi/2,-pi/2) for k in range(count)])


if __name__ == "__main__":
    build()
