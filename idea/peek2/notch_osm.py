import glob,json,math
from notch import *
for f in sorted(glob.glob('out/*.json')):
    H=[]
    try: J=json.load(open(f))
    except Exception: continue
    for w in J["elements"]:
        if 'building' in w['tags'] and len(w.get('geometry',[]))>5:
            g=w['geometry']; k=111320*math.cos(math.radians(g[0]['lat'])); h=notch([((p['lon']-g[0]['lon'])*k,(p['lat']-g[0]['lat'])*110950) for p in g])
            if h is not None: H.append(h)
    if len(H)>=150: show(f[4:-5],H)
