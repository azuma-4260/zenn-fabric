"""下見: 小さい建物の長い辺が、東西に伸びる(=広い面が南北を向く)割合。Microsoft の建物輪郭"""
import csv,io,gzip,json,math,urllib.request,collections,random
from concurrent.futures import ThreadPoolExecutor
U='https://minedbuildings.z5.web.core.windows.net/global-buildings/dataset-links.csv'
rows=list(csv.DictReader(io.TextIOWrapper(urllib.request.urlopen(U,timeout=60))))
print('一覧',len(rows),rows[0].keys())
def sz(s):
    s=s.strip(); u={'KB':1e3,'MB':1e6,'GB':1e9,'B':1}
    for k in ('KB','MB','GB','B'):
        if s.endswith(k): return float(s[:-len(k)])*u[k]
    return float(s)
W=['Japan','SouthKorea','China','Taiwan','India','Thailand','Indonesia','Germany','France','UnitedKingdom','Italy','Spain','Sweden','Turkey','Egypt','Nigeria','SouthAfrica','Brazil','Argentina','Mexico','UnitedStates','Canada','Australia','NewZealand']
by=collections.defaultdict(list)
for r in rows: by[r['Location']].append(r)
print('合計サイズ GB',round(sum(sz(r['Size']) for r in rows)/1e9,1)); print([k for k in W if k not in by])
def rect(p):
    la=math.radians(p[0][1]); P=[((x-p[0][0])*111320*math.cos(la),(y-p[0][1])*110574) for x,y in p]; best=None
    for (a,b),(c,d) in zip(P,P[1:]):
        L=math.hypot(c-a,d-b)
        if L<1: continue
        u=((c-a)/L,(d-b)/L); s=[x*u[0]+y*u[1] for x,y in P]; t=[-x*u[1]+y*u[0] for x,y in P]; w,h=max(s)-min(s),max(t)-min(t)
        if best is None or w*h<best[0]: best=(w*h,w,h,math.degrees(math.atan2(u[1],u[0])))
    return best
def job(a):
    n,r=a; H=[]
    try:
        with gzip.open(urllib.request.urlopen(r['Url'],timeout=40),'rt') as f:
            for i,l in enumerate(f):
                if i>=9000: break
                b=rect(json.loads(l)['geometry']['coordinates'][0])
                if b and 40<=b[0]<=300 and max(b[1:3])>=1.25*min(b[1:3]): H.append((b[3] if b[1]>=b[2] else b[3]+90)%180)
    except Exception as e: return n,[]
    return n,H
random.seed(1); J=[(n,r) for n in W if n in by for r in random.sample([x for x in by[n] if 3e5<sz(x['Size'])<4e7] or by[n][:1],min(12,len([x for x in by[n] if 3e5<sz(x['Size'])<4e7]) or 1))]
D=collections.defaultdict(list)
with ThreadPoolExecutor(12) as e:
    for n,h in e.map(job,J): D[n]+=h
for n,h in sorted(D.items(),key=lambda x:-sum(min(a,180-a)<=15 for a in x[1])/max(1,len(x[1]))):
    if h: ew=sum(min(a,180-a)<=15 for a in h)/len(h); ns=sum(abs(a-90)<=15 for a in h)/len(h); print(f'{n:14s} {len(h):6d}棟 東西長{100*ew:.0f}% 南北長{100*ns:.0f}% 比{ew/max(ns,.001):.2f}')
