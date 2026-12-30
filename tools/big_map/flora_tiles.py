"""Paint the plants and ground tiles for the big map.

Replaced by tools/gothic, which paints the pictures the game uses now.
"""
import math,json,os
import numpy as np,cv2
from PIL import Image
import cairocffi as cairo
rng=np.random.default_rng(7)
Z=4
def leafart(w,h,fn,name,anchor):
    s=cairo.ImageSurface(cairo.FORMAT_ARGB32,w*Z,h*Z);c=cairo.Context(s);c.scale(Z,Z);c.set_line_cap(cairo.LINE_CAP_ROUND);fn(c)
    a=np.frombuffer(s.get_data(),np.uint8).reshape(h*Z,s.get_stride()//4,4).copy();im=Image.frombuffer('RGBa',(w*Z,h*Z),a[...,[2,1,0,3]].tobytes(),'raw','RGBa',0,1).convert('RGBA').resize((w,h),Image.BOX)
    im.save(f'spr/{name}.png');meta[name]=dict(footprint=1,anchor=anchor,size=[w,h])
meta={}
def col(c,rgb,a=1): c.set_source_rgba(*(min(1,max(0,v/255)) for v in rgb),a)
def shadow(c,x,y,rx,ry,a=.4):
    for k in range(6):
        c.save();c.translate(x,y);c.scale(rx*(1-k*.13),ry*(1-k*.13));c.arc(0,0,1,0,7);c.restore();col(c,(6,8,5),a/5);c.fill()
def frond(c,x,y,ang,L,droop,base,wid=.2):
    pts=[]
    for i in range(23):
        t=i/22;px=x+math.cos(ang)*L*t;py=y+math.sin(ang)*L*.55*t-math.sin(t*2.2)*L*.24+droop*t*t*L;pts.append((px,py))
    for side in (1,-1):
        for i in range(2,22):
            (x0,y0),(x1,y1)=pts[i-1],pts[i+0];dx,dy=x1-x0,y1-y0;d=math.hypot(dx,dy)+1e-6;t=i/22;l=L*wid*math.sin(math.pi*min(1,.12+t*.92))**.7
            nx,ny=-dy/d*side,dx/d*side;ex=x1+dx/d*l*.6+nx*l*.75;ey=y1+dy/d*l*.6+ny*l*.5+l*.45
            sh=(.62 if side*math.cos(ang)>0 else 1.05)*(.75+.4*rng.random())*(1.12-.35*droop)
            col(c,[v*sh for v in base]);c.set_line_width(1.15);c.move_to(x1,y1);c.curve_to(x1+nx*l*.4,y1+ny*l*.3,ex,ey-l*.15,ex,ey);c.stroke()
    col(c,[v*.8 for v in (120,116,60)]);c.set_line_width(.9);c.move_to(*pts[0]);[c.line_to(*p) for p in pts];c.stroke()
def palm(lean,H):
    def fn(c):
        bx,by=75,170;shadow(c,bx+10,by,30,11)
        P=[(bx+lean*(i/20)**1.7,by-H*i/20) for i in range(21)]
        for i in range(20):
            for k in range(5):
                f=(k-2)/2;w=4.2-1.8*i/20;sh=(.95-.45*f)*(.7 if i%2 else 1);col(c,[v*sh for v in (112,92,66)]);c.set_line_width(w*.45+.4);c.move_to(P[i][0]+f*w*.5,P[i][1]);c.line_to(P[i+1][0]+f*w*.5,P[i+1][1]);c.stroke()
        tx,ty=P[-1]
        A=sorted([(math.sin(a),a) for a in np.linspace(0,math.tau,13,endpoint=False)+rng.random()*.4])
        for s,a in A: frond(c,tx,ty,a,46+rng.random()*9,.42+.28*rng.random()+(.12 if s>0 else 0),(66,92,38) if s<.2 else (84,112,44))
        for k in range(4): col(c,(96,70,34));c.arc(tx-4+k*2.8,ty+4+(k%2)*2,2.4,0,7);c.fill()
    return fn
for i,(l,h) in enumerate(((16,108),(-20,120),(8,92))): leafart(150,186,palm(l,h),f'palm_{i}',[75,170])
def broad(kind):
    def fn(c):
        w,h=(130,170);bx,by=65,156;shadow(c,bx+10,by,40,15,.45)
        for dx,tw in ((0,7),(-9,4),(10,4)):
            for k in range(6):
                f=(k-2.5)/2.5;col(c,[v*(1-.45*f)*.8 for v in (92,70,48)]);c.set_line_width(tw*.35);c.move_to(bx+f*tw*.6,by);c.curve_to(bx+f*tw*.5,by-25,bx+dx*1.2+f*tw*.3,by-40,bx+dx*3+f*2,by-74);c.stroke()
        cl=[(0,-98,38,30),(-26,-78,26,20),(27,-80,27,21),(-13,-112,24,19),(15,-114,25,19),(0,-70,28,17)] if kind!=1 else [(0,-90,46,24),(-28,-76,24,16),(28,-78,26,17),(2,-108,30,17)]
        P=[]
        for (x,y,rx,ry) in cl:
            for _ in range(int(rx*ry*1.15)):
                u=rng.normal(size=3);u/=np.linalg.norm(u);r=.78+.25*rng.random()
                if u[2]<-.25: continue
                P.append((u[2]*rx*r+y*.12,bx+x+u[0]*rx*r,by+y+u[1]*ry*r,u))
        P.sort(key=lambda p:p[0]);base=((58,86,34),(70,92,36),(46,76,40))[kind]
        for z,x,y,u in P:
            lit=.42+.62*max(0,-.38*u[0]-.75*u[1]+.42*u[2])+.18*rng.random();lit*=.8+.2*min(1,(by-20-y)/80)
            col(c,[v*lit*1.18 for v in base]);c.save();c.translate(x,y);c.rotate(rng.random()*7);c.scale(2.7,1.35);c.arc(0,0,1,0,7);c.restore();c.fill()
    return fn
for k in range(3): leafart(130,170,broad(k),f'jungle_{k}',[65,156])
def bamboo(c):
    bx,by=55,150;shadow(c,bx+8,by,30,12)
    for i in range(17):
        x0=bx+rng.normal()*9;y0=by+rng.normal()*3.5;l=rng.normal()*17;H=92+rng.random()*42;q=[(x0+l*(t/14)**1.8,y0-H*t/14) for t in range(15)]
        for t in range(14):
            sh=.62+.5*rng.random();col(c,[v*sh for v in (124,132,58)]);c.set_line_width(2.1-1.0*t/14);c.move_to(*q[t]);c.line_to(*q[t+1]);c.stroke()
            if t>4:
                for _ in range(5):
                    a=rng.random()*7;L=5+rng.random()*6;sh=.6+.65*rng.random();col(c,[v*sh for v in (74,102,40)]);c.set_line_width(1.2);c.move_to(*q[t]);c.line_to(q[t][0]+math.cos(a)*L,q[t][1]+math.sin(a)*L*.5+L*.45);c.stroke()
leafart(110,162,bamboo,'bamboo',[55,150])
def banana(c):
    bx,by=50,92;shadow(c,bx+5,by,20,8)
    for k in range(5): f=(k-2)/2;col(c,[v*(1-.4*f) for v in (100,106,52)]);c.set_line_width(2);c.move_to(bx+f*3,by);c.line_to(bx+f*2,by-36);c.stroke()
    for a in sorted(np.linspace(0,math.tau,9,endpoint=False)+.3,key=math.sin): frond(c,bx,by-34,a,34,.35,(78,116,44),.17)
leafart(100,102,banana,'banana',[50,92])
def crop(base,tip,hh):
    def fn(c):
        for j in range(5):
            for i in range(5):
                x=30+(i-j)*5.2;y=26+(i+j)*2.55
                for _ in range(9):
                    a=rng.normal()*.45;H=hh*(.7+.5*rng.random());sh=.6+.55*rng.random();col(c,[v*sh for v in base]);c.set_line_width(.9);c.move_to(x+rng.normal()*1.6,y);c.line_to(x+a*7,y-H);c.stroke()
                    if tip: col(c,[v*sh for v in tip]);c.arc(x+a*7,y-H,1,0,7);c.fill()
    return fn
leafart(60,52,crop((74,112,44),None,9),'rice_green',[30,37]);leafart(60,52,crop((150,122,48),(206,166,66),13),'rice_gold',[30,37]);leafart(60,52,crop((58,96,46),(128,60,82),7),'taro',[30,37])
old=json.load(open('spr/meta.json'));old.update(meta);json.dump(old,open('spr/meta.json','w'),indent=1)

# ---- ground tiles: seamless textures, cut into diamonds -----------------------
os.makedirs('tiles',exist_ok=True)
def noise2(n,cells):
    g=rng.random((cells,cells)).astype(np.float32);g=np.pad(g,((3,3),(3,3)),mode='wrap');k=n/cells
    b=cv2.resize(g,(int(round((cells+6)*k)),)*2,interpolation=cv2.INTER_CUBIC);o=int(round(3*k));return b[o:o+n,o:o+n]
def fbm(n,c0,oct=5,gain=.55):
    s=0;a=1;t=0
    for o in range(oct): s=s+a*noise2(n,c0*2**o);t+=a;a*=gain
    return s/t
yy,xx=np.mgrid[0:80,0:160].astype(np.float32);U=((xx+.5)/80+(yy+.5)/40)/2-.5;V_=((yy+.5)/40-(xx+.5)/80)/2+.5-0 # in 0..1 across a tile
mask=np.clip((1.0-(abs(xx+.5-80)/80+abs(yy+.5-40)/40))*45+1.2,0,1)
def cut(tex,name,count=6):
    n=tex.shape[0]
    for i in range(count):
        ou,ov=rng.integers(0,n,2);u=((U*n/3+ou)%n).astype(np.float32);v=((V_*n/3+ov)%n).astype(np.float32)
        im=cv2.remap(tex.astype(np.float32),u,v,cv2.INTER_LINEAR,borderMode=cv2.BORDER_WRAP)
        Image.fromarray(np.dstack((np.clip(im,0,255),mask*255)).astype(np.uint8),'RGBA').save(f'tiles/{name}_{i}.png')
n=384
def lerp(a,b,t): return np.array(a)*(1-t[...,None])+np.array(b)*t[...,None]
f=fbm(n,6);g=fbm(n,40,3);h=fbm(n,90,2)
cut(lerp((132,112,76),(170,148,104),f)*(.72+.55*g[...,None])*(.85+.3*h[...,None]),'sand')
gr=lerp((30,40,18),(58,70,30),np.clip(f*1.4-.2,0,1))*(.45+1.1*h[...,None])*(.8+.4*g[...,None]);cut(gr,'grass',8)
cut(lerp((22,32,14),(44,52,22),f)*(.4+1.15*h[...,None]),'jungle_floor')
cut(lerp((70,52,34),(104,80,54),f)*(.62+.7*g[...,None])*(.85+.3*h[...,None]),'road')
cut(lerp((62,58,52),(108,102,90),f)*(.45+1.05*g[...,None]),'rock')
cut(lerp((58,50,38),(92,82,62),f)*(.6+.75*g[...,None]),'plaza')
# paddies: rows follow one grid axis
row=(np.sin(np.arange(n)*2*math.pi*18/n)*.5+.5).astype(np.float32)[None].repeat(n,0)
cut(lerp((40,28,18),(86,62,40),row)*(.65+.6*h[...,None]),'field_soil',4)
cut(lerp((30,46,42),(58,82,70),f)*(.75+.45*g[...,None]),'paddy',4)
# planks across the walking direction
def planks(name,ax):
    a=np.arange(n);t=(a*24//n);tone=(.72+.45*rng.random(64))[t];gap=((a*24/n)%1<.12)
    im=np.ones((n,n))*tone[None]*np.where(gap,.35,1)[None];im=im*(.7+.5*cv2.resize(rng.random((12,190)).astype(np.float32),(n,n)));im=im if ax else im.T
    cut(np.array((118,86,54))*im[...,None],name,3)
planks('dock_x',1);planks('dock_y',0)
# water in three looping frames
def waves(name,deep,light,foam,amp,cells,extra=None):
    base=fbm(n,cells,3);W=[noise2(n,cells*3) for _ in range(3)];ou=rng.integers(0,n,(4,2))
    for fr in range(3):
        ph=fr*2*math.pi/3;s=sum(np.sin(2*math.pi*(w*2.0)+ph+k*2.1) for k,w in enumerate(W))/3
        t=np.clip(base*.75+amp*s*.35+.1,0,1);im=lerp(deep,light,t);cr=np.clip((abs(s)<.045)*1.0,0,1);cr=cv2.GaussianBlur(cr.astype(np.float32),(0,0),1.1);im=im+foam*cr[...,None]*np.array((.85,1,1))
        if extra is not None: im=extra(im)
        for i in range(4):
            u=((U*n/3+ou[i,0])%n).astype(np.float32);v=((V_*n/3+ou[i,1])%n).astype(np.float32);q=cv2.remap(im.astype(np.float32),u,v,cv2.INTER_LINEAR,borderMode=cv2.BORDER_WRAP)
            Image.fromarray(np.dstack((np.clip(q,0,255),mask*255)).astype(np.uint8),'RGBA').save(f'tiles/{name}_{i}_f{fr}.png')
waves('sea_deep',(10,34,52),(20,60,82),26,.9,5);waves('sea',(14,60,78),(30,98,112),40,.9,5);waves('sea_shallow',(34,108,112),(78,150,140),60,1,5)
cor=fbm(n,22,3);cm=np.clip((cor-.56)*14,0,1);hue=noise2(n,30);cc=lerp((140,66,84),(150,120,60),np.clip(hue*1.4-.2,0,1))*(.5+.8*h[...,None])
waves('reef',(20,78,92),(44,122,124),40,.9,5,lambda im: im*(1-.62*cm[...,None])+cc*.62*cm[...,None])
waves('river',(16,54,62),(44,96,98),70,1,6)
print(len(os.listdir('tiles')))
