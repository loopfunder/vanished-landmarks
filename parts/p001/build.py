"""
Original Penn Station Main Waiting Room (1910). Blender kit refinement.
Original public model SHA-256 f78b074d7315b14c00118ebfe4d6f613377e4175f6e0580e9208471d715cf5a4.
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
    prepare()
    finishes()

    mat_granite = _MATS['granite']
    mat_travertine = _MATS['travertine']
    mat_bronze = _MATS['bronze']
    mat_steel = _MATS['steel']
    mat_glass = _MATS['glass']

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
            build_exact_lunette(bm_glass, bm_steel, "Y", sy * 8.526, bx, 7.10, 1.66, radial_spokes=3)
            add_box_bounds(bm_glass, bx - 1.64, bx + 1.64, sy * 8.526 - 0.07, sy * 8.526 + 0.07, 2.25, 7.14)
            for mx in (bx - 0.82, bx, bx + 0.82):
                add_box(bm_steel, mx, sy * 8.526, 4.70, 0.14, 0.22, 4.90)
            add_box(bm_steel, bx, sy * 8.526, 5.20, 3.30, 0.22, 0.16)

    # Side single-portal walls (X = +-11.80)
    for sx in (-1.0, 1.0):
        x_wall = sx * 11.80
        add_box_bounds(bm_walls, x_wall - 0.55, x_wall + 0.55, -7.25, -2.95, 2.15, 14.05)
        add_box_bounds(bm_walls, x_wall - 0.55, x_wall + 0.55, 2.95, 7.25, 2.15, 14.05)
        add_arch_opening_wall(bm_walls, "X", x_wall, 1.10, -3.00, 3.00, 2.15, 7.10, 14.05, 1.75, segs=8)
        build_exact_lunette(bm_glass, bm_steel, "X", sx * 11.516, 0.0, 7.10, 1.76, radial_spokes=3)
        add_box_bounds(bm_glass, sx * 11.516 - 0.07, sx * 11.516 + 0.07, -1.74, 1.74, 2.25, 7.14)
        for my in (-0.86, 0.0, 0.86):
            add_box(bm_steel, sx * 11.516, my, 4.70, 0.22, 0.14, 4.90)
        add_box(bm_steel, sx * 11.516, 0.0, 5.20, 0.22, 3.50, 0.16)

    # 3. The paired end walls carry narrower versions of the same column.
    add_fluted_corinthian_column(bm_cols,0.,0.,2.22,13.80,r_base=.56)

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
            build_exact_lunette(bm_glass, bm_steel, "Y", sy * 6.798, lx, 17.42, 2.26, radial_spokes=4)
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

    # 4 Turned Beaux-Arts Bronze Lamp Standards on stair cheeks
    for sy in (-1.0, 1.0):
        for sx in (-1.0, 1.0):
            lx, ly = sx * 9.80, sy * 11.40
            add_box(bm_bronze, lx, ly, 2.65, 0.62, 0.62, 0.24, bevel=0.03)
            add_cyl(bm_bronze, lx, ly, 2.75, 3.40, 0.26, 0.18, 12)
            add_cyl(bm_bronze, lx, ly, 3.38, 4.45, 0.15, 0.11, 12)
            add_cyl(bm_bronze, lx, ly, 4.42, 4.62, 0.24, 0.28, 12)

    finalize_bm("Bronze_Roof_Ornaments", bm_bronze, mat_bronze, 0.25)
    finalize_bm("Clerestory_Arch_Glazing", bm_glass, mat_glass, 0.30)
    finalize_bm("Clerestory_Steel_Mullions", bm_steel, mat_steel, 0.35)
    finalize_bm("Coffered_Vaults", bm_vaults, mat_travertine, 0.25)
    col=finalize_bm("Corinthian_Columns",bm_cols,mat_travertine,.25)
    for j,(x,y,z,a,sx,sy,sz) in enumerate(colonnade()):
        post=col
        if j:
            post=bpy.data.objects.new("Corinthian_Columns",col.data)
            bpy.context.collection.objects.link(post)
        post.location=(x,y,z)
        post.scale=(sx,sy,sz)
    finalize_bm("Granite_Plinth_Steps", bm_granite, mat_granite, 0.25)
    finalize_bm("Travertine_Walls_Entablature", bm_walls, mat_travertine, 0.25)
    details()

def finishes():
    finish('granite','HonedGranite','595768',.565,.062,'tuff',3.333,80)
    finish('travertine','PinkTravertine','deb5a2',.704,.017,'block',3.274,131)
    finish('bronze','BeauxArtsBronze','735437',.368,.637,'rolled',3.077,94,.122)
    finish('steel','ClerestorySteel','303842',.361,.692,'bronze',2.723,76)
    finish('glass','LunetteGlazing','1f4c62',.197,.352,'glass',2.914,84,.573)
    finish('ivory','Opal lights','f5d8a0',.24,.083,'glass',2.412,71,.265,(1.,.479,.156,.653))
    finish('gold','Gilt arch trim','d3a150',.267,.694,'bronze',1.86,76)
    finish('carving','Carved travertine','e4c8ab',.647,.021,'marble',2.668,81)


def colonnade():
    return ([(x,y,0.,0.,1.,1.,1.) for y in (-9.35,9.35) for x in (-9.,-3.,3.,9.)]+
            [(x,y,0.,0.,.54/.56,.54/.56,1.) for y in (-3.35,3.35) for x in (-12.18,12.18)])


def details():
    group('Radiating acanthus above the fluted shafts')
    for k in range(12):
        a=k*pi/6
        path=[]
        for r,h,w in ((.461,12.616,.051),(.561,12.797,.228),(.68,13.118,.287),
                      (.789,13.263,.186),(.862,13.112,.06)):
            path.append(rect(r*cos(a),r*sin(a),h,.143,w,0.,a))
        loft('carving',path,True)
    place(colonnade())

    # The station clocks carried laurel wreaths. The opposed flower reliefs
    # recall Weinman's sunflower for Day and poppy for Night.
    group('Laurel-wreathed clock and paired floral reliefs')
    z=11.047
    rod('bronze',(0,.222,z),(0,-.269,z),1.247,32)
    rod('ivory',(0,-.177,z),(0,-.307,z),1.09,32)
    arch('gold',0,-.356,z,1.092,1.092,.081,.261,32,0.,tau)
    for j in range(12):
        a=j*pi/6
        rod('steel',(.849*cos(a),-.324,z+.849*sin(a)),(1.036*cos(a),-.324,z+1.036*sin(a)),.052,4)
    rod('steel',(0,-.356,z),(-.532,-.356,z+.354),.057,5)
    rod('steel',(0,-.356,z),(.716,-.356,z+.473),.046,5)
    rod('gold',(0,-.171,z),(0,-.433,z),.106,8)
    for j in range(24):
        a=j*pi/12
        x,h=1.37*cos(a),z+1.37*sin(a)
        leaf=[(x+u*cos(a)-v*sin(a),h+u*sin(a)+v*cos(a))
              for u,v in ((-.134,-.211),(.082,-.091),(.153,.218),(-.096,.109))]
        sheet('carving',leaf,-.25,.348)
    for s in (-1,1):
        x=s*1.967
        head=z+.357*s
        rod('bronze',(x,.132,head),(x,-.177,head),.234,12)
        n=8 if s==1 else 5
        for j in range(n):
            a=j*tau/n
            petal=[(x+u*cos(a)-v*sin(a),head+u*sin(a)+v*cos(a)) for u,v in
                   ((.134,-.086),(.379,-.144),(.516,0),(.379,.144),(.134,.086))]
            sheet('carving',petal,-.148,.256)
        sweep('carving',[(x+s*.131*sin(j*.851),-.047,head-(j+1)*.218) for j in range(5)],.093,4)
    block('carving',0,-.087,9.338,5.104,.39,.257,.046)
    place([(0.,-9.274,0.,0.),(0.,9.274,0.,pi),(12.349,0.,0.,pi/2),(-12.349,0.,0.,-pi/2)])

    group('Ribbed opal lamps')
    turn('ivory',0,0,[(.243,4.556),(.432,4.84),(.403,5.093),(.212,5.349)],12)
    turn('bronze',0,0,[(.347,5.223),(.312,5.366),(.093,5.507)],10)
    place([(x,y,0.,0.) for x in (-9.8,9.8) for y in (-11.4,11.4)])

    group('Bronze ticket hall doors and illuminated fanlights')
    for x in (-1.574,-.825,0.,.825,1.574):
        block('bronze',x,-.169,2.171,.115,.187,3.041)
    for s in (-1,1):
        block('bronze',s*.795,-.137,2.247,1.529,.252,.792)
        block('gold',s*.221,-.214,3.416,.068,.336,.934)
    for h in (3.,5.117):
        block('gold',0,-.198,h,3.287,.193,.147)
    block('ivory',0,-.147,5.308,3.089,.134,.456)
    arch('carving',0,-.942,7.102,1.664,1.664,.259,.418,14)
    place([(x,-8.523,0.,.0) for x in (-6.,0.,6.)]+[(x,8.523,0.,pi) for x in (-6.,0.,6.)]+
          [(11.519,0.,0.,pi/2),(-11.519,0.,0.,-pi/2)])

    group('Masonry gable field beneath the moulding')
    pediment=[(6.692*cos(.662+(pi-1.324)*k/18),18.274+6.692*sin(.662+(pi-1.324)*k/18))
              for k in range(19)]
    sheet('travertine',pediment,-10.886,.824)
    # Small, paired grille panels in the narrow end walls.
    for s in (-1,1):
        x=s*6.317
        block('carving',x,-12.393,5.408,2.48,.552,5.717,.023,bevel=.074)
        block('bronze',x,-12.689,5.879,1.797,.174,4.787)
        block('glass',x,-12.769,6.062,1.469,.089,4.406)
        for j in range(3):
            block('bronze',x+(j-1)*.417,-12.854,6.01,.065,.123,4.554)
        for z in (6.945,8.215,9.485):
            block('gold',x,-12.86,z,1.563,.114,.094)
        block('carving',x,-12.467,11.083,2.754,.758,.214,.039)
    place([(0.,0.,0.,pi/2),(0.,0.,0.,-pi/2)])


if __name__ == "__main__":
    build()
