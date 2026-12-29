"""別の建物データ(Overture)で、東アジアの町を見る"""
import duckdb,sys,re,urllib.request,time
rel=sorted(set(re.findall(r'release/(20[\d.-]+)/',urllib.request.urlopen('https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/').read().decode())))[-1]
nm,x,y=sys.argv[1],float(sys.argv[2]),float(sys.argv[3]); d=.03
c=duckdb.connect(); c.execute("SET enable_progress_bar=false; INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial; SET s3_region='us-west-2'; SET threads=6")
s=open('minami.py').read(); exec(s[s.index('def rect'):s.index('def job')],globals())
import math,json,collections
r=c.execute(f"SELECT ST_AsGeoJSON(geometry),sources[1].dataset FROM read_parquet('s3://overturemaps-us-west-2/release/{rel}/theme=buildings/type=building/*') WHERE bbox.xmin BETWEEN {x-d} AND {x+d} AND bbox.ymin BETWEEN {y-d} AND {y+d} LIMIT 60000").fetchall()
D=collections.defaultdict(list)
for g,src in r:
    g=json.loads(g)
    if g['type']!='Polygon': continue
    b=rect(g['coordinates'][0])
    if b and 40<=b[0]<=300 and max(b[1:3])>=1.25*min(b[1:3]): D[src].append((b[3] if b[1]>=b[2] else b[3]+90)%180)
for k,h in D.items():
    if len(h)>=200: print(rel,nm,k,len(h),'棟 比 %.2f'%(sum(min(a,180-a)<=15 for a in h)/max(1,sum(abs(a-90)<=15 for a in h))))
