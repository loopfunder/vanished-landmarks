"""
Sutro Baths Conservatory (1896). Blender kit refinement.
Original public model SHA-256 19905a6432dd761690676f2bf5acb37c57e0ba49f5a6079425aed2ba39268b3e.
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
    prepare()
    finishes()

    mat_basalt = _MATS['basalt']
    mat_water = _MATS['water']
    mat_sandstone = _MATS['sandstone']
    mat_redwood = _MATS['redwood']
    mat_iron = _MATS['iron']
    mat_glass = _MATS['glass']
    mat_bronze = _MATS['bronze']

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
    # Stair cheek walls on the seafront.
    for sx in (-1.0, 1.0):
        add_box_bounds(bm_basalt, sx * 3.65, sx * 4.45, -11.87, -6.30, 0.00, 2.88)
        # Outer front seawall enclosing saltwater pool basins
        add_box_bounds(bm_basalt, min(sx * 4.35, sx * 13.45), max(sx * 4.35, sx * 13.45), -11.60, -10.80, 1.35, 2.55)
        add_box_bounds(bm_basalt, sx * 12.60 - 0.55, sx * 12.60 + 0.55, -11.50, -6.40, 1.35, 2.55)
        # Terraced saltwater pool water surfaces
        add_box_bounds(bm_water, min(sx * 4.50, sx * 8.42), max(sx * 4.50, sx * 8.42), -10.90, -6.50, 1.36, 2.05)
        # Coastal basalt buttress piers along East & West flanks
        for by in [-4.5 + k * 3.80 for k in range(5)]:
            add_box(bm_basalt, sx * 12.90, by, 1.55, 0.90, 0.85, 2.70, rot_y=-sx * 0.14)
        # Bronze terrace safety railings & 4 coastal lamp standards
        add_box_bounds(bm_bronze, min(sx * 4.40, sx * 8.42), max(sx * 4.40, sx * 8.42), -11.20, -11.06, 2.75, 2.86)
        for rx in (sx * 4.55,sx * 5.79,sx * 7.012,sx * 8.33):
            add_box(bm_bronze, rx, -11.13, 2.66, 0.10, 0.10, 0.34)
        for lx in (sx * 4.10, sx * 8.08):
            add_cyl(bm_bronze, lx, -11.15, 2.48, 4.35, 0.22, 0.10, 8)

    # Interior bath pool basin floor
    add_box_bounds(bm_water, -7.20, 7.20, -5.80, 10.20, 2.38, 2.81)

    # 2. Front Classical Sandstone Entrance Pavilion & Corner Towers (Z = 1.76 .. 16.59 m)
    # Central portico plinth & back wall with 3 arched entrances
    add_box_bounds(bm_sandstone, -8.50, 8.50, -8.80, -6.00, 1.76, 2.48)
    add_box_bounds(bm_sandstone, -8.40, 8.40, -6.90, -6.10, 2.35, 11.40)
    # Recessed entrance arches + glass
    for ax in (-5.76, 0.0, 5.76):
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
    add_box_bounds(bm_sandstone,-13.20,13.20,10.55,12.10,2.2,5.55)
    for x in (-13.,-9.75,-6.5,-3.25,0.,3.25,6.5,9.75,13.):
        add_box(bm_sandstone,x,11.37,9.14,.541,1.562,7.49)
    add_box(bm_glass,0.,11.271,9.095,26.03,.154,7.287)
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
        add_box(bm_glass, cx, 2.55, cz, seg_l, 17.70, 0.12, rot_y=(am - math.pi * 0.5))
        if i in (2, 4, 6, 8, 10, 12):
            a0 = math.pi * i / segs_n
            add_box(bm_iron, -r_nave * math.cos(a0), 2.55, z_sp + r_nave * math.sin(a0), 0.16, 17.90, 0.18, rot_y=(a0 - math.pi * 0.5))
    # 7 Arched Iron Nave Ribs + Side Nave Springing Columns
    for ry in [-6.1 + k * 2.90 for k in range(7)]:
        for i in range(segs_n):
            am = math.pi * (i + 0.5) / segs_n
            seg_l = (r_nave + 0.08) * (math.pi / segs_n) * 1.14
            add_box(bm_iron, -(r_nave + 0.06) * math.cos(am), ry, z_sp + (r_nave + 0.06) * math.sin(am), seg_l, 0.24, 0.30, rot_y=(am - math.pi * 0.5))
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
    details()

def finishes():
    finish('basalt','CoastalBasaltGranite','444855',.672,.017,'block',3.374,143)
    finish('water','PacificSaltwaterBasin','157987',.143,.126,'water',3.46,128,.555)
    finish('sandstone','SanFranciscoSandstone','e4c994',.729,.025,'tuff',4.714,126)
    finish('redwood','CaliforniaRedwoodTimber','82391e',.563,.014,'timber',2.723,104)
    finish('iron','VictorianWroughtIron','203945',.323,.713,'bronze',2.517,93)
    finish('glass','ConservatoryPlateGlass','5293a2',.137,.347,'glass',3.724,84,.622)
    finish('bronze','AgedCoastalBronze','336d69',.386,.481,'verdigris',3.648,127,.177)
    finish('amber','Amber transoms and gilding','edab42',.282,.267,'glass',1.339,88,.233,(1.,.455,.164,.364))
    glass=_MATS['glass']
    glass.surface_render_method='BLENDED'
    glass.node_tree.nodes.get('Principled BSDF').inputs['Alpha'].default_value=.227


def details():
    group('Raised enamel lettering')
    block('iron',0.,-8.727,10.991,15.609,.204,1.107,.017)
    for z in (10.974,12.091):
        block('amber',0.,-8.812,z,15.834,.157,.083)
    # Draw the fascia in individual metal strokes.
    glyphs={'S':[((4,6),(4,7),(3,8),(1,8),(0,7),(0,5),(1,4),(3,4),(4,3),(4,1),(3,0),(1,0),(0,1),(0,2))],
        'U':[((0,8),(0,1),(1,0),(3,0),(4,1),(4,8))],
        'T':[((0,8),(5,8)),((2.5,8),(2.5,0))],
        'R':[((0,0),(0,8),(3,8),(4,7),(4,5),(3,4),(0,4)),((1,4),(4,0))],
        'O':[((0,1),(0,7),(1,8),(3,8),(4,7),(4,1),(3,0),(1,0),(0,1))],
        'B':[((0,0),(0,8),(3,8),(4,7),(4,5),(3,4),(0,4)),((3,4),(4,3),(4,1),(3,0),(0,0))],
        'A':[((0,0),(2,8),(3,8),(5,0)),((.65,3),(4.35,3))],
        'H':[((0,0),(0,8)),((0,4),(4,4)),((4,0),(4,8))]}
    for i,g in enumerate('SUTRO BATHS'):
        for path in glyphs.get(g,[]):
            sweep('amber',[((i-5)*1.169+(x-2)*.172,-8.838,11.17+z*.093) for x,z in path],.062,5)
    rod('amber',(0.,-8.902,13.744),(0.,-8.971,13.744),.707,24)
    for j in range(12):
        a=j*pi/6
        rod('iron',(.212*cos(a),-8.998,13.741+.212*sin(a)),(.644*cos(a),-8.998,13.741+.644*sin(a)),.044,4)
    place()

    group('Arched vestibules and double doors')
    for s in (-1,1):
        block('redwood',s*.559,-7.155,2.47,1.083,.232,3.245)
        block('glass',s*.559,-7.312,3.454,.884,.126,1.988)
        block('iron',s*.159,-7.313,3.327,.086,.241,.819)
        block('bronze',s*1.184,-7.132,2.44,.183,.326,4.972)
    sheet('amber',[(1.208*cos(j*pi/14),7.44+1.209*sin(j*pi/14)) for j in range(15)],-7.142,.351)
    arch('bronze',0.,-7.307,7.44,1.191,1.195,.209,.616,14)
    for j in range(1,6):
        a=j*pi/6
        rod('iron',(0.,-7.19,7.455),(1.249*cos(a),-7.19,7.455+1.249*sin(a)),.056,4)
    for z in (5.674,7.412):
        block('bronze',0.,-7.214,z,2.566,.417,.153)
    place([(x,0.,0.,0.) for x in (-5.76,0.,5.76)])
    group('Amber glass and bronze lamps')
    turn('amber',0,0,[(.226,4.277),(.336,4.611),(.27,4.939)],8)
    turn('bronze',0,0,[(.398,4.899),(.397,5.013),(.053,5.387)],8)
    place([(x,-11.15,0.,0.) for x in (-8.08,-4.1,4.1,8.08)])

    group('Upper lights and pilasters on the square pavilions')
    for s in (-1,1):
        block('sandstone',1.712*s,-.162,2.334,.395,.456,9.923,.062,bevel=.039)
        block('bronze',1.098*s,-.172,4.043,.161,.276,5.486)
    block('iron',0.,-.068,4.049,2.125,.181,5.511)
    block('glass',0.,-.185,4.085,2.038,.151,5.449)
    for x in (-.479,0.,.479):
        block('sandstone',x,-.289,4.193,.103,.161,5.497)
    for z in (5.716,7.747,9.509):
        block('sandstone',0.,-.273,z,2.217,.171,.124)
    sheet('amber',[(1.069*cos(j*pi/12),9.54+1.081*sin(j*pi/12)) for j in range(13)],-.259,.368)
    arch('bronze',0.,-.318,9.539,1.049,1.069,.171,.283,12)
    for j in range(1,6):
        a=j*pi/6
        rod('iron',(0.,-.304,9.583),(1.112*cos(a),-.304,9.583+1.073*sin(a)),.047,4)
    block('bronze',0.,-.167,3.768,2.61,.487,.261,.036)
    block('bronze',0.,-.143,11.749,4.839,.297,.201)
    place([(x,-11.65,0,0) for x in (-10.87,10.87)]+[(x,-8.9,0.,a) for x,a in ((-13.34,-pi/2),(13.34,pi/2))])

    group('Promenade guardrails and braced grandstands')
    for z in (2.724,5.392):
        for i in range(5):
            block('redwood',12.052,-5.684+i*.557,z,.093,.084,.957)
    for s in (-1,1):
        rod('redwood',(12.061,-4.434+s*1.372,6.575),(12.061,-4.434+s*.283,7.387),.099,4)
    block('bronze',12.041,-4.434,7.346,.341,2.858,.211)
    for j in range(4):
        block('redwood',8.133+j*.844,-4.434,5.391,.815,2.736,.297+j*.366)
        block('sandstone',8.133+j*.844,-4.434,5.673+j*.366,.809,2.736,.104)
    place([(0.,j*2.72,0.,0.) for j in range(6)]+[(0.,-8.868+j*2.72,0.,pi) for j in range(6)])

    group('Tall glazed bays on the sea elevation')
    for x in (-.83,0.,.83):
        block('iron',x,11.418,5.39,.127,.221,6.881)
    for z in (7.924,10.414):
        block('iron',0.,11.425,z,3.126,.204,.161)
    arch('bronze',0.,11.369,10.538,1.483,1.568,.214,.29,13)
    for j in range(1,8):
        a=j*pi/8
        rod('iron',(0.,11.518,10.559),(1.511*cos(a),11.518,10.541+1.606*sin(a)),.063,4)
    block('basalt',0.,12.064,4.989,3.284,.413,.426)
    place([((j-3.5)*3.25,0.,0.,0.) for j in range(8)])

    group('Swimming lanes and ladders')
    for y in (-4.628,4.718):
        for s in (-1,1):
            for x in (5.96,6.868):
                path=[(s*x,y-.546,2.469),(s*x,y-.546,3.461),(s*x,y-.299,3.708),(s*x,y+.096,3.731),
                      (s*x,y+.414,3.594),(s*x,y+.55,3.339),(s*x,y+.55,2.459)]
                sweep('iron',path,.068,6)
            block('redwood',s*6.33,y+.251,2.709,1.881,1.074,.242)
    for y in (-.21,5.036):
        block('basalt',0.,y,2.413,14.721,.56,.428)
    for x in (-2.331,2.331):
        block('basalt',x,2.174,2.446,.467,16.188,.425)
    place()

    group('Thirteen steps down to the seawall')
    stair=[(-14.341,.0),(-8.611,.0),(-8.611,2.491)]
    for j in range(12,-1,-1):
        x=-14.341+.436*j
        stair.append((x,2.491*(j+1)/13))
        if j:stair.append((x,2.491*j/13))
    sheet('basalt',stair,-3.714,7.428)
    for s in (-1,1):
        x=s*3.424
        for j in (0,3,6):
            drum('iron',-14.16+.436*j,x,.146+.1915*j,.067,1.129,6)
        rod('bronze',(-14.261,x,1.244),(-11.524,x,2.442),.093,6)
    place([(0.,0.,0.,pi/2)])

    group('Roof hips with finial lantern balls')
    for s in (-1,1):
        for q in (-1,1):
            rod('iron',(s*2.551,q*2.551,13.02),(0.,0.,16.716),.071,5)
    turn('amber',0.,0.,[(.179,17.37),(.347,17.56),(.324,17.889),(.063,18.057)],9)
    place([(x,-8.9,0.,0.) for x in (-10.87,10.87)])
    group('Mixed fanlight spandrels and metal grille')
    for s in (-1,1):
        arch('bronze',s*3.26,-6.379,13.243,1.093,1.093,.136,.21,11,0.,tau)
        for j in range(4):
            a=j*pi/4
            rod('bronze',(s*3.26-1.121*cos(a),-6.302,13.243-1.121*sin(a)),
                (s*3.26+1.121*cos(a),-6.302,13.243+1.121*sin(a)),.066,5)
    place([(0.,5.259,0.,pi)])
    group('Rear sea-wall bands and relief panels')
    for x in (-13.,-9.75,-6.5,-3.25,0.,3.25,6.5,9.75,13.):
        block('sandstone',x,12.113,2.312,.64,.348,2.892,.049)
        block('bronze',x,12.029,12.661,.788,.431,.354,.026)
    block('bronze',0.,11.381,13.609,26.893,1.943,.244,.119)
    for j in range(8):
        x=3.25*(j-3.5)
        block('bronze',x,12.147,2.863,2.21,.146,1.671)
        block('basalt',x,12.234,2.992,1.912,.094,1.38)
        for h in range(4):
            block('bronze',x,12.312,3.072+h*.328,1.892,.123,.086)
    place()


if __name__ == "__main__":
    build()
