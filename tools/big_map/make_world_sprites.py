import subprocess,numpy as np,json,sys
from PIL import Image
# name: (kind, footprint, height, extra room at the sides, frames)
S={'mountain_large':(0,9,13.5,30,1),'mountain_medium':(1,7,10.5,24,1),'mountain_small':(2,5,7,18,1),'crag':(3,3,4.2,14,1),'crag_small':(4,2,3.4,12,1),'cave':(5,7,10,30,1),'waterfall':(6,5,7.5,20,3),
'palisade_x':(7,1,2.6,12,1),'palisade_y':(8,1,2.6,12,1),'gate_post':(9,1,3.8,12,1),'guard_tower':(10,3,7,24,1),'lookout':(11,5,13.6,30,1),'granary':(12,3,6.6,34,1),
'stall_red':(13,3,2.8,20,1),'stall_blue':(14,3,2.8,20,1),'balangay_x':(15,7,4.8,14,1),'balangay_y':(16,7,4.8,14,1),'bangka_x':(17,3,1.8,30,1),'bangka_y':(18,3,1.8,30,1),
'ruin_wall':(19,1,3,14,1),'ruin_gate':(20,3,4.4,24,1),'burial_jar':(21,1,1.9,12,1),'anito':(22,1,2.2,12,1),'torch':(23,1,2.7,10,1),'boathouse':(24,5,4.2,20,1),
'rail_x':(25,1,1.4,10,1),'rail_y':(26,1,1.4,10,1),'rail_corner':(27,1,1.4,10,1),'scarecrow':(28,1,2.9,16,1),'farm_sign':(29,1,1.8,12,1)}
# Furniture for the rooms; make_gothic_art.py puts these in assets/interior.
ROOMS={'workbench':(30,2,1.5,14,1),'anvil':(31,1,1.4,14,1),'forge':(32,2,3.3,16,1),'counter':(33,5,1.7,10,1),'shelf':(34,2,2.5,12,1),'potion_table':(35,2,1.6,14,1),'saw_bench':(36,2,1.5,22,1),'fruit_crate':(37,1,1.0,12,1),'cooking_pot':(38,1,1.8,16,1)}
S.update(ROOMS)
# Houses, trees and boulders, all in the light of the rest of the world. Their
# shadows and the bare earth around them are pictures of their own, NAME_ground.
HOUSES={'kubo_0':(50,5,7.2,110,1),'kubo_1':(51,5,7.8,110,1),'kubo_2':(52,5,7.2,110,1),'player_house':(53,5,7.4,110,1)}
NATURE={'jungle_0':(60,1,5.9,150,1),'jungle_1':(61,1,5.9,150,1),'jungle_2':(62,1,5.4,150,1),'jungle_3':(63,1,5.5,150,1),'jungle_4':(66,1,6.4,150,1),'boulder_0':(64,1,1.3,44,1),'boulder_1':(65,1,1.4,44,1)}
S.update(HOUSES);S.update(NATURE)
def split(n,k,N,z,side):
    subprocess.run(['./render',str(k),'0',str(N),str(z),'o.raw',str(side),'0','split'],check=True)
    h=np.fromfile('o.raw',np.int32,4);a=np.fromfile('o.raw',np.float32,offset=16).reshape(2,h[1],h[0],4).copy()
    a[...,:3]=np.clip(a[...,:3]*1.12,0,255);meta[n]=dict(footprint=N)
    for part,end,key in ((a[0],'','anchor'),(a[1],'_ground','ground_anchor')):
        im=Image.fromarray(np.clip(part,0,255).astype(np.uint8),'RGBA')
        B=im.getchannel('A').point(lambda v:255 if v>6 else 0).getbbox();im=im.crop(B)
        im.save(f'spr/{n}{end}.png');meta[n][key]=[int(h[2]-B[0]),int(h[3]-B[1])]
meta={}
def soften(im):
    """Fade ground shadows out before the edge of the picture cuts them off."""
    a=np.array(im).astype(np.float32);h,w=a.shape[:2];y,x=np.mgrid[0:h,0:w]
    edge=np.clip(np.minimum(np.minimum(x,w-1-x),np.minimum(y,h-1-y))/22,0,1);dark=a[...,:3].max(2)<4
    a[...,3]=np.where(dark,a[...,3]*edge,a[...,3]);return Image.fromarray(a.astype(np.uint8),'RGBA')
only=sys.argv[1:]
for n,(k,N,z,side,fr) in S.items():
    if only and n not in only: continue
    if n in HOUSES or n in NATURE:
        split(n,k,N,z,side);print(n,meta[n],flush=True);continue
    for f in range(fr):
        subprocess.run(['./render',str(k),str(f),str(N),str(z),'o.raw',str(side)],check=True)
        h=np.fromfile('o.raw',np.int32,4);a=np.fromfile('o.raw',np.float32,offset=16).reshape(h[1],h[0],4)
        a[...,:3]=np.clip(a[...,:3]*1.12,0,255)
        im=Image.fromarray(np.clip(a,0,255).astype(np.uint8),'RGBA');bb=im.getchannel('A').point(lambda v:255 if v>6 else 0).getbbox()
        if f==0: B=bb
        im=im.crop(B);im=soften(im);im.save(f'spr/{n}{"_%d"%f if fr>1 else ""}.png')
        meta[n]=dict(footprint=N,anchor=[int(h[2]-B[0]),int(h[3]-B[1])],size=im.size)
    print(n,meta[n],flush=True)
import os
old=json.load(open('spr/meta.json')) if os.path.exists('spr/meta.json') else {}
old.update(meta);json.dump(old,open('spr/meta.json','w'),indent=1)
