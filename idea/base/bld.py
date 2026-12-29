"""基地の輪郭の中と周辺にある、住宅の印の付いた建物を取り出す"""
import osmium,sys,json,collections
r=sys.argv[1]; A=json.load(open('area.json'))
bb=[(k,[float(v) for v in a['boundingbox']]) for k,a in A.items() if a['type'] in('aerodrome','base','military') or k=='相模原2']
R=('house','residential','detached','semidetached_house','apartments','terrace','duplex','dormitory')
O=[]; M=[]; C=collections.Counter()
fp=osmium.FileProcessor(f'../cap47/osm/{r}.osm.pbf').with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.KeyFilter('building','landuse','military'))
for w in fp:
    try: P=[(n.lon,n.lat) for n in w.nodes]
    except Exception: continue
    if not P: continue
    x,y=P[0]; t=w.tags
    k=next((k for k,(s,n,a,b) in bb if s-.014<y<n+.014 and a-.015<x<b+.015),None)
    if k and 'building' in t: C[k,t['building']]+=1; O.append([k,t['building'],P])
    elif k and t.get('landuse')=='residential': O.append([k,'LU_residential',P])
    if (t.get('landuse')=='military' or 'military' in t) and len(P)>8: M.append([t.get('name'),t.get('military'),P])
json.dump({'b':O,'m':M},open(f'out/osm_{r}.json','w')); print(r,len(O),len(M),C.most_common(25))
