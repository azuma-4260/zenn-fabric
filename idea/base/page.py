a=open('out/map_相模原2.svg').read()
rows=[('三沢',1.03,2.16),('相模原住宅',.35,2.10),('座間',.73,1.88),('厚木',1.08,1.83),('横須賀',1.03,1.29),('コートニー',.44,1.83),('マクトリアス',.64,1.87),('レスター',1.24,1.81),('シールズ',.59,1.71),('フォスター',1.01,1.66),('嘉手納',1.12,1.58),('普天間',1.50,1.55),('キンザー',.65,1.51)]
rows.sort(key=lambda r:-r[2]); import math
x=lambda v:150+(math.log(v)-math.log(.33))/(math.log(2.5)-math.log(.33))*520
g=''
for i,(n,p,q) in enumerate(rows):
    y=44+i*25; g+=f'<text x="0" y="{y+4}" class="t">{n}</text><line x1="{x(p):.0f}" x2="{x(q):.0f}" y1="{y}" y2="{y}" class="l"/><circle cx="{x(p):.0f}" cy="{y}" r="6" class="in"/><circle cx="{x(q):.0f}" cy="{y}" r="6" class="out"/>'
B=44+len(rows)*25
ax=''.join(f'<line x1="{x(v):.0f}" x2="{x(v):.0f}" y1="26" y2="{B-8}" class="{"one" if v==1 else "g"}"/><text x="{x(v):.0f}" y="{B+10}" class="m" text-anchor="middle">{v}倍</text>' for v in (.5,1,1.5,2))
open('out/fig.html','w').write(f'''<html><style>
:root{{--south:#d9602b;--north:#2f78c4}} body{{font-family:var(--font-sans);color:var(--foreground);font-size:14px;line-height:1.6}}
h3{{font-size:15px;margin:0 0 4px}} p{{margin:0 0 10px;color:var(--muted-foreground)}} svg{{width:100%;display:block}}
.map{{border-radius:var(--radius);overflow:hidden;margin-bottom:26px;background:var(--code-background)}}
.r{{fill:none;stroke:var(--border);stroke-width:2}} .o{{fill:var(--muted-foreground);opacity:.32}} .s{{fill:var(--south)}} .n{{fill:var(--north)}} .f{{fill:none;stroke:var(--foreground);stroke-width:5;stroke-dasharray:14 8}}
.t{{fill:var(--foreground);font-size:13px}} .m{{fill:var(--muted-foreground);font-size:12px}} .g{{stroke:var(--border)}} .one{{stroke:var(--muted-foreground);stroke-dasharray:4 4}} .l{{stroke:var(--border);stroke-width:3}} .in{{fill:var(--foreground)}} .out{{fill:var(--south)}}
b.s1{{color:var(--south)}} b.n1{{color:var(--north)}}</style><body>
<h3>米軍の相模原住宅地区と、まわりの日本の町</h3><p>破線がフェンスの位置。<b class="s1">橙は南</b>、<b class="n1">青は北</b>に口を開けた建物。灰色は、欠けが無いか、東西に開いた建物。</p><div class="map">{a}</div>
<h3>13の基地すべてで、中は外より南への偏りが小さい</h3><p>南に開いた建物の数 ÷ 北に開いた建物の数。1倍なら偏りなし。30棟以上数えられた基地だけ。</p>
<svg viewBox="0 0 700 {B+18}"><circle cx="156" cy="10" r="6" class="in"/><text x="168" y="14" class="t">基地の中</text><circle cx="250" cy="10" r="6" class="out"/><text x="262" y="14" class="t">外1.5km以内</text>{ax}{g}</svg>
<p style="font-size:12px;margin-top:8px">建物: 国土地理院ベクトルタイル(床40〜1000㎡)。区域: © OpenStreetMap contributors。中は合計2,616棟で、事務所や倉庫を含む。</p></body></html>''')
