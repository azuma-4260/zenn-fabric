"""全国の無作為な600枚で、欠けの向きと最寄りの道の向きまで測る時間を出す。境界に触れる輪郭も数える"""
import pathlib,json,random,time,gzip,urllib.request,sys,math,collections
from concurrent.futures import ThreadPoolExecutor
import mapbox_vector_tile as mvt
from pmtiles.tile import tileid_to_zxy
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'peek2')); import notch,yard
U='https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/optimal_bvmap-v1.pmtiles'
z=json.load(open('z16.json')); o=json.load(open('h.json'))['off']; random.seed(2); T=random.sample(z,600)
def g(e):
    try: return e,urllib.request.urlopen(urllib.request.Request(U,headers={'Range':f'bytes={o+e[1]}-{o+e[1]+e[2]-1}'}),timeout=30).read()
    except Exception: return e,None
with ThreadPoolExecutor(6) as p: D=[x for x in p.map(g,T) if x[1]]
t0=time.time(); nb=edge=nn=nr=0
for e,b in D:
    t=mvt.decode(gzip.decompress(b)); _,x,y=tileid_to_zxy(e[0]); la=math.atan(math.sinh(math.pi*(1-2*(y+.5)/65536)))
    G=collections.defaultdict(set)
    L=t.get('RdCL')
    m=40075016.7*math.cos(la)/65536/(L or t.get('BldA') or {'extent':4096})['extent']
    for f in (L or {'features':[]})['features']:
        q=f['geometry']; ls=[q['coordinates']] if q['type']=='LineString' else q['coordinates'] if q['type']=='MultiLineString' else []
        for l in ls:
            for (a,c),(d,h) in zip(l,l[1:]):
                a,c,d,h=a*m,c*m,d*m,h*m; n=math.hypot(d-a,h-c)
                if n<2: continue
                for k in range(int(n//20)+2): u=min(1,k*20/n); G[(int((a+u*(d-a))//40),int((c+u*(h-c))//40))].add((a,c,d,h))
    B=t.get('BldA')
    if not B: continue
    X=B['extent']
    for f in B['features']:
        q=f['geometry']; ps=[q['coordinates'][0]] if q['type']=='Polygon' else [r[0] for r in q['coordinates']] if q['type']=='MultiPolygon' else []
        for P in ps:
            nb+=1
            if any(a<=0 or c<=0 or a>=X or c>=X for a,c in P): edge+=1; continue
            P=[(a*m,c*m) for a,c in P]
            if notch.notch(P) is None: continue
            nn+=1; cx=sum(p[0] for p in P[:-1])/(len(P)-1); cy=sum(p[1] for p in P[:-1])/(len(P)-1); k=(int(cx//40),int(cy//40))
            S={s for u in (-1,0,1) for v in (-1,0,1) for s in G.get((k[0]+u,k[1]+v),())}
            if S: nr+= min(yard.sd(cx,cy,s)[0] for s in S)<=25
dt=time.time()-t0; f=sum(e[2] for e in z)/sum(e[2] for e,_ in D)
print('標本',len(D),'枚 輪郭',nb,'境界に触れる',edge,'欠けあり',nn,'道が25m以内',nr,'秒',round(dt,1))
print('全国推計 延べ輪郭(万)',round(nb*f/1e4),'境界の重複を半分とみた棟数(万)',round((nb-edge/2)*f/1e4),'1コア(h)',round(dt*f/3600,1),'8並列(h)',round(dt*f/3600/8,2))
