"""太陽の力と道の力。日本は国土地理院、海外は OpenStreetMap"""
import json,glob,math,os,sys,collections,statistics as st
sys.path.insert(0,'peek2'); import notch,yard
c=lambda H,t:sum(abs((h-t+180)%360-180)<=45 for h in H)
def out(n,O):
    g={t:[h for h,a in O if a is not None and abs((a-t+180)%360-180)<=45] for t in (90,-90)}
    k={t:c(H,-90)+c(H,90) for t,H in g.items()}; N,S=[(c(g[t],-90)+.5)/(c(g[t],90)+.5) for t in (90,-90)]
    e=math.sqrt(sum(1/(c(g[t],s)+.5) for t in (90,-90) for s in (90,-90)))/2; sun=math.sqrt(N*S)
    return n,sun,math.sqrt(S/N),N,S,k[90],k[-90],sun*math.exp(-1.96*e),sun*math.exp(1.96*e)
J=[out(os.path.basename(f)[:-5],[(o[2],o[3]) for o in json.load(open(f))['h']]) for f in glob.glob('cap47/out/*.json')]
print('日本47市 太陽の力 中央値%.2f (%.2f〜%.2f) 道の力 中央値%.2f (%.2f〜%.2f)'%(st.median(r[1] for r in J),min(r[1] for r in J),max(r[1] for r in J),st.median(r[2] for r in J),min(r[2] for r in J),max(r[2] for r in J)))
print('太陽の力が1を超える市',sum(r[1]>1 for r in J),' 太陽>道の市',sum(r[1]>r[2] for r in J))
for r in sorted(J,key=lambda r:-r[1])[:4]+sorted(J,key=lambda r:r[1])[:4]: print('  %s 太陽%.2f 道%.2f'%r[:3])
def osm(f):
    E=json.load(open(f))['elements']; P0=E[0]['geometry'][0]; la,lo=P0['lat'],P0['lon']; K=111320*math.cos(math.radians(la)); X=lambda p:((p['lon']-lo)*K,(p['lat']-la)*110950); G=collections.defaultdict(set); B=[]
    for w in E:
        if 'geometry' not in w: continue
        P=[X(p) for p in w['geometry'] if p]
        if 'highway' in w.get('tags',{}):
            for (a,b),(x,y) in zip(P,P[1:]):
                L=math.hypot(x-a,y-b)
                if L<2: continue
                for k in range(int(L//20)+2): u=min(1,k*20/L); G[int((a+u*(x-a))//40),int((b+u*(y-b))//40)].add((a,b,x,y))
        elif 'building' in w.get('tags',{}): B.append(P)
    O=[]
    for P in B:
        h=notch.notch(P) if len(P)>5 else None
        if h is None: continue
        cx=sum(p[0] for p in P[:-1])/(len(P)-1); cy=sum(p[1] for p in P[:-1])/(len(P)-1); i,j=int(cx//40),int(cy//40); q={s for u in (-1,0,1) for v in (-1,0,1) for s in G.get((i+u,j+v),())}; a=None
        if q:
            z=min(q,key=lambda z:yard.sd(cx,cy,z)[0]); d,t=yard.sd(cx,cy,z); t=max(0,min(1,t))
            if d<=25: a=math.degrees(math.atan2(z[1]+t*(z[3]-z[1])-cy,z[0]+t*(z[2]-z[0])-cx))
        O.append((h,a))
    return O
print('海外(OpenStreetMap)  町 太陽の力(95%区間) 道の力 道が北/南の家の棟数')
for f in sorted(glob.glob('peek2/out/*.json')):
    if f.endswith('fig.json'): continue
    try: r=out(os.path.basename(f)[:-5],osm(f)); print('  %s 太陽%.2f (%.2f〜%.2f) 道%.2f  %d/%d'%(r[0],r[1],r[7],r[8],r[2],r[5],r[6]))
    except Exception as e: print(f,'失敗',repr(e)[:80])
