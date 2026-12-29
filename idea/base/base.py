import sys,os,json,math,urllib.request
sys.path.insert(0,'../peek2'); H=os.getcwd(); os.chdir('../peek2'); import yard,notch
s=open('gsi.py').read(); exec(s[:s.index('yard.fetch=fetch;')].replace("print(dict(lay),end=' ');","0;")); os.chdir(H)
src=open('../peek2/notch.py').read().replace('40<=A<=300','40<=A<=1000'); big={}; exec(src,big)
def inside(x,y,rs):
    r=False
    for R in rs:
        for (a,b),(c,d) in zip(R,R[1:]):
            if (b>y)!=(d>y) and x<(c-a)*(y-b)/(d-b)+a: r=not r
    return r
A=json.load(open('area.json')); ks=list(A)[int(sys.argv[1])::int(sys.argv[2])]
for k in ks:
    g=A[k]['geojson']; ps=g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']]; rs=[r for p in ps for r in p]
    s,n,w,e=map(float,A[k]['boundingbox']); la,lo=(s+n)/2,(w+e)/2; d=min(.04,max(n-s,e-w)/2+.013); K=111320*math.cos(math.radians(la))
    j=fetch(la,lo,d); O={'中':[],'外':[]}; N={'中':0,'外':0}
    pts=[p for r in rs for p in r][::3]
    for b in j['elements']:
        if 'building' not in b['tags']: continue
        G=b['geometry']; x,y=G[0]['lon'],G[0]['lat']; i=inside(x,y,rs)
        if not i and min(((x-p[0])*K)**2+((y-p[1])*110950)**2 for p in pts)>1500**2: continue
        t='中' if i else '外'; N[t]+=1; P=[((p['lon']-x)*K,(p['lat']-y)*110950) for p in G]
        O[t].append([x,y,notch.notch(P),big['notch'](P)] )
    json.dump(O,open(f'out/{k}.json','w')); c=lambda H,t:sum(abs((h-t+180)%360-180)<=45 for h in H if h is not None)
    print(k,A[k]['type'],' | '.join(f"{t} 全{N[t]}棟 "+' '.join(f"{nm}:南{c([o[i] for o in O[t]],-90)}/北{c([o[i] for o in O[t]],90)}={c([o[i] for o in O[t]],-90)/max(1,c([o[i] for o in O[t]],90)):.2f}" for nm,i in (('〜300㎡',2),('〜1000㎡',3))) for t in '中外'),flush=True)
