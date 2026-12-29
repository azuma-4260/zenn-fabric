import json,urllib.request,urllib.parse,time
Q={'横田':'横田飛行場','横田2':'Yokota Air Base Fussa','岩国':'岩国飛行場','岩国愛宕':'愛宕山 岩国 米軍','相模原住宅':'相模原住宅','相模原2':'Sagamihara Family Housing Area','池子':'Ikego','池子2':'池子米軍家族住宅','針尾':'Hario Village','針尾2':'針尾住宅','キンザー':'Camp Kinser','コートニー':'Camp Courtney','マクトリアス':'Camp McTureous','レスター':'Camp Lester','シールズ':'Camp Shields','普天間':'普天間飛行場','グリーンパーク':'三沢 米軍住宅'}
A=json.load(open('area.json'))
for k,q in Q.items():
    try:
        r=json.load(urllib.request.urlopen(urllib.request.Request('https://nominatim.openstreetmap.org/search?'+urllib.parse.urlencode({'q':q,'format':'json','polygon_geojson':1,'countrycodes':'jp','limit':5}),headers={'User-Agent':'orientation-script/0.1'}),timeout=20))
        r=[x for x in r if 'Polygon' in x['geojson']['type']]
        print(k,[(x['class'],x['type'],x['display_name'][:40],x['boundingbox']) for x in r][:3],flush=True)
        if r: A[k]=r[0]
    except Exception as e: print(k,e)
    time.sleep(1.1)
json.dump(A,open('area.json','w'),ensure_ascii=False)
