"""自衛隊の施設の中に、比べられる建物が何棟あるか。向きは数えない(見ない)"""
import json,urllib.request,urllib.parse,gzip,math,sys,collections
from concurrent.futures import ThreadPoolExecutor
import mapbox_vector_tile as mvt
from pmtiles.tile import zxy_to_tileid
sys.path.insert(0,'/Users/miura_azuma/zenn-fabric/idea/peek2'); import notch
q='''[out:json][timeout:45];area["ISO3166-1"="JP"][admin_level=2]->.a;(way[landuse=military][name~"自衛隊|駐屯地|分屯|航空基地|官舎|宿舎"](area.a);relation[landuse=military][name~"自衛隊|駐屯地|分屯|航空基地"](area.a);way[military][name~"自衛隊|駐屯地|分屯"](area.a););out geom;'''
j=None
for u in ('https://overpass-api.de/api/interpreter','https://overpass.private.coffee/api/interpreter'):
    try: j=json.load(urllib.request.urlopen(urllib.request.Request(u,urllib.parse.urlencode({'data':q}).encode(),{'User-Agent':'research-script'}),timeout=45)); break
    except Exception as e: print(u,e)
if not j: sys.exit('輪郭を取れず')
A={}
for e in j['elements']:
    n=e['tags'].get('name','?')
    if any(w in n for w in ('演習','射撃','訓練場','米軍','キャンプ・','Camp')): continue
    gs=[e['geometry']] if e['type']=='way' else [m['geometry'] for m in e.get('members',[]) if m.get('role')=='outer' and 'geometry' in m]
    P=[[(p['lon'],p['lat']) for p in g] for g in gs if len(g)>3 and g[0]==g[-1]]
    if P: A.setdefault(n,[]).extend(P)
print('施設',len(A)); json.dump(A,open('sdf_area.json','w'),ensure_ascii=False)
N=65536; tx=lambda lo:(lo+180)/360*N; ty=lambda la:(1-math.asinh(math.tan(math.radians(la)))/math.pi)/2*N
I={e[0]:e for e in json.load(open('z16.json'))}; o=json.load(open('h.json'))['off']; need=collections.defaultdict(set)
for n,ps in A.items():
    for p in ps:
        X=[tx(a) for a,_ in p]; Y=[ty(b) for _,b in p]
        if (max(X)-min(X))*(max(Y)-min(Y))>120: continue
        for x in range(int(min(X)),int(max(X))+1):
            for y in range(int(min(Y)),int(max(Y))+1): need[x,y].add(n)
print('タイル',len(need))
def inside(x,y,p):
    r=False
    for (a,b),(c,d) in zip(p,p[1:]):
        if (b>y)!=(d>y) and x<(c-a)*(y-b)/(d-b)+a: r=not r
    return r
U='https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/optimal_bvmap-v1.pmtiles'
def g(k):
    e=I.get(zxy_to_tileid(16,*k))
    if not e: return k,None
    try: return k,urllib.request.urlopen(urllib.request.Request(U,headers={'Range':f'bytes={o+e[1]}-{o+e[1]+e[2]-1}'}),timeout=20).read()
    except Exception: return k,None
C=collections.Counter(); C2=collections.Counter(); al=0
# notch の広さの上限だけを変えて数える
src=open('/Users/miura_azuma/zenn-fabric/idea/peek2/notch.py').read(); M={}; exec(src.replace('<=300','<=1000'),M)
with ThreadPoolExecutor(8) as p:
    for (x,y),b in p.map(g,need):
        if not b: continue
        L=mvt.decode(gzip.decompress(b)).get('BldA')
        if not L: continue
        X=L['extent']; la=math.atan(math.sinh(math.pi*(1-2*(y+.5)/N))); m=40075016.7*math.cos(la)/N/X
        for f in L['features']:
            q=f['geometry']; ps=[q['coordinates'][0]] if q['type']=='Polygon' else [r[0] for r in q['coordinates']] if q['type']=='MultiPolygon' else []
            for P in ps:
                if any(a<=0 or c<=0 or a>=X or c>=X for a,c in P): continue
                cx=x+sum(a for a,_ in P)/len(P)/X; cy=y+1-sum(c for _,c in P)/len(P)/X
                n=next((n for n in need[x,y] for r in A[n] if inside(cx,cy,[(tx(a),ty(b)) for a,b in r])),None)
                if not n: continue
                al+=1; Q=[(a*m,c*m) for a,c in P]
                C[n]+=notch.notch(Q) is not None; C2[n]+=M['notch'](Q) is not None
print('中の建物',al,'欠けのある建物 40〜300㎡',sum(C.values()),' 40〜1000㎡',sum(C2.values()),' 30棟以上の施設(〜300)',sum(v>=30 for v in C.values()),'(〜1000)',sum(v>=30 for v in C2.values())); print(C2.most_common(12))
