import json,pathlib,sys,urllib.request,urllib.parse,math,collections,time
from concurrent.futures import ThreadPoolExecutor
R=f'{pathlib.Path(__file__).resolve().parents[2]}/'
sys.path.insert(0,R+'peek2'); import notch
def c(H,t): return sum(abs((h-t+180)%360-180)<=45 for h in H)
def one(a):
    i,n=a; d=json.load(open(f'{R}cap47/out/{n}.json')); la,lo,r=d['la'],d['lo'],.025
    q=f'[out:json][timeout:50];way[building]({la-r},{lo-r},{la+r},{lo+r});out geom;'
    for u in (['https://overpass-api.de/api/interpreter','https://overpass.kumi.systems/api/interpreter','https://overpass.private.coffee/api/interpreter'][i%3:]+['https://overpass-api.de/api/interpreter']):
        try: j=json.load(urllib.request.urlopen(urllib.request.Request(u,urllib.parse.urlencode({'data':q}).encode(),{'User-Agent':'research-script'}),timeout=55)); break
        except Exception as e: j=None; err=str(e)
    if not j: return n+' 取れず '+err
    k=111320*math.cos(math.radians(la)); H=[]
    for w in j['elements']:
        h=notch.notch([((p['lon']-lo)*k,(p['lat']-la)*110950) for p in w['geometry']])
        if h is not None: H.append(h)
    G=[o[2] for o in d['h']]; f=lambda H:f"{len(H)}棟 南/北 {c(H,-90)/max(1,c(H,90)):.2f} 東/西 {c(H,0)/max(1,c(H,180)):.2f}"
    return f"{n}: OSM 全{len(j['elements'])} 欠け{f(H)} | 地理院 全{d['n']} 欠け{f(G)}"
N=sys.argv[1:]
with ThreadPoolExecutor(3) as p:
    for x in p.map(one,enumerate(N)): print(x,flush=True)
