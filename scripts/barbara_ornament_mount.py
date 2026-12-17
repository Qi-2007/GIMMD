"""Rigid upper mount for the original Barbara Body ornament, on same-pose baked captures.
No access to a running process. Calibrate on one pose; apply the SAME attachment map to another.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import runpy
import struct

HERE=Path(__file__).resolve().parent
geom=runpy.run_path(str(HERE/'analyze-breast-crossings.py'))
view=runpy.run_path(str(HERE/'analyze-breast-front.py'))
MODEL='Avatar_Girl_Catalyst_Barbara'
INDEX_SHA='1dd56c3184aa0d949ce976be0964a4efffbc985d3f2312233e7c209ed90875b7'
TARGET=range(8478,8929)  # 28 complete index islands on this topology only
REFERENCE={3096,4792,8929}
MAX_SWING=25  # degrees around the upper edge, not a per-vertex displacement limit


def add(a,b): return tuple(x+y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def mul(a,s): return tuple(x*s for x in a)
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def unit(a):
    size=math.hypot(*a)
    if not math.isfinite(size) or size<1e-8:raise ValueError('degenerate attachment frame')
    return mul(a,1/size)
def mean(v):return tuple(sum(p[k] for p in v)/len(v) for k in range(3))
def point(v,f,w): return tuple(sum(v[i][k]*s for i,s in zip(f,w)) for k in range(3))


def check_capture(j):
    if (j.get('model'),j.get('renderer'),j.get('vertexCount'),j.get('baselineScale'),j.get('projection'))!=(MODEL,'Body',12498,1,0):
        raise ValueError('requires the original Barbara Body, baseline scale 1 and zero projection')
    if not 1<=j['stretchedScale']<=1.600001:raise ValueError('this correction is calibrated for enlargement only')
    indices=j['indices']
    if len(indices)!=48951 or any(type(i) is not int or not 0<=i<12498 for i in indices):raise ValueError('invalid Body triangles')
    if hashlib.sha256(struct.pack('<48951I',*indices)).hexdigest()!=INDEX_SHA:raise ValueError('Barbara Body topology mismatch')
    for name,n in [('baselineVertices',12498),('stretchedVertices',12498),('breastCentersLR',2)]:
        if len(j[name])!=n or any(len(p)!=3 or not all(map(math.isfinite,p)) for p in j[name]): raise ValueError('invalid '+name)


def frame(v,centers,top,bottom):
    # Chest lateral and ornament up are pose-local; only the calibration uses world up.
    h=unit(sub(centers[0],centers[1])); axis=sub(mean([v[i] for i in top]),mean([v[i] for i in bottom])); u=unit(sub(axis,mul(h,dot(h,axis))))
    return h,u,unit(geom['cross'](u,h))


def local(p,pivot,axes): return tuple(dot(sub(p,pivot),axis) for axis in axes)


class DepthSurface:
    """Frontmost point on reference triangles on a parallel ray; retain triangle and barycentric coordinates."""
    def __init__(self,vertices,faces,pivot,axes):
        self.bins={}; self.tris={};cell=self.cell=.025
        for fid,f in faces:
            a,b,c=(local(vertices[i],pivot,axes) for i in f); ab=sub(b,a); ac=sub(c,a); det=ab[0]*ac[1]-ab[1]*ac[0]
            if abs(det)<1e-10:continue
            self.tris[fid]=(f,a,ab,ac,det)
            for x in range(math.floor(min(a[0],b[0],c[0])/cell),math.floor(max(a[0],b[0],c[0])/cell)+1):
                for y in range(math.floor(min(a[1],b[1],c[1])/cell),math.floor(max(a[1],b[1],c[1])/cell)+1): self.bins.setdefault((x,y),[]).append(fid)
    def hit(self,x,y):
        best=None
        for fid in self.bins.get((math.floor(x/self.cell),math.floor(y/self.cell)),()):
            f,a,b,c,det=self.tris[fid]; dx=x-a[0]; dy=y-a[1]
            s=(dx*c[1]-dy*c[0])/det; t=(dy*b[0]-dx*b[1])/det
            if min(s,t,1-s-t)<-1e-7:continue
            depth=a[2]+s*b[2]+t*c[2]
            if best is None or depth>best[0]:best=(depth,f,(1-s-t,s,t))
        return best


def calibrate(j):
    check_capture(j);v=j['baselineVertices'];idx=j['indices'];faces=list(zip(idx[::3],idx[1::3],idx[2::3]));labels=geom['islands'](faces,len(v))
    refs=[(i,f) for i,f in enumerate(faces) if labels[f[0]] in REFERENCE]
    # Equalize split vertices when selecting landmarks; duplicated UV charts must not bias the pivot.
    unique=list({tuple(v[i]):i for i in TARGET}.values());order=sorted(unique,key=lambda i:v[i][1]);top=order[-max(3,len(order)//8):];bottom=order[:max(3,len(order)//8)]
    axes=frame(v,j['breastCentersLR'],top,bottom);pivot=mean([v[i] for i in top]);surf=DepthSurface(v,refs,pivot,axes)
    samples=[]
    for i in unique:
        x,y,d=local(v[i],pivot,axes);hit=surf.hit(x,y)
        if hit and -.0002<=d-hit[0]<=.04:samples.append((i,hit[1],hit[2],y))
    if len(samples)<8:raise ValueError('insufficient chest contacts below the ornament')
    highest=max(s[3] for s in samples); upper=[i for i,_,_,y in samples if y>=highest-.015]
    if len(upper)<3:raise ValueError('no reliable upper edge attachments')
    return {'model':MODEL,'indicesSHA256':INDEX_SHA,'top':top,'bottom':bottom,'upper':upper,'supports':[(i,f,w) for i,f,w,_ in samples],
            'referenceFaces':[i for i,_ in refs]}


def transform(p,pivot,axes,shift,angle):
    # H right, U up, F front: a positive hinge angle carries the lower end forward.
    x,y,z=local(p,pivot,axes);cs,sn=math.cos(angle),math.sin(angle)
    rotated=add(mul(axes[0],x),add(mul(axes[1],y*cs+z*sn),mul(axes[2],z*cs-y*sn)))
    return add(add(pivot,shift),rotated)


def apply(j,recipe):
    check_capture(j)
    if recipe['model']!=MODEL or recipe['indicesSHA256']!=INDEX_SHA:raise ValueError('incompatible mount recipe')
    a,b=j['baselineVertices'],j['stretchedVertices']; centers=j['breastCentersLR'];idx=j['indices']
    ref=[(i,idx[i*3:i*3+3]) for i in recipe['referenceFaces']];pivot=mean([a[i] for i in recipe['top']]);axes=frame(a,centers,recipe['top'],recipe['bottom'])
    s0,s1=DepthSurface(a,ref,pivot,axes),DepthSurface(b,ref,pivot,axes);upper=set(recipe['upper']);upper_motion=[];contacts=[]
    for i,f,w in recipe['supports']:
        motion=sub(point(b,f,w),point(a,f,w));x,y,z=local(a[i],pivot,axes);before=s0.hit(x,y)
        if before is None or not -.001<=z-before[0]<=.05:continue  # temporarily hidden support is not a front-layer constraint
        contacts.append((x,y,z,max(0.,z-before[0])))
        if i in upper:
            # Track material points, not the depth difference of potentially different triangles on a ray.
            upper_motion.append(dot(motion,axes[2]))
    if not upper_motion or not contacts:raise ValueError('upper mount unavailable in this pose')
    # The mount must lie within the observed upper-edge support travel. Allow no extra clearance by translation.
    upper_motion.sort();shift_d=max(0.,upper_motion[round(.9*(len(upper_motion)-1))]);shift=mul(axes[2],shift_d)
    # Choose the smallest swing clearing the original front-layer gap; if infeasible, minimize residual.
    # A change that hides a sample outside the projected silhouette is not evidence of penetration.
    best=None
    for degree in range(MAX_SWING+1):
        angle=math.radians(degree);cs,sn=math.cos(angle),math.sin(angle);errors=[];excess=[]
        for x,y,z,gap in contacts:
            hit=s1.hit(x,y*cs+z*sn);new_z=z*cs-y*sn+shift_d
            change=new_z-hit[0]-gap if hit else 0.
            errors.append(max(0.,-change-.0005));excess.append(max(0.,change-.002))
        # Preserve the rest gap as well as resisting intrusion; large free-end pitch is not free clearance.
        rms=math.sqrt(sum(e*e for e in errors)/len(errors));extra=math.sqrt(sum(e*e for e in excess)/len(excess))
        cost=math.hypot(rms,.5*extra)+degree*.00002
        if best is None or cost<best[0]:best=(cost,degree,rms,extra)
    _,degree,rms,extra=best;out=list(b)
    if shift_d or degree:
        for i in TARGET:out[i]=transform(a[i],pivot,axes,shift,math.radians(degree))
    else:
        for i in TARGET:out[i]=a[i]
    return out,{'upperSupportCount':len(upper_motion),'maxUpperSupportTravelMm':1000*max(upper_motion),'translationMm':1000*shift_d,
                'swingDegrees':degree,'contactCount':len(contacts),'clearanceResidualRmsMm':1000*rms,'excessGapRmsMm':1000*extra}


def residual(j,corrected):
    if j.get('authoringSource')!='unity-editor-owned-body-v1' or j['stretchedScale']!=1.6:
        raise ValueError('a bind-space corrective requires the matching Unity Editor export, not a baked game capture')
    def xyz(p):return dict(zip('xyz',p))
    return {'schemaVersion':1,'source':j['authoringSource'],'shapeName':'GIMMD_Barbara_OrnamentMount_160','indicesSHA256':INDEX_SHA,
            'vertexCount':j['vertexCount'],'start':TARGET.start,'baseline':[xyz(j['baselineVertices'][i]) for i in TARGET],
            'stretched':[xyz(j['stretchedVertices'][i]) for i in TARGET],'delta':[xyz(sub(corrected[i],j['stretchedVertices'][i])) for i in TARGET]}


def evaluate(j,vertices):
    trial={**j,'seconds':j.get('seconds',0),'stretchedVertices':vertices,'measuredSubtreeInfluenceLR':None}
    geo=geom['analyze'](trial,());z=view['analyze'](trial,(512,384),(-.16,.16,-.12,.12),1e-6);hits=geo['sweep'][-1]
    pairs=z['approximateFront']['frontReversalPairs'];idx=j['indices'];a=j['baselineVertices'];edges=set()
    for i in range(0,len(idx),3):
        p,q,r=idx[i:i+3]
        if p in TARGET:edges.update(tuple(sorted(e)) for e in [(p,q),(q,r),(r,p)])
    return {'crossings':hits['crossingPairs'],'newCrossings':hits['addedVsBase'],'newIslandPairs':hits['islandPairsAbsentAtBase'],
            'seamGaps':geo['seamGaps'],'frontPixels':z['approximateFront']['pixels'],'oppositeReversals':z['oppositeSideControl']['pixels']['strict_reversal'],
            'frontReversalsInvolvingOrnament':sum(n for k,n in pairs.items() if any(int(id_) in TARGET for id_ in k.split('->'))),
            'maxOrnamentEdgeLengthChangeMm':1000*max(abs(math.dist(vertices[p],vertices[q])-math.dist(a[p],a[q])) for p,q in edges),
            'maxChangeOutsideOrnamentMm':1000*max(math.dist(j['stretchedVertices'][i],vertices[i]) for i in range(len(vertices)) if i not in TARGET)}


def write_comparison_png(path,j,corrected):
    from PIL import Image,ImageDraw
    W,H=320,270; origin,lateral,front=view['basis'](j['breastCentersLR']);full=view['islands'](j['vertexCount'],j['indices'])
    faces=[f for f in full if f[0] in TARGET or f[0] in REFERENCE];image=Image.new('RGB',(3*W,2*(H+30)+22),(22,26,34));draw=ImageDraw.Draw(image)
    for row,(name,axes,crop) in enumerate([('Front',(origin,lateral,front),(-.145,.145,-.14,.1)),('Side',(origin,front,lateral),(-.115,.165,-.14,.1))]):
        for col,(label,v) in enumerate([('Baseline 1.0',j['baselineVertices']),('Original 1.6',j['stretchedVertices']),('Upper mount 1.6',corrected)]):
            panel=Image.new('RGB',(W,H),(25,30,40));pixels=panel.load()
            for band,tris in enumerate(view['prepare'](v,faces,axes,crop,W,H)):
                row0=band*view['TILE']; cells=view['raster'](tris,row0,W,H)
                for k,cell in enumerate(cells):
                    if cell:
                        nearest=max(cell,key=lambda island:cell[island][0]);pixels[k%W,row0+k//W]=(245,151,62) if nearest in TARGET else (99,147,174)
            y=row*(H+30);draw.text((col*W+8,y+5),name+' / '+label,fill='white');image.paste(panel,(col*W,y+23))
    draw.text((8,2*(H+30)),'Orange: ornament assembly. Blue: reference surfaces. Orthographic diagnostic, not game materials.',fill='white');image.save(path)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);p.add_argument('--calibrate-from',type=Path)
    p.add_argument('--recipe',type=Path,default=HERE.parent/'data'/'barbara-ornament-mount.json');p.add_argument('--save-recipe',type=Path)
    p.add_argument('--report',type=Path);p.add_argument('--glb',type=Path);p.add_argument('--png',type=Path);p.add_argument('--author-residual',type=Path)
    args=p.parse_args();inputs={args.capture.resolve(),(args.calibrate_from or args.recipe).resolve()}; outputs=[x.resolve() for x in (args.save_recipe,args.glb,args.png,args.report,args.author_residual) if x]
    if not outputs or len(set(outputs))!=len(outputs) or inputs.intersection(outputs):p.error('choose distinct output paths without overwriting inputs')
    if args.save_recipe and not args.calibrate_from:p.error('--save-recipe requires --calibrate-from')
    data=args.capture.read_bytes();j=json.loads(data)
    if args.calibrate_from:
        raw=args.calibrate_from.read_bytes();recipe=calibrate(json.loads(raw));recipe['calibrationSHA256']=hashlib.sha256(raw).hexdigest()
    else:recipe=json.loads(args.recipe.read_bytes())
    vertices,metrics=apply(j,recipe)
    def dump(path,value):path.write_text(json.dumps(value,separators=(',',':'),allow_nan=False)+'\n',encoding='utf-8')
    if args.author_residual:dump(args.author_residual,residual(j,vertices))
    if args.save_recipe:dump(args.save_recipe,recipe)
    if args.glb:
        from ornament_preview import write_glb
        write_glb(args.glb,j['baselineVertices'],j['stretchedVertices'],vertices,j['indices'],j['breastCentersLR'],TARGET)
    if args.png:write_comparison_png(args.png,j,vertices)
    if args.report:
        report={'model':MODEL,'seconds':j.get('seconds'),'baselineScale':j['baselineScale'],'stretchedScale':j['stretchedScale'],'projection':0,
                'captureSHA256':hashlib.sha256(data).hexdigest(),'recipeCalibrationSHA256':recipe['calibrationSHA256'],'ornamentVertexCount':len(TARGET),
                'mount':metrics,'original':evaluate(j,j['stretchedVertices']),'corrected':evaluate(j,vertices)}
        args.report.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(f"{MODEL}: {len(TARGET)} ornament vertices; forward {metrics['translationMm']:.2f} mm, swing {metrics['swingDegrees']} deg")


if __name__=='__main__':main()
