"""Overture のファイルの目次だけを読み、都市の5km四方に重なる区画の大きさを見積もる"""
import urllib.request,re,io,json,random,sys
import numpy as np, pyarrow.parquet as pq
from concurrent.futures import ThreadPoolExecutor
B='https://overturemapswestus2.blob.core.windows.net/release'
def ls(p):
    t=urllib.request.urlopen(B+'?restype=container&comp=list&maxresults=5000&prefix='+p,timeout=30).read().decode()
    return list(zip(re.findall(r'<Name>([^<]+)',t),map(int,re.findall(r'<Content-Length>(\d+)',t))))
def rng(n,a,b): return urllib.request.urlopen(urllib.request.Request(B+'/'+n,headers={'Range':f'bytes={a}-{b}'}),timeout=60).read()
P=np.array([(f['properties']['longitude'],f['properties']['latitude']) for f in json.load(open('ne.json'))['features']])
F=ls('2026-12-16.0/theme=buildings/type=building/'); tot=sum(s for _,s in F); random.seed(1); T=random.sample(F,int(sys.argv[1]))
def one(a):
    n,s=a; t=rng(n,s-8,s-1); L=int.from_bytes(t[:4],'little'); ft=rng(n,s-8-L,s-1)
    m=pq.read_metadata(io.BytesIO(b'PAR1'+ft)); g=m.num_row_groups; al=hit=hg=rows=0
    for i in range(g):
        r=m.row_group(i); c={r.column(j).path_in_schema:r.column(j) for j in range(r.num_columns)}
        z=lambda k,q:getattr(c['bbox.'+k].statistics,q); x0,x1,y0,y1=z('xmin','min'),z('xmax','max'),z('ymin','min'),z('ymax','max')
        w=sum(k.total_compressed_size for k in c.values()); q=sum(k.total_compressed_size for p,k in c.items() if p.startswith(('geometry','bbox','sources')))
        al+=w; rows+=r.num_rows
        if ((P[:,0]+.03>x0)&(P[:,0]-.03<x1)&(P[:,1]+.025>y0)&(P[:,1]-.025<y1)).any(): hit+=w; hg+=q
    return s,g,al,hit,hg,rows,L
with ThreadPoolExecutor(8) as p: R=list(p.map(one,T))
S=[sum(r[i] for r in R) for i in range(7)]; f=tot/S[0]
print('目次を読んだファイル',len(R),'/',len(F),' 区画',S[1]); print('全世界の建物(億)',round(S[5]*f/1e8,1)); print('都市に重なる区画 %.0f%%'%(100*S[3]/S[2]),'全列',round(S[3]*f/1e9),'GB 要る列だけ',round(S[4]*f/1e9),'GB')
