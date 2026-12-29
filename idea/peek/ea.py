import json,math,urllib.request,urllib.parse,sys
s=open('minami.py').read(); exec(s[s.index('def rect'):s.index('def job')])
P={'韓国 全州':(35.80,127.08),'韓国 水原近郊':(37.20,127.00),'韓国 慶州':(35.84,129.21),'中国 北京近郊':(39.70,116.30),'中国 西安近郊':(34.15,108.90),'台湾 台南':(23.00,120.20),'日本 松本':(36.22,137.95),'日本 前橋':(36.38,139.07),'日本 熊本':(32.78,130.73)}
nm=list(P)[int(sys.argv[1])]; la,lo=P[nm]; d=.035
q=f'[out:json][timeout:60];way["building"]({la-d},{lo-d},{la+d},{lo+d});out geom 25000;'
for h in ('https://overpass-api.de/api/interpreter','https://overpass.kumi.systems/api/interpreter'):
    try:
        j=json.load(urllib.request.urlopen(urllib.request.Request(h,data=urllib.parse.urlencode({'data':q}).encode(),headers={'User-Agent':'building-orientation-script/0.1'}),timeout=70)); break
    except Exception as e: j=None; er=e
if not j: print(nm,'取得できず',er); sys.exit()
H=[]
for w in j['elements']:
    b=rect([(p['lon'],p['lat']) for p in w['geometry']])
    if b and 40<=b[0]<=300 and max(b[1:3])>=1.25*min(b[1:3]): H.append((b[3] if b[1]>=b[2] else b[3]+90)%180)
e=sum(min(a,180-a)<=15 for a in H); n=sum(abs(a-90)<=15 for a in H); print(nm,len(H),'棟 東西長/南北長 = %.2f'%(e/max(n,1)))
