import json,math,sys,time,urllib.request,urllib.parse,statistics as st,collections
T={'日本 前橋':(36.375,139.085),'日本 宇都宮':(36.575,139.905),'日本 浜松':(34.735,137.735),'日本 松本':(36.215,137.960),'日本 岡山':(34.640,133.900),'日本 熊本':(32.785,130.745),'日本 宮崎':(31.900,131.405),'日本 帯広':(42.900,143.170),'日本 仙台':(38.290,140.920),
'NZ クライストチャーチ':(-43.505,172.600),'NZ パーマストンノース':(-40.365,175.600),'NZ ハミルトン':(-37.760,175.270),'豪 メルボルン東':(-37.850,145.170),'豪 アデレード':(-34.960,138.560),
'仏 アンジェ':(47.480,-0.590),'仏 ディジョン':(47.300,5.050),'仏 トゥールーズ':(43.570,1.400),'蘭 アペルドールン':(52.200,5.960),'蘭 アイントホーフェン':(51.460,5.500),'独 ハノーファー':(52.400,9.660),'独 フライブルク':(48.010,7.800),'英 ノッティンガム':(52.970,-1.210),'米 オマハ':(41.250,-96.060),'米 サクラメント':(38.560,-121.440),'韓 全州':(35.800,127.110),'韓 清州':(36.640,127.450),'台 台南':(23.000,120.210)}
def fetch(la,lo,d):
    q=f'[out:json][timeout:50];(way["building"]({la-d},{lo-d},{la+d},{lo+d});way["highway"~"^(residential|unclassified|living_street|tertiary)$"]({la-d},{lo-d},{la+d},{lo+d}););out tags geom 40000;'
    for k in range(3):
        for h in ('https://overpass-api.de/api/interpreter','https://overpass.kumi.systems/api/interpreter'):
            try:
                j=json.load(urllib.request.urlopen(urllib.request.Request(h,data=urllib.parse.urlencode({'data':q}).encode(),headers={'User-Agent':'yard-orientation-script/0.1'}),timeout=55))
                if j['elements']: return j
            except Exception: time.sleep(3)
def sd(px,py,s):
    x1,y1,x2,y2=s[:4]; dx,dy=x2-x1,y2-y1; t=((px-x1)*dx+(py-y1)*dy)/(dx*dx+dy*dy); u=max(0,min(1,t)); return math.hypot(px-x1-u*dx,py-y1-u*dy),t
def run(n):
    la,lo=T[n]; j=fetch(la,lo,.017)
    if not j: return print(n,'取得できず',flush=True)
    json.dump(j,open(f'out/{n}.json','w')); K=111320*math.cos(math.radians(la)); X=lambda p:((p['lon']-lo)*K,(p['lat']-la)*110950)
    G=collections.defaultdict(list); B=[]
    for w in j['elements']:
        P=[X(p) for p in w.get('geometry',[])]
        if 'highway' in w['tags']:
            for (a,b),(c,d) in zip(P,P[1:]):
                L=math.hypot(c-a,d-b)
                if L<2: continue
                s=(a,b,c,d,math.degrees(math.atan2(d-b,c-a))%180,w['id'])
                for i in range(int(L//20)+2):
                    f=min(1,i*20/L); g=(int((a+f*(c-a))//40),int((b+f*(d-b))//40))
                    if s not in G[g]: G[g].append(s)
        elif len(P)>3:
            A=abs(sum(p[0]*q[1]-q[0]*p[1] for p,q in zip(P,P[1:])))/2
            if 40<=A<=300: B.append(P)
    E=collections.defaultdict(lambda:([],[])); W=collections.defaultdict(lambda:([],[]))
    for P in B:
        cx=sum(p[0] for p in P[:-1])/(len(P)-1); cy=sum(p[1] for p in P[:-1])/(len(P)-1); g=(int(cx//40),int(cy//40)); S={s for i in (-1,0,1) for k in (-1,0,1) for s in G.get((g[0]+i,g[1]+k),())}
        if not S: continue
        s=min(S,key=lambda s:sd(cx,cy,s)[0]); d0,t=sd(cx,cy,s)
        if not 0<=t<=1: continue
        e=min(sd(p[0],p[1],s)[0] for p in P)
        if not 1<e<25: continue
        ux,uy=math.cos(math.radians(s[4])),math.sin(math.radians(s[4])); nx,ny=cx-(s[0]+t*(s[2]-s[0])),cy-(s[1]+t*(s[3]-s[1]))
        if min(s[4],180-s[4])<=20: E[s[5]][0 if ny>0 else 1].append(e)
        elif abs(s[4]-90)<=20: W[s[5]][0 if nx>0 else 1].append(e)
    def D(E):
        z=[(st.median(a)-st.median(b),min(len(a),len(b))) for a,b in E.values() if len(a)>=3 and len(b)>=3]
        a=[x for v in E.values() for x in v[0]]; b=[x for v in E.values() for x in v[1]]
        return (st.median(x for x,_ in z) if z else float('nan')),len(z),100*sum(x>0 for x,_ in z)/max(1,len(z)),(st.median(a)-st.median(b) if a and b else float('nan')),len(a)+len(b)
    e,w=D(E),D(W); print(f'{n}|北−南 {e[0]:+.2f}m (道{e[1]}本, 正{e[2]:.0f}%, 全体の差{e[3]:+.2f}, 家{e[4]})|対照 東−西 {w[0]:+.2f}m (道{w[1]}本, 正{w[2]:.0f}%, 全体{w[3]:+.2f})',flush=True)
if __name__=='__main__':
    for n in list(T)[int(sys.argv[1])::3]: run(n)
