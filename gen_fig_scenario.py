import math,sys,json,csv
from collections import defaultdict
W,H=1300,600
F='font-family="Arial, Helvetica, sans-serif"'
o=[];a=o.append
def T(x,y,s,sz=13,w="normal",anc="middle",fill="#222",st=""):
    a(f'<text x="{x:.1f}" y="{y:.1f}" {F} font-size="{sz}" font-weight="{w}" text-anchor="{anc}" fill="{fill}"'+(f' font-style="{st}"' if st else '')+f'>{s}</text>')
def R(x,y,w,h,fill,stroke="#333",sw=1.5,rx=6,dash=""):
    a(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"'+(f' stroke-dasharray="{dash}"' if dash else '')+'/>')
def P(pts,c="#222",w=2,dash=""):
    a('<polyline points="%s" fill="none" stroke="%s" stroke-width="%s"%s/>'%(" ".join(f"{x:.1f},{y:.1f}" for x,y in pts),c,w,(f' stroke-dasharray="{dash}"' if dash else '')))
def head(x,y,ang,c="#222",s=10):
    p=[(x,y),(x-s*math.cos(ang-.4),y-s*math.sin(ang-.4)),(x-s*math.cos(ang+.4),y-s*math.sin(ang+.4))]
    a('<polygon points="%s" fill="%s"/>'%(" ".join(f"{px:.1f},{py:.1f}" for px,py in p),c))
def arrow(pts,c="#222",w=2,dash="",s=10):
    (x0,y0),(x1,y1)=pts[-2],pts[-1]; ang=math.atan2(y1-y0,x1-x0)
    q=pts[:-1]+[(x1-s*0.8*math.cos(ang),y1-s*0.8*math.sin(ang))]
    P(q,c,w,dash); head(x1,y1,ang,c,s)
def box(x,y,w,h,title,lines,fill,stroke="#333",tsz=14,lsz=11.5,sw=1.6,tcol="#222"):
    R(x,y,w,h,fill,stroke,sw,7)
    T(x+w/2,y+22,title,tsz,"bold",fill=tcol)
    for i,l in enumerate(lines): T(x+w/2,y+42+i*16,l,lsz,fill="#333")
a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">')
a(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
BLUE="#1f5f9e"; ORANGE="#d4740f"; RED="#b22222"; PURPLE="#6a3d9a"
# usage: gen_fig_scenario.py out.svg placements.csv results.json
RES=json.load(open(sys.argv[3]))
rows=list(csv.DictReader(open(sys.argv[2])))
RED="#b22222"; OK="#2e7d32"
SC={"DE":"#59656f","FR":"#3f8f5a","GB":"#c08a2e"}
# ---------- panel (a): scenario ----------
T(15,22,"(a) Scenario",15,"bold",anc="start")
# EU perimeter
R(30,40,505,330,"none","#1f5f9e",1.6,14,"8,5"); T(520,60,"EU jurisdiction perimeter",12,"bold",anc="end",fill="#1f5f9e",st="italic")
box(45,170,120,62,"Users",["Frankfurt"],"#ffffff","#333",tsz=13.5,lsz=12)
def site(x,y,name,lines,col):
    R(x,y,190,86,"#ffffff",col,2,7); T(x+95,y+22,name,14,"bold",fill=col)
    for i,l in enumerate(lines): T(x+95,y+42+i*16,l,11.5,fill="#333")
site(330,72,"DE (local)",["372 gCO₂eq/kWh mean","24 MW · PUE 1.25"],SC["DE"])
R(330,220,190,118,"#ffffff",SC["FR"],2,7); T(425,242,"FR",14,"bold",fill=SC["FR"])
for i,l in enumerate(["64 gCO₂eq/kWh mean","20 MW · PUE 1.30","Water 1.2 to 2.2 m³/MWh","Permit 500 m³/day"]):
    T(425,262+i*16,l,11.5,w=("bold" if i==3 else "normal"),fill=("#a0620a" if i>=2 else "#333"))
site(330,400,"GB (outside EU)",["226 gCO₂eq/kWh mean","20 MW · PUE 1.20"],SC["GB"])
# links
P([(165,190),(330,115)],"#333",2.2); T(240,140,"RTT 0.5 ms",12,"bold")
P([(165,212),(330,279)],"#333",2.2); T(322,296,"650 km · RTT 6.8 ms",12,"bold",anc="end"); T(322,311,"400 Gb/s",11.5,anc="end")
P([(130,232),(180,330)],"#333",2.2); P([(180,330),(330,445)],"#333",2.2,"6,4")
T(45,405,"900 km · RTT 9.3 ms",12,"bold",anc="start"); T(45,420,"400 Gb/s",11.5,anc="start"); T(45,435,"submarine segment dashed",11,anc="start",st="italic",fill="#555")
# workload key
R(30,500,505,92,"#f7f7f7","#999",1.2,6)
T(45,520,"Workloads (one week, 1,260 workload-hours)",12.5,"bold",anc="start")
for i,l in enumerate(["3 inference services: 4 MW, 100 Gb/s, RTT ≤ 5 ms, EU-only",
                      "2 training jobs, all week: 8 MW, 150 Gb/s; one EU-only",
                      "6 batch jobs per day: 2 MW, 50 Gb/s, 10 h within 24 h; half EU-only"]):
    T(45,540+i*17,l,11.5,anc="start",fill="#333")
# ---------- panel (b): placements from the solved schedules ----------
X=575; T(X,22,"(b) Where each schedule places the work",15,"bold",anc="start")
POL=[("carbon","Carbon-only"),("network","Network-aware"),("fsor","FSOR")]
GR=[("inference",1,"Inference (EU-only)"),("training",1,"Training, EU-only"),("training",0,"Training, unrestricted"),
    ("batch",1,"Batch, EU-only"),("batch",0,"Batch, unrestricted")]
cnt=defaultdict(int); lat=defaultdict(int); jur=defaultdict(int); water=defaultdict(float)
for r in rows:
    k=(r["policy"],r["class"],int(r["eu_only"])); cnt[k+(r["site"],)]+=1
    lat[k]+=1-int(r["rtt_ok"]); jur[k]+=1-int(r["jurisdiction_ok"])
    if r["site"]=="FR": water[(r["policy"],int(r["slot"])//24)]+=float(r["water_m3"])
LW=175; CW=170; cx0=X+LW
for j,(p,name) in enumerate(POL):
    x=cx0+j*CW; T(x+CW/2-5,52,name,13.5,"bold"); T(x+CW/2-5,69,f'{RES[p]["emissions_t"]:,.0f} tCO₂eq',12,fill="#444")
RH=56; y0=82
for i,(c,eu,label) in enumerate(GR):
    y=y0+i*RH
    if i%2==0: R(X-5,y,LW+3*CW,RH,"#f4f6f8","none",0,0)
    T(X,y+33,label,12.5,anc="start")
    for j,(p,_) in enumerate(POL):
        x=cx0+j*CW+8; bw=CW-26; tot=sum(cnt[(p,c,eu,s)] for s in SC); xx=x
        for s in SC:
            n=cnt[(p,c,eu,s)]
            if not n: continue
            w=bw*n/tot; R(xx,y+10,w,22,SC[s],"#ffffff",1,3)
            if w>28: T(xx+w/2,y+26,s,11.5,"bold",fill="#ffffff")
            xx+=w
        v=[]
        if lat[(p,c,eu)]: v.append(f"latency ✗ {lat[(p,c,eu)]} h")
        if jur[(p,c,eu)]: v.append(f"jurisdiction ✗ {jur[(p,c,eu)]} h")
        T(x+bw/2,y+49,", ".join(v) if v else "✓",11 if v else 15,"bold",fill=RED if v else OK)
# shared constraints rows
y=y0+5*RH+6; P([(X-5,y-3),(X+LW+3*CW-5,y-3)],"#999",1)
T(X,y+22,"FR water, worst day",12.5,anc="start"); T(X,y+38,"(permit 500 m³/day)",11,anc="start",fill="#555",st="italic")
T(X,y+70,"Optical link overload",12.5,anc="start")
for j,(p,_) in enumerate(POL):
    x=cx0+j*CW+8+(CW-26)/2
    days=[water[(p,d)] for d in range(7)]; mx=max(days); over=sum(1 for d in days if d>500+1e-6)
    col=RED if over else OK
    T(x,y+22,f"{mx:,.0f} m³",12,"bold",fill=col); T(x,y+38,f"{over} of 7 days over" if over else "all days within",11,fill=col)
    lo=RES[p]["link_overload_slot_sites"]
    T(x,y+70,f"{lo} site-hours" if lo else "none",12,"bold" if lo else "normal",fill=RED if lo else OK)
# legend
ly=y+100
for k,s in enumerate(SC):
    R(X+k*120,ly,16,14,SC[s],"none",0,3); T(X+k*120+22,ly+12,s,12,anc="start")
T(X+360,ly+12,"bar width = share of the group's workload-hours",11,anc="start",fill="#555",st="italic")
a('</svg>')
open(sys.argv[1],'w').write('\n'.join(o))
