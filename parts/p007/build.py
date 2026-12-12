"""
Pharos Lighthouse of Alexandria (c. 280 BCE). Blender kit refinement.
Original public model SHA-256 1f5e5620c96029b0f6364c8c8dde02da5b898ad009c6f499b2331f69689f69c8.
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


def dome(key,x,y,z,r,h,n=32,steps=9,cap=.95):
    profile = [(r*cos(.5*pi*cap*i/steps), z+h*sin(.5*pi*cap*i/steps))
               for i in range(steps+1)]
    turn(key,x,y,profile,n)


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

# Reconstructed from the measured 64.8 m public museum model. No editable
# source accompanied that export. The stepped ramp stays on its original four
# sides. It now returns to a threshold on the western face.
def build():
    prepare()
    finish('stone','Limestone voussoirs and courses','cfb684',.706,.026,'block',5.88,166)
    finish('marble','Honed pale marble','f3dfba',.473,.032,'marble',4.783,124,.085)
    finish('granite','Aswan granite','9e5d47',.653,.018,'tuff',3.399,121)
    finish('bronze','Cast marine bronze','316154',.395,.594,'verdigris',2.916,126,.136)
    finish('gold','Bright chased trim','db9637',.293,.705,'rolled',1.641,101,.153)
    finish('night','Recessed vents','162335',.471,.297,'rolled',2.895,78)
    finish('blue','Blue frit and lime','1a4e70',.436,.229,'lapis',2.923,101,.257)
    finish('amber','Bronze lamps below the beacon','e8811c',.327,.065,'glass',1.65,72,.07,(1.,.254,.031,.737))
    finish('core','Beacon flame','ff8a0a',.315,.016,'glass',1.197,72,.027,(1.,.322,.014,4.692))
    finish('ember','Spindrift flame','df3303',.361,.015,'glass',1.583,69,.037,(1.,.062,.003,1.327))
    terrace()
    square_shaft()
    middle_tower()
    ramp()
    lighthouse()
    tritons()
    summit()


def terrace():
    group('Harbour podium')
    for j in range(3):
        size=28.4-1.8*j
        block('granite',0,0,j*.55,size,size,.60,.433,bevel=.101)
        if j>0:
            block('marble',0,0,j*.55+.413,size+.05,size+.05,.105,.437)
    block('stone',0,0,1.645,19.914,19.914,.796,.164,bevel=.124)
    block('marble',0,0,2.411,19.41,19.41,.23,.145)
    place()


# Model the reveals in the slope itself. Each panel has two tapered edges,
# lintels, deep sills and recessed glass. The four large corners meet at a miter.
def panel(edge,base,top,bays,story,wide,materials,half=1.):
    z0,z1=story
    def pt(x,z,setback=0.):
        return (x,-edge(z)+setback,z)
    def wall(a,b,c,d):
        add('stone',[a,b,c,d],[(0,1,2,3)])
    wall(pt(-edge(base)*half,base),pt(edge(base)*half,base),pt(edge(z0)*half,z0),pt(-edge(z0)*half,z0))
    start=-edge(z0)*half
    stop=-edge(z1)*half
    for loc,key in zip(bays,materials):
        lo=loc-wide
        hi=loc+wide
        wall(pt(start,z0),pt(lo,z0),pt(lo,z1),pt(stop,z1))
        outline=[(lo,z0),(hi,z0),(hi,z1),(lo,z1)]
        front=[pt(x,z) for x,z in outline]
        rear=[pt(x,z,.43) for x,z in outline]
        for i in range(4):
            k=(i+1)%4
            add('marble',[front[i],front[k],rear[k],rear[i]],[(0,1,2,3)])
        add(key,rear,[(0,1,2,3)])
        for z,ex,rise in [(z0-.128,.376,.154),(z1-.016,.533,.206)]:
            block('marble',loc,-edge(z)+.026,z,wide*2+ex,.388,rise,.036)
        start=stop=hi
    wall(pt(start,z0),pt(edge(z0)*half,z0),pt(edge(z1)*half,z1),pt(stop,z1))
    wall(pt(-edge(z1)*half,z1),pt(edge(z1)*half,z1),pt(edge(top)*half,top),pt(-edge(top)*half,top))


def square_shaft():
    edge=lambda z:9.4-3.*(z-1.6)/29.4
    for west in (False,True):
        group('West front with raised entrance' if west else 'Tapered ashlar with deep reveals')
        for i,(lo,hi,win_lo,win_hi) in enumerate(((1.6,9.,4.876,7.233),(9.,17.,11.684,14.418),
                                      (17.,25.,19.323,22.134),(25.,31.22,26.627,29.457))):
            bays=(-3.868,0,3.868)
            colours=['night']*3
            if i in (0,2) and not west:
                colours[i]='amber'
            if west and i==1:
                bays=(-4.083,4.083)
                colours=['night','amber']
            if west and i==2:
                bays=(-4.083,4.083)
            panel(edge,lo,hi,bays,(win_lo,win_hi),.509,colours)
        place([(0,0,0,a) for a in ((-pi/2,) if west else (0,pi/2,pi))])
    group('Deep lintels and corner arrises')
    for z in (9.,17.,25.):
        w=edge(z)
        block('marble',0,-w,z-.294,2*w+.305,.587,.446,.078)
        block('gold',0,-w-.133,z+.113,2*w+.217,.289,.092)
        block('blue',0,-w-.022,z-.518,2*w+.136,.225,.236)
    for s in (-1,1):
        loft('marble',[rect(s*(edge(z)-.283),-edge(z),z,.618,.247,.073) for z in (2.61,30.882)])
    place([(0,0,0,a) for a in (0,pi/2,pi,-pi/2)])

    group('First terrace and cornice')
    setbacks(0,0,[('stone',30.242,12.88,12.88,.18),('marble',30.581,13.189,13.189,.22),
        ('blue',30.786,13.576,13.576,.21),('gold',31.344,13.654,13.654,.21),
        ('marble',31.438,13.793,13.793,.21),('stone',31.661,14.202,14.202,.182),
        ('marble',32.024,14.204,14.204,.182),('marble',32.302,14.029,14.029,.177)])
    place()
    group('Rising sun frieze')
    for i in range(-8,9):
        x=i*.734
        sheet('gold',[(x-.317,30.799),(x+.317,30.799),(x,31.271)],-6.874,.122)
    for x in (-5.465,-3.629,-1.818,0,1.818,3.629,5.465):
        loft('marble',[rect(x,-w,z,width,depth,.061) for z,w,width,depth in
                ((29.97,6.561,.376,.335),(30.729,6.701,.66,.429))])
    place([(0,0,0,a) for a in (0,pi/2,pi,-pi/2)])
    group('Small windows and vertical bronze grille bars')
    for s in (-1,1):
        rod('bronze',(.169*s,-.063,0.),(.169*s,.223,2.763),.054,6)
    block('bronze',0,.091,1.634,1.077,.104,.132)
    reps=[]
    for side in range(4):
        a=side*pi/2
        for i,(lo,hi) in enumerate(((4.876,7.233),(11.684,14.418),(19.323,22.134),(26.627,29.457))):
            for x in ((-4.083,4.083) if side==3 and i in (1,2) else (-3.868,0.,3.868)):
                y=-edge(lo)+.163
                reps.append((x*cos(a)-y*sin(a),x*sin(a)+y*cos(a),lo,a,1.,1.,(hi-lo)/2.763))
    place(reps)
    group('Terrace rails between the sea messengers')
    for x in (-4.946,-3.391,-1.797,0.,1.797,3.391,4.946):
        turn('marble',x,-6.454,[(.185,32.237),(.198,32.451),(.119,32.486),(.129,33.062),(.126,33.128)],6,0,False)
    block('bronze',0,-6.449,33.081,10.078,.267,.184,.068)
    block('gold',0,-6.447,33.248,10.078,.213,.067)
    place([(0,0,0,a) for a in (0,pi/2,pi,-pi/2)])


def middle_tower():
    edge=lambda z:cos(pi/8)*(5.9-.8*(z-32.2)/15.8)
    group('Octagonal second storey')
    panel(edge,32.219,40.284,(0.,),(35.457,38.877),.611,('night',),math.tan(pi/8))
    panel(edge,40.284,48.209,(0.,),(41.737,45.169),.561,('night',),math.tan(pi/8))
    for z in (35.457,41.737):
        for s in (-1,1):
            rod('bronze',(s*.214,-edge(z)+.091,z),(s*.214,-edge(z)+.232,z+3.453),.057,6)
        block('gold',0,-edge(z)+.139,z+2.345,1.169,.134,.123)
        block('blue',0,-edge(z+3.473)-.047,z+3.565,1.677,.246,.215)
    for s in (-1,1):
        loft('marble',[rect(s*edge(z)*.383,-edge(z),z,.147,.187) for z in (32.812,47.764)])
    place([(0,0,0,j*pi/4) for j in range(8)])
    group('Second-storey cornice')
    for shape,key in [([(5.973,32.236),(6.07,32.521),(6.051,32.852),(5.812,33.169)],'marble'),
        ([(5.969,32.968),(5.963,33.247)],'gold'),
        ([(5.614,40.083),(5.721,40.246),(5.693,40.481),(5.341,40.517)],'marble'),
        ([(5.145,46.704),(5.262,46.87),(5.251,47.656)],'blue'),
        ([(5.263,47.519),(5.588,47.802),(5.793,48.416),(5.793,48.842),(4.673,49.242)],'marble'),
        ([(5.569,47.764),(5.7,47.941)],'gold')]:
        turn(key,0,0,shape,8,pi/8,False)
    place()
    group('Foiled second cornice')
    for j in range(-3,4):
        a=j*.535
        block('gold',a,-4.864,46.957,.186,.177,.592,.05)
    place([(0,0,0,j*pi/4) for j in range(8)])


def ramp():
    # Twenty-eight short flights at 1 in 5.85. At each corner, the two flights
    # meet a level turning platform. The final platform reaches the actual door.
    step=12./28
    pitch=2.5075
    reach=11.3
    def plan(x,y,q):
        return (x*cos(q)-y*sin(q),x*sin(q)+y*cos(q))
    bays=[]
    piers=[]
    pads=[]
    for side in range(4):
        angle=side*pi/2
        height=1.7+8*step*side
        count=8 if side<3 else 4
        for i in range(count):
            x=(i-4)*pitch
            z=height+step*i
            bays.append((*plan(x+pitch/2,-reach,angle),z,angle))
            if z>2.37:
                piers.append((*plan(x,-reach,angle),z,angle))
        if side<3:
            pads.append((*plan(reach,-reach,angle),height+8*step,angle))
            piers.append((*plan(pitch*4,-reach,angle),height+8*step,angle))
            piers.append((*plan(reach,-reach,angle),height+8*step,angle))
    bays.pop()
    group('Rose granite ramp piers')
    for x,y,z,a in piers:
        base=1.512
        dz=z-base-.842
        if dz>.043:
            block('granite',x,y,base,.847,1.537,dz,.119,a)
            block('marble',x,y,z-.966,1.078,1.766,.268,.071,a)
            if dz>1.16:
                block('granite',x,y,base,.978,1.783,.483,.085,a)
    place()
    group('Sloped stone vault on granite imposts')
    h=pitch/2
    cut=[(-h,-1.321),(-.889,-1.321)]
    cut+=[(.884*cos(j*pi/12),-1.281+.731*sin(j*pi/12)) for j in range(12,-1,-1)]
    cut+=[(.889,-1.321),(h,-1.321),(h,step-.092),(-h,-.092)]
    sheet('stone',cut,-.909,1.818)
    for s in (-1,1):
        arch('marble',0,.896*s-.107,-1.281,.871,.718,.203,.218,12)
    place(bays)
    group('Stair ramp, kerbs and parapet coping')
    # Two shallow risers follow each sloping vault.
    deck=[(-h,-.347),(h,step-.347),(h,step),(0.,step),(0.,step*.5),(-h,step*.5)]
    sheet('stone',deck,-1.27,2.54)
    for s in (-1,1):
        sheet('marble',[(-h,-.017),(h,step-.017),(h,step+.407),(-h,.407)],1.115*s-.155,.31)
        sheet('gold',[(-h,.385),(h,step+.385),(h,step+.493),(-h,.493)],1.108*s-.17,.34)
        rod('bronze',(-h,s*1.115,.974),(h,s*1.115,.974+step),.072,6)
        drum('bronze',0,s*1.115,.557,.084,.691,6)
    place(bays)
    group('Level turning platforms')
    block('stone',0,0,-.816,2.54,2.54,.816,.037)
    for x,y,a in ((1.102,0,pi/2),(0,-1.102,0)):
        block('marble',x,y,-.026,2.453,.326,.457,.042,a)
        block('gold',x,y,.409,2.431,.356,.1,.069,a)
        for d in (-1,1):
            drum('bronze',x+d*.964*cos(a),y+d*.964*sin(a),.481,.091,.527,6)
        rod('bronze',(x-1.202*cos(a),y-1.202*sin(a),.972),(x+1.202*cos(a),y+1.202*sin(a),.972),.074,6)
    place(pads)
    # The final stretch bends inward across the moat between shaft and ramp.
    group('Western landing bridge')
    block('stone',0,-10.143,12.798,2.817,4.915,.902,.104)
    block('granite',0,-10.028,1.602,1.898,2.296,11.397,.169)
    block('marble',0,-10.035,12.498,2.44,2.495,.376,.226)
    block('granite',0,-11.799,1.605,1.548,1.339,11.249,.124)
    for s in (-1,1):
        block('marble',s*1.218,-9.137,13.629,.275,2.21,.757,.054)
        block('gold',s*1.219,-9.138,14.31,.313,2.254,.119,.061)
    block('marble',.021,-12.371,13.641,2.687,.318,.751,.049)
    block('gold',0,-12.379,14.311,2.748,.353,.119,.068)
    block('marble',1.221,-11.261,13.642,.275,2.299,.754,.064)
    block('gold',1.219,-11.269,14.31,.311,2.32,.129,.063)
    block('stone',-1.943,-11.314,12.603,1.278,2.508,1.029)
    for yy in (-12.377,-10.166):
        block('marble',-1.918,yy,13.491,1.261,.294,.717,.029)
        drum('bronze',-2.356,yy,13.699,.114,.567,6)
        rod('bronze',(-2.556,yy,14.259),(-1.212,yy,14.375),.086,6)
        turn('gold',-1.269,yy,[(.214,14.245),(.218,14.458),(.114,14.52)],8)
    # A flash of chased bronze at each turn in the handrail.
    for yy in (-12.342,-10.143):
        turn('bronze',1.168,yy,[(.168,14.329),(.174,14.622),(.104,14.671)],8)
        ellipsoid('gold',1.168,yy,14.72,.125,.125,.165,8)
    place([(0,0,0,-pi/2)])

    group('Ramp threshold and paired granite posts')
    block('marble',-11.296,-11.304,1.504,2.578,2.614,.187,.173)
    for y in (-12.426,-10.207):
        turn('granite',-11.411,y,[(.374,1.597),(.397,1.947),(.323,2.014),(.337,2.947)],8)
        turn('bronze',-11.411,y,[(.404,2.867),(.404,3.02),(.289,3.169)],8)
        ellipsoid('gold',-11.411,y,3.225,.214,.214,.231,8)
        rod('bronze',(-11.387,y,2.88),(-9.971,y,2.635),.086,6)
    place()
    group('Granite doorway and chased bronze leaves')
    for s in (-1,1):
        block('granite',s*1.459,-8.143,13.636,.491,1.012,4.086,.052)
        block('marble',s*1.456,-8.141,17.501,.664,1.117,.267,.037)
        block('bronze',s*.618,-8.165,13.657,1.212,.456,3.815)
        for z in (14.01,15.297,17.114):
            block('gold',s*.692,-8.418,z,1.011,.131,.119)
        for j in range(3):
            for z in (14.062,15.347,17.172):
                rod('bronze',(s*(.369+j*.292),-8.45,z),(s*(.369+j*.292),-8.521,z),.042,6)
        block('blue',s*.685,-8.403,15.631,.454,.047,1.249,.042)
        for z in (15.859,16.276,16.669):
            rod('gold',(s*.674,-8.41,z),(s*.674,-8.487,z),.072,6)
        arch('gold',s*.294,-8.522,15.664,.141,.157,.054,.147,10,0,tau)
    block('granite',0,-8.131,17.695,3.864,1.214,.591,.094)
    block('gold',0,-8.141,18.199,3.979,1.321,.135,.068)
    block('marble',0,-8.067,18.325,4.117,1.438,.226,.072)
    rod('gold',(0,-8.669,17.977),(0,-8.842,17.977),.314,16)
    for s in (-1,1):
        for j in range(4):
            rod('gold',(s*(.191+.257*j),-8.734,17.836),(s*(.531+.286*j),-8.756,18.143),.073,5)
    place([(0,0,0,-pi/2)])


def lighthouse():
    group('Circular lantern foundation')
    turn('stone',0,0,[(4.315,48.966),(4.315,54.651)],48)
    turn('marble',0,0,[(4.511,49.061),(4.515,49.417),(4.239,49.641)],32)
    turn('gold',0,0,[(4.371,49.489),(4.371,49.751)],32)
    turn('blue',0,0,[(4.356,52.993),(4.389,53.772)],32)
    turn('gold',0,0,[(4.411,53.664),(4.445,53.838)],32)
    turn('marble',0,0,[(4.361,53.789),(4.686,54.211),(4.686,54.476),(4.396,54.682)],40)
    turn('marble',0,0,[(4.267,58.543),(4.539,58.792),(4.539,59.173),(4.193,59.512)],40)
    turn('blue',0,0,[(4.58,58.894),(4.58,59.179)],40)
    turn('gold',0,0,[(4.552,59.165),(4.542,59.248)],40)
    turn('bronze',0,0,[(3.94,59.399),(3.94,59.602),(3.612,59.778)],40)
    dome('bronze',0,0,59.698,3.635,2.219,40,9)
    turn('gold',0,0,[(.757,61.757),(.727,61.951),(.592,62.041)],20)
    place()
    group('Fluted lantern shafts and vents')
    x=0.
    y=-3.707
    turn('marble',x,y,[(.461,54.592),(.461,54.843),(.397,54.926),(.266,55.009)],12)
    for z in (54.908,58.171):
        drum('gold',x,y,z,.349,.149,12)
    rings=[]
    for z,r in ((54.969,.317),(55.737,.329),(58.258,.259)):
        rings.append([(r*(1-.113*(j%2))*cos(pi*j/10),y+r*(1-.113*(j%2))*sin(pi*j/10),z) for j in range(20)])
    loft('marble',rings)
    turn('marble',x,y,[(.292,58.243),(.467,58.427),(.461,58.632)],12)
    block('marble',0,-4.289,50.00,1.283,.366,.258,.062)
    for s in (-1,1):
        block('marble',s*.549,-4.226,50.114,.164,.294,1.681)
    arch('marble',0,-4.407,51.772,.455,.663,.184,.322,12)
    sheet('night',[(-.464,50.223),(.464,50.223)]+[(.471*cos(pi*j/12),51.774+.694*sin(pi*j/12))
                for j in range(13)],-4.326,.241)
    for s in (-1,1):
        block('gold',s*.17,-4.336,50.191,.067,.078,2.243)
    sweep('gold',[(0,-3.662*cos(j*pi/22),59.713+2.238*sin(j*pi/22)) for j in range(11)],.049,5)
    place([(0,0,0,j*pi/4) for j in range(8)])
    group('Lantern dais and cauldron')
    turn('granite',0,0,[(1.812,54.623),(1.817,54.875),(1.417,55.131)],20)
    turn('bronze',0,0,[(1.07,54.876),(1.088,55.316),(1.763,55.782),(1.891,56.055)],24)
    turn('gold',0,0,[(1.916,55.889),(1.927,56.075)],24)
    drum('core',0,0,56.052,1.695,.076,24)
    place()
    group('Wind-carried flame')
    for i in range(14):
        a=tau*i/14
        h=1.287+.452*cos(a*5)+.419*sin(a*3)
        radius=1.26+.164*sin(a*3)
        rings=[]
        for k in range(9):
            t=k/8.
            r=.014+.372*(1.-t)**.753*(1.+.176*sin(14.*t+a))
            x=(radius-.317*t)*cos(a+t*.446)+.358*t+.211*sin(t*7.5+a)*t
            y=(radius-.172*t)*sin(a+t*.406)+.247*sin(t*9.+a)*t
            z=56.087+h*t
            rings.append([(x+r*cos(j*pi/4),y+r*sin(j*pi/4),z) for j in range(8)])
        loft('ember' if i%3 else 'core',rings,True)
    rings=[]
    for t,r in ((0,1.143),(.216,.918),(.351,.841),(.582,.55),(.714,.367),(.852,.171),(.934,.097),(1.,.017)):
        rings.append([(.351*t+.281*sin(7*t)+r*cos(k*pi/7),.168*t+r*sin(k*pi/7),56.087+2.181*t) for k in range(14)])
    loft('core',rings,True)
    place()


def ellipsoid(key,x,y,z,rx,ry,rz,n=8,m=4):
    rings=[]
    for j in range(m+1):
        a=(j/m-.5)*pi*.89
        rings.append([(x+rx*cos(a)*cos(k*tau/n),y+ry*cos(a)*sin(k*tau/n),z+rz*sin(a)) for k in range(n)])
    loft(key,rings,True)


def taper(key,path,n=8):
    # Transport a variable-radius section along a curved axis.
    if len(path)>=3:
        # Hermite tangents give the arm and fish tail a continuous silhouette.
        fine=[]
        for i,row in enumerate(path[:-1]):
            p,q=path[max(0,i-1)],row
            r,s=path[i+1],path[min(len(path)-1,i+2)]
            fine.append(row)
            fine.append(tuple((9.*(q[j]+r[j])-p[j]-s[j])*.0625 for j in range(4)))
        path=fine+[path[-1]]
    centre=[Vector(row[:3]) for row in path]
    rings=[]
    for i,(p,row) in enumerate(zip(centre,path)):
        tangent=(centre[min(i+1,len(path)-1)]-centre[max(0,i-1)]).normalized()
        if not i:
            ref=Vector((1,0,0) if abs(tangent.x)<.86 else (0,1,0))
        ref=(ref-tangent*ref.dot(tangent)).normalized()
        second=tangent.cross(ref)
        rings.append([tuple(p+row[3]*(cos(tau*j/n)*ref+sin(tau*j/n)*second)) for j in range(n)])
    loft(key,rings,True,True)


def portrait(y,z,k):
    ellipsoid('bronze',0,y,z,.245*k,.246*k,.318*k,10,5)
    ellipsoid('bronze',0,y+.085*k,z+.17*k,.31*k,.256*k,.277*k,10,5)
    for s in (-1,1):
        ellipsoid('bronze',s*.214*k,y+.092*k,z+.019*k,.096*k,.162*k,.278*k,7,4)
        rod('gold',(s*.054*k,y-.221*k,z+.06*k),(s*.181*k,y-.176*k,z+.064*k),.021*k,5)
    taper('bronze',[(0,y-.184*k,z+.091*k,.047*k),(0,y-.278*k,z-.034*k,.054*k),(0,y-.211*k,z-.061*k,.041*k)],6)
    turn('gold',0,y+.03*k,[(.278*k,z+.112*k),(.292*k,z+.184*k)],10)
    for s in (-1,1):
        for j in range(3):
            ellipsoid('bronze',s*.21*k,y+(.1-j*.069)*k,z+(.164-j*.137)*k,.106*k,.113*k,.121*k,6,3)
        ellipsoid('night',s*.103*k,y-.223*k,z+.016*k,.048*k,.032*k,.023*k,6,3)
    taper('bronze',[(-.082*k,y-.204*k,z-.119*k,.023*k),(0,y-.243*k,z-.112*k,.028*k),
              (.088*k,y-.209*k,z-.115*k,.019*k)],5)


def tritons():
    group('Four draped bronze Tritons blowing gilt conches')
    turn('marble',0,0,[(.99,31.913),(.996,32.543),(.801,32.677)],8,pi/8,False)
    turn('gold',0,0,[(.842,32.62),(.842,32.763)],8)
    # A strong S-shaped tail rising from the polished base, with split fin.
    taper('bronze',[(.67,.676,33.442,.096),(.726,.421,33.091,.159),(.578,.057,32.981,.244),
        (.098,-.127,33.027,.306),(-.239,.008,33.317,.363),(-.229,.106,33.641,.327),(-.063,.06,34.052,.401)],12)
    for s in (-1,1):
        taper('bronze',[(.658,.654,33.388,.081),(.616+s*.249,.685,33.674,.147),
              (.554+s*.371,.627,33.947,.059),(.526+s*.387,.598,34.037,.021)],6)
    # Carved mantle folds follow the rib cage up to the shoulder line.
    rings=[]
    for z,x,y,w,d in ((33.791,-.147,.044,.376,.362),(34.219,0.,.016,.415,.336),
                   (34.423,.026,0.,.391,.308),(34.914,0.,-.109,.523,.367),
                   (35.133,0.,-.103,.583,.363),(35.257,0.,-.093,.214,.223)):
        rings.append([(x+w*(1-.108*(k%2))*cos(pi*k/9),y+d*(1-.108*(k%2))*sin(pi*k/9),z) for k in range(18)])
    loft('bronze',rings,True)
    turn('gold',0,0,[(.425,34.352),(.427,34.464)],12)
    turn('gold',-.147,.044,[(.368,33.782),(.379,33.848)],12)
    for q in range(3):
        shift=q*.096
        taper('bronze',[(-.391,-.219,35.104+shift*.527,.049),(-.176,-.428,34.812+shift,.068),
             (.264,-.345,34.526+shift,.069),(.367,-.108,34.473+shift,.038)],7)
    ellipsoid('gold',-.353,-.316,35.081,.118,.063,.119,7)
    taper('gold',[(-.083,.316,33.711,.038),(-.392,.227,33.657,.043),(-.497,-.011,33.599,.048),
                 (-.325,-.23,33.503,.053),(.06,-.18,33.392,.032)],7)
    taper('bronze',[(0,-.137,35.118,.278),(0,-.204,35.582,.182)],8)
    portrait(-.261,35.603,1.151)
    # Lift a conch to the lips with one hand. The other steadies its flared shell.
    for s in (-1,1):
        elbow=(s*.629,-.646,34.783 if s<0 else 35.032,.151)
        grip=(s*.129,-.774 if s<0 else -1.282,35.587 if s<0 else 35.916,.096)
        taper('bronze',[(s*.318,-.086,35.068,.211),(s*.557,-.218,35.065,.197),
                (s*.595,-.453,34.894 if s<0 else 35.04,.182),elbow,
                (s*.497,-.717 if s<0 else -.91,35.076 if s<0 else 35.443,.166),grip],10)
        ellipsoid('bronze',*grip[:3],.141,.126,.157,8)
        for digit in range(3):
            rod('bronze',(grip[0],grip[1]-.064,grip[2]+digit*.048),
                (grip[0]-.079*s,grip[1]-.124,grip[2]+digit*.048),.045,5)
    taper('gold',[(0,-.523,35.471,.082),(0,-.743,35.597,.085),(0,-1.132,35.827,.176),
                (0,-1.434,36.052,.337),(0,-1.693,36.279,.439),(0,-1.724,36.318,.396),(0,-1.587,36.19,.317)],12)
    rod('night',(0,-1.569,36.177),(0,-1.629,36.231),.344,12)
    for i in range(3):
        t=i*.098
        taper('bronze',[(0,-1.162-t,35.84+t*.717,.207+t*.556),(0,-1.185-t,35.861+t*.717,.224+t*.556)],10)
    place([(6.011*s,6.011*t,0,atan2(s,-t)) for s in (-1,1) for t in (-1,1)])


def summit():
    group('Crowned figure above the dome')
    # The identity of the summit figure is uncertain.
    for s in (-1,1):
        ellipsoid('bronze',s*.218,-.163,62.095,.144,.292,.107,8)
    rings=[]
    for z,y,w,d in ((62.059,0,.516,.404),(62.324,.008,.495,.401),(63.113,-.038,.342,.286),
          (63.441,.041,.294,.264),(63.92,0,.427,.259),(64.03,.013,.451,.239),(64.111,.037,.148,.173)):
        rings.append([(w*(1-.139*(k%2))*cos(pi*k/10),y+d*(1-.139*(k%2))*sin(pi*k/10),z) for k in range(20)])
    loft('bronze',rings,True)
    turn('gold',0,0,[(.344,63.33),(.338,63.429)],12)
    for z,w,d in ((62.126,.511,.399),(62.221,.499,.398)):
        loft('gold',[[(w*(1.-.121*(k%2))*cos(pi*k/10),d*(1.-.121*(k%2))*sin(pi*k/10),z+dz)
                    for k in range(20)] for dz in (0.,.033)],True)
    for i in range(3):
        t=.062*i
        sweep('bronze',[(-.272,-.202,64.01-t),(-.083,-.261,63.956-t),(.187,-.201,63.72-t),(.306,-.098,63.667-t)],.041,6)
    ellipsoid('gold',-.227,-.233,63.962,.083,.066,.089,7,3)
    taper('bronze',[(0,.01,64.06,.158),(0,-.042,64.276,.119)],8)
    portrait(-.053,64.394,.823)
    for s in (-1,1):
        taper('bronze',[(s*.264,-.017,63.952,.151),(s*.417,-.034,63.967,.134),
          (s*.604,-.221,63.593,.097),(s*.889,-.472,63.922+s*.143,.08)],8)
        ellipsoid('bronze',s*.889,-.488,63.959+s*.143,.081,.114,.147,6)
    place()


if __name__ == "__main__":
    build()
