/* Draws one figure made of smoothly joined round cones and ellipsoids.

   stdin:  size count, then per picture: 16 materials as red green blue shine,
   the number of parts, and the parts.
   stdout: size*size*4 floats per picture: red, green, blue, coverage.
   A part is: kind(0 cone, 1 ellipsoid) material blend, then
     cone:      ax ay az ra bx by bz rb 0 0 0 0
     ellipsoid: cx cy cz, radii along three axes, first axis, second axis
   Axes: x is right on screen, y towards the viewer, z up. The ground point is
   at the middle of the picture, 58/64 of the way down. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { float x, y, z; } V;
static inline V v(float x, float y, float z) { V r = {x, y, z}; return r; }
static inline V add(V a, V b) { return v(a.x + b.x, a.y + b.y, a.z + b.z); }
static inline V sub(V a, V b) { return v(a.x - b.x, a.y - b.y, a.z - b.z); }
static inline V mul(V a, float k) { return v(a.x * k, a.y * k, a.z * k); }
static inline float dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static inline V cross(V a, V b) { return v(a.y*b.z-a.z*b.y, a.z*b.x-a.x*b.z, a.x*b.y-a.y*b.x); }
static inline float len(V a) { return sqrtf(dot(a, a)); }
static inline V norm(V a) { return mul(a, 1 / (len(a) + 1e-9f)); }

typedef struct { int kind, mat; float k, p[12]; } Part;
enum { MATS = 16, MOST = 1200 };  /* their names and colors come from hero.py */
typedef struct { float r, g, b, shine; } Look;

static float part(const Part *q, V p) {
  const float *a = q->p;
  if (q->kind == 0) {
    V ba = v(a[4]-a[0], a[5]-a[1], a[6]-a[2]), pa = v(p.x-a[0], p.y-a[1], p.z-a[2]);
    float t = dot(pa, ba) / (dot(ba, ba) + 1e-6f);
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    return len(sub(pa, mul(ba, t))) - (a[3] + (a[7] - a[3]) * t);
  }
  V d = v(p.x-a[0], p.y-a[1], p.z-a[2]), i = v(a[6], a[7], a[8]), j = v(a[9], a[10], a[11]);
  V l = v(dot(d, i), dot(d, j), dot(d, cross(i, j)));
  V s = v(l.x/a[3], l.y/a[4], l.z/a[5]), g = v(s.x/a[3], s.y/a[4], s.z/a[5]);
  float k0 = len(s), k1 = len(g);
  return k1 < 1e-6f ? -a[3] : k0 * (k0 - 1) / k1;
}

/* Parts of one material melt into each other; materials meet at an edge. */
static float map(const Part *q, const int *of, int n, V p, int *mat) {
  float best[MATS];
  for (int m = 0; m < MATS; m++) best[m] = 1e6f;
  for (int j = 0; j < n; j++) {
    int i = of[j];
    float d = part(q + i, p), b = best[q[i].mat], k = q[i].k;
    float h = k > 0 ? fmaxf(k - fabsf(b - d), 0) / k : 0;
    best[q[i].mat] = fminf(b, d) - h * h * k * .25f;
  }
  int m = 0;
  for (int i = 1; i < MATS; i++) if (best[i] < best[m]) m = i;
  if (mat) *mat = m;
  return best[m];
}

/* The parts that come near a line, so that a picture may have hundreds. */
static int along(const Part *q, int n, V from, V way, float room, int *of) {
  int found = 0;
  for (int i = 0; i < n; i++) {
    const float *a = q[i].p;
    V c = v(a[0], a[1], a[2]); float r = fmaxf(a[3], fmaxf(a[4], a[5]));
    if (q[i].kind == 0) {
      V b = v(a[4], a[5], a[6]);
      r = fmaxf(a[3], a[7]) + len(sub(b, c)) / 2; c = mul(add(b, c), .5f);
    }
    V d = sub(c, from);
    if (len(cross(d, way)) < r + room) of[found++] = i;
  }
  return found;
}

int main(void) {
  int size, count;
  if (scanf("%d %d", &size, &count) != 2) return 1;
  int *n = malloc(count * sizeof *n);
  Part **all = malloc(count * sizeof *all);
  Look (*looks)[MATS] = malloc(count * sizeof *looks);
  for (int c = 0; c < count; c++) {
    for (int m = 0; m < MATS; m++) {
      Look *q = &looks[c][m];
      if (scanf("%f %f %f %f", &q->r, &q->g, &q->b, &q->shine) != 4) return 1;
    }
    if (scanf("%d", n + c) != 1) return 1;
    if (n[c] > MOST) return 1;
    all[c] = malloc(n[c] * sizeof(Part));
    for (int i = 0; i < n[c]; i++) {
      Part *q = all[c] + i;
      if (scanf("%d %d %f", &q->kind, &q->mat, &q->k) != 3) return 1;
      for (int j = 0; j < 12; j++) if (scanf("%f", q->p + j) != 1) return 1;
    }
  }
  size_t block = (size_t)size * size * 4;
  float *out = calloc(block * count, sizeof *out);
  const V back = v(0, .8660f, .5f);                 /* towards the camera */
  const V up = v(0, -.5f, .8660f);
  const V key = norm(v(-.55f, .55f, .80f)), rim = norm(v(.75f, -.45f, .45f));
  #pragma omp parallel for schedule(dynamic)
  for (int c = 0; c < count; c++)
    for (int py = 0; py < size; py++)
      for (int px = 0; px < size; px++) {
        float unit = 128.f / size;
        float sx = (px + .5f) * unit - 64, sy = 116 - (py + .5f) * unit;
        V o = add(add(v(sx, 0, 0), mul(up, sy)), mul(back, 90));
        int of[MOST], by[MOST];
        int seen = along(all[c], n[c], o, back, 6, of);
        if (!seen) continue;
        float t = 0, d = 1; int m = 0;
        for (int s = 0; s < 90 && t < 190; s++) {
          d = map(all[c], of, seen, sub(o, mul(back, t)), &m);
          if (d < .03f) break;
          t += d * .85f;
        }
        if (d >= .1f) continue;
        V p = sub(o, mul(back, t));
        const float e = .08f;
        #define M(a, b, g) map(all[c], of, seen, v(p.x + a, p.y + b, p.z + g), 0)
        V nn = norm(v(M(e,0,0)-M(-e,0,0), M(0,e,0)-M(0,-e,0), M(0,0,e)-M(0,0,-e)));
        float shade = 1, far = 1.2f;                 /* soft shadow */
        int shady = along(all[c], n[c], p, key, 8, by);
        for (int s = 0; s < 26 && far < 50; s++) {
          float h = map(all[c], by, shady, add(add(p, mul(nn, .3f)), mul(key, far)), 0);
          shade = fminf(shade, 7 * h / far);
          if (shade < .02f) { shade = 0; break; }
          far += fmaxf(h, .6f);
        }
        float open = 0;                              /* light in the creases */
        for (int s = 1; s <= 4; s++)
          open += fmaxf(0, s * 1.5f - map(all[c], of, seen, add(p, mul(nn, s * 1.5f)), 0)) / (s * 1.5f);
        open = 1 - .22f * open;
        float light = fmaxf(0, dot(nn, key)) * shade;
        float edge = powf(1 - fmaxf(0, dot(nn, back)), 2.2f) * fmaxf(0, dot(nn, rim) * .7f + .3f);
        float gloss = powf(fmaxf(0, dot(nn, norm(add(key, back)))), 14) * shade * looks[c][m].shine;
        float sky = .5f + .5f * nn.z;
        float *q = out + block * c + (size_t)(py * size + px) * 4;
        for (int j = 0; j < 3; j++) {
          float warm = j == 0 ? 1.04f : j == 1 ? 1 : .92f, cool = j == 0 ? .9f : j == 1 ? .97f : 1.08f;
          float base = j == 0 ? looks[c][m].r : j == 1 ? looks[c][m].g : looks[c][m].b;
          q[j] = base * open * (.20f + .22f * sky * cool + .92f * light * warm)
               + 60 * edge * cool * open + 210 * gloss * warm;
        }
        q[3] = 1;
      }
  fwrite(out, sizeof *out, block * count, stdout);
  return 0;
}
