"""Overture の Parquet の目次だけを読み、列ごとの大きさと、全世界の実行で飛ばせる行グループの数を見積もる
uv run --with pyarrow python idea/plan/check/overture_columns.py buildings/type=building 60
uv run --with pyarrow python idea/plan/check/overture_columns.py transportation/type=segment 30
"""
import io,random,re,sys,collections,urllib.request
import pyarrow.parquet as pq
from concurrent.futures import ThreadPoolExecutor
B='https://overturemapswestus2.blob.core.windows.net/release'
def rng(n,a,b): return urllib.request.urlopen(urllib.request.Request(B+'/'+n,headers={'Range':f'bytes={a}-{b}'}),timeout=60).read()
f,k=sys.argv[1],int(sys.argv[2]); t=urllib.request.urlopen(f'{B}?restype=container&comp=list&maxresults=5000&prefix=2026-12-16.0/theme={f}/',timeout=60).read().decode()
F=[(n,int(s)) for n,s in re.findall(r'<Name>([^<]+\.parquet)</Name>.*?<Content-Length>(\d+)</Content-Length>',t,re.S)]
random.seed(1); T=random.sample(F,k)
ROADS={"residential","unclassified","living_street","tertiary","secondary","primary"}
def one(a):
    n,s=a; z=rng(n,s-8,s-1); L=int.from_bytes(z[:4],'little'); m=pq.read_metadata(io.BytesIO(b'PAR1'+rng(n,s-8-L,s-1)))
    c=collections.Counter(); g=skip=0
    for i in range(m.num_row_groups):
        r=m.row_group(i); g+=1; st={}
        for j in range(r.num_columns):
            q=r.column(j); c[q.path_in_schema]+=q.total_compressed_size; st[q.path_in_schema]=q.statistics
        def no(col,vals):
            x=st.get(col); return bool(x and x.has_min_max and not any(x.min<=v<=x.max for v in vals))
        skip+= no('subtype',{'road'}) or no('class',ROADS) if 'segment' in f else no('sources.list.element.dataset',{'OpenStreetMap'})
    return s,c,g,skip
with ThreadPoolExecutor(8) as p: R=list(p.map(one,T))
tot=sum(s for _,s in F); smp=sum(r[0] for r in R); c=sum((r[1] for r in R),collections.Counter()); cs=sum(c.values())
print(f,'files',len(R),'/',len(F),'total GB',tot/1e9,'row groups',sum(r[2] for r in R),'skippable by min/max',sum(r[3] for r in R))
top=collections.Counter()
for p,v in c.items(): top[p.split('.')[0]]+=v
for p,v in top.most_common(8): print('  ',p,round(v/cs*tot/1e9,1),'GB')
for p,v in c.items():
    if p.startswith('sources') and p.endswith('dataset'): print('  ',p,round(v/cs*tot/1e9,2),'GB')
