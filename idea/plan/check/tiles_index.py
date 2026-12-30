import urllib.request,json,time,random,gzip,collections,sys,math
from concurrent.futures import ThreadPoolExecutor
from pmtiles.tile import deserialize_header,deserialize_directory,tileid_to_zxy,zxy_to_tileid
U='https://cyberjapandata.gsi.go.jp/xyz/optimal_bvmap-v1/optimal_bvmap-v1.pmtiles'
def rng(o,l):
    return urllib.request.urlopen(urllib.request.Request(U,headers={'Range':f'bytes={o}-{o+l-1}'}),timeout=60).read()
h=deserialize_header(rng(0,16384)[:127]); print({k:h[k] for k in('min_zoom','max_zoom','addressed_tiles_count','tile_entries_count','tile_contents_count','internal_compression','tile_compression','tile_data_length')})
root=deserialize_directory(rng(h['root_offset'],h['root_length']))
leaf=rng(h['leaf_directory_offset'],h['leaf_directory_length']); print('leaf',len(leaf))
E=[]
for e in root:
    if e.run_length==0: E+=deserialize_directory(leaf[e.offset:e.offset+e.length])
    else: E.append(e)
lo=[zxy_to_tileid(z,0,0) for z in range(18)]
Z=collections.defaultdict(lambda:[0,0])
import bisect
for e in E:
    z=bisect.bisect_right(lo,e.tile_id)-1; Z[z][0]+=e.run_length; Z[z][1]+=e.length
for z in sorted(Z): print(z,Z[z][0],'枚',round(Z[z][1]/1e9,2),'GB')
z16=[(e.tile_id,e.offset,e.length) for e in E if bisect.bisect_right(lo,e.tile_id)-1==16 and e.run_length==1]
json.dump(z16,open('z16.json','w')); json.dump({'off':h['tile_data_offset']},open('h.json','w'))
