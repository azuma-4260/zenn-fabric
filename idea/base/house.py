import json,random,math,collections,glob
random.seed(2)
c=lambda h,t:abs((h-t+180)%360-180)<=45
exec(open('base.py').read().split('def inside')[1].split('A=json')[0].join(['def inside','']))
OS=[b for f in glob.glob('out/osm_*.json') for b in json.load(open(f))['b']]; R={'house','residential','detached','semidetached_house','apartments','terrace','duplex','dormitory'}
for nm,i in (('〜300',2),('〜1000',3)):
    cells=[]; E=0;T=0
    for k in sorted({b[0] for b in OS}):
        D=json.load(open(f'out/{k}.json')); la=D['外'][0][1]; KX=111320*math.cos(math.radians(la)); g=collections.defaultdict(list)
        A=json.load(open('area.json'))[k]; s,n,a,b=map(float,A['boundingbox'])
        for q in OS:
            if q[0]!=k: continue
        G=[q for q in OS if s-.002<q[2][0][1]<n+.002 and a-.002<q[2][0][0]<b+.002]
        for q in G:
            if q[1] in R:
                for x,y in q[2]: X,Y=x*KX,y*110950; g[int(X//12),int(Y//12)].append((X,Y))
        L=[q[2] for q in G if q[1]=='LU_residential']; d=collections.defaultdict(lambda:[0,0]); al=[0,0]
        for o in D['中']:
            if o[i] is None: continue
            X,Y=o[0]*KX,o[1]*110950; u,v=int(X//12),int(Y//12)
            ok=any((X-x)**2+(Y-y)**2<=144 for e in(-1,0,1) for f in(-1,0,1) for x,y in g.get((u+e,v+f),())) or any(inside(o[0],o[1],[l]) for l in L)
            z=(c(o[i],-90),c(o[i],90)); al[0]+=z[0]; al[1]+=z[1]
            if ok: q=d[round(o[0]/.002),round(o[1]/.0018)]; q[0]+=z[0]; q[1]+=z[1]
        S=sum(c(o[i],-90) for o in D['外'] if o[i] is not None); N=sum(c(o[i],90) for o in D['外'] if o[i] is not None); a1,b1=[sum(v[j] for v in d.values()) for j in(0,1)]
        cells+= [(v[0],v[1],S/(S+N)) for v in d.values() if sum(v)]
        print(nm,k,f'住宅 南{a1}/北{b1}={a1/max(1,b1):.2f}  中全体 {al[0]/max(1,al[1]):.2f}  外 {S/N:.2f}')
    def st(C): a=sum(x[0] for x in C); b=sum(x[1] for x in C); e=sum((x[0]+x[1])*x[2] for x in C); return a/b,(a/b)/(e/(a+b-e))
    m=st(cells); B=[st(random.choices(cells,k=len(cells))) for _ in range(2000)]; q=lambda j:'%.2f〜%.2f'%tuple(sorted(x[j] for x in B)[w] for w in(50,1950))
    print('■',nm,'住宅合計',sum(x[0]+x[1] for x in cells),'棟 中の南北比 %.2f (%s) 比の比 %.2f (%s)'%(m[0],q(0),m[1],q(1)),flush=True)
