import pathlib,json,random,time,gzip,urllib.request,collections,sys
from concurrent.futures import ThreadPoolExecutor
import mapbox_vector_tile as mvt
from pmtiles.tile import tileid_to_zxy
import math
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'peek2')); import notch
U='https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/optimal_bvmap-v1.pmtiles'
z=json.load(open('z16.json')); o=json.load(open('h.json'))['off']; tot=sum(e[2] for e in z); random.seed(1)
T=random.sample(z,600)
def g(e):
    try: return e,urllib.request.urlopen(urllib.request.Request(U,headers={'Range':f'bytes={o+e[1]}-{o+e[1]+e[2]-1}'}),timeout=60).read()
    except Exception as x: return e,None
with ThreadPoolExecutor(4) as p: D=[x for x in p.map(g,T) if x[1]]
print('取れた',len(D)); lay=collections.Counter(); nb=nn=0; t0=time.time(); td=0
for e,b in D:
    a=time.time(); t=mvt.decode(gzip.decompress(b)); td+=time.time()-a
    for k,L in t.items(): lay[k]+=len(L['features'])
    _,x,y=tileid_to_zxy(e[0]); ext=4096; la=math.atan(math.sinh(math.pi*(1-2*(y+.5)/65536))); m=40075016.7*math.cos(la)/65536/ext
    for k in t:
        if 'Bld' in k or k=='building':
            ex=t[k]['extent']; mm=m*ext/ex
            for f in t[k]['features']:
                G=f['geometry']; ps=[G['coordinates'][0]] if G['type']=='Polygon' else [q[0] for q in G['coordinates']] if G['type']=='MultiPolygon' else []
                for P in ps:
                    nb+=1; nn+= notch.notch([(a*mm,b*mm) for a,b in P]) is not None
dt=time.time()-t0; sb=sum(e[2] for e,_ in D)
print('層',lay.most_common(12)); print('標本',len(D),'枚',sb/1e6,'MB 建物',nb,'欠け',nn,'秒',round(dt,1),'うち復号',round(td,1))
f=len(z)/len(D); fb=tot/sb
print('全国の推計(枚数比/容量比) 建物(万)',round(nb*f/1e4),round(nb*fb/1e4),' 1コアの時間(h)',round(dt*f/3600,1),round(dt*fb/3600,1),' 8並列(h)',round(dt*fb/3600/8,1))
