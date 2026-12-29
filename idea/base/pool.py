import json,random,math,collections
random.seed(1)
B='三沢 キンザー 嘉手納 コートニー フォスター 相模原2 マクトリアス 座間 池子 レスター 厚木 シールズ 横須賀 普天間'.split()
c=lambda H,t:sum(abs((h-t+180)%360-180)<=45 for h in H)
for nm,i in (('主 〜300',2),('補助 〜1000',3)):
    D={k:json.load(open(f'out/{k}.json')) for k in B}
    cell={}
    for k in B:
        for t in '中外':
            d=collections.defaultdict(lambda:[0,0])
            for o in D[k][t]:
                h=o[i]
                if h is None: continue
                z=d[(round(o[0]/.002),round(o[1]/.0018))]; z[0]+=c([h],-90); z[1]+=c([h],90)
            cell[k,t]=list(d.values())
    def R(S,t): 
        return sum(x[0] for k in B for x in S[k,t]),sum(x[1] for k in B for x in S[k,t])
    # 中: 全基地合算 外: 各基地の外の南の割合を、中の棟数で重み付け(基地ごとの構成をそろえる)
    def stat(S):
        s,n=R(S,'中'); e=0
        for k in B:
            m=sum(sum(x) for x in S[k,'中']); a=sum(x[0] for x in S[k,'外']); b=sum(x[1] for x in S[k,'外']); e+=m*a/(a+b)
        T=s+n; return s/n, e/(T-e), (s/n)/(e/(T-e))
    m=stat(cell); bs=[]
    for _ in range(1000):
        S={q:random.choices(v,k=len(v)) for q,v in cell.items() if q[1]=='中'}; S.update({q:v for q,v in cell.items() if q[1]=='外'}); bs.append(stat(S))
    q=lambda j:(sorted(b[j] for b in bs)[25],sorted(b[j] for b in bs)[975])
    print(nm,'中の棟数',sum(R(cell,'中')),'中 %.2f (%.2f〜%.2f)'%(m[0],*q(0)),'外 %.2f'%m[1],'比の比 %.2f (%.2f〜%.2f)'%(m[2],*q(2)))
    z=[]
    for k in B:
        a,b=[sum(x[j] for x in cell[k,'中']) for j in (0,1)]; p,r=[sum(x[j] for x in cell[k,'外']) for j in (0,1)]
        if a+b>=30: z.append((k,round(a/b,2),round(p/r,2)))
    print(' 30棟以上:',z,'中<外',sum(x[1]<x[2] for x in z),'/',len(z))
