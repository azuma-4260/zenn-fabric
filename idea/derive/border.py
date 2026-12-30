"""エ. 国境の両側で、OpenStreetMap の建物が比べられるだけあるか"""
import json,sys,urllib.request,urllib.parse,math
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'peek2'); import notch
c=lambda H,t:sum(abs((h-t+180)%360-180)<=45 for h in H)
B=[('仏 ストラスブール',48.5734,7.7521),('独 ケール',48.5733,7.8150),('伊 ゴリツィア',45.9414,13.6220),('スロベニア ノヴァ・ゴリツァ',45.9560,13.6480),('蘭 エンスヘデ',52.2215,6.8937),('独 グローナウ',52.2120,7.0230)]
E=['https://overpass-api.de/api/interpreter','https://overpass.private.coffee/api/interpreter']
def one(a):
    i,(n,la,lo)=a; q=f'[out:json][timeout:40];way[building]({la-.025},{lo-.025},{la+.025},{lo+.025});out geom;'; j=None
    for u in (E[i%2],E[1-i%2]):
        try: j=json.load(urllib.request.urlopen(urllib.request.Request(u,urllib.parse.urlencode({'data':q}).encode(),{'User-Agent':'research-script'}),timeout=45)); break
        except Exception as e: err=str(e)
    if not j: return n+' 取れず '+err
    k=111320*math.cos(math.radians(la)); H=[h for w in j['elements'] if (h:=notch.notch([((p['lon']-lo)*k,(p['lat']-la)*110950) for p in w['geometry']])) is not None]
    N=len(j['elements']); return f'{n}: 全{N} 欠け{len(H)} ({len(H)/max(1,N):.0%}) 南北に欠けた棟{c(H,-90)+c(H,90)} 南北比{c(H,-90)/max(1,c(H,90)):.2f} 東西比{c(H,0)/max(1,c(H,180)):.2f}'
with ThreadPoolExecutor(2) as p:
    for x in p.map(one,enumerate(B)): print(x,flush=True)
