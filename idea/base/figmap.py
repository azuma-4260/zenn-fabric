import sys,os,json,math
sys.path.insert(0,'../peek2'); H=os.getcwd(); os.chdir('../peek2'); import yard,notch
s=open('gsi.py').read(); exec(s[:s.index('yard.fetch=fetch;')].replace("print(dict(lay),end=' ');","0;")); os.chdir(H)
big={}; exec(open('../peek2/notch.py').read().replace('40<=A<=300','40<=A<=1000'),big)
k,la,lo,d=sys.argv[1],float(sys.argv[2]),float(sys.argv[3]),float(sys.argv[4])
K=111320*math.cos(math.radians(la)); j=fetch(la,lo,d); Y=110950; W=d*K; Hh=d*Y*.62
g=json.load(open('area.json'))[k]['geojson']; rs=[r for p in (g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']]) for r in p]
X=lambda x,y:((x-lo)*K+W,Hh-(y-la)*Y); o=[]; c={'s':0,'n':0,'o':0}
for b in j['elements']:
    P=[X(p['lon'],p['lat']) for p in b['geometry']]
    if not any(0<=x<=2*W and 0<=y<=2*Hh for x,y in P): continue
    q='M'+'L'.join(f'{x:.0f} {y:.0f}' for x,y in P)
    if 'building' in b['tags']:
        h=big['notch']([(x,-y) for x,y in P]); t='o' if h is None else 's' if abs(h+90)<=45 else 'n' if abs(h-90)<=45 else 'o'; c[t]+=1; o.append(f'<path class="{t}" d="{q}Z"/>')
    else: o.insert(0,f'<path class="r" d="{q}"/>')
f=''.join('<path class="f" d="M'+'L'.join(f'{x:.0f} {y:.0f}' for x,y in (X(*p) for p in r))+'Z"/>' for r in rs)
o=[f'<path class="{t}" d="'+''.join(x.split(' d="')[1].split('"')[0] for x in o if f'class="{t}"' in x)+'"/>' for t in 'rosn']
open(f'out/map_{k}.svg','w').write(f'<svg viewBox="0 0 {2*W:.0f} {2*Hh:.0f}">{"".join(o)}{f}</svg>'); print(k,c,len(o),os.path.getsize(f'out/map_{k}.svg'))
