import json,glob,os,statistics as st
c=lambda H,t:sum(abs((h-t+180)%360-180)<=45 for h in H)
R=[]
for f in glob.glob('out/*.json'):
    j=json.load(open(f)); ew=[h[2] for h in j['h'] if h[3] is not None and min(abs(h[3]),180-abs(h[3]))<=60]; ns=[h[2] for h in j['h'] if h[3] is not None and abs(abs(h[3])-90)<=30]
    R.append((c(ew,-90)/max(1,c(ew,90)),os.path.basename(f)[:-5],c(ew,-90)+c(ew,90),c(ns,0)/max(1,c(ns,180)),c(ns,-90)/max(1,c(ns,90)),j['title']))
R.sort(reverse=True); json.dump({r[1]:r[0] for r in R},open('ratio.json','w'),ensure_ascii=False)
for r in R: print(f'{r[1]}\t{r[0]:.2f}\t{r[2]}棟\t対照{r[3]:.2f}\t道が南北の家{r[4]:.2f}\t{r[5]}')
ok=[r for r in R if r[2]>=30]; print(len(R),'市 1.2以上',sum(r[0]>=1.2 for r in ok),'/',len(ok),'中央値',round(st.median(r[0] for r in ok),2),'対照の中央値',round(st.median(r[3] for r in ok),2))
