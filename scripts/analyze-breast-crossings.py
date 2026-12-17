"""Offline strict surface-crossing comparison for a same-pose breast mesh capture (stdlib only)."""
import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import product
import json
import math
from pathlib import Path

RADIUS = .16          # fixed ROI: baseline face centroids near either rest anchor
PLANE_EPS = 1e-6      # metres; both triangles must strictly straddle the other's plane
MIN_SEGMENT = .0001   # ignore point contacts and sub-0.1 mm intersection segments
SEAM_EPS = .00001     # exclude faces incident to coincident split vertices at rest


def sub(p, q):
    return (p[0]-q[0], p[1]-q[1], p[2]-q[2])


def dot(p, q):
    return p[0]*q[0] + p[1]*q[1] + p[2]*q[2]


def cross(p, q):
    return (p[1]*q[2]-p[2]*q[1], p[2]*q[0]-p[0]*q[2], p[0]*q[1]-p[1]*q[0])


def normal(tri):
    n = cross(sub(tri[1], tri[0]), sub(tri[2], tri[0])); size = math.hypot(*n)
    return tuple(x/size for x in n) if size > 1e-13 else None


def interval(tri, distances, direction):
    cuts = []
    for i, d in enumerate(distances):
        j = (i + 1) % 3; e = distances[j]
        if d == 0:
            cuts.append(dot(direction, tri[i]))
        elif d * e < 0:
            cuts.append(dot(direction, tri[i]) + (d/(d-e))*dot(direction, sub(tri[j], tri[i])))
    return min(cuts), max(cuts)


def crossing_length(a, b, na, nb):
    if na is None or nb is None:
        return 0.
    db = [dot(na, sub(p, a[0])) for p in b]
    if min(db) >= -PLANE_EPS or max(db) <= PLANE_EPS:
        return 0.
    da = [dot(nb, sub(p, b[0])) for p in a]
    if min(da) >= -PLANE_EPS or max(da) <= PLANE_EPS:
        return 0.
    axis = cross(na, nb); size = math.hypot(*axis)
    if size < 1e-6:
        return 0.
    axis = tuple(x/size for x in axis)
    u, v = interval(a, da, axis), interval(b, db, axis)
    length = min(u[1], v[1]) - max(u[0], v[0])
    return length if length > MIN_SEGMENT else 0.


def bounds(points):
    axes = tuple(zip(*points)); return tuple(map(min, axes)) + tuple(map(max, axes))


def overlap(a, b):
    return a[0]<=b[3] and b[0]<=a[3] and a[1]<=b[4] and b[1]<=a[4] and a[2]<=b[5] and b[2]<=a[5]


def islands(faces, n):
    parent = list(range(n))
    def root(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for f in faces:
        roots = [root(i) for i in f]; k = min(roots)
        for x in roots: parent[x] = k
    return [root(i) for i in range(n)]


def candidates(faces, base, end, roi):
    bins = defaultdict(list); boxes = {}; pairs = []
    for i in roi:
        f = faces[i]; box = bounds([v[k] for v in (base,end) for k in f]); boxes[i] = box
        cells = list(product(*(range(math.floor(box[k]/.025), math.floor(box[k+3]/.025)+1) for k in range(3))))
        adjacent = {j for cell in cells for j in bins[cell]}
        for j in sorted(adjacent):
            g = faces[j]
            if overlap(box, boxes[j]) and not any(a==b or math.dist(base[a],base[b])<=SEAM_EPS for a in f for b in g):
                pairs.append((j,i))
        for cell in cells: bins[cell].append(i)
    return pairs


def crossings(vertices, faces, roi, pairs):
    tris = {i: [vertices[k] for k in faces[i]] for i in roi}
    boxes = {i: bounds(t) for i,t in tris.items()}; normals = {i:normal(t) for i,t in tris.items()}
    out = {}
    for i,j in pairs:
        if overlap(boxes[i], boxes[j]):
            length = crossing_length(tris[i],tris[j],normals[i],normals[j])
            if length: out[i,j] = length
    return out


def coincident_pairs(base, ids):
    groups = defaultdict(list); cell = SEAM_EPS
    for i in sorted(ids):
        p = base[i]; key = tuple(math.floor(x/cell) for x in p)
        for offset in product((-1,0,1), repeat=3):
            for j in groups.get(tuple(a+b for a,b in zip(key,offset)), ()):
                if math.dist(p, base[j]) <= SEAM_EPS:
                    yield j,i
        groups[key].append(i)


def seam_gaps(base, end, ids):
    count=0; largest=0.; witness=None
    for j,i in coincident_pairs(base,ids):
        d=math.dist(end[i],end[j]); count+=d>.001
        if d>largest: largest,witness=d,[j,i]
    return {'pairsOpeningOver1mm':count,'maxGapMm':round(1000*largest,4),'maxPair':witness}


def closest_weights(p, a, b, c):
    """Barycentric coordinates of closest point on ABC; degenerate triangles use edges."""
    u,v,w=sub(b,a),sub(c,a),sub(p,a); uu,uv,vv=dot(u,u),dot(u,v),dot(v,v)
    wu,wv=dot(w,u),dot(w,v); det=uu*vv-uv*uv
    if det>1e-20:
        s,t=(wu*vv-wv*uv)/det,(wv*uu-wu*uv)/det
        if s>=0 and t>=0 and s+t<=1: return 1-s-t,s,t
    tri=(a,b,c); best=math.inf; chosen=(1.,0.,0.)
    for i,j in ((0,1),(1,2),(2,0)):
        axis=sub(tri[j],tri[i]); l2=dot(axis,axis); d=sub(p,tri[i]); t=min(1.,max(0.,dot(d,axis)/l2)) if l2 else 0.
        ds=sum((d[k]-t*axis[k])**2 for k in range(3))
        if ds<best:
            best=ds; weights=[0.,0.,0.]; weights[i]=1-t; weights[j]=t; chosen=tuple(weights)
    return chosen


def fade(distance, limit):
    t=min(1.,max(0.,2*(1-distance/limit))); return t*t*(3-2*t)


def lock_seams(base,end,predicted,labels,reference):
    # Constrain corrections only for duplicates co-located at BOTH real endpoints.
    links=[(i,j) for i,j in coincident_pairs(base,range(len(base))) if math.dist(end[i],end[j])<=SEAM_EPS]
    classes=islands(links,len(base)); groups=defaultdict(list)
    for i,c in enumerate(classes):groups[c].append(i)
    output=list(predicted)
    for ids in groups.values():
        if len(ids)<2:continue
        active=[i for i in ids if math.dist(predicted[i],end[i])>1e-8]
        if not active:continue
        d=(0.,0.,0.) if any(labels[i] in reference for i in ids) else tuple(
            sum(predicted[i][k]-end[i][k] for i in active)/len(active) for k in range(3))
        for i in ids:output[i]=tuple(end[i][k]+d[k] for k in range(3))
    return output


def follow_trial(j, report, reference, reach=.025):
    """Counterfactual only: nearest baseline surface displacement, never mesh/weight writes."""
    if not reference or not math.isfinite(reach) or reach<=0: raise ValueError('Invalid trial reference/reach')
    base,end,raw=j['baselineVertices'],j['stretchedVertices'],j['indices']; centers=j['breastCentersLR']; radius=report['roiRadiusM']
    faces=list(zip(raw[::3],raw[1::3],raw[2::3])); labels=islands(faces,len(base)); bins=defaultdict(list)
    if not reference<=set(labels): raise ValueError('Unknown reference island')
    targets=set(); rows=report['islandPairsWithNewFaceCrossings']
    for row in rows:
        pair=set(row['islands'])
        if pair&reference: targets.update(pair-reference)
    for f in faces:
        if labels[f[0]] not in reference:continue
        box=bounds([base[i] for i in f]); cells=product(*(range(math.floor((box[k]-reach)/reach),math.floor((box[k+3]+reach)/reach)+1) for k in range(3)))
        for key in cells: bins[key].append(f)
    predicted=list(end)
    for i,p in enumerate(base):
        if labels[i] not in targets:continue
        radial=min(math.dist(p,c) for c in centers)
        if radial>=radius:continue
        best=reach; match=None
        for f in bins.get(tuple(math.floor(x/reach) for x in p),()):
            w=closest_weights(p,*(base[k] for k in f)); pt=[sum(v*base[k][a] for k,v in zip(f,w)) for a in range(3)]
            d=math.dist(p,pt)
            if d<best: best=d; match=(f,w)
        if match is None:continue
        f,w=match; blend=fade(best,reach)*fade(radial,radius)
        ref=[sum(v*(end[k][a]-base[k][a]) for k,v in zip(f,w)) for a in range(3)]
        predicted[i]=tuple(end[i][a]+blend*(p[a]+ref[a]-end[i][a]) for a in range(3))
    def score(vertices):
        candidate={**j,'stretchedVertices':vertices,'measuredSubtreeInfluenceLR':None}
        result=analyze(candidate,(),radius); counts=result['sweep'][-1].copy();counts.pop('source')
        correction=[math.dist(a,b) for a,b in zip(end,vertices)]
        return candidate,{'changedOver1mmVertices':sum(d>.001 for d in correction),'maxCorrectionMm':round(1000*max(correction),3),
            'referenceMaxChangeMm':max((1000*d for i,d in enumerate(correction) if labels[i] in reference),default=0),
            'crossingsVsOriginalBaseline':counts,'seamGaps':result['seamGaps']}
    _,raw_score=score(predicted);candidate,locked=score(lock_seams(base,end,predicted,labels,reference))
    return candidate,{'kind':'offline-nearest-surface-follow','referenceIslands':sorted(reference),'eligibleIslands':sorted(targets),
                      'reachM':reach,'unconstrained':raw_score,'seamLocked':locked}


def analyze(j, scales=(1.,1.05,1.1,1.2,1.3,1.4,1.5,1.6), radius=RADIUS):
    base, end, centers = j['baselineVertices'], j['stretchedVertices'], j['breastCentersLR']
    raw = j['indices']; weights = j['measuredSubtreeInfluenceLR']; lo, hi = j['baselineScale'],j['stretchedScale']
    if not (0 < radius and lo < hi and all(lo<=s<=hi for s in scales) and len(base)==len(end)==j['vertexCount'] and len(centers)==2
            and all(len(v)==3 and all(map(math.isfinite,v)) for arr in [base,end,centers] for v in arr)
            and raw and not len(raw)%3 and all(type(i) is int and 0<=i<len(base) for i in raw)):
        raise ValueError('Invalid mesh, radius, or scales outside the captured endpoints')
    if weights is not None and not (len(weights)==len(base) and all(len(w)==2 and all(0<=x<=1 for x in w) for w in weights)):
        raise ValueError('Invalid measured subtree influence')
    faces = list(zip(raw[::3],raw[1::3],raw[2::3])); labels = islands(faces,len(base))
    roi = [i for i,f in enumerate(faces) if min(math.dist([sum(base[k][a] for k in f)/3 for a in range(3)],c) for c in centers)<=radius]
    ids = sorted({k for i in roi for k in faces[i]}); pairs = candidates(faces,base,end,roi)
    first = crossings(base,faces,roi,pairs); sweep=[]
    def group(pair): return tuple(sorted(labels[faces[i][0]] for i in pair))
    first_groups=Counter(map(group,first)); delta=[math.dist(a,b) for a,b in zip(base,end)]
    for scale in sorted({lo,hi,*scales}):
        if scale==lo: hits=first
        else:
            t=(scale-lo)/(hi-lo); v=end if scale==hi else [tuple(x+t*(y-x) for x,y in zip(a,b)) for a,b in zip(base,end)]
            hits=crossings(v,faces,roi,pairs)
        added=hits.keys()-first.keys(); sweep.append({'scale':scale,'source':'capture' if scale in (lo,hi) else 'linear-interpolation',
            'crossingPairs':len(hits),'addedVsBase':len(added),'removedVsBase':len(first.keys()-hits.keys()),
            'islandPairsAbsentAtBase':len(set(map(group,hits))-first_groups.keys())})
    last_groups=Counter(map(group,hits)); added_by=defaultdict(list)
    for pair in added: added_by[group(pair)].append(pair)
    top=[]
    for g, added_pairs in sorted(added_by.items(),key=lambda row:(-len(row[1]),row[0])):
        witness=min(added_pairs,key=lambda p:(-hits[p],p)); details=[]
        for f in witness:
            verts=faces[f];details.append({'face':f,'island':labels[verts[0]],'vertexIds':verts,'displacementsMm':[round(1000*delta[k],3) for k in verts],
                'weightLR':[[round(x,4) for x in weights[k]] for k in verts] if weights is not None else None})
        top.append({'islands':g,'baseline':first_groups[g],'stretched':last_groups[g],'added':len(added_pairs),
                    'removed':first_groups[g]-last_groups[g]+len(added_pairs),'witness':details,'witnessCrossingLengthMm':round(1000*hits[witness],3)})
    return {'model':j['model'],'seconds':j['seconds'],'projection':j['projection'],'roiRadiusM':radius,'roiFaces':len(roi),'roiVertices':len(ids),
            'roiIndexedIslands':len({labels[k] for k in ids}),'planeEpsilonM':PLANE_EPS,'minIntersectionLengthM':MIN_SEGMENT,'seamEpsilonM':SEAM_EPS,
            'seamGaps':seam_gaps(base,end,ids),'sweep':sweep,'islandPairsWithNewFaceCrossings':top}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('capture',type=Path)
    parser.add_argument('--radius',type=float,default=RADIUS);parser.add_argument('--scales',type=float,nargs='+',default=[1.,1.05,1.1,1.2,1.3,1.4,1.5,1.6]);parser.add_argument('--out',type=Path)
    parser.add_argument('--trial-reference',type=int,nargs='+',help='run offline nearest-surface follow from these minimum-vertex island IDs')
    parser.add_argument('--reach',type=float,default=.025,help='trial transfer cutoff (metres)')
    parser.add_argument('--check-front',action='store_true',help='also compare original and seam-locked endpoint visibility (requires --trial-reference)')
    args=parser.parse_args();data=args.capture.read_bytes();j=json.loads(data);report=analyze(j,args.scales,args.radius)
    if args.check_front and not args.trial_reference: parser.error('--check-front requires --trial-reference')
    if args.trial_reference:
        prediction,report['followTrial']=follow_trial(j,report,set(args.trial_reference),args.reach)
        if args.check_front:
            import runpy
            front=runpy.run_path(str(Path(__file__).with_name('analyze-breast-front.py')))['analyze']
            for name,mesh in [('captured',j),('seamLockedTrial',prediction)]:
                view=front(mesh,(512,384),(-.16,.16,-.12,.12),1e-6)
                report.setdefault('visibility',{})[name]={k:view[k] for k in ('resolution','cropUV','depthTolerance','origin','H','V','F')}
                for side in ('approximateFront','oppositeSideControl'):
                    side_data=view[side]; key=max(side_data['frontReversalPairs'],key=side_data['frontReversalPairs'].get,default=None)
                    report['visibility'][name][side]={'pixels':side_data['pixels'],'pairs':side_data['frontReversalPairs'],
                        'strongestExampleOfMostFrequentPair':{key:side_data['examples'][key]} if key is not None else {}}
    report['captureSHA256']=hashlib.sha256(data).hexdigest(); text=json.dumps(report,indent=2,allow_nan=False)+'\n'
    if args.out: args.out.write_text(text,encoding='utf-8')
    else: print(text,end='')
