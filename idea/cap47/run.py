import sys,os,json,math,collections,urllib.request,urllib.parse,time
sys.path.insert(0,'../peek2'); H=os.getcwd(); os.chdir('../peek2'); import yard,notch
s=open('gsi.py').read(); exec(s[:s.index('yard.fetch=fetch;')].replace("print(dict(lay),end=' ');","0;")); os.chdir(H)
C='札幌 青森 盛岡 仙台 秋田 山形 福島 水戸 宇都宮 前橋 さいたま 千葉 新宿区 横浜 新潟 富山 金沢 福井 甲府 長野 岐阜 静岡 名古屋 津 大津 京都 大阪 神戸 奈良 和歌山 鳥取 松江 岡山 広島 山口 徳島 高松 松山 高知 福岡 佐賀 長崎 熊本 大分 宮崎 鹿児島 那覇'.split()
i,n=int(sys.argv[1]),int(sys.argv[2])
for c in C[i::n]:
    if os.path.exists(f'out/{c}.json'): continue
    q=c+('役所' if c.endswith('区') else '市役所')
    r=json.load(urllib.request.urlopen('https://msearch.gsi.go.jp/address-search/AddressSearch?q='+urllib.parse.quote(q),timeout=20))
    r=[x for x in r if x['properties']['title']==q] or [x for x in r if q in x['properties']['title']] or r
    lo,la=r[0]['geometry']['coordinates']; j=fetch(la,lo,.025)
    if not j: print(c,'なし',flush=True); continue
    K=111320*math.cos(math.radians(la)); X=lambda p:((p['lon']-lo)*K,(p['lat']-la)*110950); G=collections.defaultdict(set); B=[]
    for w in j['elements']:
        P=[X(p) for p in w['geometry']]
        if 'highway' in w['tags']:
            for (a,b),(x,y) in zip(P,P[1:]):
                L=math.hypot(x-a,y-b)
                if L<2: continue
                for k in range(int(L//20)+2):
                    f=min(1,k*20/L); G[(int((a+f*(x-a))//40),int((b+f*(y-b))//40))].add((a,b,x,y))
        elif len(P)>5: B.append(P)
    O=[]
    for P in B:
        h=notch.notch(P)
        if h is None: continue
        cx=sum(p[0] for p in P[:-1])/(len(P)-1); cy=sum(p[1] for p in P[:-1])/(len(P)-1); g=(int(cx//40),int(cy//40)); S={s for u in (-1,0,1) for v in (-1,0,1) for s in G.get((g[0]+u,g[1]+v),())}; a=None
        if S:
            z=min(S,key=lambda z:yard.sd(cx,cy,z)[0]); d,t=yard.sd(cx,cy,z); t=max(0,min(1,t))
            if d<=25: a=round(math.degrees(math.atan2(z[1]+t*(z[3]-z[1])-cy,z[0]+t*(z[2]-z[0])-cx)),1)
        O.append([round(cx),round(cy),round(h,1),a])
    json.dump({'title':r[0]['properties']['title'],'la':la,'lo':lo,'n':len(B),'h':O},open(f'out/{c}.json','w'),ensure_ascii=False); print(c,r[0]['properties']['title'],len(B),len(O),flush=True)
