"""
Babylon Ishtar Gate Double Portal (575 BCE). A self-contained Blender study in metres.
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
    joints = kind in ('block', 'brick', 'faience')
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
                courses = 8 if kind != 'brick' else 12
                y = v * courses
                x = u * (courses // 2) + .5 * (floor(y) % 2)
                bed = min(abs(x-round(x)) * n / (courses//2), abs(y-round(y)) * n / courses)
                recess = clamp(1.-bed*.64)
                face = speck(floor(x) % (courses//2), floor(y))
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


def sheet(key, xz, y, depth):
    """Extrude a CCW elevation toward the rear."""
    rings = [[(x, y+t, z) for x,z in reversed(xz)] for t in (0,depth)]
    loft(key, rings)


def arch(key,x,y,z,rx,rz,t,d,n=20,start=0.,end=pi):
    # Rectangular archivolt section with a continuously modelled intrados.
    rings = []
    for j in range(n+1):
        a = start+(end-start)*j/n
        rings.append([(x+(rx+s)*cos(a), y+b, z+(rz+s)*sin(a))
                      for s,b in ((0,0),(t,0),(t,d),(0,d))])
    loft(key,rings)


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


# Interpretive model of Babylon’s paired portals, compressed along the Processional Way for the museum plot. Rows of moulded aurochs and mušḫuššu alternate beneath stepped blue battlements, with rosettes fitted around both arches.


# The outer gate in Berlin is a partial reconstruction. The taller gate, roadway
# length and relief registers here are a museum-scale interpretation.
# References: UNESCO's Babylon nomination, p. 27, and the Berlin museums'
# “Monumental” gallery of the Ishtar Gate and the Processional Way.
def glazes():
    finish('blue','Lapis glazed brick','16568d',.294,.04,'brick',2.34,192,.34)
    finish('marine','Deep marine glazed brick','163e66',.26,.06,'faience',1.56,84,.28)
    finish('gold','Ochre relief glaze','cf912e',.27,.055,'brick',2.34,120,.35)
    finish('ivory','Pale calcareous glaze','e5c88f',.29,.02,'brick',2.34,120,.27)
    finish('dark','Bitumen and dark outlines','302128',.58,.08,'stone',1.,72)
    finish('clay','Sun fired bedding bricks','aa7150',.78,.008,'brick',2.4,96)
    finish('road','Honed limestone setts','a7896a',.73,0.,'block',2.75,112)
    finish('green','Turquoise border tiles','268482',.27,.08,'faience',1.56,84,.28)


def relief(key,outline,y,depth=.12,edge=.021):
    """Carved return and low rounded bevel around a glazed silhouette."""
    p=[Vector((x,z)) for x,z in outline]
    if sum(a.x*b.y-b.x*a.y for a,b in zip(p,p[1:]+p[:1]))<0:
        p.reverse()
    inner=[]
    for i,v in enumerate(p):
        u=(v-p[i-1]).normalized()
        w=(p[(i+1)%len(p)]-v).normalized()
        n=(u+w).normalized()
        inner.append(v+Vector((-n.y,n.x))*edge)
    loft(key,[[(a.x,y+d,a.y) for a in reversed(poly)]
              for d,poly in [(-edge,inner),(0,p),(depth,p)]])


def bull(sign):
    group('Aurochs and Mušḫuššu • alternating moulded registers')
    def shape(points,depth=.1,key='ivory',edge=.02):
        relief(key,[(x*sign,z) for x,z in points],-depth,depth+.013,edge)
    # Far legs and raised tail.
    shape([(-1.01,.92),(-.4,.84),(-.67,.42),(-.89,.13),(-.84,.03),
           (-1.2,.03),(-1.13,.13),(-.89,.56)],.061,'gold')
    shape([(.56,.83),(.91,.87),(.97,.41),(1.26,.15),(1.49,.05),
           (1.15,.03),(.78,.29)],.061,'gold')
    shape([(-1.13,1.39),(-1.48,1.14),(-1.64,.61),(-1.93,.38),
           (-1.77,.31),(-1.55,.53),(-1.38,1.08),(-1.07,1.24)],.071,'gold')
    # The hump, flank, throat and muzzle.
    shape([(-1.25,.98),(-1.27,1.27),(-1.21,1.419),(-1.13,1.48),(-.62,1.5),(-.08,1.44),
           (.39,1.59),(.57,1.662),(.76,1.677),(.92,1.639),(1.,1.56),(1.32,1.59),(1.53,1.47),(1.62,1.22),
           (1.85,1.11),(1.77,.95),(1.55,.96),(1.30,1.08),(1.17,1.0),(1.,.77),
           (.69,.71),(.17,.66),(-.11,.69),(-.69,.83),(-.99,.69)])
    shape([(-1.23,1.12),(-.94,1.22),(-.78,.93),(-.88,.71),(-.61,.37),
           (-.38,.11),(-.36,.03),(-.64,.03),(-.71,.2),(-1.04,.51),(-1.21,.66)],.137)
    shape([(.64,1.08),(.88,1.),(.74,.58),(.69,.25),(.92,.11),(.91,.03),
           (.53,.03),(.51,.22),(.49,.66)],.134)
    shape([(1.26,1.55),(1.06,1.78),(1.04,2.11),(1.16,1.88),
           (1.58,1.68),(1.48,1.52)],.122,'gold',.012)
    shape([(1.32,1.51),(1.06,1.60),(.90,1.51),(1.17,1.40)],.137,'gold',.01)
    shape([(1.34,1.39),(1.44,1.43),(1.54,1.39),(1.45,1.33)],.124,'dark',.007)
    shape([(1.65,1.10),(1.78,1.10),(1.74,1.054),(1.64,1.06)],.124,'dark',.006)


def dragon(sign,positions):
    def shape(points,depth=.1,key='gold',edge=.015):
        relief(key,[(x*sign,z+2.90) for x,z in points],-depth,depth+.013,edge)
    shape([(-.72,.98),(-.46,.88),(-.61,.55),(-.28,.23),(-.05,.14),
           (-.03,.05),(-.11,.08),(-.18,.031),(-.22,.08),(-.31,.035),(-.39,.07),(-.85,.51)],.06,'ivory')
    shape([(.21,.86),(.41,.78),(.61,.35),(1.12,.1),(1.11,.03),
           (.77,.04),(.41,.27)],.058,'ivory')
    shape([(-.69,1.08),(-1.35,1.28),(-1.86,1.62),(-2.22,2.06),(-2.,1.55),
           (-1.46,1.12),(-.78,.86)],.075)
    shape([(-.98,.89),(-.75,1.16),(-.53,1.24),(.11,1.14),(.46,1.19),
           (.701,1.41),(.82,1.86),(.988,2.049),(1.14,2.059),(1.49,1.97),(1.91,1.83),
           (1.92,1.69),(1.43,1.68),(1.22,1.62),(1.15,1.48),(1.07,1.08),(.84,.73),
           (.53,.66),(.18,.7),(-.36,.88),(-.69,.75)])
    shape([(-.68,1.08),(-.53,.92),(-1.14,.52),(-1.32,.15),(-1.11,.1),
           (-1.04,.035),(-1.14,.058),(-1.19,.026),(-1.27,.067),(-1.33,.031),(-1.49,.035),(-1.42,.17),(-1.33,.59)],.127)
    shape([(.40,.96),(.63,.86),(.57,.28),(.69,.16),(.78,.055),
           (.32,.04),(.34,.21),(.40,.57)],.135)
    shape([(1.17,1.994),(.82,2.39),(1.49,1.9)],.113,'ivory',.009)
    shape([(1.22,1.82),(1.35,1.88),(1.46,1.82),(1.34,1.76)],.13,'dark',.011)
    shape([(1.8,1.74),(2.12,1.74),(2.22,1.8),(2.13,1.69),
           (2.23,1.6),(2.08,1.66),(1.8,1.69)],.119,'ivory',.007)
    for x,z in ((-.24,1.07),(.19,1.04),(.65,1.15),(.9,1.47)):
        shape([(x-.084,z),(x,z+.073),(x+.077,z),(x,z-.073)],.121,'ivory',.01)
    place(positions)


def rosettes(centres):
    group('Daisy bosses • the glazed rosette course')
    points = []
    for i in range(16):
        a=i*tau/16
        r=.146 if i%2==0 else .066
        points.append((r*cos(a),r*sin(a)))
    sheet('ivory',points,-.057,.068)
    sheet('gold',[(.048*cos(tau*i/5),.048*sin(tau*i/5)) for i in range(5)],-.078,.047)
    array(centres[:len(centres)//2])
    # The opposite face is a half-turn about the centre of the arch.
    place([(0,0,0,0),(0,centres[0][1]+centres[-1][1],0,pi)])


def chariot_way():
    group('Foundation • sand-coloured museum section')
    setbacks(0,0,[('dark',0,27.92,28.22,3.4),('dark',.16,27.92,28.22,3.4),
                  ('clay',.23,27.84,27.94,3.4),('road',.29,27.74,27.94,3.39),
                  ('road',.53,26.56,26.95,3.23)])
    for s in (-1,1):
        block('dark',s*2.55,0,.51,.158,26.9,.092)
        block('gold',s*2.67,0,.52,.095,26.82,.09)
    for j in range(17):
        for i in range(-1,2):
            block('road',i*1.64,(j-8)*1.562,.502,1.631,1.555,.121,.044)
    place()


def passage(y,z0,w,d):
    group('Vault • open brick portal at the Processional Way')
    r=2.82
    spring=z0-5.69
    # Wedge-shaped spandrels over a clear barrel vault.
    outline=[((r+.27)*cos(pi*i/36),spring+(r+.27)*sin(pi*i/36)) for i in range(36,-1,-1)]
    outline.extend([(w*.5,spring),(w*.5,z0),(-w*.5,z0),(-w*.5,spring)])
    sheet('blue',outline,y-d*.5,d)
    for s in (-1,1):
        block('marine',s*(w/2+r)/2,y,.5,w/2-r,d,spring-.49)
        # Deeply splayed blue and ochre reveals continue to the floor.
        for x,width,key,proj in [(r+.088,.18,'gold',.12),(r+.421,.51,'marine',.081),
                                 (r+.738,.126,'ivory',.083)]:
            for m in (-1,1):
                block(key,s*x,y+m*d*.5,.46,width,proj+.065,spring-.425,.032)
    # Curved border archivolts. Recessed rosette ribbon is laid into the arch.
    for off,width,key,proj in [(.0,.18,'gold',.16),(.165,.49,'marine',.13),
                               (.65,.129,'ivory',.157)]:
        arch(key,0,y-d/2-proj/2,spring,r+off,r+off,width,d+proj,32)
    for z,key,thick in [(z0-.85,'ivory',.1),(z0-.68,'marine',.49),(z0-.17,'gold',.169)]:
        for s in (-1,1):
            block(key,0,y+s*d*.5,z,w,.131,thick)
    place()
    # Bosses are on both faces.
    buds=[]
    for s in (-1,1):
        y1=y+s*(d*.5+.065)
        for j in range(17):
            a=pi*(j+.5)/17
            buds.append(((r+.41)*cos(a),y1,spring+(r+.41)*sin(a),pi if s==1 else 0.))
        for j in range(13):
            buds.append((.59*(j-6),y1,z0-.433,pi if s==1 else 0.))
    rosettes(buds)


def crenels(points):
    group('Battlements • three-tiered triangular merlons')
    outline=[(-.716,0.),(.716,0.),(.716,.33),(.47,.33),(.47,.63),
             (.225,.63),(.225,.923),(-.225,.923),(-.225,.63),(-.47,.63),
             (-.47,.33),(-.716,.33)]
    loft('marine',[[(x,b,z) for x,z in reversed(outline)] for b in (-.32,.32)],close=False)
    for sign in (-1,1):
        # Ochre glazed bevels protect each stepped edge of the merlons.
        loft('gold', [[(x*scale,sign*(.32+dep),z*scale) for x,z in
                       (outline if sign<0 else reversed(outline))]
                      for scale,dep in ((1.,0),(.87,.106))],close=False)
        face=[(x*.87,sign*.426,z*.87) for x,z in outline]
        add('blue',face,[tuple(range(12)) if sign<0 else tuple(reversed(range(12)))])
    ends=len(points)//2
    array(points[:ends])
    pivot=min(p[1] for p in points)+max(p[1] for p in points)
    if len(points)==10: pivot=points[0][1]+points[-1][1]
    place([(0,0,0,0),(0,pivot,0,pi)])


def bastion(y,w,d,h,rows,registers):
    group('Gate towers • tiled piers and ochre plinth')
    cx=4.1+w/2
    # Exposed brick parapets wrap around a weathered clay roof terrace.
    levels=[('dark',.48,w+.47,d+.47,.27),('clay',.8,w+.47,d+.47,.27),
            ('gold',1.06,w+.13,d+.13,.15),('marine',1.26,w+.13,d+.13,.15),
            ('blue',1.44,w,d,.12),('ivory',h-1.08,w,d,.12),
            ('marine',h-.98,w+.12,d+.12,.125),('marine',h-.38,w+.12,d+.12,.125),
            ('gold',h-.31,w+.2,d+.2,.148),('gold',h-.09,w+.2,d+.2,.148),
            ('blue',h,w+.08,d+.08,.091),('clay',h,w-.91,d-.91,.085)]
    setbacks(0,0,levels)
    for sx in (-1,1):
        for sy in (-1,1):
            x,yt=sx*(w*.5-.39),sy*(d*.5-.43)
            # Splayed brick returns seen from the street and from above.
            block('marine',x,sy*(d*.5+.05),1.16,.71,.51,h-2.16,.239)
            block('green',x,sy*(d*.5+.32),1.38,.216,.169,h-2.45,.07)
            block('marine',sx*(w*.5+.05),yt,1.15,.51,.71,h-2.16,.239)
            block('green',sx*(w*.5+.32),yt,1.38,.169,.216,h-2.45,.07)
    place([(-cx,y,0,0),(cx,y,0,0)])

    crowns=[]
    for sx in (-1,1):
        for s in (-1,1):
            count=round(w/1.51)
            for i in range(count):
                crowns.append((sx*cx+w*((i+.5)/count-.5),y+s*(d/2-.32),h-.036,0))
            count=max(1,round((d-1.4)/1.59))
            for i in range(count):
                crowns.append((sx*cx+s*(w/2-.32),y+(d-1.52)*((i+.5)/count-.5),h-.036,pi/2))
    crenels(crowns)
    for sign in (-1,1):
        bands=registers[sign]
        for j in range(0,rows,2):
            z=1.67+(h-2.91)/rows*(j+.02)
            for s in (-1,1):
                # Facing in towards the street on each elevation.
                bands.append((sign*s*cx,y+s*d/2,z,pi if s>0 else 0))
            # The smaller returns carry correspondingly narrower relief courses.
            relief_width=1. if rows>=6 else .86
            bands.append((-sign*(cx+w/2),y,z,-sign*pi/2,relief_width,1.,1.))



def build():
    prepare()
    glazes()
    chariot_way()
    # Low return walls make the linked chamber legible while leaving its plan open.
    group('Gate court • return walls and sloped copings')
    for s in (-1,1):
        x=9.29*s
        setbacks(x,-1.37,[('clay',.49,1.9,6.86,.13),('blue',.94,1.74,6.86,.11),
                        ('green',1.33,1.74,6.86,.11),('blue',1.46,1.74,5.97,.11),
                        ('gold',3.04,1.74,5.86,.11),('marine',3.25,1.82,5.86,.13),
                        ('green',3.58,1.82,5.86,.12),('clay',3.87,1.31,5.86,.09)])
        for j in range(7):
            block('marine',x,(j-3)*.84-1.37,3.81,1.37,.66,.26,.045)
    place()
    registers={1:[],-1:[]}
    for y,height,width,depth,rows in ((-7.55,14.31,6.12,5.66,4),(6.08,21.16,8.42,8.3,6)):
        passage(y,height-1.78,8.25,depth-1.32)
        bastion(y,width,depth,height,rows,registers)
        crenels([(j*1.59,y+s*((depth-1.32)*.5-.32),height-1.81,0) for j in range(-2,3) for s in (-1,1)])
    for sign,bands in registers.items():
        bull(sign)
        dragon(sign,bands)


if __name__ == "__main__":
    build()
