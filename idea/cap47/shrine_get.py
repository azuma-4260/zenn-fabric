import sys,json,time,urllib.request,urllib.parse
q={'torii':'[out:json][timeout:80];area["ISO3166-1"="JP"][admin_level=2]->.a;node(area.a)[man_made=torii];out skel;',
'shrine':'[out:json][timeout:80];area["ISO3166-1"="JP"][admin_level=2]->.a;way(area.a)[building][~"^(religion|building)$"~"^(shinto|shrine)$"];out ids center tags;'}[sys.argv[1]]
for k in range(3):
    for h in ('https://overpass-api.de/api/interpreter','https://overpass.kumi.systems/api/interpreter','https://overpass.private.coffee/api/interpreter'):
        try:
            r=urllib.request.urlopen(urllib.request.Request(h,data=urllib.parse.urlencode({'data':q}).encode(),headers={'User-Agent':'orientation-script/0.1'}),timeout=90).read(); j=json.loads(r)
            if j['elements']: open(sys.argv[1]+'.json','wb').write(r); print(sys.argv[1],len(j['elements']),h); sys.exit()
            print(h,j.get('remark'))
        except Exception as e: print(h,e,flush=True)
        time.sleep(4)
