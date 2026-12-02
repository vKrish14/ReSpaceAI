from __future__ import annotations
import math, random

def corners(p):
    cx,cy=p['x'],p['y']; w,d=p['width'],p['depth']; a=math.radians(p.get('rotation',0)); pts=[]
    for x,y in [(-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2)]: pts.append((cx+x*math.cos(a)-y*math.sin(a),cy+x*math.sin(a)+y*math.cos(a)))
    return pts
def inside(p,L,W,margin=0): return all(margin<=x<=L-margin and margin<=y<=W-margin for x,y in corners(p))
def overlap(a,b):
    for poly in (corners(a),corners(b)):
        pass
    for axis in axes(a)+axes(b):
        pa=[x*axis[0]+y*axis[1] for x,y in corners(a)]; pb=[x*axis[0]+y*axis[1] for x,y in corners(b)]
        if max(pa)<=min(pb)+1e-8 or max(pb)<=min(pa)+1e-8:return False
    return True
def axes(p):
    c=corners(p); out=[]
    for i in range(2):
        dx=c[i+1][0]-c[i][0]; dy=c[i+1][1]-c[i][1]; n=math.hypot(dx,dy); out.append((-dy/n,dx/n))
    return out
def opening_blocked(p,o,L,W,clearance=0.15):
    # Opening keep-out approximated as an oriented rectangle extending into the room.
    wall=o.get('wall','south'); off=float(o.get('offset',0)); span=float(o.get('width',0)); depth=max(clearance, float(o.get('keepout',0.8)) if o.get('kind')=='door' else clearance)
    if wall in ('north','south'):
        y0=0 if wall=='south' else W-depth; zone={'x':off+span/2,'y':y0+depth/2,'width':span,'depth':depth,'rotation':0}
    else:
        x0=0 if wall=='west' else L-depth; zone={'x':x0+depth/2,'y':off+span/2,'width':depth,'depth':span,'rotation':0}
    return overlap(p,zone)
def validate(placements,L,W,openings=(),clearance=.65,wall_clearance=.05):
    errors=[]
    if L<=0 or W<=0: return ['Room length and width must be positive measured values.']
    for i,o in enumerate(openings):
        span=L if o.get('wall') in ('north','south') else W; off=float(o.get('offset',0)); width=float(o.get('width',0))
        if off<0 or width<=0 or off+width>span+1e-6: errors.append(f"{o.get('kind','Opening').title()} lies outside the measured {span:g} m wall.")
        for prior in openings[:i]:
            if o.get('wall')==prior.get('wall') and off<float(prior['offset'])+float(prior['width']) and float(prior['offset'])<off+width: errors.append(f"Openings overlap on the {o.get('wall')} wall.")
    for i,p in enumerate(placements):
        if not inside(p,L,W,wall_clearance): errors.append(f"{p['name']} extends beyond the room boundary")
        for o in openings:
            if opening_blocked(p,o,L,W): errors.append(f"{p['name']} blocks the {o.get('kind','opening')} on the {o.get('wall','')} wall")
        for q in placements[:i]:
            if overlap(p,q): errors.append(f"{p['name']} overlaps {q['name']}")
            elif clearance>0 and _distance(p,q)<clearance-1e-6: errors.append(f"Insufficient {clearance:.2f} m clearance between {p['name']} and {q['name']}")
    return errors
def _distance(a,b):
    if overlap(a,b): return 0
    pa,pb=corners(a),corners(b); best=1e9
    def point_segment(x,y,u,v):
        dx=v[0]-u[0]; dy=v[1]-u[1]; den=dx*dx+dy*dy
        t=max(0,min(1,((x-u[0])*dx+(y-u[1])*dy)/den)) if den else 0
        return math.hypot(x-u[0]-t*dx,y-u[1]-t*dy)
    for poly,other in ((pa,pb),(pb,pa)):
        for x,y in poly:
            for j in range(4): best=min(best,point_segment(x,y,other[j],other[(j+1)%4]))
    return best

def _functional_grouping(placements):
    """Score measured proximity for common furniture roles, not generic clustering."""
    def category(item): return str(item.get('category','')).casefold()
    pairs=[]
    for i,a in enumerate(placements):
        ca=category(a)
        for b in placements[:i]:
            cb=category(b)
            relation=None
            if ('sofa' in ca or 'sectional' in ca or 'armchair' in ca) and 'coffee table' in cb or ('sofa' in cb or 'sectional' in cb or 'armchair' in cb) and 'coffee table' in ca:
                seat=a if 'coffee table' not in ca else b; table=b if seat is a else a
                target=(float(seat.get('depth',.8))+float(table.get('depth',.5)))*.5+.55
                relation=(seat,table,target)
            elif ('sofa' in ca or 'sectional' in ca) and 'side table' in cb or ('sofa' in cb or 'sectional' in cb) and 'side table' in ca:
                seat=a if 'side table' not in ca else b; table=b if seat is a else a
                target=(float(seat.get('width',1.8))+float(table.get('width',.5)))*.5+.18
                relation=(seat,table,target)
            elif ('sofa' in ca or 'sectional' in ca or 'armchair' in ca) and 'lamp' in cb or ('sofa' in cb or 'sectional' in cb or 'armchair' in cb) and 'lamp' in ca:
                seat=a if 'lamp' not in ca else b; lamp=b if seat is a else a
                target=(float(seat.get('width',1.))+float(lamp.get('width',.4)))*.5+.3
                relation=(seat,lamp,target)
            elif 'desk' in ca and ('office chair' in cb or cb == 'chair') or 'desk' in cb and ('office chair' in ca or ca == 'chair'):
                desk=a if 'desk' in ca else b; chair=b if desk is a else a
                target=(float(desk.get('depth',.7))+float(chair.get('depth',.6)))*.5+.55
                relation=(desk,chair,target)
            elif 'bed' in ca and 'bedside table' in cb or 'bed' in cb and 'bedside table' in ca:
                bed=a if 'bed' in ca else b; table=b if bed is a else a
                target=(float(bed.get('width',1.6))+float(table.get('width',.5)))*.5+.2
                relation=(bed,table,target)
            if relation:
                first,second,target=relation
                actual=math.hypot(float(first['x'])-float(second['x']),float(first['y'])-float(second['y']))
                pairs.append(max(0.,1.-abs(actual-target)/max(target,.25)))
    return sum(pairs)/len(pairs) if pairs else .5

def score(placements,L,W,objective,clearance=.65):
    used=sum(p['width']*p['depth'] for p in placements); centers=[(p['x'],p['y']) for p in placements]
    balance=1/(1+sum(abs(x-L/2)+abs(y-W/2) for x,y in centers)/max(1,len(centers)))
    free=max(0,1-used/(L*W)); gaps=[_distance(a,b) for i,a in enumerate(placements) for b in placements[:i]]
    circulation=min(1.0,(sum(gaps)/len(gaps) if gaps else clearance)/max(clearance,.1))
    grouping=_functional_grouping(placements)
    objective=objective.lower()
    if 'access' in objective or 'walking' in objective or 'clearance' in objective: value=.38*free+.14*balance+.28*circulation+.20*grouping
    elif 'conversation' in objective: value=.30*free+.18*balance+.17*circulation+.35*grouping
    elif 'balance' in objective: value=.36*free+.38*balance+.14*circulation+.12*grouping
    elif 'usable' in objective: value=.62*(1-free)+.18*balance+.08*circulation+.12*grouping
    else: value=.62*free+.18*balance+.12*circulation+.08*grouping
    return round(100*value,1)
def score_explanation(placements,L,W,objective,score_value):
    area=sum(p['width']*p['depth'] for p in placements); share=100*area/(L*W)
    grouping=' functional furniture relationships' if _functional_grouping(placements)!=.5 else ''
    return f"{score_value:.1f}/100 · {objective}. Furniture footprints occupy {share:.0f}% of measured floor area; the score combines the selected objective, spatial balance, measured pairwise spacing and{grouping or ' layout geometry'}. This is a comparative planning heuristic, not a building-code or ergonomic rating."

def conversation_layout(furniture,L,W,openings=(),clearance=.45):
    """Build a category-aware seating group, then accept it only after full geometry validation."""
    items=[]
    for item in furniture:
        for index in range(int(item.get('quantity',1))):
            items.append({**item,'name':item['name']+(f" {index+1}" if int(item.get('quantity',1))>1 else ''),
                          'width':float(item['width']),'depth':float(item['depth'])})
    if not items:return None
    assigned={}
    def assign(item,x,y,rotation=0):
        assigned[id(item)]={'id':item['id'],'name':item['name'],'x':round(float(x),3),'y':round(float(y),3),
                            'width':item['width'],'depth':item['depth'],'height':float(item.get('height',.8)),
                            'rotation':rotation,'category':item.get('category','Other'),
                            'image_path':item.get('image_path'),'cutout_path':item.get('cutout_path'),
                            'colour':item.get('colour'),'material':item.get('material')}
    sofas=[item for item in items if any(word in str(item.get('category','')).casefold() for word in ('sofa','sectional'))]
    tables=[item for item in items if 'coffee' in str(item.get('category','')).casefold()]
    chairs=[item for item in items if any(word in str(item.get('category','')).casefold() for word in ('armchair','dining chair'))]
    sides=[item for item in items if 'side table' in str(item.get('category','')).casefold()]
    lamps=[item for item in items if 'lamp' in str(item.get('category','')).casefold()]
    if sofas:
        sofa=max(sofas,key=lambda item:item['width']*item['depth'])
        sx,sy=L*.5,W*.77
        assign(sofa,sx,sy)
        for item in sofas:
            if item is not sofa: assign(item,L*.5,W*.28)
        for index,item in enumerate(tables): assign(item,L*.5,W*.50+index*(item['depth']+.15))
        for index,item in enumerate(chairs):
            x=L*.22 if index%2==0 else L*.78
            assign(item,x,W*.49)
        for index,item in enumerate(sides):
            x=sx+sofa['width']/2+item['width']/2+clearance+.05
            if x+item['width']/2>L-.05:x=sx-sofa['width']/2-item['width']/2-clearance-.05
            assign(item,x,sy)
        for index,item in enumerate(lamps): assign(item,L*.84 if index%2==0 else L*.16,W*.23)
        assigned_ids={id(item) for item in sofas+tables+chairs+sides+lamps}
        loose=[item for item in items if id(item) not in assigned_ids]
        for index,item in enumerate(loose):
            assign(item,L*(.78 if index%2==0 else .22),W*.23+index*.55)
    else:
        return None
    placements=[assigned[id(item)] for item in items]
    return placements if not validate(placements,L,W,openings,clearance) else None

def generate(furniture,L,W,openings=(),clearance=.65,seed=41,count=4,attempts=1400,objective='Maximize open space'):
    rng=random.Random(seed); valid=[]; seen=set(); target=max(count,min(count*8,64))
    items=[]
    for f in furniture:
        q=int(f.get('quantity',1))
        for k in range(q): items.append({**f,'name':f['name']+(f" {k+1}" if q>1 else ''),'width':float(f['width']),'depth':float(f['depth'])})
    if len(items)>20: return []
    for trial in range(attempts):
        ps=[]
        for item in sorted(items,key=lambda i:-i['width']*i['depth']):
            rotations=[0,90] if abs(item['width']-item['depth'])>0.08 else [0]
            rng.shuffle(rotations); candidate=None
            for rot in rotations:
                w,d=(item['width'],item['depth']) if rot==0 else (item['depth'],item['width'])
                for _ in range(80):
                    p={'id':item['id'],'name':item['name'],'x':round(rng.uniform(w/2+.05,L-w/2-.05),3) if L>w+.1 else L/2,'y':round(rng.uniform(d/2+.05,W-d/2-.05),3) if W>d+.1 else W/2,'width':item['width'],'depth':item['depth'],'height':float(item.get('height',.8)),'rotation':rot,'category':item.get('category','Other'),'image_path':item.get('image_path'),'cutout_path':item.get('cutout_path'),'colour':item.get('colour'),'material':item.get('material')}
                    if inside(p,L,W,.04) and not any(overlap(p,q) or _distance(p,q)<clearance for q in ps) and not any(opening_blocked(p,o,L,W) for o in openings): candidate=p; break
                if candidate:break
            if not candidate:break
            ps.append(candidate)
        if len(ps)==len(items):
            sig=tuple((p['id'],round(p['x']*2),round(p['y']*2),p['rotation']) for p in ps)
            if sig not in seen:
                seen.add(sig); valid.append(ps)
                if len(valid)>=target: break
    return sorted(valid,key=lambda ps:score(ps,L,W,objective,clearance),reverse=True)[:count]
