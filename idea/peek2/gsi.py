"""国土地理院ベクトルタイル(試験公開)で同じ測り方。建物と道路中心線が同じ機関の整備"""
import sys,math,urllib.request,gzip,json,collections
import mapbox_vector_tile as mvt
from concurrent.futures import ThreadPoolExecutor
import yard
Z=16
def tl(la,lo): n=2**Z; return (lo+180)/360*n,(1-math.asinh(math.tan(math.radians(la)))/math.pi)/2*n
def get(a):
    x,y=a
    try: r=urllib.request.urlopen(f'https://cyberjapandata.gsi.go.jp/xyz/experimental_bvmap/{Z}/{x}/{y}.pbf',timeout=20).read()
    except Exception as e: return a,None
    return a,mvt.decode(gzip.decompress(r) if r[:2]==b'\x1f\x8b' else r)
def ll(x,y,px,py,ext): n=2**Z; X=x+px/ext; Y=y+1-py/ext; return {'lon':X/n*360-180,'lat':math.degrees(math.atan(math.sinh(math.pi*(1-2*Y/n))))}
def fetch(la,lo,d):
    x0,y0=tl(la+d,lo-d); x1,y1=tl(la-d,lo+d); E=[]; i=0; seen=set(); lay=collections.Counter()
    with ThreadPoolExecutor(6) as e:
        for (x,y),t in e.map(get,[(x,y) for x in range(int(x0),int(x1)+1) for y in range(int(y0),int(y1)+1)]):
            if not t: continue
            for nm in ('road','building'):
                L=t.get(nm); 
                if not L: continue
                for f in L['features']:
                    g=f['geometry']; ps=[g['coordinates']] if g['type']=='LineString' else g['coordinates'] if g['type']=='MultiLineString' else [g['coordinates'][0]] if g['type']=='Polygon' else [p[0] for p in g['coordinates']] if g['type']=='MultiPolygon' else []
                    if nm=='road' and 'Polygon' in g['type']: continue
                    for p in ps:
                        if nm=='building' and any(a<=0 or b<=0 or a>=L['extent'] or b>=L['extent'] for a,b in p): continue
                        i+=1; lay[nm+g['type']]+=1; E.append({'id':i,'tags':{'highway':'r'} if nm=='road' else {'building':'y'},'geometry':[ll(x,y,a,b,L['extent']) for a,b in p]})
    print(dict(lay),end=' '); return {'elements':E} if E else None
yard.fetch=fetch; yard.json.dump=lambda *a:None
import notch, math as m
_o=fetch
def fetch2(la,lo,d):
    j=_o(la,lo,d); H=[]
    for w in (j or {"elements":[]})["elements"]:
        if "building" in w["tags"]:
            g=w["geometry"]; k=111320*m.cos(m.radians(la)); h=notch.notch([((p["lon"]-g[0]["lon"])*k,(p["lat"]-g[0]["lat"])*110950) for p in g])
            if h is not None: H.append(h)
    if H: notch.show("地理院",H)
    return j
yard.fetch=fetch2
for n in [x for x in yard.T if x.startswith("日本")][int(sys.argv[1])::3]: yard.run(n)
