import urllib.request,re,sys,html,urllib.parse
R=sys.argv[1]
for th in ('theme=buildings/type=building/','theme=transportation/type=segment/'):
    n=s=0; tok=None
    while True:
        u='https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix='+urllib.parse.quote(R+th)+('&continuation-token='+urllib.parse.quote(tok) if tok else '')
        t=urllib.request.urlopen(u,timeout=30).read().decode(); z=[int(x) for x in re.findall(r'<Size>(\d+)',t)]; n+=len(z); s+=sum(z)
        m=re.search(r'<NextContinuationToken>([^<]+)',t); tok=html.unescape(m.group(1)) if m else None
        if not tok: break
    print('S3',th,n,'files',round(s/1e9,1),'GB')
    try:
        t=urllib.request.urlopen('https://overturemapswestus2.blob.core.windows.net/release?restype=container&comp=list&prefix='+urllib.parse.quote(R.replace('release/','')+th)+'&maxresults=5000',timeout=30).read().decode()
        z=[int(x) for x in re.findall(r'<Content-Length>(\d+)',t)]; print('Azure',th,len(z),'files',round(sum(z)/1e9,1),'GB')
    except Exception as e: print('Azure',th,e)
