"""
Kowloon Walled City Central Courtyard (1985). A self-contained Blender study in metres.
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
    if kind not in ('glass','satin'):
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


def ring(key,x,y,z,r,t,n=32,m=6):
    rings = []
    for i in range(n+1):
        a = tau*i/n
        rings.append([(x+(r+t*cos(-tau*k/m))*cos(a), y+(r+t*cos(-tau*k/m))*sin(a),
                       z+t*sin(-tau*k/m)) for k in range(m)])
    loft(key,rings,True,True,False)


# A courtyard vignette inspired by late-1980s photographs. A small brick shrine anchors three residential wings with caged verandas, pitched metal awnings, drying racks, water tanks and improvised pipe runs.


# A conjectural corner of the Walled City, informed by the material and domestic
# detail in late-1980s photographs. No facades, photographs or signs are traced.
# Storey elevations here represent a small sample of the wider settlement.


def palette():
    finish('render','Rain-stained lime and aggregate','8f887b',.91,.014,'render',9.36,168)
    finish('brick','Grey fired brick and mortar','756654',.79,.02,'brick',1.62,144)
    finish('iron','Charcoal shopfront and cage iron','262d30',.57,.34,'bronze',1.68,80)
    finish('steel','Weathered galvanised line pipe','888c85',.4,.64,'bronze',1.72,88)
    finish('zinc','Blue-green corrugated zinc','3d6568',.487,.38,'verdigris',3.34,96)
    finish('red','Red lacquer under old paint','8b2c1c',.49,.091,'timber',1.957,96,.216)
    finish('ground','Wet paving blocks','776f64',.529,.043,'flagstone',4.467,128)
    brass=bpy.data.materials.new('Polished incense brass')
    if not brass.node_tree:
        brass.use_nodes=True
    bs=brass.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value=(.603,.327,.087,1.)
    bs.inputs['Metallic'].default_value=.788
    bs.inputs['Roughness'].default_value=.314
    _MATS['brass']=brass
    _TILES['brass']=1.
    finish('glass','Foggy aluminium casements','304546',.227,.42,'glass',2.74,76,.311)
    finish('lamp','Amber window light','be8e5b',.461,.107,'glass',1.732,80,.133,(1.,.44,.171,.524))
    leaves=bpy.data.materials.new('Waxy green leaves')
    if not leaves.node_tree:
        leaves.use_nodes=True
    leaf=leaves.node_tree.nodes.get('Principled BSDF')
    leaf.inputs['Base Color'].default_value=(.057,.141,.051,1.)
    leaf.inputs['Roughness'].default_value=.421
    _MATS['leaf']=leaves
    _TILES['leaf']=1.
    _MATS['zinc'].use_backface_culling=False
    _MATS['red'].use_backface_culling=False


def point(base,x,y,z):
    bx,by,a=base[:3]
    return (bx+x*cos(a)-y*sin(a),by+x*sin(a)+y*cos(a),z)


def xyz(base,x=0.,y=0.,z=0.,rot=0.,sx=1.,sy=1.,sz=1.):
    return (*point(base,x,y,z),base[2]+rot,sx,sy,sz)


def lots():
    # Each anchor lies on the courtyard face. Dimensions follow the uneven lots.
    return [(-.55,6.54,-.108,5.029,6,3.251,10),
            (-6.971,-.662,pi/2+.118,4.663,5,2.984,8),
            (7.179,1.135,-pi/2+.133,4.467,3,2.811,6)]


def facades():
    result=[]
    for k,b in enumerate(lots()):
        x,y,a,d,n,w,h=b
        for side in range(4):
            cx,cy=[(0,0),(n*w/2,d/2),(0,d),(-n*w/2,d/2)][side]
            u,v,_=point(b,cx,cy,0)
            result.append((u,v,a+side*pi/2,(1 if side%2 else n),
                           (d-.768 if side%2 else w),h,k,side))
    return result


def deck():
    group('01 • Courtyard paving, drains and low kerbs')
    block('iron',0,0,0.,27.441,27.69,.209,.12)
    block('ground',0,0,.173,27.357,27.607,.165,.081)
    for x in (-4.818,5.232):
        block('iron',x,0,.319,.316,27.308,.038)
        for j in range(3):
            block('steel',x+.082*(j-1),0,.346,.038,27.299,.022)
        for j in range(17):
            block('iron',x,j*1.596-12.804,.359,.334,.045,.014)
    for y in (-11.2,10.629):
        block('iron',0,y,.326,26.847,.047,.023)
    place()


def blocks():
    for k,t in enumerate(lots()):
        x,y,a,d,n,w,h=t
        z=.337+2.728*h
        group('02 • Walk-up '+str(k+1)+' and roof enclosure')
        block('brick' if k==2 else 'render',0,d/2,.318,n*w,d,z-.318)
        # Exposed reinforced concrete edges and interrupted roof parapets.
        for j in range(1,h+1):
            reach=.172+.079*speck(j,k)
            block('render',0,d/2,.139+j*2.728,n*w+reach,d+reach,.231)
        for u in (-.005,d-.047):
            block('brick' if k==2 else 'render',0,u,z-.032,n*w,.169,.689)
        for s in (-1,1):
            block('render',s*(n*w/2-.092),d/2,z-.027,.18,d+.074,.677)
        block('brick' if k==1 else 'render',n*w*.207,d*.51,z-.038,2.919,2.666,2.309)
        block('iron',n*w*.207,d*.51-1.352,z+.049,.946,.147,1.992)
        block('zinc',n*w*.207,d*.51,z+2.21,3.514,3.038,.161)
        # Narrow concrete uprights interrupt the floor edges.
        for s in (-1,1):
            for yy in (0,d):
                block('render',s*(n*w/2-.134),yy,.326,.301,.337,z+.463)
        place([xyz(t)])


def band(key,x,y,z,w,h):
    # Shallow metal channels set against the window glass.
    pts=rect(x,y,z,w,.069)+rect(x,y,z+h,w,.069)
    faces=[(0,1,5,4)]
    if w>h:
        faces.extend([(4,5,6,7),(3,2,1,0)])
    else:
        faces.extend([(3,0,4,7),(1,2,6,5)])
    add(key,pts,faces)


def panel(key,x,y,z,w,h):
    add(key,[(x+u*w,y,z+v*h) for u,v in ((-.5,0.),(.5,0.),(.5,1.),(-.5,1.))],[(0,1,2,3)])


def windows():
    # A vertical stack of windows shares its frame and glazing draws.
    for wing in (0,1,2):
        for variant in range(3):
            poses=[]
            for base in facades():
                x,y,a,n,w,h,k,side=base
                if k!=wing:
                    continue
                for j in range(n):
                    if (side+j*2)%3==variant:
                        poses.append(xyz(base,(j+.5-n*.5)*w,0,.337,sx=w/3.2))
            group('03 • Casements '+str(wing+1)+' · pattern '+str(variant+1))
            for j in range(1,lots()[wing][-1]):
                z=j*2.728
                style=round((speck(17*wing+j*3,variant+j)+.5)*5.)
                light=style==1
                post='steel' if style in (1,3,4) else 'iron'
                panel('lamp' if light else 'glass',0,-.103,z+.596,2.294,1.766)
                block('render',0,-.109,z+.489,2.507,.351,.133)
                for t in (-1,-.298,.316,1):
                    if abs(t)==1:
                        # Return the outer jambs to the concrete.
                        u=1.105*t
                        add(post,[(u,-.139,h) for h in (z+.596,z+2.376)]+
                            [(u,.015,h) for h in (z+.596,z+2.376)],
                            [(0,2,3,1) if t>0 else (0,1,3,2)])
                    band(post,1.108*t,-.125,z+.584,.063,1.778)
                for h in (2.312,1.781):
                    band(post,0,-.132,z+h,2.296,.063)
                if style==2:
                    panel('zinc',-.712,-.119,z+1.228,.735,.568)
                if style==0:
                    panel('lamp',.712,-.119,z+.608,.742,1.194)
            place(poses)


def canopy(key,x,y,z,w,d,drop,fins):
    points=[]
    for j in range(2*fins+1):
        for k in (0,1):
            points.append((x-w/2+w*j/(2*fins),y-k*d,z-k*drop-.057*(j%2)))
    faces=[(j,j+1,j+3,j+2) for j in range(0,4*fins,2)]
    add(key,points,faces)


def rail(key,x,y,z,w,d,h):
    # Three-sided drawn tube between welded junctions.
    axis=0 if w>d and w>h else (1 if d>h else 2)
    def vertex(t,a):
        u,v=.58*cos(a),.58*sin(a)
        i,j,k=[(t,u,v),(v,t,u),(u,v,t)][axis]
        return (x+w*i,y+d*j,z+h*(k+.5))
    loft(key,[[vertex(t,tau*j/3) for j in range(3)] for t in (-.5,.5)],True,True,False)


def cages():
    # Some galleries are enclosed to the eave, others are short drying racks.
    for style in range(3):
        group('04 • Welded balconies • type '+str(style+1))
        depth=1.013 if style!=2 else .721
        metal='steel' if style==1 else 'iron'
        block('render',0,-depth*.5,.049,2.65,depth+.141,.151)
        for z in (.317,1.231,2.31):
            if style==2 and z>2:
                continue
            rail(metal,0,-depth,z,2.55,.064,.067)
            for s in (-1,1):
                rail(metal,s*1.251,-depth/2,z,.056,depth+.071,.073)
        for j in range(9):
            edge=j in (0,8)
            rail(metal,(j-4)*.316,-depth,.171,.052,.059,2.24 if edge or style!=2 else 1.12)
        for s in (-1,1):
            rail(metal,s*1.255,-depth*.51,.166,.049,.057,1.076)
        if style==2:
            block('zinc',0,-.062,2.356,2.71,.143,.119)
        else:
            canopy('zinc' if style==0 else 'red',0,.088,2.672,2.832,depth+.255,.293,13)
        if style==1:
            for r in (-1,1):
                block('red',r*.578,-depth+.035,.391,1.028,.073,.797)
        poses=[]
        for base in facades():
            x,y,a,n,w,h,k,side=base
            for j in range(1,h):
                for i in range(n):
                    if n==1:
                        continue
                    if k==2 and side==0 and i==0:
                        continue
                    if k==0 and side==0 and i in (0,n-1):
                        continue
                    f=speck(side*13+k*79+i*61,j*11+3)+.5
                    if f>(.461 if side==0 else .124):
                        continue
                    if int(3*(speck(197*i+31*j+side,k+91*j)+.499))%3==style:
                        poses.append(xyz(base,(i+.5-n/2)*w,0,.337+j*2.728,
                                         sx=w/3.2,sy=1.+speck(j,i)*.21))
        place(poses)


def coolers():
    group('05 • Window air conditioners and drain trays')
    block('steel',0,-.319,.446,.957,.759,.627,.048)
    block('iron',0,-.714,.538,.712,.063,.404)
    block('render',0,-.391,.351,1.09,.871,.123)
    for i in range(4):
        block('steel',0,-.754,.573+i*.109,.756,.038,.035)
    poses=[]
    for base in facades():
        x,y,a,n,w,h,k,side=base
        for j in range(1,h):
            for i in range(n):
                v=speck(i+142*j,k*19+side)
                if v>-.405:
                    continue
                x=(i+.5-n/2)*w+.591
                poses.append(xyz(base,x,0,.337+j*2.728))
    place(poses)


def piping():
    group('06 • Galvanised risers and conduit loops')
    for j in range(3):
        x=-.316+.248*j
        pts=[(x,-.108,.336),(x,-.281,.85)]
        for t in (3.2,9.86,16.14):
            x+=(-1)**(j+1)*.191
            pts.extend([(x-(-1)**(j+1)*.191,-.281-.062*j,t),
                        (x,-.572+.143*j,t+.26),(x,-.572+.143*j,t+.736),
                        (x,-.284-.055*j,t+1.023)])
        pts.extend([(x,-.283,21.222),(x,.096,21.591)])
        sweep('iron' if j==1 else 'steel',pts,.101 if j==0 else .066,5)
    for z in (2.191,6.071,11.925,15.703,19.961):
        block('steel',0,-.187,z,.913,.491,.097)
    poses=[]
    for base in facades():
        x,y,a,n,w,h,k,side=base
        if n==1:
            if side==1:
                poses.append(xyz(base,w*.382,0,.054,sz=h/8.0))
        else:
            for i in range(1,n,2 if side==0 else 4):
                poses.append(xyz(base,(i-n*.5)*w,0,.054,sz=h/8.0))
    place(poses)

    group('07 • Service mains above the shops')
    for z,r in ((2.696,.064),(2.404,.099),(2.186,.07)):
        sweep('steel' if z>2.25 else 'iron',[(-7.404,.077,z),(-7.404,-.321,z),
              (-4.742,-.44,z),(-4.293,-.577,z-.113),(-.846,-.496,z-.091),
              (-.447,-.549,z+.202),(3.484,-.394,z+.148),(4.024,-.449,z),
              (7.404,-.363,z),(7.404,.074,z)],r,6)
    place([xyz(b,0,0,.142,sx=b[3]*b[4]/15.264) for b in facades() if b[3]>1])


def shopfronts():
    group('08 • Street shopfront and rolling shutter')
    block('iron',0,-.084,.34,2.855,.271,2.341)
    block('zinc',0,-.251,.375,1.288,.155,1.981)
    for i in range(6):
        band('iron',0,-.345,.509+.327*i,1.273,.051)
    for s in (-1,1):
        panel('lamp',s*.991,-.229,1.049,.632,1.062)
        band('steel',s*.982,-.247,1.751,.657,.05)
    canopy('zinc',0,.07,3.068,3.068,1.464,.48,14)
    poses=[xyz(b,(j+.5-b[3]*.5)*b[4],0,0,sx=b[4]/3.2)
           for b in facades() for j in range(b[3])]
    place(poses)


def rooftops():
    group('09 • Roof tanks, straps, float chambers and returns')
    for s in (-1,1):
        block('render',s*.581,0,-.037,.259,1.471,.439)
    turn('zinc',0,0,[(.832,.369),(.94,.514),(.94,2.062),(.841,2.196),(.378,2.286)],14)
    drum('steel',0,0,2.247,.416,.128,12)
    for z in (.611,1.173,1.948):
        drum('iron',0,0,z,.968,.07,14)
    sweep('steel',[(.62,0,2.166),(.62,0,2.583),(.937,0,2.583),(1.082,0,2.44),
                   (1.082,0,.376),(1.131,.008,.286),(1.453,.009,.261),(1.458,.009,-.146)],.076,6)
    poses=[]
    for i,b in enumerate(lots()):
        z=.337+2.728*b[6]
        for j in range(2 if i!=2 else 1):
            poses.append(xyz(b,-b[4]*b[5]/2+1.743+j*2.242,b[3]*.58,z,sx=1.-j*.134,sz=1.-j*.147))
    place(poses)

    group('10 • Television aerials and mast brackets')
    drum('steel',0,0,-.123,.044,3.48,6)
    drum('render',0,0,-.039,.219,.267,6)
    for y in (0.,):
        rod('iron',(-1.026,y,3.067),(1.026,y,3.067),.046,5)
        for j in range(-3,4):
            r=.517+.043*j
            rail('steel',j*.288,y,3.023,.044,2*r,.062)
    rod('iron',(0,0,2.166),(.478,0,3.068),.026,4)
    place([xyz(b,b[4]*b[5]*.411,b[3]*.688,.337+2.728*b[6],i*.686,
               sz=1.+.19*speck(i,71)) for i,b in enumerate(lots())])


def overhead():
    group('11 • Drooping utility cables and water runs')
    a,b,c=lots()
    for i,(left,right) in enumerate([
            (point(a,-7.81,.11,20.278),point(b,2.83,.092,18.809)),
            (point(a,-2.76,.11,16.897),point(c,.623,.117,15.144)),
            (point(b,-3.278,.09,12.674),point(c,1.151,.141,10.849)),
            (point(a,6.45,.122,26.98),point(c,-2.693,.211,16.61))]):
        for k in range(2):
            pts=[]
            for j in range(8):
                u=j/7.
                p=Vector(left).lerp(Vector(right),u)
                p.z-=(.678+.553*k+.108*i)*sin(pi*u)+.108*k
                p.y+=.421*sin(pi*u)*(k*.554-i*.161)
                pts.append(tuple(p))
            sweep('steel' if i==1 and k==0 else 'iron',pts,.041 if k==0 else .028,5)
    place()


def linen():
    group('12 • Drying lines and coloured laundry')
    rail('steel',0,-1.41,1.984,2.602,.049,.064)
    for s in (-1,1):
        block('iron',s*1.252,-.674,1.95,.053,1.548,.078)
    for i,mat in enumerate(('red','render','zinc')):
        points=[]
        for j in range(6):
            x=(i-1)*.759+(j/5-.5)*.619
            for k in (0,1,2):
                points.append((x+.046*k*.5,-1.411+.046*cos(j*2.454+.78*k)
                               +.122*k*.5,2.026-(.527+.128*(i%2))*k+.038*sin(j*k)))
        faces=[(j,j+1,j+4,j+3) for t in range(5) for j in (t*3,t*3+1)]
        add(mat,points,faces,len(faces))
    poses=[]
    for idx,upper,j in ((0,5,1),(0,3,3),(0,7,4),(1,3,0),(1,6,2),(2,3,1),(2,5,0)):
        b=lots()[idx]
        poses.append(xyz(b,(j+.5-b[4]/2)*b[5],0,.337+2.728*upper,sx=b[5]/3.2))
    place(poses)


def shrine():
    home=(.066,-4.47,-.078)
    group('13 • Shrine, brick flanks and recessed offering table')
    for j in range(3):
        block('brick',0,-.237,.312+.181*j,7.341-.382*j,5.992-.419*j,.209,.088)
    block('brick',0,.409,.851,6.421,3.446,3.669)
    for s in (-1,1):
        block('brick',s*2.294,-1.771,.851,1.837,1.805,3.557)
        block('render',s*2.257,-2.702,1.034,1.279,.098,2.898)
        block('red',s*2.294,-2.786,1.301,.871,.128,2.412,.062)
        for u in (-1,1):
            block('brass',s*2.294+.283*u,-2.853,1.414,.04,.038,2.123)
        block('red',s*1.249,-2.061,.84,.42,1.211,3.498)
        for z in (1.,3.879):
            block('brass',s*1.249,-2.071,z,.446,1.241,.094)
        block('lamp',s*.667,-1.426,1.707,.439,.248,1.591)
        block('red',s*.669,-1.595,2.051,.069,.162,1.448)
    block('red',0,-1.839,1.557,2.258,.741,.166,.08)
    block('brass',0,-1.858,1.657,2.424,.837,.102,.044)
    block('iron',0,-1.347,1.723,.627,.192,1.694)
    block('brass',0,-1.456,1.907,.382,.099,1.347)
    block('red',0,-.241,4.144,6.833,5.446,.435,.116)
    block('brass',0,-.229,4.469,6.963,5.41,.081)
    for s in (-1,1):
        x=s*3.044
        block('ground',x,-3.049,.329,.847,.847,.576,.066)
        drum('brick',x,-3.049,.813,.316,.463,10)
        turn('red',x,-3.049,[(.212,1.225),(.232,1.405),(.192,3.867),(.265,4.087)],12)
        drum('brass',x,-3.049,1.296,.244,.116,10)
        block('zinc',x,-3.021,3.825,.625,.625,.291,.08)
        block('red',x,-2.741,4.069,.597,1.865,.267)
        block('brass',x,-3.316,4.28,.622,.592,.21)
    block('red',0,-3.159,4.061,6.713,.473,.344)
    block('iron',0,-2.967,3.179,1.359,.693,1.167,.073)
    block('red',0,-3.316,3.248,1.198,.127,1.03)
    place([xyz(home)])

    group('14 • Gilt blessing plaque')
    # 福. The left radical and the three stacked elements on the right.
    strokes=[(-.446,.427,-.337,.321),(-.47,.182,-.207,.182),
             (-.217,.182,-.489,-.128),(-.342,.041,-.342,-.412),(-.354,.025,-.17,-.116),
             (-.104,.365,.427,.365),(-.029,.244,.346,.244),(-.029,.078,.346,.078),
             (-.029,.257,-.029,.059),(.346,.257,.346,.059),(-.092,-.043,.427,-.043),
             (-.092,-.221,.427,-.221),(-.092,-.397,.427,-.397),(-.096,-.021,-.096,-.419),
             (.164,-.024,.164,-.417),(.428,-.021,.428,-.419)]
    for x,z,u,v in strokes:
        rod('brass',(x,-3.393,3.767+z),(u,-3.393,3.767+v),.039,5)
    place([xyz(home)])

    group('15 • Scalloped tiled gables and ridge beasts')
    def pt(u,v,sign):
        return (u*(3.87-v*.409),-.212+sign*3.581*(1-v),
                4.642+1.529*v**1.44+.457*abs(u)**4)
    for s in (-1,1):
        pts=[pt(j/8-1,k/5,s) for k in range(6) for j in range(17)]
        faces=[(j,j+1,j+18,j+17) for k in range(5) for j in range(k*17,k*17+16)]
        if s>0:
            faces=[tuple(reversed(f)) for f in faces]
        add('zinc',pts,faces,len(faces))
        for i in range(25):
            u=i/12-1.
            # Glazed roll tiles break up the plane of the roof.
            path=[pt(u,j/5,s) for j in range(6)]
            sweep('zinc',path,.088,5)
        for key,w,dz in (('red',.118,-.137),('brass',.061,-.066)):
            sweep(key,[(x,y,z+dz) for x,y,z in pts[:17]],w,6)
        for j in (-1,1):
            sweep('brick',[pt(j,k/5,s) for k in range(6)],.208,7)
    sweep('red',[pt(j/8-1,1,-1) for j in range(17)],.221,8)
    for s in (-1,1):
        x,y,z=pt(s,1,-1)
        sweep('brass',[(x,y,z),(x+s*.212,y,z+.121),
                       (x+s*.261,y,z+.383),(x+s*.132,y,z+.502)],.104,7)
    for j in (-1,1):
        # Brick gables close the two gable ends beneath the roof.
        pts=[(-3.167,-2.69,4.318),(-3.167,2.107,4.318),(-3.167,-.212,6.411)]
        add('brick',[(x*j,y,z) for x,y,z in pts],[(0,2,1) if j>0 else (0,1,2)])
    place([xyz(home)])

    group('16 • Lantern drums and brass tassel collars')
    turn('lamp',0,0,[(.139,.117),(.328,.246),(.389,.48),(.367,.796),(.276,.947),(.147,.992)],10)
    drum('red',0,0,.055,.16,.158,8)
    drum('red',0,0,.932,.17,.126,8)
    rod('iron',(0,0,1.005),(0,0,1.561),.038,5)
    for j in range(6):
        a=tau*j/6
        sweep('red',[(r*cos(a),r*sin(a),z) for r,z in
                     ((.139,.117),(.328,.246),(.389,.48),(.367,.796),(.147,1.002))],.031,4,False)
    turn('red',0,0,[(.087,-.324),(.031,.044),(.052,.091)],8)
    place([xyz(home,i*1.596,-3.175,2.701) for i in (-1,1)])

    group('17 • Three-footed incense bowl with loop handles')
    for j in range(3):
        a=tau*j/3
        drum('brass',.351*cos(a),.351*sin(a)-3.17,.512,.082,.419,7)
    turn('brass',0,-3.17,[(.253,.739),(.498,.883),(.579,1.154),(.508,1.304),
                          (.652,1.369),(.65,1.463),(.489,1.468),(.433,1.293)],16)
    drum('brick',0,-3.17,1.285,.439,.046,16)
    ring('red',0,-3.17,1.267,.537,.036,16,5)
    for s in (-1,1):
        sweep('brass',[(x*s,-3.17,z) for x,z in
                       ((.532,1.119),(.811,1.189),(.884,1.52),(.761,1.642),(.612,1.461))],.059,6)
    for j in range(-2,3):
        rod('red',(j*.082,-3.174,1.309),(j*.153,-3.144,2.27+.048*j),.021,5)
    place([xyz(home)])



def shopboards():
    # Hand-built shop lettering, reading vertically. Coordinates are brush strokes.
    strokes={
        '茶': [(-4,2.9,4,2.9),(-1.7,4.2,-1.7,2.1),(1.7,4.2,1.7,2.1),
               (0,2.3,-1.9,.79),(-1.9,.79,-4.1,.06),(0,2.3,1.86,.87),
               (1.86,.87,4.1,.06),(-2.96,-.86,2.96,-.86),(0,.66,0,-4.21),
               (-1.4,-1.88,-3.34,-3.66),(1.4,-1.88,3.34,-3.66)],
        '室': [(-.49,4.36,.28,3.56),(-3.95,2.01,-3.95,3.167),(-4.04,3.12,3.95,3.12),
               (3.95,3.207,3.7,2.019),(-2.88,1.736,2.88,1.736),(-.97,1.736,-2.71,-.164),
               (-2.71,-.164,2.46,.229),(1.237,1.103,3.091,-.321),
               (-.059,-.351,-.059,-3.844),(-2.98,-1.927,2.98,-1.927),(-3.99,-3.912,3.99,-3.912)],
        '米': [(-3.193,3.618,-1.363,1.416),(3.193,3.618,1.363,1.416),
               (-4.09,.537,4.09,.537),(-.018,4.236,-.018,-4.291),
               (-.42,.265,-1.856,-1.925),(-1.856,-1.925,-3.982,-3.46),
               (.42,.265,1.856,-1.925),(1.856,-1.925,3.982,-3.46)],
        '店': [(-.193,4.236,.37,3.371),(-3.212,3.018,4.159,3.018),
               (-3.212,3.178,-3.357,-1.807),(-3.357,-1.807,-4.193,-3.963),
               (.78,2.483,.78,-.622),(.78,1.145,3.986,1.145),(-1.456,-.733,3.162,-.733),
               (-1.411,-.646,-1.411,-4.076),(3.176,-.653,3.176,-4.076),(-1.456,-3.795,3.216,-3.795)]}
    for k,(base,x,word) in enumerate(((facades()[7],-1.638,'茶室'),(facades()[9],1.571,'米店'))):
        group('18 • Enamel projecting sign '+word)
        block('iron',0,-.64,3.52,1.469,.301,3.949,.049)
        block('red' if not k else 'zinc',0,-.811,3.61,1.349,.112,3.765)
        for z in (3.595,7.312):
            block('brass',0,-.879,z,1.327,.071,.057)
            block('steel',0,-.282,z,.207,.711,.144)
        for row,char in enumerate(word):
            for x1,y1,x2,y2 in strokes[char]:
                z=6.424-1.864*row
                rod('lamp',(.137*x1,-.879,z+.167*y1),(.137*x2,-.879,z+.167*y2),.061,5)
        place([xyz(base,x)])


def produce():
    # Jointed counter under the tea-room awning. Two stacked crates of oranges.
    group('19 • Street counter and shade')
    block('zinc',0,-.718,.328,2.777,.684,.768)
    block('steel',0,-.718,1.064,2.863,.841,.135)
    for j in (-1,1):
        x=j*1.477
        block('iron',x,-1.734,.331,.063,.067,2.328)
        block('red',x,-1.72,1.724,.129,.364,.673)
    block('iron',0,-1.757,2.472,3.273,.114,.086)
    canopy('red',0,.04,3.127,3.278,1.972,.661,16)
    block('red',0,-1.938,2.198,3.313,.061,.247)
    for j in range(8):
        block('lamp',j*.413-1.445,-1.975,2.231,.221,.072,.037)
    place([xyz(facades()[7])])

    group('20 • Stacked fruit trays')
    for z in (.335,.692):
        block('red',0,0,z,.996,.612,.068)
        for y in (-.305,.305):
            for k in (0,.144):
                block('brick',0,y,z+.068+k,1.038,.053,.109)
        for x in (-.49,.49):
            block('red',x,0,z+.049,.071,.621,.324)
    block('brick',0,0,.736,.921,.553,.176)
    for j in range(4):
        for i in (-1,1):
            x=(j-1.5)*.227
            turn('brass',x,.134*i,[(.057,.893),(.126,1.036),(.071,1.137)],5)
    place([xyz(facades()[7],1.918,-1.67),xyz(facades()[9],-1.283,-1.154),
           xyz(facades()[9],-.187,-1.187)])


def rafters():
    home=(.066,-4.47,-.078)
    group('21 • Shrine roof tie beams and offering plinth')
    block('brick',0,-3.313,.334,1.657,1.263,.217,.086)
    block('render',0,-3.321,.501,1.746,1.284,.053,.105)
    for s in (-1,1):
        block('red',s*.943,-2.093,.846,.177,.179,.873)
        x=s*3.075
        block('red',x,-.224,4.438,.492,6.339,.221)
        block('zinc',x,-3.14,4.562,.547,.53,.331)
        block('brass',x,-3.245,4.691,.463,.568,.088)
        block('red',x,-.219,4.642,.342,.482,1.552)
        for j in (-1,1):
            sweep('red',[(x,-.212+j*t,z) for t,z in
                          ((0.,6.206),(1.453,5.391),(2.61,4.837),(3.367,4.619))],.126,6)
    for z in (1.103,1.306,1.511):
        block('red',0,-2.101,z,1.919,.101,.062)
    place([xyz(home)])


def daily_life():
    group('22 • Communal standpipe and wash trough')
    block('ground',0,0,.321,2.096,1.283,.237,.162)
    block('brick',0,.417,.489,1.941,.264,1.101)
    for s in (-1,1):
        block('ground',s*.881,-.016,.493,.172,.941,.417)
        sweep('steel',[(s*.697,.61,.319),(s*.697,.61,1.49),
                       (s*.697,.41,1.811),(s*.697,-.117,1.811),
                       (s*.697,-.216,1.68),(s*.697,-.216,1.456)],.075,7)
        drum('brass',s*.697,-.219,1.39,.115,.18,8)
        drum('iron',s*.697,.106,1.816,.033,.185,6)
        drum('red',s*.697,.106,1.964,.127,.047,8)
    block('ground',0,-.459,.493,1.912,.153,.427)
    block('glass',0,-.063,.523,1.765,.817,.12)
    block('render',0,.387,1.563,2.014,.413,.113)
    place([(7.803,-7.847,0,.237),(-2.747,4.822,0,-.121)])

    group('23 • Canton pots and broad leaves')
    turn('red',0,0,[(.253,0.),(.316,.317),(.394,.534),(.429,.559),
                     (.437,.622),(.323,.625)],10)
    drum('brick',0,0,.563,.319,.086,10)
    for j in range(12):
        a=j*2.394
        r=.754+speck(j,11)*.311
        h=1.54+speck(74,j)*.883
        def leaf(t,w,z):
            return (r*t*cos(a)-w*sin(a),r*t*sin(a)+w*cos(a),z)
        pts=[leaf(.116,0.,.616)]
        for t,w,z in ((.316,.047,h-.327),(.542,.173,h-.059),(.764,.131,h-.104)):
            pts.extend((leaf(t,-w,z),leaf(t-.018,0.,z+.066),leaf(t,w,z)))
        pts.append(leaf(1.,0.,h-.421))
        add('leaf',pts,[(0,1,2),(0,2,3),(1,4,5,2),(2,5,6,3),(4,7,8,5),
                        (5,8,9,6),(7,10,8),(8,10,9)],8)
    poses=[(x,y,.323,a,s,s,h) for x,y,a,s,h in
           ((-4.027,-7.623,1.,1.,1.),(4.023,-7.238,.4,.967,1.1),
            (3.978,-8.179,.4,.723,.619),(9.731,-8.074,1.,1.17,1.256),
            (-5.428,-10.455,0.,.816,.879),(-4.047,4.981,.4,.787,.887))]
    for i,b in enumerate(lots()):
        h=.337+b[6]*2.728
        poses.append(xyz(b,-.54,.966,h,sx=.863,sy=.863,sz=.834))
    place(poses)

    group('24 • Roof ladder and rungs')
    for s in (-1,1):
        sweep('steel',[(.389*s,-.236,.237),(.389*s,-.236,2.648),
                       (.389*s,.139,2.758),(.389*s,.646,2.389)],.043,5)
    for i in range(7):
        rail('steel',0.,-.234,.51+.295*i,.806,.064,.056)
    place([xyz(b,b[4]*b[5]*.207-.98,b[3]*.51-1.335,.337+2.728*b[6]-.273) for b in lots()])


def repairs():
    group('25 • Storm awnings on the end walls')
    for j in (-1,1):
        rod('iron',(j*1.22,0.,1.954),(j*1.22,-1.015,2.345),.034,4)
    canopy('zinc',0.,.066,2.567,2.824,1.212,.263,15)
    block('iron',0,-1.134,2.192,2.86,.083,.114)
    place([xyz(facades()[idx],0,0,.337+j*2.728) for idx,j in
           ((7,4),(7,6),(1,7),(3,5),(3,3),(9,3),(9,4),(11,2))])

    group('26 • Enclosed corner drying platforms')
    block('render',0,-.507,.065,2.802,1.068,.149)
    for j in range(10):
        rail('steel',(j-4.5)*.291,-1.023,.203,.049,.051,1.993)
    for z in (.296,1.219,2.129):
        rail('iron',0.,-1.023,z,2.728,.081,.082)
        for s in (-1,1):
            rail('iron',s*1.319,-.516,z,.072,1.109,.074)
    for i,key in enumerate(('red','zinc','ground')):
        block(key,(i-1)*.832,-.999,1.133,.682,.053,.743)
    place([xyz(facades()[idx],0,0,.337+j*2.728) for idx,j in
          ((7,4),(7,6),(3,5),(1,7))])

    group('27 • Draped lighting cable')
    b=lots()[1]
    a=lots()[2]
    left=point(b,-4.37,.23,8.092)
    right=point(a,2.937,.198,7.147)
    line=[]
    for i in range(13):
        u=i/12
        x,y,z=Vector(left).lerp(Vector(right),u)
        line.append((x,y,z-1.229*sin(pi*u)))
    sweep('iron',line,.031,5)
    for x,y,z in line[1:-1]:
        drum('iron',x,y,z-.112,.039,.127,5)
        turn('lamp',x,y,[(.042,z-.293),(.103,z-.22),(.068,z-.101)],7)
    place()


def build():
    prepare()
    palette()
    deck()
    blocks()
    windows()
    cages()
    coolers()
    piping()
    shopfronts()
    rooftops()
    overhead()
    linen()
    shrine()
    shopboards()
    produce()
    rafters()
    daily_life()
    repairs()
    # The courtyard faces due east.
    for obj in bpy.context.scene.objects:
        x,y,z=obj.location
        obj.location=(-y,x,z)
        obj.rotation_euler[2]+=pi/2


if __name__ == "__main__":
    build()
