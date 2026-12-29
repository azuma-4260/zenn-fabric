"""欠けの向き。長方形に対して欠けた面積の重心方向を数える"""
import math,sys
def rect_axis(P):
    best=None
    for (a,b),(c,d) in zip(P,P[1:]):
        L=math.hypot(c-a,d-b)
        if L<1: continue
        u=((c-a)/L,(d-b)/L); s=[x*u[0]+y*u[1] for x,y in P]; t=[-x*u[1]+y*u[0] for x,y in P]
        A=(max(s)-min(s))*(max(t)-min(t))
        if best is None or A<best[0]: sc,tc=(max(s)+min(s))/2,(max(t)+min(t))/2; best=(A,sc*u[0]-tc*u[1],sc*u[1]+tc*u[0])
    return best
def notch(P):
    if len(P)<6: return
    a=cx=cy=0
    for (x,y),(z,w) in zip(P,P[1:]): k=x*w-z*y; a+=k; cx+=(x+z)*k; cy+=(y+w)*k
    if abs(a)<1: return
    cx/=3*a; cy/=3*a; A=abs(a)/2; b=rect_axis(P)
    if not b or not 40<=A<=300: return
    f=A/b[0]
    if not .65<=f<=.93: return
    dx,dy=b[1]-cx,b[2]-cy   # 欠けの方向 = 長方形の中心 - 建物の重心
    if math.hypot(dx,dy)<.15: return
    return math.degrees(math.atan2(dy,dx))
def show(n,H):
    c=lambda t:sum(abs((h-t+180)%360-180)<=45 for h in H); N,S,E,W=c(90),c(-90),c(0),c(180)
    print(f'{n:16s} {len(H):6d}棟 南開き/北開き {S/max(N,1):.2f}  対照 東/西 {E/max(W,1):.2f}  (南{100*S/len(H):.0f}% 北{100*N/len(H):.0f}% 東{100*E/len(H):.0f}% 西{100*W/len(H):.0f}%)',flush=True)
