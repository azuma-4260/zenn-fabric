"""ア. 欠けの向きだけで南を当てる。イ. 道の方角ごとの南北比"""
import json,glob,math,random,os,statistics as st
random.seed(1); c=lambda H,t:sum(abs((h-t+180)%360-180)<=45 for h in H)
D={os.path.basename(f)[:-5]:json.load(open(f)) for f in glob.glob('cap47/out/*.json')}
NS=[1,3,10,30,100,300,1000]; T={}
for k,d in D.items():
    V=[(math.cos(math.radians(o[2])),math.sin(math.radians(o[2]))) for o in d['h']]; r=[]
    for n in NS:
        ok=0
        for _ in range(300):
            s=random.choices(V,k=n); a=math.degrees(math.atan2(sum(v[1] for v in s),sum(v[0] for v in s))); ok+=abs((a+90+180)%360-180)<=45
        r.append(ok/300)
    T[k]=r
print('ア 当たる割合の中央値'); 
for i,n in enumerate(NS): print(' ',n,'軒',round(st.median(r[i] for r in T.values()),2),'最小',round(min(r[i] for r in T.values()),2),'9割以上の市',sum(r[i]>=.9 for r in T.values()))
need={k:next((n for n,p in zip(NS,r) if p>=.9),9999) for k,r in T.items()}
import collections; print(collections.Counter(need.values())); print('当てにくい',[k for k,v in need.items() if v>=1000])
print('イ 道の方角ごと'); R={}
for k,d in D.items():
    g={t:[o[2] for o in d['h'] if o[3] is not None and abs((o[3]-t+180)%360-180)<=45] for t in (90,0,-90,180)}
    R[k]={t:c(H,-90)/max(1,c(H,90)) for t,H in g.items()}
for t,n in ((90,'北'),(0,'東'),(-90,'南'),(180,'西')): print(' 道が',n,'の家の南北比 中央値',round(st.median(r[t] for r in R.values()),2),'範囲',round(min(r[t] for r in R.values()),2),round(max(r[t] for r in R.values()),2))
s=sorted(R,key=lambda k:-R[k][90]); print('道が北でも南が多い市',sum(R[k][90]>1 for k in R),'/',len(R)); print('上',[(k,round(R[k][90],2)) for k in s[:6]],'下',[(k,round(R[k][90],2)) for k in s[-6:]])
