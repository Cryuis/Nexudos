/* Renders the big-map scenery sprites in the game's own isometric angle.
 *
 *   gcc -O3 -march=native -ffast-math -fopenmp scenery_render.c -lm -o render
 *   ./render <sprite> <frame> out.raw     (see make_world_sprites.py)
 *
 * One world unit is one tile: x runs down-right, y runs down-left, z is up.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct { float x, y, z; } V;
static V v(float x, float y, float z) { V r = {x, y, z}; return r; }
static V add(V a, V b) { return v(a.x+b.x, a.y+b.y, a.z+b.z); }
static V sub(V a, V b) { return v(a.x-b.x, a.y-b.y, a.z-b.z); }
static V mul(V a, float k) { return v(a.x*k, a.y*k, a.z*k); }
static float dot(V a, V b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
static float len(V a) { return sqrtf(dot(a,a)); }
static V norm(V a) { return mul(a, 1/(len(a)+1e-9f)); }
static float cl(float x, float a, float b) { return x<a?a:x>b?b:x; }
static float mix(float a, float b, float t) { return a+(b-a)*t; }
static float sst(float a, float b, float x) { x=cl((x-a)/(b-a),0,1); return x*x*(3-2*x); }
static float hash(int x, int y, int z) {
  unsigned h = x*374761393u + y*668265263u + z*2147483647u; h=(h^(h>>13))*1274126177u; return ((h^(h>>16))&0xffffff)/16777215.f; }
static float noise(V p) {
  int x=floorf(p.x),y=floorf(p.y),z=floorf(p.z); float a=p.x-x,b=p.y-y,c=p.z-z;
  a=a*a*(3-2*a); b=b*b*(3-2*b); c=c*c*(3-2*c);
  #define H(i,j,k) hash(x+i,y+j,z+k)
  return mix(mix(mix(H(0,0,0),H(1,0,0),a),mix(H(0,1,0),H(1,1,0),a),b),mix(mix(H(0,0,1),H(1,0,1),a),mix(H(0,1,1),H(1,1,1),a),b),c); }
static float fbm(V p, int n) { float s=0,a=.5; for(int i=0;i<n;i++){ s+=a*noise(p); p=mul(p,2.03f); p.x+=17; a*=.5; } return s; }
static float ridge(V p, int n) { float s=0,a=.55; for(int i=0;i<n;i++){ float t=1-fabsf(2*noise(p)-1); s+=a*t*t; p=mul(p,2.1f); p.y+=9; a*=.5; } return s; }

enum { ROCK, WOOD, BARK, THATCH, DARK, WATER, RED, CREAM, OCHRE, BLUE, SAIL, STONE, CLAY, GOLD, BAMBOO, ROPE };
static float best; static int bestm;
#pragma omp threadprivate(best, bestm)
static void put(float d, int m) { if (d<best) { best=d; bestm=m; } }
static float box(V p, V c, V h) { p=sub(p,c); V q=v(fabsf(p.x)-h.x,fabsf(p.y)-h.y,fabsf(p.z)-h.z);
  return len(v(fmaxf(q.x,0),fmaxf(q.y,0),fmaxf(q.z,0)))+fminf(fmaxf(q.x,fmaxf(q.y,q.z)),0); }
static float cap(V p, V a, V b, float r) { V pa=sub(p,a),ba=sub(b,a); float h=cl(dot(pa,ba)/dot(ba,ba),0,1); return len(sub(pa,mul(ba,h)))-r; }
/* upright pointed log */
static float log_(V p, float x, float y, float h, float r) { p.x-=x; p.y-=y; float d=sqrtf(p.x*p.x+p.y*p.y);
  float rr = p.z>h-.35f ? r*cl((h-p.z)/.35f,0,1) : r; return fmaxf((d-rr)*.7f, fmaxf(-p.z,p.z-h)); }
/* gabled roof: ridge along x (dir 0) or y (dir 1); c = middle of the eaves */
static float roof(V p, V c, float half, float run, float rise, int dir) { p=sub(p,c); if(dir){float t=p.x;p.x=p.y;p.y=t;}
  float s=rise/run, d=(p.z-(rise-fabsf(p.y)*s))/sqrtf(1+s*s); d=fabsf(d+.10f)-.10f; return fmaxf(d, fmaxf(fabsf(p.x)-half, -p.z-.05f)); }
/* pyramid roof */
static float pyr(V p, V c, float run, float rise) { p=sub(p,c); float s=rise/run; float m=fmaxf(fabsf(p.x),fabsf(p.y));
  return fmaxf((p.z-(rise-m*s))/sqrtf(1+s*s), -p.z); }

static int kind, frame; static float N; static float LX,LY; 
/* A cluster of faceted crags. Outside its base the height is far below ground. */
static float peak(V p, float c, float R, float H, int seed) {
  float dx=p.x-c, dy=p.y-c, r=fmaxf(sqrtf(dx*dx+dy*dy),.9f*fmaxf(fabsf(dx),fabsf(dy)))/R;
  float edge=1.0f+.16f*(noise(v(p.x*.9f+seed,p.y*.9f,7))-.6f); if(r>edge) return -9;
  float wx=.35f*(noise(v(p.x*.8f,p.y*.8f,seed))-.5f), wy=.35f*(noise(v(p.x*.8f,p.y*.8f,seed+40))-.5f);
  float h=0; int n=R>3.6f?20:R>2?12:7;
  for(int i=0;i<n;i++){ float a=i*2.4f+seed, q=i?sqrtf((i+.3f)/n)*.74f:.0f; float cx=c+cosf(a)*q*R-.12f*R*(i==0), cy=c+sinf(a)*q*R-.12f*R*(i==0);
    float top=H*(i?(.5f+.5f*hash(i,seed,1))*(1.12f-1.05f*q):1), slope=H/R*(1.55f+.8f*hash(i,seed,2)); float X=p.x-cx+wx,Y=p.y-cy+wy,m=-9;
    int sides=5+(i&1); for(int k=0;k<sides;k++){ float t=6.2832f*(k+.5f*hash(i,k,seed))/sides; float tilt=.65f+.8f*hash(k,i,seed+3); m=fmaxf(m,(X*cosf(t)+Y*sinf(t))*tilt);} 
    float b=.16f*(1+hash(i,seed,9))*fminf(1,R/3); h=fmaxf(h,top-(sqrtf(fmaxf(m,0)*fmaxf(m,0)+b*b*4)-b*1.2f)*slope); }
  float drop=cl((edge-r)*R/.55f,0,1); h=fminf(h,H*1.05f)*powf(drop,.55f);
  float g=ridge(v(p.x*1.25f+seed,p.y*1.25f,h*.35f),4)-.42f; h+=g*.55f*drop*fminf(1,H/5);
  float k=.9f,f=h*k,st=floorf(f)+powf(f-floorf(f),2.4f); h=mix(h,st/k,.22f);
  return fmaxf(h,.03f); }
static void boat(V p, float cx, float cy, int dir, float L, int sail) {
  p.x-=cx; p.y-=cy; if(dir){float t=p.x;p.x=p.y;p.y=t;}
  float u=p.x/L, up=.35f+1.15f*u*u*u*u+.25f*u*u, w=.52f*sqrtf(cl(1-u*u,0,1))+.015f;
  float hull=fmaxf(fabsf(p.y)-w*cl((p.z+.25f)/.6f,.25f,1), fmaxf(-p.z-.1f,p.z-up)); hull=fmaxf(hull,fabsf(p.x)-L);
  float hole=fmaxf(fabsf(p.y)-w+.13f, fmaxf(.22f+.2f*u*u-p.z, fabsf(p.x)-L*.86f)); put(fmaxf(hull,-hole)*.5f,WOOD);
  for(int s=-1;s<=1;s+=2){ put(cap(p,v(-L*.62f,s*1.35f,.06f),v(L*.62f,s*1.35f,.06f),.07f),BAMBOO);
    for(int k=-1;k<=1;k++) put(cap(p,v(k*L*.4f,0,.52f),v(k*L*.4f,s*1.35f,.1f),.045f),BAMBOO); }
  for(int k=-2;k<=2;k++) put(box(p,v(k*L*.27f,0,.36f),v(.09f,.42f,.03f)),WOOD);
  if(sail){ put(cap(p,v(0,0,.2f),v(0,0,4.3f),.06f),BARK);
    float z=cl((p.z-1.1f)/2.9f,0,1), belly=.45f*sinf(3.14f*z); float hw=mix(1.35f,.95f,z);
    put(fmaxf(fmaxf(fabsf(p.y-.12f-belly)-.03f, fabsf(p.x)-hw), fabsf(p.z-2.55f)-1.45f)*.7f, SAIL);
    put(cap(p,v(-1.45f,.12f,1.08f),v(1.45f,.12f,1.08f),.05f),BAMBOO); put(cap(p,v(-1.05f,.12f,4.0f),v(1.05f,.12f,4.0f),.05f),BAMBOO); }
  else if(sail==0){ float r=sqrtf(p.y*p.y+(p.z-.45f)*(p.z-.45f)); put(fmaxf(fabsf(r-.55f)-.03f,fmaxf(fabsf(p.x)-L*.3f,.5f-p.z)),THATCH);} }
static void wall_logs(V p, int along_y) { for(int i=0;i<4;i++){ float t=-.375f+.25f*i; float h=2.05f+.22f*hash(i,kind,5);
    put(log_(p, along_y?0:t, along_y?t:0, h,.135f), BARK);} 
  for(int k=0;k<2;k++){ float z=.65f+.95f*k; put(along_y?cap(p,v(.13f,-.5f,z),v(.13f,.5f,z),.05f):cap(p,v(-.5f,.13f,z),v(.5f,.13f,z),.05f),ROPE);} }
static void legs(V p, float c, float w, float h, float r) { for(int i=0;i<4;i++){ float sx=i&1?1:-1, sy=i&2?1:-1; put(cap(p,v(c+sx*w,c+sy*w,0),v(c+sx*w*.86f,c+sy*w*.86f,h),r),BARK);} 
  for(int k=0;k<(int)(h/1.5f);k++){ float z=.4f+1.5f*k,z2=z+1.2f; float a=w*mix(1,.86f,z/h),b=w*mix(1,.86f,z2/h);
   put(cap(p,v(c+a,c-a,z),v(c+b,c+b,z2),r*.45f),BAMBOO); put(cap(p,v(c-a,c+a,z),v(c+b,c+b,z2),r*.45f),BAMBOO); 
   put(cap(p,v(c+a,c+a,z),v(c+b,c-b,z2),r*.45f),BAMBOO); put(cap(p,v(c+a,c+a,z),v(c-b,c+b,z2),r*.45f),BAMBOO);} }
static void rail(V p, float c, float w, float z) { for(int k=0;k<2;k++){ float y=z+.32f+.32f*k; 
   put(cap(p,v(c-w,c+w,y),v(c+w,c+w,y),.045f),BAMBOO); put(cap(p,v(c+w,c-w,y),v(c+w,c+w,y),.045f),BAMBOO); put(cap(p,v(c-w,c-w,y),v(c+w,c-w,y),.045f),BAMBOO); put(cap(p,v(c-w,c-w,y),v(c-w,c+w,y),.045f),BAMBOO);} }

#define GN 900
static float GH[GN][GN], GB[GN][GN], gscale, gorg;
static float grid(float (*g)[GN], float x, float y) { x=(x-gorg)*gscale; y=(y-gorg)*gscale; int i=x, j=y;
  if(x<0||y<0||i>=GN-1||j>=GN-1) return -9; float a=x-i,b=y-j; float q=g[j][i],r=g[j][i+1],s=g[j+1][i],t=g[j+1][i+1];
  if(fminf(fminf(q,r),fminf(s,t))<-5) return a<.5f?(b<.5f?q:s):(b<.5f?r:t); return mix(mix(q,r,a),mix(s,t,a),b); }
static float ground_height(V p) { float c=(N-1)/2; 
  if(kind<3){ float H[3]={11.5f,8.8f,6.f}; return peak(p,c,N/2+.35f,H[kind],kind+1); }
  if(kind<5) return peak(p,c,N/2+.3f,kind==3?3.5f:2.5f,kind+4);
  if(kind==5) { float h=peak(p,c,N/2+.35f,8.6f,11); float gx=fabsf(p.x-c+.3f), gy=p.y-(N-1.9f); if(gy>0&&gx<1.7f) h=h<-5?h:fminf(h,.03f+5*sst(1.15f,1.7f,gx)); return h; }
  /* a spring breaking out of the rock halfway up and falling to the front */
  float back=c-.1f, pk=peak(p,c-.35f,N/2+.25f,7.4f,24), ch=fabsf(p.x-c)-.85f, front=N-1.75f;
  float lip=3.5f+.25f*noise(v(p.x*3,2,5)), bed=p.y<front?lip-.25f*(p.y-back)/(front-back):lip*cl(1-(p.y-front)/.55f,0,1)-.25f;
  if(ch<.35f&&p.y>back&&p.y<N-.5f){ float side=fmaxf(pk,fmaxf(.02f,bed)+.5f); return mix(side,fmaxf(bed,.16f),sst(.3f,-.05f,ch)); } return pk; }
static void build_grid(void) { gorg=-2; gscale=(GN-1)/(N+3); 
  #pragma omp parallel for schedule(dynamic,8)
  for(int j=0;j<GN;j++) for(int i=0;i<GN;i++) { float h=ground_height(v(gorg+i/gscale,gorg+j/gscale,0)); GH[j][i]=h<.14f?-9:h; }
  int R=(int)(.8f*gscale); static float T[GN][GN];
  #pragma omp parallel for
  for(int j=0;j<GN;j++) for(int i=0;i<GN;i++){ float a=0;int n=0; for(int k=-R;k<=R;k+=3){int q=i+k; if(q>=0&&q<GN){a+=fmaxf(GH[j][q],0);n++;}} T[j][i]=a/n; }
  #pragma omp parallel for
  for(int j=0;j<GN;j++) for(int i=0;i<GN;i++){ float a=0;int n=0; for(int k=-R;k<=R;k+=3){int q=j+k; if(q>=0&&q<GN){a+=T[q][i];n++;}} GB[j][i]=a/n; } }
#define HF fminf((p.z-grid(GH,p.x,p.y))*.2f,.14f)
static float map(V p) {
  best=1e9; float c=(N-1)/2;
  switch(kind) {
  case 0: case 1: case 2: case 3: case 4: put(HF,ROCK); break;
  case 5: { float x=c-.3f, gy=N-1.9f; float hole=cap(p,v(x,c,.5f),v(x,gy+2,.5f),1.05f); put(fmaxf(HF,-hole*.8f),ROCK); if(p.y<gy-.25f) put(hole<0?.02f:.05f+hole,DARK);
     for(int s=-1;s<=1;s+=2) put(cap(p,v(x+s*1.12f,gy+.1f,0),v(x+s*1.0f,gy+.1f,1.75f),.12f),BARK); put(cap(p,v(x-1.4f,gy+.1f,1.8f),v(x+1.4f,gy+.1f,1.8f),.13f),BARK); } break;
  case 6: { put(HF,ROCK); float ch=fabsf(p.x-c)-.95f; ch+=.1f; if(ch<.05f&&p.y>c-.1f&&p.y<N-.5f){ float w=grid(GH,p.x,p.y)+.12f; put(fmaxf(fminf((p.z-w)*.2f,.14f),ch),WATER);} } break;
  case 7: wall_logs(p,0); break;
  case 8: wall_logs(p,1); break;
  case 9: put(log_(p,0,0,3.5f,.24f),BARK); for(int k=0;k<4;k++) put(fmaxf(fabsf(len(v(p.x,p.y,0))-.25f)-.05f,fabsf(p.z-.8f-k*.6f)-.05f),k&1?RED:CREAM);
     put(box(p,v(.02f,.27f,2.15f),v(.2f,.02f,.7f)),RED); put(box(p,v(.02f,.285f,2.4f),v(.13f,.02f,.13f)),CREAM); break;
  case 10: { legs(p,c,1.05f,3.6f,.12f); put(box(p,v(c,c,3.6f),v(1.2f,1.2f,.08f)),WOOD); rail(p,c,1.12f,3.65f); 
     for(int i=0;i<4;i++) put(cap(p,v(c+(i&1?1:-1)*1.0f,c+(i&2?1:-1)*1.0f,3.6f),v(c+(i&1?1:-1)*1.0f,c+(i&2?1:-1)*1.0f,5.2f),.07f),BARK); put(pyr(p,v(c,c,5.0f),1.65f,1.5f)*.8f,THATCH); } break;
  case 11: { legs(p,c,1.55f,8.6f,.15f); for(int f=0;f<3;f++){ float z=3.2f+f*2.7f,w=1.62f-.1f*f; put(box(p,v(c,c,z),v(w,w,.09f)),WOOD); rail(p,c,w-.06f,z);} 
     put(box(p,v(c,c,9.2f),v(1.0f,1.0f,.65f)),WOOD); put(pyr(p,v(c,c,9.8f),2.05f,2.3f)*.8f,THATCH); put(cap(p,v(c,c,12),v(c,c,13.1f),.05f),BARK); put(box(p,v(c+.42f,c,12.7f),v(.4f,.02f,.24f)),RED);
     put(cap(p,v(c+2.0f,c+1.2f,0),v(c+1.55f,c+1.2f,3.2f),.05f),BAMBOO); put(cap(p,v(c+2.0f,c+.75f,0),v(c+1.55f,c+.75f,3.2f),.05f),BAMBOO); for(int k=1;k<9;k++){float t=k/9.f; put(cap(p,v(c+2.0f-.45f*t,c+.75f,3.2f*t),v(c+2.0f-.45f*t,c+1.2f,3.2f*t),.03f),BAMBOO);} } break;
  case 12: { legs(p,c,1.15f,1.5f,.15f); for(int i=0;i<4;i++){float sx=i&1?1:-1,sy=i&2?1:-1; V q=sub(p,v(c+sx*1.05f,c+sy*1.05f,1.25f)); put(fmaxf(sqrtf(q.x*q.x+q.y*q.y)-.34f,fabsf(q.z)-.06f),WOOD);} 
     put(box(p,v(c,c,2.35f),v(1.3f,1.3f,.85f)),BAMBOO); put(box(p,v(c,c+1.31f,2.3f),v(.32f,.03f,.55f)),DARK); put(pyr(p,v(c,c,3.0f),2.05f,3.1f)*.8f,THATCH); } break;
  case 13: case 14: { float w=.95f; for(int i=0;i<4;i++){float sx=i&1?1:-1,sy=i&2?1:-1; put(cap(p,v(c+sx*w,c+sy*w,0),v(c+sx*w,c+sy*w,1.75f+(sy<0?.55f:0)),.06f),BAMBOO);} 
     float zz=2.05f-.29f*(p.y-c)-.12f*cosf((p.x-c)*3.3f); put(fmaxf(fabsf(p.z-zz)-.035f,fmaxf(fabsf(p.x-c)-1.15f,fabsf(p.y-c)-1.2f))*.7f,kind==13?RED:BLUE);
     put(box(p,v(c,c+.35f,.55f),v(.85f,.42f,.06f)),WOOD); put(box(p,v(c,c+.35f,.27f),v(.75f,.34f,.27f)),WOOD);
     for(int i=0;i<7;i++){ V q=v(c-.7f+.23f*i,c+.22f+.25f*(i%2),.7f); put(len(sub(p,q))-.12f,i%3==0?OCHRE:i%3==1?RED:CLAY);} } break;
  case 15: boat(p,c,c,0,3.1f,1); break;
  case 16: boat(p,c,c,1,3.1f,1); break;
  case 17: boat(p,c,c,0,1.75f,0); break;
  case 18: boat(p,c,c,1,1.75f,0); break;
  case 19: { float h=2.6f*(.5f+.5f*noise(v(2.1f,p.x*2.5f+3,p.y*2.5f))); put(box(p,v(0,0,h/2),v(.46f,.46f,h/2))-.03f*noise(mul(p,6)),STONE);} break;
  case 20: { for(int s=-1;s<=1;s+=2){ put(box(p,v(c+s*1.05f,c,1.6f),v(.42f,.42f,1.6f)),STONE); put(box(p,v(c+s*1.05f,c,3.2f),v(.52f,.52f,.13f)),STONE);} put(box(p,v(c-.25f,c,3.65f),v(1.35f,.42f,.32f)),STONE);
     put(box(p,v(c+.2f,c+1.1f,.2f),v(.5f,.3f,.2f)),STONE); put(box(p,v(c-1.1f,c-1.0f,.55f),v(.35f,.35f,.55f)),STONE);} break;
  case 21: { float z=p.z; float r=z<.12f?.2f:.42f*sqrtf(cl(1-powf((z-.55f)/.62f,2),0,1)); r=fmaxf(r,z>1.0f&&z<1.2f?.24f:.16f); put(fmaxf((len(v(p.x,p.y,0))-r)*.6f,fmaxf(z-1.22f,-z)),CLAY);
     put(cap(p,v(0,0,1.25f),v(0,0,1.3f),.2f),CLAY); put(len(sub(p,v(0,0,1.55f)))-.1f,CLAY);} break;
  case 22: { put(box(p,v(0,0,.18f),v(.36f,.36f,.18f)),WOOD); put(cap(p,v(0,0,.5f),v(0,0,1.15f),.24f),WOOD); put(len(sub(p,v(0,0,1.68f)))-.27f,WOOD);
     for(int s=-1;s<=1;s+=2){ put(cap(p,v(s*.24f,.02f,1.2f),v(s*.33f,.2f,.85f),.08f),WOOD); put(cap(p,v(s*.33f,.2f,.85f),v(0,.3f,.8f),.08f),WOOD); put(cap(p,v(s*.17f,.1f,.4f),v(s*.26f,.34f,.78f),.1f),WOOD); put(cap(p,v(s*.26f,.34f,.78f),v(s*.2f,.36f,.35f),.09f),WOOD);
       put(len(sub(p,v(s*.1f,.23f,1.72f)))-.05f,CREAM);} put(fmaxf(len(v(p.x,p.y,0))-.29f,fabsf(p.z-1.86f)-.05f),RED);} break;
  case 23: { put(cap(p,v(0,0,0),v(0,0,1.7f),.07f),BARK); put(fmaxf(len(v(p.x,p.y,0))-.05f-.1f*(p.z-1.5f),fabsf(p.z-1.75f)-.2f),CLAY); V q=sub(p,v(0,0,2.1f)); q.z*=.55f; put(len(q)-.13f,GOLD);} break;
  case 24: { put(box(p,v(c,c,.9f),v(1.35f,2.0f,.06f)),WOOD); for(int i=0;i<4;i++) put(cap(p,v(c+(i&1?1.2f:-1.2f),c+(i&2?1.8f:-1.8f),0),v(c+(i&1?1.2f:-1.2f),c+(i&2?1.8f:-1.8f),2.4f),.08f),BARK);
     put(roof(p,v(c,c,2.35f),2.35f,1.85f,1.35f,1)*.8f,THATCH); for(int i=0;i<3;i++) put(cap(p,v(c-.8f+.8f*i,c-1.2f,1.1f),v(c-.8f+.8f*i,c+1.2f,1.1f),.13f),i==1?OCHRE:CREAM);} break;
  }
  return best; }

static const float COL[16][3]={{136,132,120},{104,70,42},{74,50,33},{112,92,54},{8,7,7},{120,164,172},{128,34,26},{186,166,126},{170,112,40},{38,74,92},{178,158,118},{104,106,98},{140,74,46},{255,176,64},{134,112,66},{120,100,66}};
int main(int argc, char **argv) {
  kind=atoi(argv[1]); frame=atoi(argv[2]); N=atof(argv[3]); float zmax=atof(argv[4]); int SS=3; float side=atof(argv[6]);
  /* canvas around the footprint, in game pixels */
  int left=(int)(N*25+side), right=left, up=(int)(zmax*30.6f+14), down=(int)((2*N-1)*12+14+side/2);
  int W=left+right,H=up+down; float *out=calloc(W*H*4,sizeof(float)); 
  if(kind<=6) build_grid();
  V view=norm(v(1,1,.784f)), L=norm(v(-.25f,.62f,.86f)), L2=norm(v(.8f,.1f,.35f));
  #pragma omp parallel for schedule(dynamic,4)
  for(int j=0;j<H;j++) for(int i=0;i<W;i++) { float acc[4]={0};
    for(int s=0;s<SS*SS;s++){ float sx=i-left+(s%SS+.5f)/SS, sy=j-up+(s/SS+.5f)/SS;
      float a=sy/12.f,b=sx/25.f; V g=v((a+b)/2,(a-b)/2,0); 
      float t=(zmax+.5f)/view.z; V p=add(g,mul(view,t)); float d=0; int hit=0;
      while(t>0){ p=add(g,mul(view,t)); d=map(p); if(d<(kind<=6?.006f:.012f)){hit=1;break;} t-=fmaxf(d,.008f); }
      if(!hit){ /* soft shadow on the ground */
        float sh=0,mn=1,ao; V q=g; q.z=.03f; if(kind<=6){ for(float tt=.05f;tt<12;tt+=.06f+tt*.03f){ V r=add(q,mul(L,tt)); mn=fminf(mn,.5f+3*(r.z-grid(GH,r.x,r.y))/(tt+.3f)); if(mn<0)break; } ao=9; }
        else { float tt=.05f; for(int k=0;k<60&&tt<9;k++){ float e=map(add(q,mul(L,tt))); mn=fminf(mn,7*e/tt); if(e<.01f){mn=0;break;} tt+=cl(e,.04f,.4f);} ao=map(v(g.x,g.y,.15f)); }
        sh=(1-cl(mn,0,1))*.42f; sh=fmaxf(sh,.4f*cl(1-ao/.45f,0,1)); if(kind>=15&&kind<=18) sh*=.6f; acc[3]+=sh; continue; }
      int m=bestm; float e=.02f; V n=norm(v(map(v(p.x+e,p.y,p.z))-map(v(p.x-e,p.y,p.z)),map(v(p.x,p.y+e,p.z))-map(v(p.x,p.y-e,p.z)),map(v(p.x,p.y,p.z+e))-map(v(p.x,p.y,p.z-e))));
      float ao=1,shd=1; int hf=kind<=6;
      if(hf&&m==ROCK){ float d=.035f; n=norm(v(grid(GH,p.x-d,p.y)-grid(GH,p.x+d,p.y),grid(GH,p.x,p.y-d)-grid(GH,p.x,p.y+d),2*d)); }
      if(hf){ ao=cl(1.12f-.33f*fmaxf(0,grid(GB,p.x,p.y)-p.z),.4f,1); for(float tt=.08f;tt<11;tt+=.05f+tt*.03f){ V q=add(p,mul(L,tt)); float e=q.z-grid(GH,q.x,q.y); shd=fminf(shd,.55f+e*5/(tt+.25f)); if(shd<0) break; } }
      else { float occ=0,w=1; for(int k=1;k<=5;k++){ float h=.09f*k*k*.6f; occ+=(h-map(add(p,mul(n,h))))*w; w*=.7f;} ao=cl(1-1.5f*occ,.18f,1);
        float tt=.06f; for(int k=0;k<50&&tt<8;k++){ float h=map(add(p,mul(L,tt))); shd=fminf(shd,6*h/tt); if(h<.006f){shd=0;break;} tt+=cl(h,.03f,.35f);} } shd=cl(shd,0,1);
      float key=cl(dot(n,L),0,1)*shd, fill=cl(dot(n,L2),0,1), sky=.5f+.5f*n.z;
      float c[3]={COL[m][0],COL[m][1],COL[m][2]}; float tx=1;
      if(m==ROCK||m==STONE){ tx=.62f+.75f*fbm(mul(p,3.1f),5); float cr=ridge(v(p.x*1.7f,p.y*1.7f,p.z*2.6f),3); tx*=1-.35f*sst(.62f,.9f,cr);
        float moss=sst(.46f,.74f,n.z+.75f*(fbm(mul(p,1.1f),3)-.5f)-.0f*p.z)*(m==ROCK?.92f:.5f); if(kind==19||kind==20) moss*=.6f; float g2[3]={46,64,28}; for(int k=0;k<3;k++) c[k]=mix(c[k],g2[k],moss);
        if(m==STONE){ float bx=fmodf(p.z+20,.42f); if(bx<.045f) tx*=.5f; } }
      else if(m==WOOD||m==BARK||m==BAMBOO){ tx=.66f+.68f*noise(v(p.x*9,p.y*9,p.z*1.6f)); if(m!=BAMBOO) tx*=.85f+.3f*noise(mul(p,22)); }
      else if(m==THATCH){ tx=.5f+.95f*noise(v(p.x*17,p.y*17,p.z*2.2f)); tx*=.8f+.35f*noise(mul(p,3)); float bd=fmodf(p.z*2.3f+10+.3f*noise(mul(p,5)),1); tx*=.78f+.3f*bd; }
      else if(m==WATER){ float st=noise(v(p.x*8,p.y*8,p.z*1.1f+frame*2.3f)); tx=.75f+.75f*st; if(st>.62f){c[0]=214;c[1]=228;c[2]=226;} }
      else if(m==SAIL){ tx=.82f+.25f*noise(mul(p,4)); float q=(kind==16||kind==18)?p.y:p.x; float z=fmodf(p.z*2.6f+20,1); if(z<.12f) tx*=.75f; if(fabsf(p.z-2.6f)<.42f && fmodf(fabsf(q-c[0]*0)+fabsf(p.z-2.6f)+20,.5f)<.2f){c[0]=126;c[1]=40;c[2]=28;} }
      else if(m==CLAY){ tx=.8f+.3f*noise(mul(p,9)); if(fabsf(p.z-.62f)<.04f||fabsf(p.z-.75f)<.02f) tx*=.5f; }
      else if(m==RED||m==BLUE){ float q=fmodf((p.x-p.y)*2+40,1); if(kind==13||kind==14) { q=fmodf(p.x*2.2f+40,1); if(q<.3f){c[0]=178;c[1]=158;c[2]=116;} } tx=.85f+.25f*noise(mul(p,8)); }
      float lit=.34f*sky*ao+1.05f*key+.26f*fill*ao; if(m==GOLD) lit=1.2f; if(m==DARK) lit=.5f; if(m==WATER) lit=.45f+.6f*key+.2f*sky;
      for(int k=0;k<3;k++){ float warm=k==0?1.05f:k==2?.92f:1; acc[k]+=cl(c[k]*tx*lit*mix(1,warm,key),0,255); } acc[3]+=1+1000; }
    float hits=floorf(acc[3]/1001.f+1e-3f), rest=acc[3]-hits*1001; int o=(j*W+i)*4; float n=SS*SS; float al=(hits+fmaxf(rest,0))/n;
    for(int k=0;k<3;k++) out[o+k]= al>0? acc[k]/n/al : 0; out[o+3]=al*255; }
  FILE*f=fopen(argv[5],"wb"); int hd[4]={W,H,left,up}; fwrite(hd,4,4,f); fwrite(out,4,W*H*4,f); fclose(f); return 0; }
