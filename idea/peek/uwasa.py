"""下見: 突然注目された項目が、元の閲覧数に戻るまで何日かかるか。言語版ごと。個別の項目名は出さない"""
import json,urllib.request,urllib.parse,random,statistics as st,datetime as dt,sys
from concurrent.futures import ThreadPoolExecutor
def get(u):
    for _ in range(3):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'pageview-research-script/0.1'}),timeout=20))
        except urllib.error.HTTPError as e:
            if e.code==404: return None
        except Exception: pass
B='https://wikimedia.org/api/rest_v1/metrics/pageviews/'
random.seed(3); days=[dt.date(2024,1,15)+dt.timedelta(d) for d in random.sample(range(0,540),36)]
def top(a):
    l,d=a; j=get(f'{B}top/{l}.wikipedia/all-access/{d:%Y/%m/%d}'); return l,d,[x['article'] for x in j['items'][0]['articles'][:300]] if j else []
def series(a):
    l,d,t=a; s,e=d-dt.timedelta(70),d+dt.timedelta(330)
    j=get(f"{B}per-article/{l}.wikipedia/all-access/user/{urllib.parse.quote(t,safe='')}/daily/{s:%Y%m%d}/{e:%Y%m%d}")
    if not j: return
    v={x['timestamp'][:8]:x['views'] for x in j['items']}; f=lambda k:v.get(f'{d+dt.timedelta(k):%Y%m%d}',0)
    base=st.median(f(k) for k in range(-60,-9)); pk=max(range(-3,4),key=f)
    if base<20 or f(pk)<20*base: return
    sm=[st.median(f(pk+k+i) for i in range(-3,4)) for k in range(4,300)]
    r=lambda m:next((k+4 for k,x in enumerate(sm) if x<=m*base),999)
    half=next((k for k in range(1,300) if f(pk+k)<=f(pk)/2),999)
    return l,half,r(2),r(1.2),f(pk)/base
if __name__=='__main__':
    L=sys.argv[1:]
    with ThreadPoolExecutor(12) as e:
        T=list(e.map(top,[(l,d) for l in L for d in days])); jobs=[]
        for l in L:
            c={}
            for ll,d,a in T:
                if ll==l:
                    for t in a: c.setdefault(t,[]).append(d)
            J=[(l,x[0],t) for t,x in c.items() if len(x)==1 and ':' not in t]; random.shuffle(J); jobs+=J[:700]
        R=[r for r in e.map(series,jobs) if r]
    for l in L:
        q=[r for r in R if r[0]==l]
        if len(q)>8:
            m=lambda i:[round(x) for x in st.quantiles([r[i] for r in q],n=4)]
            print(l,len(q),'件 半減まで',m(1),' 元の2倍以下まで',m(2),' 元の1.2倍以下まで',m(3),' 75日以内に1.2倍以下 %.0f%%'%(100*sum(r[3]<=75 for r in q)/len(q)),' 9日以内に2倍以下 %.0f%%'%(100*sum(r[2]<=9 for r in q)/len(q)))
