"""ウ. 外国人の割合が高い500m升目と、低い升目の南北比。引数は国勢調査のファイルを置く場所"""
import json,glob,math,os,sys,subprocess,zipfile,io,csv,random,collections
from concurrent.futures import ThreadPoolExecutor
W=sys.argv[1]; os.makedirs(W,exist_ok=True); random.seed(1)
c=lambda H,t:sum(abs((h-t+180)%360-180)<=45 for h in H)
def m1(la,lo): return f'{int(la*1.5):02d}{int(lo)-100:02d}'
def mesh(la,lo):
    a=la*1.5; p=int(a); a=(a-p)*8; q=int(a); a=(a-q)*10; r=int(a); a=(a-r)*2; s=int(a); b=lo-100; u=int(b); b=(b-u)*8; v=int(b); b=(b-v)*10; w=int(b); b=(b-w)*2; x=int(b)
    return f'{p:02d}{u:02d}{q}{v}{r}{w}{s*2+x+1}'
D={os.path.basename(f)[:-5]:json.load(open(f)) for f in glob.glob('cap47/out/*.json')}
need={m1(d['la']+a,d['lo']+b) for d in D.values() for a in (-.026,.026) for b in (-.031,.031)}
def get(k):
    f=f'{W}/{k}.zip'
    if not os.path.exists(f):
        try: b=subprocess.run(['curl','-sL','-m','40',f'https://www.e-stat.go.jp/gis/statmap-search/data?statsId=T001101&code={k}&downloadType=2'],capture_output=True).stdout; zipfile.ZipFile(io.BytesIO(b)); open(f,'wb').write(b)
        except Exception as e: return k,None
    return k,zipfile.ZipFile(f)
P={}; miss=[]
n=lambda s:int(s) if s.strip().isdigit() else 0
with ThreadPoolExecutor(5) as p:
    for k,z in p.map(get,sorted(need)):
        if z is None: miss.append(k); continue
        # 文字コードがファイルごとに違うので、列は番号で選ぶ。001=人口総数、031=外国人人口総数
        f=next(i for i in z.namelist() if i.startswith('tbl')); r=list(csv.reader(io.TextIOWrapper(z.open(f),encoding='latin-1')))
        t,f=r[0].index('T001101001'),r[0].index('T001101031')
        for x in r[2:]:
            if len(x)>f: P[x[0]]=(n(x[t]),n(x[f]))
print('国勢調査の区画',len(need),'取れず',miss,'升目',len(P))
C=collections.defaultdict(lambda:[0,0,0]) # 市,升目 -> 南,北,欠けのある棟数
for k,d in D.items():
    K=111320*math.cos(math.radians(d['la']))
    for o in d['h']:
        z=C[k,mesh(d['la']+o[1]/110950,d['lo']+o[0]/K)]; z[2]+=1; z[0]+=abs((o[2]+90+180)%360-180)<=45; z[1]+=abs((o[2]-90+180)%360-180)<=45
rate=lambda q:(P[q[1]][1]/P[q[1]][0]) if q[1] in P and P[q[1]][0]>=500 else None
for th in (.05,.1,.15):
    H=[q for q in C if (rate(q) or 0)>=th]; L=[q for q in C if rate(q) is not None and rate(q)<.05]
    s,b=sum(C[q][0] for q in H),sum(C[q][1] for q in H)
    if s+b==0: continue
    by=collections.defaultdict(list); [by[q[0]].append(q) for q in L]
    def low(sel):  # 市ごとの構成を多い側にそろえた、少ない側の南北比
        e=m=0
        for k in {q[0] for q in H}:
            w=sum(C[q][0]+C[q][1] for q in H if q[0]==k); a=sum(C[q][0] for q in sel(k)); d=sum(C[q][1] for q in sel(k))
            if a+d: e+=w*a/(a+d); m+=w
        return e/(m-e)
    near=lambda k:[l for q in H if q[0]==k for l in sorted(by[k],key=lambda l:abs(C[l][2]-C[q][2]))[:3]]
    bs=[]
    for _ in range(1000):
        R=random.choices(H,k=len(H)); a,d=sum(C[q][0] for q in R),sum(C[q][1] for q in R); bs.append(a/max(1,d))
    bs.sort(); print(f'外国人{th:.0%}以上: 升目{len(H)} 市{len({q[0] for q in H})} 南北に欠けた棟{s+b} 南北比{s/b:.2f} ({bs[25]:.2f}〜{bs[975]:.2f}) | 同じ市の5%未満 {low(lambda k:by[k]):.2f} | うち建物の数が近い升目 {low(near):.2f}'); print('  市',collections.Counter(q[0] for q in H).most_common(8))
