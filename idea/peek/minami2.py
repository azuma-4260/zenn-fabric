"""日本とドイツほかで地点を増やし、地点ごとのばらつきも見る"""
import csv,io,urllib.request,random,collections,statistics as st
from concurrent.futures import ThreadPoolExecutor
import re
s=open('minami.py').read(); exec(s[:s.index("random.seed(1)")])
def q2(q):
    x=y=0
    for ch in q: x=x*2+int(ch)%2; y=y*2+int(ch)//2
    n=2**len(q); return math.degrees(math.atan(math.sinh(math.pi*(1-2*(y+.5)/n)))),(x+.5)/n*360-180
random.seed(7); R=collections.defaultdict(list)
P={'Japan':60,'Germany':30,'UnitedKingdom':20,'UnitedStates':30,'Italy':20,'Turkey':20}
J=[(n,r) for n,k in P.items() for r in random.sample([x for x in by[n] if 2e5<sz(x['Size'])<3e7],min(k,len([x for x in by[n] if 2e5<sz(x['Size'])<3e7])))]
with ThreadPoolExecutor(14) as e:
    for (n,r),(_,h) in zip(J,e.map(job,J)):
        if len(h)>=300: R[n].append((q2(r['QuadKey']),sum(min(a,180-a)<=15 for a in h)/max(1,sum(abs(a-90)<=15 for a in h)),len(h)))
for n,v in R.items():
    q=sorted(x[1] for x in v); print(f'{n} 地点{len(v)} 比の中央値{st.median(q):.2f} 下位1/4 {q[len(q)//4]:.2f} 上位1/4 {q[3*len(q)//4]:.2f} 1を超える地点{100*sum(x>1 for x in q)/len(q):.0f}%')
print('日本の緯度別:',[(b,round(st.median([x[1] for x in R['Japan'] if b<=x[0][0]<b+3]),2),len([1 for x in R['Japan'] if b<=x[0][0]<b+3])) for b in (24,30,33,36,39,42) if any(b<=x[0][0]<b+3 for x in R['Japan'])])
