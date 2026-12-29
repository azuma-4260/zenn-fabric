import sys,os,json,math,glob
sys.path.insert(0,'../peek2'); os.chdir('../peek2'); import yard
s=open('gsi.py').read(); exec(s[:s.index('yard.fetch=fetch;')].replace("print(dict(lay),end=' ');","0;")); os.chdir('../kimon')
def corner(P):
    if len(P)<6: return
    a=cx=cy=0
    for (x,y),(z,w) in zip(P,P[1:]): k=x*w-z*y; a+=k; cx+=(x+z)*k; cy+=(y+w)*k
    if abs(a)<1: return
    cx/=3*a; cy/=3*a; A=abs(a)/2
    if not 40<=A<=300: return
    b=None
    for (p,q),(c,d) in zip(P,P[1:]):
        L=math.hypot(c-p,d-q)
        if L<1: continue
        t=math.atan2(d-q,c-p); t-=round(t/(math.pi/2))*math.pi/2; C,S=math.cos(t),math.sin(t)
        U=[x*C+y*S for x,y in P]; V=[-x*S+y*C for x,y in P]; R=(max(U)-min(U))*(max(V)-min(V))
        if b is None or R<b[0]: b=(R,t,max(U)+min(U),max(V)+min(V),max(U)-min(U),max(V)-min(V))
    f=A/b[0]; t=b[1]
    if not .65<=f<=.95 or abs(math.degrees(t))>20: return
    C,S=math.cos(t),math.sin(t); u=(b[2]/2-(cx*C+cy*S))/b[4]; v=(b[3]/2-(-cx*S+cy*C))/b[5]
    if min(abs(u),abs(v))<.012: return    # 角ではなく辺の中ほどの欠け
    return ('北' if v>0 else '南')+('東' if u>0 else '西'),math.degrees(t)
def show(n,H):
    def o(h):
        k={c:sum(x[0]==c for x in h)+.5 for c in ('北東','北西','南東','南西')}; l=math.log(k['北東']*k['南西']/k['北西']/k['南東']); e=1.96*sum(1/v for v in k.values())**.5
        return k,math.exp(l),math.exp(l-e),math.exp(l+e)
    k,m,a,b=o(H); print(f"{n:14s}{len(H):6d}棟 "+' '.join(f'{c}{100*v/len(H):.0f}%' for c,v in k.items())+f'  指標{m:.2f} ({a:.2f}〜{b:.2f}) 傾き+{o([h for h in H if h[1]>1])[1]:.2f} 傾き−{o([h for h in H if h[1]<-1])[1]:.2f}',flush=True)
i=int(sys.argv[1]); N=[x for x in yard.T if x.startswith('日本')][i::3]
def polys(j,la,lo):
    K=111320*math.cos(math.radians(la)); return [[((p['lon']-lo)*K,(p['lat']-la)*110950) for p in w['geometry']] for w in j['elements'] if 'building' in w['tags'] and len(w.get('geometry',[]))>5]
for n in N:
    la,lo=yard.T[n]; j=fetch(la,lo,.017); json.dump(j,open(f'out/{n}.json','w')); show(n,[h for h in map(corner,polys(j,la,lo)) if h])
for f in [f for f in sorted(glob.glob('../peek2/out/*.json')) if os.path.getsize(f)>1e5 and '日本' not in f and 'fig' not in f][i::3]:
    n=os.path.basename(f)[:-5]
    if n not in yard.T: continue
    H=[h for h in map(corner,polys(json.load(open(f)),*yard.T[n])) if h]
    if len(H)>=300: show(n,H)
