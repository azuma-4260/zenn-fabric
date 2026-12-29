import json,urllib.request,urllib.parse,time
Q={'横田':'Yokota Air Base','三沢':'Misawa Air Base','嘉手納':'Kadena Air Base','フォスター':'Camp Foster','岩国':'Marine Corps Air Station Iwakuni','座間':'Camp Zama','相模原住宅':'相模原住宅地区','池子':'池子住宅地区','厚木':'厚木海軍飛行場','横須賀':'横須賀海軍施設','針尾':'針尾住宅地区'}
A={}
for k,q in Q.items():
    try:
        r=json.load(urllib.request.urlopen(urllib.request.Request('https://nominatim.openstreetmap.org/search?'+urllib.parse.urlencode({'q':q,'format':'json','polygon_geojson':1,'countrycodes':'jp','limit':5}),headers={'User-Agent':'orientation-script/0.1'}),timeout=20))
        r=[x for x in r if 'Polygon' in x['geojson']['type']]
        print(k,[(x['class'],x['type'],x['display_name'][:40],x['boundingbox']) for x in r][:3],flush=True)
        if r: A[k]=r[0]
    except Exception as e: print(k,e)
    time.sleep(1.1)
json.dump(A,open('area.json','w'),ensure_ascii=False)
