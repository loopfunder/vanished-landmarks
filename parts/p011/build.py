"""
Singer Building Tower Crown (1908). A self-contained Blender study in metres.
Run build() in a new Blender scene, then use tools/blender/export_part.py.
"""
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
    joints = kind in ('block', 'brick', 'faience', 'english')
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
            colour.extend([clamp(c*(1+delta)) for c in rgb] + [1.])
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
    channels = nt.nodes.new('ShaderNodeSeparateColor')
    nt.links.new(image('surface', orm), channels.inputs[0])
    nt.links.new(channels.outputs[1], bs.inputs['Roughness'])
    nt.links.new(channels.outputs[2], bs.inputs['Metallic'])
    if kind != 'glass':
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


def prism(key, xy, z0, z1):
    loft(key, [[(x,y,z) for x,y in xy] for z in (z0,z1)])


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


def setbacks(x, y, sections):
    """Stacked cornice profiles share joints and never hide floors inside a wall."""
    rings = [rect(x,y,z,w,d,c) for mat,z,w,d,c in sections]
    for a,b,section in zip(rings,rings[1:],sections):
        loft(section[0],[a,b],close=False)
    add(sections[0][0],rings[0],[tuple(reversed(range(len(rings[0]))))])
    add(sections[-1][0],rings[-1],[tuple(range(len(rings[-1])))])


def array(positions):
    """Batch repeating motifs into one draw per finish, preserving mapped metres."""
    source = (_points[:], _faces[:], _surfaces[:], _uv[:], _smooth[:])
    group(_title)
    pts, faces, keys, uv, normals = source
    for x,y,z,angle in positions:
        ca,sa = cos(angle),sin(angle)
        offset = len(_points)
        _points.extend((x+ca*u-sa*v, y+sa*u+ca*v, z+h) for u,v,h in pts)
        _faces.extend(tuple(i+offset for i in face) for face in faces)
        _surfaces.extend(keys)
        _uv.extend(uv)
        _smooth.extend(normals)


# An 88% scale study after Semsch (1908) and HABS NY-5463. A bowed balcony, slate mansard, copper cresting and lantern rise above English-bond brick. The imagined TDL hoist wishes a passenger a pleasant voyage.


# Study dimensions below are nominal metres before placement in the display plot.
# Semsch, A History of the Singer Building Construction (1908), pp. 24 and 45
# Historic American Buildings Survey NY-5463, pp. 6 to 8. The 1908 cresting
# was removed before the survey, so the rolled copper ornament is interpretive.


def quarters():
    return [(0.,0.,0.,j*pi/2) for j in range(4)]


def materials():
    finish('brick','English bond • oxblood brick','843e30',.83,.01,'english',1.64,168)
    finish('stone','Honed limestone','d5c09a',.64,.014,'stone',2.13,96)
    finish('copper','Oxidised sheet copper','438072',.46,.48,'bronze',1.92,96)
    finish('metal','Rolled steel • blue-black enamel','263438',.38,.62,'sheet',1.89,80,.18)
    finish('glass','Cool sky in plate glass','2d4554',.22,.52,'glass',2.4,80,.51)
    finish('lit','Silk blinds in the lantern','c79a5f',.36,.15,'glass',1.73,72,.2,(1.,.39,.12,.35))
    finish('ridge','Weathered gilt crest','986136',.31,.73,'bronze',1.48,96)
    finish('slate','Maine roof slate','203440',.53,.12,'slate',2.32,120)


def plate(key,x,y,z,rx,rz,d,n=24):
    sheet(key,[(x+rx*cos(tau*i/n),z+rz*sin(tau*i/n)) for i in range(n)],y,d)


def sash(key,x,y,z,w,d,h):
    # Rolled channels return into the glass. The rear and both ends are open.
    pts=rect(x,y,z,w,d)+rect(x,y,z+h,w,d)
    faces=[(0,1,5,4)]
    if h>w:
        faces.extend([(3,0,4,7),(1,2,6,5)])
    else:
        faces.extend([(3,2,1,0),(4,5,6,7)])
    add(key,pts,faces)


def panes(x,y,z,w,h,n,m,light=False,frame='metal'):
    block('lit' if light else 'glass',x,y,z,w,.115,h)
    for j in range(n+1):
        sash(frame,x+w*(j/n-.5),y-.075,z-.02,.086,.103,h+.04)
    for j in range(m+1):
        sash(frame,x,y-.082,z-.023+h*j/m,w+.138,.106,.075)


def head(x,y,z,r,up,frame,light=False,n=16):
    # Arched transom with a return extending back to the wall.
    sheet('lit' if light else 'glass',
          [(x+r*cos(i*pi/n),z+up*sin(i*pi/n)) for i in range(n+1)],y,.214)
    arch(frame,x,y-.072,z,r-.03,up-.03,.115,.252,n)


def shaft():
    group('01 • Square tower below the roof')
    setbacks(0,0,[
        ('stone',0.,20.05,20.05,.095),('stone',.15,20.05,20.05,.095),
        ('brick',.21,19.82,19.82,.095),('brick',7.32,19.82,19.82,.095),
        ('stone',7.32,20.45,20.45,.095),('stone',7.61,20.45,20.45,.095),
        ('brick',7.61,19.82,19.82,.095),('brick',10.51,19.82,19.82,.095),
        ('stone',10.51,20.6,20.6,.095),('stone',10.92,20.6,20.6,.095),
        ('brick',11.01,19.82,19.82,.095),('brick',21.69,19.82,19.82,.095),
        ('stone',21.69,20.25,20.25,.095),('stone',21.88,20.62,20.62,.095),
        ('stone',22.12,20.62,20.62,.095),('stone',22.37,20.99,20.99,.095),
        ('copper',22.55,20.99,20.99,.095),('copper',22.62,20.87,20.87,.095)])
    place()

    group('02 • Three-bay rolled-steel office windows')
    for z in (.45,4.035):
        panes(0,-9.929,z,8.46,2.97,11,3)
        for s in (-1,1):
            block('metal',s*1.924,-10.094,z-.057,.198,.176,3.1)
            panes(s*7.58,-9.93,z,2.26,2.97,2,3)
            block('stone',s*7.58,-10.019,z-.13,2.65,.32,.128)
        block('metal',0,-9.95,z-.18,8.8,.277,.206)
    for s in (-1,1):
        for x in (4.39,6.264,8.862):
            block('stone',s*x,-9.987,.217,.164,.29,7.12)
    place(quarters())


def balcony():
    group('03 • Five windows, brackets and bowed balcony')
    for j in range(5):
        x=(j-2)*2.08
        panes(x,-9.945,7.847,1.38,2.165,2,2)
    for j in range(6):
        x=(j-2.5)*2.08
        reach=sqrt(12.31**2-x*x)-10.
        loft('stone',[rect(x,-9.86-d/2,z,w,d) for z,w,d in
                      ((7.66,.515,.48),(8.33,.43,.59),(9.85,.44,reach),
                       (10.18,.68,reach+.19),(10.47,.68,reach+.19))])
        block('stone',x,-10.21,7.71,.63,.71,.185)
    for s in (-1,1):
        panes(s*7.58,-9.953,7.92,2.21,2.27,2,2)
        for x in (6.22,8.94):
            block('stone',s*x,-9.978,7.62,.174,.28,2.86)
    for z,r,w,h,key in ((10.32,12.2,5.94,.38,'stone'),(10.61,12.43,6.04,.31,'stone'),
                        (10.91,12.44,6.08,.093,'ridge')):
        arc=[(x,-sqrt(r*r-x*x)) for x in [w*(i/12.-1.) for i in range(25)]]
        prism(key,arc+[(w,-9.91),(-w,-9.91)],z,z+h)
    # The ironwork returns against the brick on either side.
    for h in (11.14,11.98):
        sweep('metal',[(-5.94,-9.85,h)]+[(x,-sqrt(12.27**2-x*x),h)
                       for x in [5.94*(i/12-1) for i in range(25)]]+[(5.94,-9.85,h)],.067,5)
    for i in range(35):
        x=5.94*(i/17.-1.)
        y=-sqrt(12.27**2-x*x)
        block('metal',x,y,10.991,.061,.07,1.)
    place(quarters())


def great_arch():
    group('04 • Great limestone arch, carved archivolt and keystone')
    for y,r,t,d in ((-10.31,4.105,.823,.57),(-10.45,4.081,.187,.42),
                    (-10.48,4.709,.242,.37),(-10.41,4.337,.094,.18)):
        arch('stone',0,y,17.19,r,r,t,d,26)
    for j in range(29):
        a=(j+.5)*pi/29
        arch('stone',0,-10.48,17.19,4.501,4.501,.18,.23,1,a-.026,a+.026)
    for s in (-1,1):
        block('stone',s*4.565,-10.034,10.96,.815,.66,6.32,.069)
        for x in (4.246,4.82):
            block('stone',s*x,-10.375,10.95,.133,.214,6.31)
        for h in (11.,16.73):
            block('stone',s*4.535,-10.2,h,1.164,.84,.478,.07)
        block('stone',s*4.53,-10.33,17.08,1.317,.858,.207,.08)
    sheet('stone',[(-.39,21.04),(.39,21.04),(.61,22.45),(-.61,22.45)],-10.699,1.)
    for j in range(7):
        a=pi*.116*(j-3)
        rod('stone',(0,-10.71,21.42),(.56*sin(a),-10.693,21.6+.712*cos(a)),.086,5)
    plate('ridge',0,-10.811,21.468,.17,.22,.201,10)
    place(quarters())

    group('05 • Three-storey fanlight and pediment')
    panes(0,-9.924,11.075,8.23,6.108,10,5)
    head(0,-9.969,17.16,4.15,4.15,'metal',False,23)
    arch('metal',0,-10.092,17.15,2.65,2.65,.114,.226,18)
    for j in range(11):
        t=pi*j/10.
        rod('metal',(0,-10.117,17.15),(4.144*cos(t),-10.117,17.15+4.144*sin(t)),.058,4)
    panes(0,-10.114,11.127,4.719,5.903,6,4,True)
    for s in (-1,1):
        block('stone',s*2.513,-10.175,11.024,.305,.65,5.871)
        block('stone',s*2.507,-10.266,16.66,.596,.746,.42,.064)
    for h in (11.054,13.816,16.994):
        block('stone',0,-10.214,h,5.606,.624,.268,.052)
    sheet('stone',[(-2.86,17.183),(2.86,17.183),(0,18.483)],-10.311,.51)
    sheet('copper',[(-2.277,17.324),(2.277,17.324),(0,18.321)],-10.387,.117)
    for s in (-1,1):
        rod('stone',(s*2.99,-10.446,17.184),(0,-10.446,18.564),.177,6)
    plate('ridge',0,-10.458,17.78,.286,.277,.129,12)
    rod('stone',(0,-10.266,18.472),(0,-10.572,18.472),.192,8)
    for sign in (-1,1):
        sweep('ridge',[(sign*x,-10.427,h) for x,h in
                       ((.186,17.675),(.49,17.691),(.831,17.45),
                        (1.118,17.449),(1.24,17.54),(1.147,17.622))],.057,5)
    place(quarters())


def corner():
    group('06 • Double window, oval oeil-de-boeuf and dentils')
    x=7.59
    for z in (11.405,14.541):
        panes(x,-9.99,z,2.31,2.914,2,2)
    for h in (11.112,14.312,17.469):
        block('stone',x,-10.032,h,2.977,.537,.28,.054)
    for j in (-1,1):
        block('stone',x+1.304*j,-10.021,11.261,.291,.446,6.256)
        block('stone',x+1.411*j,-10.211,11.239,.111,.206,6.414)
    plate('glass',x,-9.979,19.558,.929,1.272,.26,24)
    arch('stone',x,-10.296,19.558,.931,1.239,.286,.561,24,0.,tau)
    arch('stone',x,-10.413,19.558,1.173,1.497,.104,.263,24,0.,tau)
    for s in (-1,1):
        block('stone',x+s*1.219,-10.231,19.376,.427,.488,.375,.041)
    for h in (17.916,20.666):
        block('stone',x,-10.291,h,.443,.579,.533,.041)
    block('metal',x,-10.061,18.271,.102,.145,2.584)
    block('metal',x,-10.066,19.517,1.939,.137,.093)
    for j in range(11):
        block('stone',5.122+j*.46,-10.126,21.526,.275,.481,.407)
    # Each side has a pair of identical bays.
    array([(0,0,0,0),(-2*x,0,0,0)])
    place(quarters())


def urns():
    group('07 • Stone corner urns')
    x,y=9.84,-9.84
    block('stone',x,y,22.49,1.722,1.722,.773,.115)
    block('stone',x,y,23.16,1.904,1.904,.231,.12)
    turn('stone',x,y,[(.759,23.343),(.707,23.557),(.423,23.676),
                      (.348,23.865),(.556,23.953),(.754,24.342),
                      (.717,24.637),(.54,24.739),(.57,24.912),
                      (.755,24.989),(.73,25.126),(.25,25.287)],14)
    turn('ridge',x,y,[(.095,25.235),(.188,25.406),(.032,25.705)],10)
    place(quarters())


def mansard():
    # A segmental curve, square in plan, sweeps back to a flat tiled deck.
    profile=[(10.056,22.576),(9.966,23.328),(9.372,26.351),(8.865,28.092),
             (8.296,29.657),(7.651,30.958),(6.963,32.117),
             (6.034,33.188),(5.195,33.824),(4.637,34.116)]
    group('08 • Maine slate and standing-seam copper deck')
    loft('slate',[rect(0,0,z,2*r,2*r,.771) for r,z in profile])
    setbacks(0,0,[
        ('copper',33.991,9.668,9.668,.638),('copper',34.183,9.973,9.973,.681),
        ('ridge',34.312,9.973,9.973,.682),('copper',34.381,9.859,9.859,.651)])
    place()

    group('09 • Scalloped copper hip rolls')
    edge=[(r-.364,-r+.364,z) for r,z in profile]
    sweep('copper',edge,.258,8)
    sweep('ridge',[(x+.081,y-.081,z+.121) for x,y,z in edge],.115,6)
    for j in (-1,1):
        sweep('copper',[(r-.365+.311*j,-r+.365+.311*j,z) for r,z in profile],.106,6)
    for i in range(2,len(edge)-1):
        x,y,z=edge[i]
        # Copper spurs and curled oval leaves sit proud of the ridge.
        sweep('copper',[(x,y,z),(x+.31,y-.31,z+.387),
                        (x+.269,y-.269,z+.721),(x+.071,y-.071,z+.83)],.093,5)
        rod('ridge',(x+.27,y-.27,z+.696),(x+.579,y-.579,z+.737),.114,5)
    for side in (-1,1):
        for u in (.24,.61):
            sweep('copper',[(u*side*r,-r,z) for r,z in profile],.059,5)
    place(quarters())


def dormers():
    group('10 • Three round-headed dormers')
    for x in (-2.737,0.,2.737):
        block('copper',x,-9.697,22.573,2.67,1.08,3.137,.075)
        panes(x,-10.259,22.874,1.959,2.763,2,2)
        head(x,-10.271,25.633,.99,1.274,'metal')
        arch('copper',x,-10.48,25.634,1.037,1.273,.308,1.42,14)
        arch('ridge',x,-10.572,25.634,1.269,1.524,.102,.211,14)
        for s in (-1,1):
            block('copper',x+s*1.183,-10.32,22.671,.29,.51,3.03)
            block('ridge',x+s*1.267,-10.505,22.667,.107,.132,3.055)
            block('copper',x+s*1.18,-10.405,25.392,.49,.376,.309,.061)
        block('metal',x,-10.39,25.591,.094,.154,1.291)
        block('ridge',x,-10.37,22.694,2.742,.417,.163,.071)
        turn('copper',x,-10.248,[(.256,27.061),(.189,27.357),(.287,27.422),(.04,27.925)],8)
    for s in (-1,1):
        x=s*6.731
        plate('glass',x,-10.13,24.612,.962,.966,.948,18)
        arch('copper',x,-10.296,24.612,.959,.961,.229,1.18,20,0.,tau)
        arch('ridge',x,-10.401,24.612,1.095,1.096,.112,.261,20,0.,tau)
        block('metal',x,-10.211,23.62,.098,.168,1.972)
        block('metal',x,-10.213,24.563,1.96,.167,.093)
    place(quarters())

    group('11 • Glazed trapezoidal skylights')
    # Reproduce the earlier sloping skylight in place of the later large dormer.
    skylight=[(8.865,28.092),(8.296,29.657),(7.651,30.958),(6.963,32.117),(6.034,33.188)]
    def p(x,j,n=0.):
        r,z=skylight[j]
        return (x*(1.-j*.091),-r-.172-n,z)
    strip=[p(x,j) for j in range(5) for x in (-3.,3.)]
    add('glass',strip,[(k,k+1,k+3,k+2) for k in range(0,8,2)],4)
    for j in range(7):
        sweep('copper',[p(j-3.,k,.014) for k in range(5)],.076,5)
    for j in range(5):
        rod('copper',p(-3.,j,.015),p(3.,j,.015),.086,5)
    for x in (-3.,3.):
        pair=[p(x,j,k) for j in range(5) for k in (0.,-.35)]
        faces=[(k,k+2,k+3,k+1) for k in range(0,8,2)]
        add('copper',pair,faces if x<0 else [tuple(reversed(f)) for f in faces])
    for j in (0,4):
        add('copper',[p(-3.,j),p(3.,j),p(3.,j,-.335),p(-3.,j,-.335)],
            [(0,1,2,3) if j else (0,3,2,1)])
    place(quarters())


def balustrade():
    group('12 • Scrolled roof cresting')
    for h in (34.503,35.196):
        block('copper',0,-4.485,h,8.944,.144,.146)
    for j in range(9):
        x=j*1.099-4.396
        block('copper',x,-4.469,34.26,.126,.141,1.047)
        if j%2==0:
            turn('ridge',x,-4.469,[(.11,35.27),(.19,35.416),(.041,35.887)],7)
        if j<8:
            for k in (-1,1):
                u=x+.548
                sweep('copper',[(u,-4.477,34.502),(u+.369*k,-4.477,34.896),
                                (u+.274*k,-4.477,35.074),(u,-4.477,34.934)],.059,4,False)
    place(quarters())


def lantern():
    group('13 • Copper-clad steel lantern')
    setbacks(0,0,[
        ('copper',34.269,6.94,6.94,.586),('copper',34.585,6.94,6.94,.586),
        ('copper',35.063,6.031,6.031,.486),('copper',36.055,6.031,6.031,.486),
        ('ridge',36.179,6.312,6.312,.53),('copper',36.29,6.312,6.312,.53),
        ('copper',36.39,5.761,5.761,.47),('copper',41.713,5.761,5.761,.47),
        ('copper',41.868,6.395,6.395,.47),('ridge',42.092,6.395,6.395,.47),
        ('copper',42.171,6.262,6.262,.47),('copper',42.494,5.372,5.372,.47),
        ('copper',44.668,4.212,4.212,.46),('copper',44.944,3.875,3.875,.41),
        ('ridge',45.093,4.452,4.452,.483),('copper',45.212,4.452,4.452,.473),
        ('copper',45.341,4.394,4.394,.471)])
    turn('copper',0,0,[(1.985,45.225),(1.98,45.487),(1.66,45.653),(1.54,45.933),
                       (1.514,49.735),(1.717,49.811),(1.717,50.121),
                       (1.544,50.284),(1.49,50.766),(1.306,51.276),(1.069,51.64),
                       (.674,51.958),(.454,52.111),(.38,52.57),(.259,52.91)],24)
    turn('ridge',0,0,[(.233,52.384),(.469,52.596),(.41,52.792),
                      (.203,52.904),(.16,53.382),(.225,53.481),(.114,53.629)],16)
    place()

    group('14 • Belvedere windows and engaged columns')
    panes(0,-2.911,36.564,2.218,3.09,2,3,True)
    head(0,-2.928,39.632,1.135,1.511,'metal',True)
    arch('copper',0,-3.172,39.632,1.195,1.563,.226,.658,16)
    arch('ridge',0,-3.283,39.632,1.346,1.725,.107,.242,16)
    for s in (-1,1):
        x=s*1.963
        turn('copper',x,-2.993,[(.401,36.25),(.381,36.573),(.222,36.93),
                                 (.21,41.293),(.33,41.412),(.392,41.736)],10)
        for z in (36.683,41.213):
            drum('ridge',x,-2.993,z,.281,.155,10)
        sweep('copper',[(s*2.665,-2.603,36.306),(s*2.562,-2.584,41.921),
                        (s*2.131,-2.173,43.921),(s*1.662,-1.731,45.051)],.178,6)
        block('copper',s*1.31,-2.971,36.353,.245,.453,3.32)
    block('metal',0,-3.028,39.572,.118,.159,1.595)
    plate('glass',0,-2.81,43.369,.542,.617,.885,16)
    arch('ridge',0,-2.931,43.369,.54,.609,.147,.783,18,0.,tau)
    place(quarters())

    group('15 • Upper lantern and cupola ribs')
    block('lit',0,-1.502,46.018,.733,.135,2.743)
    head(0,-1.564,48.725,.385,.696,'metal',True,9)
    for x in (-.462,.462):
        block('copper',x,-1.515,45.976,.151,.267,2.819)
    rod('ridge',(-.44,-1.604,46.397),(.44,-1.604,46.397),.061,5)
    sweep('ridge',[(0,-r,z) for r,z in
                   ((1.47,50.121),(1.489,50.766),(1.306,51.276),(1.069,51.64),(.674,51.958),(.454,52.111))],.067,5)
    place([(0,0,0,j*pi/4) for j in range(8)])

    group('16 • Sixty-foot flagstaff, gilded truck and halyard')
    turn('stone',0,0,[(.173,53.415),(.084,71.709)],10)
    turn('ridge',0,0,[(.078,71.474),(.217,71.633),(.198,71.768),(.031,71.944)],10)
    sweep('metal',[(0,0,71.561),(.296,0,71.5),(.296,0,54.2),(.096,.019,53.82)],.029,5)
    place()


def bunting():
    # The New Yorker, June 27 1936, recalls the tower's 1908 farewell signals.
    # Interpret that tradition with the TDL group in the 1907 Hydrographic
    # Office code. D was still a pointed blue pennant with a white disc.
    mat=bpy.data.materials.new('Dyed wool signal bunting')
    if not mat.node_tree:
        mat.use_nodes=True
    nt=mat.node_tree
    bs=nt.nodes.get('Principled BSDF')
    bs.inputs['Roughness'].default_value=.78
    _MATS['bunting']=mat
    _TILES['bunting']=1.
    n=192
    pixels=[]
    red,ivory,blue,yellow,dark=(.83,.08,.065),(.92,.88,.75),(.064,.22,.44),(.93,.656,.051),(.106,.095,.102)
    for j in range(3*n):
        v=(j%n+.5)/n
        for i in range(n):
            u=(i+.5)/n
            if j<n:
                col=(red,ivory,blue)[int(u*3)]
            elif j<2*n:
                col=ivory if hypot((u-.282)*1.7,v-.5)<.205 else blue
            else:
                col=yellow if (v>.5)==(u<.5) else dark
            weave=1.+.019*sin(72*tau*u)+.017*sin(48*tau*v)+.045*speck(i,j)
            if u<.031:
                col=ivory
            pixels.extend([clamp(k*weave) for k in col]+[1.])
    swatch=bpy.data.images.new('T D L • wool',width=n,height=3*n,alpha=False)
    swatch.pixels.foreach_set(pixels)
    swatch.update()
    swatch.pack()
    dye=nt.nodes.new('ShaderNodeTexImage')
    dye.image=swatch
    nt.links.new(dye.outputs['Color'],bs.inputs['Base Color'])

    group('17 • Farewell signal group, 1907 international code')
    m,n=20,10
    for k in range(3):
        pts,uv,faces=[],[],[]
        for i in range(m+1):
            u=i/m
            width=5.797 if k==1 else 4.462
            for j in range(n+1):
                v=j/n-.5
                height=v*(1-.989*u if k==1 else 1.)
                wave=1.234*k+.42*v+tau*(1.36*u+.125*u*u)
                billow=sin(wave)*(.117+.46*u)+.17*sin(1.839*wave)*u
                x=.296+width*u-.243*u*u+.052*sin(wave)*v*u
                y=.186*width*u+billow*min(1.,3.6*u)
                z=69.034-k*5.172+height*3.925-.726*u+.198*u*sin(wave+v)
                pts.append((x,y,z))
                uv.append((.01+.98*u,(k+.5+.96*height)/3))
        for i in range(m):
            for j in range(n):
                a=i*(n+1)+j
                faces.append((a,a+n+1,a+n+2,a+1))
        add('bunting',pts,faces,len(faces),[tuple(uv[i] for i in f) for f in faces])
    place()


def blinds():
    # Drawn roller blinds vary from one bank of offices to the next.
    group('18 • Individual office blinds and brass bottom rails')
    for side in range(4):
        angle=side*pi/2
        def shade(x,y,top,width,drop):
            u=x*cos(angle)-y*sin(angle)
            v=x*sin(angle)+y*cos(angle)
            block('lit',u,v,top-drop,width,.045,drop,0.,angle)
            block('ridge',u,v,top-drop,width,.072,.051,0.,angle)
        for row in range(2):
            for i in range(3):
                if speck(side*3+i,row+31)>.05:
                    width=(2.287,3.814,2.287)[i]
                    shade((i-1)*3.082,-9.984,3.414+row*3.585,width,
                          1.316+speck(side+row,i+19)*2.24)
        for i in range(2):
            x=7.58*(i*2-1)
            floor=(i+2*side)%4
            top=(3.403,6.985,14.31,17.425)[floor]
            shade(x,-9.985 if floor<2 else -10.047,top,2.217,1.528+speck(i,side)*1.73)
        shade(((side+2)%3-1)*2.737,-10.314,25.631,1.931,1.604+speck(side,17))
    place()


def build():
    prepare()
    materials()
    shaft()
    balcony()
    great_arch()
    corner()
    urns()
    mansard()
    dormers()
    balustrade()
    lantern()
    bunting()
    blinds()
    for obj in bpy.context.scene.objects:
        obj.location*=.88
        obj.scale*=.88


if __name__ == "__main__":
    build()
