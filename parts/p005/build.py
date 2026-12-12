"""
Old London Bridge Gatehouse Span (c. 1600). Blender kit refinement.
Original public model SHA-256 2f4cd9414bda40d133a3bfa6814b493515a1c7bcf0b962a6831d7dbbbd359e71.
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
        add_box(bm_glass, cx, y_out + side_sign * 0.18, (z0 + z1) * 0.5, sx * 0.48, 0.317, 1.32)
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
    z_ridge = roofline(cx,side_sign)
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
    for py in (y0_t - .083, y1_t + .083):
        add_beam(bm_oak, (x0_t - 0.10, py, z_eave - 0.10), (cx, py, z_ridge + 0.08), 0.22, 0.20)
        add_beam(bm_oak, (x1_t + 0.10, py, z_eave - 0.10), (cx, py, z_ridge + 0.08), 0.22, 0.20)
        add_box(bm_oak, cx, py, (z_eave + z_ridge) * 0.5, 0.18, 0.22, z_ridge - z_eave)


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
    chim_y = y_road + side_sign * (depth_y * (.67 if cx*side_sign>0 else .4))
    add_box_bounds(bm_tile, cx + 0.70, cx + 1.65, chim_y - 0.48, chim_y + 0.48, 17.50, z_ridge+.70)
    add_box_bounds(bm_tile, cx + 0.60, cx + 1.75, chim_y - 0.56, chim_y + 0.56, z_ridge+.50,z_ridge+.80)
    for py_off in (-0.22, 0.22):
        add_cyl(bm_tile, cx + 1.18, chim_y + py_off, z_ridge+.72, z_ridge+1.43, 0.15, 0.13, 6)


def build():
    prepare()
    finishes()

    mat_water = _MATS['water']
    mat_stone = _MATS['stone']
    mat_daub = _MATS['daub']
    mat_oak = _MATS['oak']
    mat_tile = _MATS['tile']
    mat_slate = _MATS['slate']
    mat_iron = _MATS['iron']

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

    # 4 Octagonal Corner Turrets & Crowned Domical Roofs (Z = 7.50 .. 27.35 m)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            tx, ty = sx * 3.05, sy * 4.35
            add_cyl(bm_stone, tx, ty, 7.50, 21.75, 1.02, 0.98, 8)
            add_cyl(bm_stone, tx, ty, 21.50, 21.95, 1.12, 1.12, 8)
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
    details()

def finishes():
    finish('water','Thames current','235264',.163,.083,'water',3.83,102,.57)
    finish('stone','Course laid Kentish rag','ad9b85',.742,.011,'block',3.927,127)
    finish('daub','Limewash','efd5a2',.783,.012,'tuff',3.712,96)
    finish('oak','Smoke darkened oak','3f2117',.596,.026,'timber',2.787,107)
    finish('tile','Fired clay plain tiles','9a3a22',.619,.022,'slate',2.27,96)
    finish('slate','Blue slate and lead','234657',.354,.445,'rolled',3.36,94,.131)
    finish('iron','Forged straps','17212e',.416,.705,'bronze',1.88,78)
    finish('light','Horn lanterns and candlelight','ea923b',.235,.137,'glass',1.64,77,.376,(1.,.37,.094,.495))
    finish('brass','Gilt repoussé','d59b41',.318,.663,'rolled',1.8,74,.129)


def roofline(cx,side):
    if abs(cx)<7.:
        return 21.71 if cx*side>0 else 22.11
    return 20.45 if cx*side>0 else 20.836


def crossing():
    group('Pointed vault and spandrels')
    def spring(t,s,r=0.):
        return (s*((1.801+r)*(1-t*t)+.05*r*t),3.183+t*(3.218+r))
    shape=[(-3.1,3.183)]+[spring(j/12,-1) for j in range(13)]
    shape+=[spring(j/12,1) for j in range(11,-1,-1)]+[(3.1,3.183),(3.1,6.84),(-3.1,6.84)]
    sheet('stone',shape,-5.742,11.484)
    # Both string courses project beyond the deck.
    for side in (-1,1):
        block('stone',0,side*5.819,6.952,6.298,.386,.219,.058)
    place([(x,0,0,0) for x in (-6.3,0,6.3)])

    group('Arch rings with individual voussoirs')
    for s in (-1,1):
        for j in range(7):
            t,u=(j+.016)/7,(j+.986)/7
            wedge=[spring(t,s,-.04),spring(u,s,-.04),spring(u,s,.293),spring(t,s,.293)]
            sheet('stone',wedge if s==-1 else list(reversed(wedge)),-5.969-(j%2)*.022,.322)
    sheet('daub',[(-.111,6.128),(.111,6.128),(.237,6.746),(-.237,6.746)],-6.035,.36)
    place([(x,0,0,a) for x in (-6.3,0,6.3) for a in (0,pi)])
    group('Straps above the waterline')
    for x,y in ((0,-9.35),(-.9,-8.1),(.9,-8.1),(-1.68,-6.3),(1.68,-6.3)):
        drum('iron',x,y,3.158,.179,.116,6,0,False)
    place([(x,0,0,a) for x in (-9.45,-3.15,3.15,9.45) for a in (0,pi)])


def crown():
    group('Eight sided cupola and gilded arrises')
    profile=[(1.137,21.924),(1.274,22.132),(.823,22.414),(.757,22.772),
             (.832,23.048),(1.118,23.457),(1.238,23.978),(1.194,24.3),
             (.926,24.765),(.427,25.196),(.204,25.57),(.096,26.136)]
    turn('slate',0,0,profile,8,0,False)
    for j in range(8):
        a=j*pi/4
        sweep('brass',[(r*cos(a),r*sin(a),z) for r,z in profile[2:]],.032,4,False)
        t=a+pi/8
        block('slate',.931*cos(t),.931*sin(t),19.28,.123,.384,1.474,0,t)
    for z,r,h in ((21.945,1.161,.118),(22.408,.844,.125),(25.602,.209,.117)):
        drum('brass',0,0,z,r,h,8,0,False)
    turn('brass',0,0,[(.089,26.074),(.236,26.213),(.25,26.389),(.141,26.525),(.081,26.532),(.023,27.28)],8)
    place([(x,y,0,0) for x in (-3.05,3.05) for y in (-4.35,4.35)])
    group('Fishtail vane and octagonal louvre')
    sheet('brass',[(-.04,27.396),(.876,27.286),(.589,27.6),(.876,27.909),(-.04,27.847)],-.041,.082)
    for z in (24.829,25.08,25.312,25.593):
        turn('brass',0,0,[(.882,z),(.783,z+.082)],8,0,False)
    place()

    group('Dial, projecting belfry and recessed hall lights')
    for z,w in ((12.73,4.756),(16.938,4.619),(17.573,4.739)):
        block('stone',0,-4.618,z,w,.413,.186)
    # Tudor rose in low relief on the apron.
    block('slate',0,-4.604,8.945,2.929,.33,3.61,.11)
    for j in range(5):
        a=j*tau/5+pi/2
        axis=(cos(a),sin(a))
        ux,uz=axis
        sheet('tile',[(u*uz+v*ux,10.836-u*ux+v*uz) for u,v in
                      ((-.19,.254),(.19,.254),(.588,.766),(.421,1.159),(0,1.239),(-.421,1.159),(-.588,.766))],-4.836,.233)
        rod('brass',(ux*.753,-4.778,10.836+uz*.753),(ux*.753,-4.892,10.836+uz*.753),.297,8)
    rod('daub',(0,-4.801,10.836),(0,-4.916,10.836),.471,10)
    rod('brass',(0,-4.873,10.836),(0,-4.998,10.836),.312,10)
    for x in (-1.547,1.547):
        block('stone',x,-4.754,8.7,.213,.406,3.876)
        turn('stone',x,-4.769,[(.232,12.561),(.292,12.721),(.049,13.198)],6)
    for x in (-1.29,0,1.29):
        for key,w,h,d,y in [('daub',.497,2.683,.272,-4.723),('iron',.388,2.555,.208,-4.837),('light',.294,2.429,.157,-4.923)]:
            sheet(key,[(x-w,13.52),(x+w,13.52),(x+w,13.52+h),(x,14.166+h),(x-w,13.52+h)],y,d)
        block('oak',x,-4.941,13.531,.068,.068,2.961)
        block('oak',x,-4.953,15.012,.619,.079,.073)
    rod('oak',(0,-3.132,20.549),(0,-3.492,20.549),1.472,24)
    rod('brass',(0,-3.421,20.549),(0,-3.552,20.549),1.373,24)
    rod('slate',(0,-3.524,20.549),(0,-3.598,20.549),1.235,24)
    for j in range(12):
        a=j*tau/12
        rod('brass',(.912*cos(a),-3.607,20.549+.912*sin(a)),(1.15*cos(a),-3.608,20.549+1.15*sin(a)),.064,4)
    rod('brass',(0,-3.601,20.549),(-.489,-3.636,20.992),.086,5)
    rod('brass',(0,-3.602,20.549),(.763,-3.638,21.171),.066,5)
    for x in (-1.722,1.722):
        block('stone',x,-3.243,18.332,.46,.48,3.986)
    place([(0,0,0,a) for a in (0,pi)])

    group('Roadway grille and jack arch')
    arch('stone',0,-3.297,10.467,2.138,1.919,.34,.381,14)
    for s in (-1,1):
        block('stone',s*2.281,-3.136,7.625,.38,.425,2.941)
    for j in range(-4,5):
        block('iron',j*.431,-3.11,10.774,.086,.157,1.796)
    for z in (11.158,11.951):
        block('iron',0,-3.169,z,4.693,.095,.106)
    for x in (-1.275,0,1.275):
        block('slate',x,-3.176,13.907,.725,.13,2.689)
        block('daub',x,-3.238,15.664,.75,.16,.112)
        block('daub',x,-3.239,13.917,.089,.16,2.701)
    place([(0,0,0,a) for a in (-pi/2,pi/2)])


def rows():
    ends=[(x,s) for x in (-10.35,-5.85,5.85,10.35) for s in (-1,1)]
    faces=[(x,s*7.05,0,0 if s==-1 else pi) for x,s in ends]
    group('Gable lights and foiled bargeboards')
    block('oak',0,-.123,17.243,1.401,.271,1.724)
    block('slate',0,-.253,17.398,1.117,.128,1.398)
    block('oak',0,-.309,17.381,.089,.116,1.472)
    block('oak',0,-.312,18.22,1.153,.119,.105)
    block('oak',0,-.136,17.208,3.472,.228,.155)
    block('oak',0,-.156,18.845,2.029,.198,.135)
    for s in (-1,1):
        rod('oak',(s*1.69,-.151,16.412),(s*.791,-.151,17.264),.104,4)
        rod('oak',(s*.644,-.156,18.945),(0,-.156,19.643),.116,4)
    place(faces)
    group('Casement tracery and stout jetty brackets')
    for s in (-1,1):
        block('oak',s*.509,-.356,-.662,.052,.082,1.323)
        rod('oak',(s*.917,.032,-1.241),(s*.917,-.331,-.719),.086,4)
    block('oak',0,-.365,.17,2.106,.097,.077)
    block('oak',0,-.23,-.883,2.576,.496,.155,.037)
    block('oak',0,-.263,.694,2.493,.466,.177,.041)
    place([(x,y*s,z,0 if s<0 else pi) for x,s in ends for y,z in ((6.45,9.01),(6.75,11.875),(7.05,14.875))])
    group('Shuttered and candlelit windows')
    block('light',0,-.34,-.623,.879,.015,1.239)
    place([(x+(.47 if (i+int(x))%2 else -.47),y*s,z,0) if s<0 else (x+(.47 if (i+int(x))%2 else -.47),y*s,z,pi) for x,s in ends for i,(y,z) in enumerate(((6.45,9.01),(6.75,11.875),(7.05,14.875))) if (i+round(x)+s)%3])
    group('Turned terracotta chimney pots')
    turn('tile',0,0,[(.222,0),(.223,.16),(.134,.208),(.157,.623),(.218,.672),(.215,.806)],8,0,False)
    drum('iron',0,0,.791,.146,.026,8)
    place([(x+1.18,s*(1.95+4.5*(.67 if x*s>0 else .4))+d,roofline(x,s)+.711,0) for x,s in ends for d in (-.22,.22)])

    group('Projecting end bays')
    block('oak',0,-.135,-.933,2.223,.553,1.83,.167)
    block('slate',0,-.375,-.771,1.857,.115,1.517)
    for x in (-.922,-.321,.321,.922):
        block('oak',x,-.428,-.789,.105,.116,1.571)
    block('oak',0,-.441,.19,1.971,.121,.124)
    block('tile',0,-.236,.834,2.548,.622,.164,.087)
    for t in (-1,1):
        block('oak',t*1.314,-.037,-1.5,.158,.17,3.028)
        rod('oak',(t*1.32,-.05,-1.371),(t*2.182,-.05,.926),.132,4)
    place([(x*t,y*s,z,t*pi/2) for t in (-1,1) for s in (-1,1) for x,y,z in
                    ((12.35,4.2,9.093),(12.425,4.298,11.871),(12.5,4.396,14.885))])
    group('Shops under the eaves')
    block('oak',.803,.014,7.532,1.187,.364,2.417)
    block('iron',.768,-.169,9.201,.879,.096,.58)
    block('oak',-.716,-.174,8.201,1.61,.422,1.653)
    block('light',-.724,-.371,8.374,1.33,.079,1.347)
    for j in (-1,0,1):
        block('oak',-.743+j*.35,-.402,8.333,.069,.091,1.426)
    block('oak',-.781,-.421,9.118,1.39,.062,.082)
    for z in (11.855,14.874):
        block('oak',0,-.105,z-.947,2.158,.436,1.997)
        block('slate',0,-.276,z-.81,1.884,.169,1.681)
        block('oak',0,-.383,z-.831,.116,.133,1.693)
        block('oak',0,-.373,z,1.886,.145,.117)
    place([(x,s*1.95,0,pi if s<0 else 0) for x,s in ends])


def wherry():
    group('River wherry with thwarts and sculls')
    hull=[(-2.201,-.066),(-1.406,-.563),(.083,-.733),(1.313,-.538),(2.256,-.238),
          (2.256,.238),(1.313,.538),(.083,.733),(-1.406,.563),(-2.201,.066)]
    loft('oak',[[(x*f,y*g,h+.033*x*x) for x,y in hull] for f,g,h in
                ((.807,.623,.991),(1.,1.,1.579),(.967,.933,1.579),(.821,.644,1.285))])
    for x in (-.874,.361,1.228):
        block('tile',x,0,1.519,.278,1.36-.197*abs(x),.102)
    for s in (-1,1):
        rod('daub',(s*.243,-.953,1.528),(-s*.336,.974,1.736),.046,6)
    place([(-6.249,-8.164,0,1.356)])


def details():
    crossing()
    crown()
    rows()
    wherry()
    landings()


def landings():
    group('Sawn end of the span and timber mooring gates')
    # The two ends of this cropped span use different surfaces above the waterline.
    for x in (-5.614,-3.944,-.379,2.055,5.63):
        loft('stone',[rect(x,-13.844,z,w,d) for z,w,d in ((.92,.972,.831),(1.654,.948,.794),
                    (3.192,.672,.586),(6.63,.597,.54),(7.072,.751,.723))])
    for x in (-2.24,3.91):
        block('oak',x,-13.943,1.341,2.323,.211,3.206)
        disk=[(x+1.151*cos(j*pi/10),4.524+1.333*sin(j*pi/10)) for j in range(11)]
        sheet('oak',disk,-14.047,.272)
        arch('stone',x,-14.136,4.533,1.109,1.327,.27,.416,10)
        for s in (-1,1):
            block('stone',x+s*1.23,-13.981,1.218,.284,.367,3.354)
            rod('iron',(x+s*.148,-14.067,2.267),(x+s*.964,-14.067,3.995),.072,4)
            for z in (2.221,4.037):
                block('iron',x+s*.629,-14.077,z,.856,.088,.105)
        block('iron',x,-14.062,1.361,.118,.109,4.491)
    block('stone',0,-13.942,6.903,12.381,.643,.223,.096)
    for j in range(-5,6):
        block('stone',j*1.046,-13.968,6.448,.414,.471,.492)
    place([(0,0,0,a) for a in (pi/2,-pi/2)])

    group('Watch lanterns')
    turn('iron',0,0,[(.254,0),(.267,.116),(.096,.301),(.112,.607),(.227,.681)],6)
    turn('light',0,0,[(.224,.67),(.293,1.179)],6,0,False)
    turn('iron',0,0,[(.349,1.11),(.358,1.196),(.081,1.409),(.028,1.61)],6,0,False)
    for j in range(0,6,2):
        a=j*pi/3
        rod('iron',(.226*cos(a),.226*sin(a),.661),(.297*cos(a),.297*sin(a),1.166),.027,4)
    place([(x,y,9.887,0) for x in (-13,13) for y in (-5.45,5.45)])

    group('High passage lights and gable loft hatch')
    for x in (-1.221,0,1.221):
        block('oak',x,-2.572,19.321,.872,.173,2.369)
        block('slate',x,-2.644,19.448,.681,.117,2.07)
        block('daub',x,-2.701,20.717,.725,.087,.126)
        block('daub',x,-2.714,19.451,.107,.078,2.087)
    place([(0,0,0,a) for a in (pi/2,-pi/2)])
    group('Loft hatch')
    block('oak',0,-.127,16.616,1.597,.178,1.78)
    block('slate',0,-.207,16.801,1.354,.161,1.444)
    block('oak',0,-.291,16.786,.111,.083,1.474)
    block('oak',0,-.307,17.583,1.421,.082,.126)
    place([(x,y,0,pi if y<0 else 0) for x in (-10.35,-5.85,5.85,10.35) for y in (-1.74,1.74)])
    group('Precipitous ridge, copper crockets')
    turn('brass',0,0,[(.147,0),(.167,.149),(.091,.234),(.023,.573)],7)
    place([(x,s*7.05,roofline(x,s)+.607,0) for x in (-10.35,-5.85,5.85,10.35) for s in (-1,1)])


if __name__ == "__main__":
    build()
