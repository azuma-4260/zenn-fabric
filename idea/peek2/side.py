import sys,json,math,collections,glob,os
import yard,notch
src=sys.argv[1]
if src=='gsi':
    s=open('gsi.py').read(); exec(s[:s.index('yard.fetch=fetch;')].replace("print(dict(lay),end=' ');","0;"))
    N=[x for x in yard.T if x.startswith('日本')][int(sys.argv[2])::3]
else: N=[os.path.basename(f)[:-5] for f in glob.glob('out/*.json') if os.path.getsize(f)>1e5][int(sys.argv[2])::3]
for n in N:
    la,lo=yard.T[n]; j=fetch(la,lo,.017) if src=='gsi' else json.load(open(f'out/{n}.json'))
    if not j: print(n,'なし'); continue
    K=111320*math.cos(math.radians(la)); X=lambda p:((p['lon']-lo)*K,(p['lat']-la)*110950); G=collections.defaultdict(set); B=[]
    for w in j['elements']:
        P=[X(p) for p in w.get('geometry',[])]
        if 'highway' in w['tags']:
            for (a,b),(c,d) in zip(P,P[1:]):
                L=math.hypot(c-a,d-b)
                if L<2: continue
                for i in range(int(L//20)+2):
                    f=min(1,i*20/L); G[(int((a+f*(c-a))//40),int((b+f*(d-b))//40))].add((a,b,c,d))
        elif len(P)>5: B.append(P)
    R=collections.defaultdict(list)
    for P in B:
        h=notch.notch(P)
        if h is None: continue
        cx,cy=sum(p[0] for p in P[:-1])/(len(P)-1),sum(p[1] for p in P[:-1])/(len(P)-1); g=(int(cx//40),int(cy//40)); S={s for i in (-1,0,1) for k in (-1,0,1) for s in G.get((g[0]+i,g[1]+k),())}
        R['all'].append(h)
        if not S: continue
        s=min(S,key=lambda s:yard.sd(cx,cy,s)[0]); d,t=yard.sd(cx,cy,s); t=max(0,min(1,t))
        if d>25: continue
        a=math.degrees(math.atan2(s[1]+t*(s[3]-s[1])-cy,s[0]+t*(s[2]-s[0])-cx))
        R['道が北' if abs(a-90)<=30 else '道が南' if abs(a+90)<=30 else '道が東西'].append(h)
    c=lambda H,t:sum(abs((h-t+180)%360-180)<=45 for h in H)
    o={'town':n,'src':src}
    for k,H in R.items(): o[k]=[len(H),round(c(H,-90)/max(1,c(H,90)),2),round(c(H,0)/max(1,c(H,180)),2)]
    print(json.dumps(o,ensure_ascii=False),flush=True)
