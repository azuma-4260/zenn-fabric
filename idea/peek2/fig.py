import json,glob,html
R=[json.loads(l) for f in glob.glob('out/s?.txt')+glob.glob('out/t?.txt') for l in open(f) if l.startswith('{')]
import math
g=lambda t:0 if t.startswith('日本') else 2 if t[:1] in 'N豪' else 1
D=[(g(r['town']),r['town'].split(' ',1)[1]+({'日本':'','仏':'(仏)','蘭':'(蘭)','独':'(独)','英':'(英)','米':'(米)','台':'(台湾)','韓':'(韓)','NZ':'(NZ)','豪':'(豪)'}[r['town'].split(' ')[0]]),r['道が東西'][1],r['道が東西'][0],r['道が東西'][2]) for r in R if r['道が東西'][0]>=150]
D.sort(key=lambda x:(x[0],-x[2])); json.dump(D,open('out/fig.json','w'),ensure_ascii=False)
x=lambda v:100*(math.log(v)-math.log(1/3.5))/(2*math.log(3.5)); o=[]; G=['日本','北半球のほかの町','南半球の町']; last=-1
for k,n,v,c,e in D:
    if k!=last: o.append(f'<div class="g">{G[k]}</div>'); last=k
    a,b=sorted((50,x(v))); s='s' if v>=1 else 'n'
    o.append(f'<div class="r" tabindex="0" title="{n}: 南開きは北開きの{v:.2f}倍({c:,}棟)。東開き÷西開きは{e:.2f}倍"><span class="l">{n}</span><span class="p"><i class="z"></i><i class="b {s}" style="left:{a:.1f}%;width:{b-a:.1f}%"></i><i class="d {s}" style="left:{x(v):.1f}%"></i></span><span class="v">{v:.2f}</span></div>')
t=''.join(f'<tr><td>{n}<td>{v:.2f}<td>{e:.2f}<td>{c:,}' for k,n,v,c,e in D)
open('out/fig.html','w').write('''<!doctype html><meta charset="utf-8"><style>
:root{--s:#d03b3b;--n:#2a78d6}@media(prefers-color-scheme:dark){:root{--s:#e66767;--n:#3987e5}}
body{font-family:var(--font-sans);color:var(--foreground);font-size:13px;margin:0}h3{font-size:16px;margin:0 0 2px}p{margin:0 0 10px;color:var(--muted-foreground)}
.g{font-weight:600;margin:12px 0 2px}.r,.ax{display:grid;grid-template-columns:minmax(118px,170px) 1fr 40px;gap:8px;align-items:center;height:21px}.r:hover,.r:focus{background:var(--muted);outline:none}
.l{white-space:nowrap}.p{position:relative;height:100%;display:block}.z{position:absolute;left:50%;top:0;bottom:0;border-left:1px solid var(--border)}
.b{position:absolute;top:calc(50% - 1px);height:2px}.d{position:absolute;top:calc(50% - 5px);width:10px;height:10px;border-radius:50%;margin-left:-5px}.s{background:var(--s)}.n{background:var(--n)}.v{text-align:right;font-variant-numeric:tabular-nums}
.ax{color:var(--muted-foreground);font-size:12px}.ax .p span{position:absolute;transform:translateX(-50%);white-space:nowrap}table{border-collapse:collapse;margin-top:6px}td,th{padding:2px 12px 2px 0;text-align:left}summary{cursor:pointer;margin-top:10px;color:var(--muted-foreground)}
</style><h3>家は、南と北のどちらに口を開けているか</h3><p>L字やコの字の建物で、南に開いた数が北に開いた数の何倍か。道路が東か西にある家だけ。1倍なら偏りなし。</p>
<div class="ax"><span></span><span class="p"><span style="left:14%">← 北に開く</span><span style="left:50%">1倍</span><span style="left:86%">南に開く →</span></span><span></span></div>'''+''.join(o)+f'<details><summary>表で見る</summary><table><tr><th>町<th>南÷北<th>東÷西(対照)<th>棟数</tr>{t}</table></details>')
for d in D: print(d)
