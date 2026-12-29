import csv,io,gzip,json,math,urllib.request,collections,random
from concurrent.futures import ThreadPoolExecutor
from notch import *
rows=list(csv.DictReader(io.TextIOWrapper(urllib.request.urlopen('https://minedbuildings.z5.web.core.windows.net/global-buildings/dataset-links.csv'))))
by=collections.defaultdict(list)
for r in rows:
    if r['Size'].strip().endswith('MB') and float(r['Size'].strip()[:-2])<40: by[r['Location']].append(r)
W=['Japan','Germany','France','UnitedKingdom','Italy','Spain','Turkey','India','Thailand','Vietnam','UnitedStates','Canada','Mexico','Brazil','Argentina','SouthAfrica','Australia']
random.seed(5); J=[(n,r) for n in W for r in random.sample(by[n],min(14 if n!='Japan' else 30,len(by[n])))]
def job(a):
    H=[]
    try:
        with gzip.open(urllib.request.urlopen(a[1]['Url'],timeout=40),'rt') as f:
            for i,l in enumerate(f):
                if i>=9000: break
                p=json.loads(l)['geometry']['coordinates'][0]; k=111320*math.cos(math.radians(p[0][1])); h=notch([((x-p[0][0])*k,(y-p[0][1])*110950) for x,y in p])
                if h is not None: H.append(h)
    except Exception: pass
    return a[0],H
D=collections.defaultdict(list)
with ThreadPoolExecutor(10) as e:
    for n,h in e.map(job,J): D[n]+=h
for n,h in D.items():
    if len(h)>200: show(n,h)
