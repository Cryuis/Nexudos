/* Renders the portal hall and the worlds seen through them.
 *
 *   cave_render cave SAMPLES CHAINS OUT        the whole hall, from the game's own angle
 *   cave_render view ACT SAMPLES CAMERA OUT    what is seen through one portal
 *
 * Everything is ray marched. OUT.rgb is raw 8-bit color and OUT.id holds, for every
 * sample, which thing it hit. make_portal_cave.py turns both into pictures.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { float x, y, z; } V;
static V v(float x, float y, float z) { V r = {x, y, z}; return r; }
static V add(V a, V b) { return v(a.x + b.x, a.y + b.y, a.z + b.z); }
static V sub(V a, V b) { return v(a.x - b.x, a.y - b.y, a.z - b.z); }
static V mul(V a, float k) { return v(a.x * k, a.y * k, a.z * k); }
static V had(V a, V b) { return v(a.x * b.x, a.y * b.y, a.z * b.z); }
static float dot(V a, V b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
static float len(V a) { return sqrtf(dot(a, a)); }
static V norm(V a) { return mul(a, 1 / (len(a) + 1e-9f)); }
static V mix3(V a, V b, float t) { return add(mul(a, 1 - t), mul(b, t)); }
static float clampf(float x, float a, float b) { return x < a ? a : x > b ? b : x; }
static float mixf(float a, float b, float t) { return a + (b - a) * t; }
static float step2(float a, float b, float x) { x = clampf((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x); }
static float hyp(float a, float b) { return sqrtf(a * a + b * b); }
static float minf(float a, float b) { return a < b ? a : b; }
static float maxf(float a, float b) { return a > b ? a : b; }

static float hash3(int x, int y, int z) {
    unsigned h = (unsigned)x * 374761393u + (unsigned)y * 668265263u + (unsigned)z * 2147483647u;
    h = (h ^ (h >> 13)) * 1274126177u;
    h ^= h >> 16;
    return (h & 0xffffff) / 16777216.0f;
}
static float noise(V p) {
    float fx = floorf(p.x), fy = floorf(p.y), fz = floorf(p.z);
    int x = (int)fx, y = (int)fy, z = (int)fz;
    float a = p.x - fx, b = p.y - fy, c = p.z - fz;
    a = a * a * (3 - 2 * a); b = b * b * (3 - 2 * b); c = c * c * (3 - 2 * c);
    float r[2];
    for (int k = 0; k < 2; k++)
        r[k] = mixf(mixf(hash3(x, y, z + k), hash3(x + 1, y, z + k), a),
                    mixf(hash3(x, y + 1, z + k), hash3(x + 1, y + 1, z + k), a), b);
    return mixf(r[0], r[1], c);
}
static float fbm(V p, int n) {
    float s = 0, a = 0.5f;
    for (int i = 0; i < n; i++) { s += a * noise(p); p = add(mul(p, 2.03f), v(17.3f, 9.1f, 4.7f)); a *= 0.5f; }
    return s;
}
static float ridge(V p, int n) {
    float s = 0, a = 0.5f;
    for (int i = 0; i < n; i++) {
        float k = 1 - fabsf(2 * noise(p) - 1);
        s += a * k * k; p = add(mul(p, 2.07f), v(5.3f, 11.9f, 7.7f)); a *= 0.5f;
    }
    return s;
}
static float box(V p, V b) {
    V q = v(fabsf(p.x) - b.x, fabsf(p.y) - b.y, fabsf(p.z) - b.z);
    V o = v(maxf(q.x, 0), maxf(q.y, 0), maxf(q.z, 0));
    return len(o) + minf(maxf(q.x, maxf(q.y, q.z)), 0);
}
static float capsule(V p, V a, V b, float r) {
    V pa = sub(p, a), ba = sub(b, a);
    float h = clampf(dot(pa, ba) / dot(ba, ba), 0, 1);
    return len(sub(pa, mul(ba, h))) - r;
}
static float cyl(V p, float r, float z0, float z1) {
    return maxf(hyp(p.x, p.y) - r, maxf(z0 - p.z, p.z - z1));
}
/* Signed distance to a pointed arch in the plane: inside is negative. */
static float arch(float u, float z, float a, float h, float c) {
    u = fabsf(u);
    return z < h ? u - a : hyp(u + c, z - h) - (a + c);
}

/* ------------------------------------------------------------- the portal hall */
/* Halls of stone that hang in the dark, joined by stairs and bridges. The game itself
   is flat, so a hall that is raised by K steps of 24 pixels is walked on K tiles
   further up. HIGH and LOW are such heights. */
#define STEP (24.0f / 31.0f)
#define HIGH (5 * STEP)
#define LOW (-5 * STEP)
#define HALF 2.1f
#define SPRING 3.4f
#define LEAN 1.6f
#define PORTALS 6
#define R2 1.41421356f
enum { FLOOR = 2, SIDE, IRON, TRIM, WOOD, BARS, CANDLE, CLOTH, GLASS = 10, GATEWAY = 30, THING = 40, RAIL = 60, CHAIN = 80, LOCK = 90, ROCK = 100 };
typedef struct { V at, along, out; V light; float power; } Portal;
/* Acts 1 to 5, and the way back to the island. */
static Portal portals[PORTALS] = {
    {{-0.5f, 6.6f, 0}, {0, 1, 0}, {1, 0, 0}, {0.62f, 1.0f, 0.72f}, 19},
    {{6.6f, -0.5f, 0}, {1, 0, 0}, {0, 1, 0}, {1.0f, 0.62f, 0.28f}, 8},
    {{-14.5f, 14.0f, 0}, {0, 1, 0}, {1, 0, 0}, {1.0f, 0.26f, 0.08f}, 9},
    {{17.5f, -17.5f, HIGH}, {1, 0, 0}, {0, 1, 0}, {0.35f, 0.72f, 1.0f}, 9},
    {{26.5f, 7.5f, 0}, {1, 0, 0}, {0, 1, 0}, {0.66f, 0.32f, 1.0f}, 10},
    {{-3.5f, 28.0f, LOW}, {0, 1, 0}, {1, 0, 0}, {0.28f, 0.55f, 1.0f}, 12},
};
typedef struct { float x0, y0, x1, y1, z; } Hall;
#define HALLS 7
static const Hall halls[HALLS] = {{-0.5f, -0.5f, 16.5f, 16.5f, 0}, {-14.5f, 8.5f, -5.5f, 19.5f, 0}, {21.5f, 7.5f, 31.5f, 18.5f, 0},
    {11.5f, -17.5f, 23.5f, -6.5f, HIGH}, {-3.5f, 22.5f, 8.5f, 33.5f, LOW},
    {-6.0f, 12.2f, 0.0f, 15.8f, 0}, {16.0f, 11.6f, 22.0f, 15.4f, 0}}; /* the last two are bridges */
typedef struct { float x0, x1, top, bottom, high, low; } Stair; /* both lead down along +y */
static const Stair stairs[2] = {{12.5f, 16.5f, -6.5f, -0.5f, HIGH, 0}, {2.5f, 6.5f, 16.5f, 22.5f, 0, LOW}};
/* Railings, from end to end. The first FRONT of them can stand before the player. */
typedef struct { V a, b; } Rail;
#define FRONT 17
#define RAILS 29
static const Rail rails[RAILS] = {
    {{-0.3f, 16.3f, 0}, {2.6f, 16.3f, 0}}, {{6.4f, 16.3f, 0}, {16.3f, 16.3f, 0}},
    {{16.3f, -0.3f, 0}, {16.3f, 11.7f, 0}}, {{16.3f, 15.3f, 0}, {16.3f, 16.3f, 0}},
    {{-14.3f, 19.3f, 0}, {-5.7f, 19.3f, 0}}, {{-5.7f, 8.7f, 0}, {-5.7f, 12.3f, 0}}, {{-5.7f, 15.7f, 0}, {-5.7f, 19.3f, 0}},
    {{-5.7f, 15.7f, 0}, {-0.3f, 15.7f, 0}},
    {{21.7f, 18.3f, 0}, {31.3f, 18.3f, 0}}, {{31.3f, 7.7f, 0}, {31.3f, 18.3f, 0}}, {{16.3f, 15.3f, 0}, {21.7f, 15.3f, 0}},
    {{16.4f, -6.7f, HIGH}, {23.3f, -6.7f, HIGH}}, {{23.3f, -17.3f, HIGH}, {23.3f, -6.7f, HIGH}},
    {{-3.3f, 33.3f, LOW}, {8.3f, 33.3f, LOW}}, {{8.3f, 22.7f, LOW}, {8.3f, 33.3f, LOW}},
    {{16.4f, -6.6f, HIGH}, {16.4f, -0.4f, 0}}, {{6.4f, 16.4f, 0}, {6.4f, 22.6f, LOW}},
    /* behind the player, wherever he is */
    {{-0.3f, 10.4f, 0}, {-0.3f, 12.3f, 0}}, {{-0.3f, 15.7f, 0}, {-0.3f, 16.3f, 0}},
    {{-5.7f, 12.3f, 0}, {-0.3f, 12.3f, 0}}, {{16.3f, 11.7f, 0}, {21.7f, 11.7f, 0}},
    {{21.7f, 7.7f, 0}, {21.7f, 11.7f, 0}}, {{21.7f, 15.3f, 0}, {21.7f, 18.3f, 0}},
    {{11.7f, -17.3f, HIGH}, {11.7f, -6.7f, HIGH}}, {{11.7f, -6.7f, HIGH}, {12.6f, -6.7f, HIGH}},
    {{-3.3f, 22.7f, LOW}, {2.6f, 22.7f, LOW}}, {{6.4f, 22.7f, LOW}, {8.3f, 22.7f, LOW}},
    {{12.6f, -6.6f, HIGH}, {12.6f, -0.4f, 0}}, {{2.6f, 16.4f, 0}, {2.6f, 22.6f, LOW}},
};
#define BRAZIERS 20
static const V braziers[BRAZIERS] = {{3, 1, 0}, {1, 3, 0}, {0, 11, 0}, {15, 15, 0}, {2, 15, 0}, {7, 15, 0}, {15, 1, 0},
    {-13, 10, 0}, {-13, 18, 0}, {-7, 18, 0}, {23, 9, 0}, {30, 9, 0}, {30, 17, 0},
    {13, -16, HIGH}, {22, -16, HIGH}, {22, -8, HIGH}, {-2, 24, LOW}, {-2, 32, LOW}, {7, 32, LOW}, {7, 24, LOW}};
#define CANDLES 12
static const V candles[CANDLES] = {{9.9f, .4f, 0}, {12.0f, .5f, 0}, {-0.1f, 15.9f, 0}, {15.9f, 9.0f, 0}, {-14.0f, 9.0f, 0}, {-6.2f, 12.0f, 0},
    {22.2f, 11.2f, 0}, {31.0f, 13.0f, 0}, {12.2f, -12.0f, HIGH}, {21.0f, -17.0f, HIGH}, {0.8f, 23.1f, LOW}, {7.9f, 28.0f, LOW}};
/* Doors that stay shut: middle, way they face (0 along x, 1 along y, 2 to the viewer), barred or not. */
typedef struct { V at; int face, barred; } Door;
#define DOORS 9
static const Door doors[DOORS] = {{{0.45f, 0.45f, 0}, 2, 1}, {{11.2f, -0.5f, 0}, 1, 0}, {{-14.5f, 9.9f, 0}, 0, 0}, {{-10.0f, 8.5f, 0}, 1, 1},
    {{23.3f, 7.5f, 0}, 1, 0}, {{13.4f, -17.5f, HIGH}, 1, 0}, {{21.8f, -17.5f, HIGH}, 1, 1}, {{-3.5f, 24.1f, LOW}, 0, 0}, {{-3.5f, 32.0f, LOW}, 0, 1}};
/* Small portals that drift in the dark, too far to reach. */
#define FLOATS 8
#define SMALL 0.50f
static Portal floats[FLOATS] = {
    {{-7.0f, -6.0f, 1.0f}, {1 / R2, -1 / R2, 0}, {1 / R2, 1 / R2, 0}, {0.35f, 0.62f, 1.0f}, 0},
    {{3.0f, -11.0f, 0.5f}, {1, 0, 0}, {0, 1, 0}, {1.0f, 0.62f, 0.25f}, 0},
    {{-16.0f, 1.0f, 1.0f}, {0, 1, 0}, {1, 0, 0}, {0.66f, 0.32f, 1.0f}, 0},
    {{-14.0f, 25.0f, -1.0f}, {0, 1, 0}, {1, 0, 0}, {1.0f, 0.70f, 0.34f}, 0},
    {{17.5f, 23.5f, -1.5f}, {1 / R2, -1 / R2, 0}, {1 / R2, 1 / R2, 0}, {0.6f, 1.0f, 0.6f}, 0},
    {{27.5f, -3.5f, 0.0f}, {1, 0, 0}, {0, 1, 0}, {1.0f, 0.26f, 0.08f}, 0},
    {{28.0f, 25.0f, -2.0f}, {1, 0, 0}, {0, 1, 0}, {0.35f, 0.72f, 1.0f}, 0},
    {{21.0f, 32.0f, -4.0f}, {0, 1, 0}, {1, 0, 0}, {0.66f, 0.32f, 1.0f}, 0},
};
static int with_chains;

static V to_portal(const Portal *q, V p) {
    V d = sub(p, q->at);
    return v(dot(d, q->along), d.z, dot(d, q->out)); /* along, up, out */
}

static float chain_line(V p, V a, V b) { /* links of a taut chain */
    V d = sub(b, a);
    float length = len(d);
    d = mul(d, 1 / length);
    V e = sub(p, a);
    float t = dot(e, d);
    V side = norm(v(-d.y, d.x, 0));
    float s = dot(e, side), w = e.z;
    float sag = 0.16f * sinf(3.14159f * clampf(t / length, 0, 1));
    w -= sag;
    if (hyp(s, w) > 0.5f) return hyp(s, w) - 0.35f;
    float pitch = 0.40f, best = 9;
    int n = (int)floorf(t / pitch);
    for (int i = n - 1; i <= n + 1; i++) {
        float c = (i + 0.5f) * pitch;
        if (c < 0 || c > length) continue;
        float x = t - c, y = i & 1 ? s : w, z = i & 1 ? w : s;
        float q = hyp(maxf(fabsf(x) - 0.14f, 0), y) - 0.105f;
        best = minf(best, hyp(q, z) - 0.052f);
    }
    return best;
}

static float rail_line(V p, const Rail *q) {
    V d = sub(q->b, q->a);
    float length = hyp(d.x, d.y), slope = d.z / length;
    float dx = d.x / length, dy = d.y / length;
    float t = (p.x - q->a.x) * dx + (p.y - q->a.y) * dy, w = -(p.x - q->a.x) * dy + (p.y - q->a.y) * dx;
    float z = p.z - q->a.z - slope * clampf(t, 0, length);
    float far = maxf(maxf(-t, t - length), maxf(fabsf(w), maxf(z - 1.6f, -z - 0.5f)));
    if (far > 1.0f) return (far - 0.5f) * 0.8f;
    float k = 1 / sqrtf(1 + slope * slope);
    float inside = maxf(-t, t - length);
    float d0 = maxf(maxf(fabsf(w) - 0.14f, fabsf(z - 0.78f) - 0.075f), inside);          /* hand rail */
    d0 = minf(d0, maxf(maxf(fabsf(w) - 0.15f, fabsf(z - 0.05f) - 0.09f), inside));        /* sill */
    float gap = 0.42f, c = t - gap * floorf(t / gap) - gap / 2;
    float swell = 0.065f + 0.05f * expf(-(z - 0.34f) * (z - 0.34f) * 45);
    d0 = minf(d0, maxf(maxf(hyp(c, w) - swell, fabsf(z - 0.4f) - 0.4f), inside));
    int n = (int)(length / 2.7f + 0.5f); if (n < 1) n = 1;
    float pitch = length / n, near = clampf(floorf(t / pitch + 0.5f), 0, n) * pitch;
    V post = v(t - near, w, p.z - q->a.z - slope * near);
    d0 = minf(d0, box(sub(post, v(0, 0, 0.5f)), v(0.19f, 0.19f, 0.58f)) - 0.02f);
    d0 = minf(d0, box(sub(post, v(0, 0, 1.08f)), v(0.25f, 0.25f, 0.05f)) - 0.02f);
    float spike = maxf((fabsf(post.x) + fabsf(post.y)) * 0.9f - 0.24f * clampf((1.62f - post.z) / 0.5f, 0, 1), maxf(post.z - 1.62f, 1.1f - post.z));
    return minf(d0, spike * 0.7f) * k;
}

static float map_cave(V p, int *id) {
    float best = 1e9f;
    int hit = 0;
#define PUT(value, name) do { float d_ = (value); if (d_ < best) { best = d_; hit = (name); } } while (0)
    /* the floors, and the arcades they rest on */
    for (int i = 0; i < HALLS; i++) {
        const Hall *q = &halls[i];
        float cx = (q->x0 + q->x1) / 2, cy = (q->y0 + q->y1) / 2, hx = (q->x1 - q->x0) / 2, hy = (q->y1 - q->y0) / 2;
        V c = v(p.x - cx, p.y - cy, p.z - q->z);
        float out = maxf(fabsf(c.x) - hx, fabsf(c.y) - hy);
        float far = maxf(out, maxf(c.z, -c.z - 9));
        if (far > 1.2f) { PUT(far - 0.5f, SIDE); continue; }
        PUT(box(sub(c, v(0, 0, -0.14f)), v(hx, hy, 0.14f)), FLOOR);
        PUT(box(sub(c, v(0, 0, -0.42f)), v(hx - 0.12f, hy - 0.12f, 0.16f)) - 0.02f, TRIM);
        int bridge = i >= 5;
        float body = maxf(out + 0.32f, c.z + 0.5f);
        if (body < 2) {
            for (int s = 0; s < 2; s++) {
                float size = s ? hx : hy, u = s ? c.x : c.y, w = s ? fabsf(c.y) - hy : fabsf(c.x) - hx;
                float n = floorf(size * 2 / 3.4f + 0.5f), pitch = size * 2 / n, k = (u + size) / pitch;
                k = (k - floorf(k) - 0.5f) * pitch;
                float cut = arch(k, c.z + 5.2f, pitch * 0.34f, 2.0f, 0.9f);
                body = maxf(body, -maxf(cut, -w - (bridge ? 9 : 2.0f)));
                if (!bridge) { /* ribs round the openings, buttresses between them */
                    float rib = maxf(fabsf(cut - 0.14f) - 0.10f, fabsf(w + 0.28f) - 0.14f);
                    body = minf(body, maxf(rib, maxf(c.z + 0.5f, -5.2f - c.z)));
                    float e = pitch / 2 - fabsf(k);
                    body = minf(body, maxf(maxf(e - 0.26f, fabsf(w + 0.1f) - 0.30f + 0.05f * minf(c.z + 1, 0) * 0), maxf(c.z + 0.55f, -3.4f - c.z - 0)));
                    /* banners */
                    int cell = (int)floorf((u + size) / pitch + 0.5f);
                    if (w > -0.6f && (cell & 1) && cell > 0 && cell < n) {
                        float drop = -2.9f + 0.45f * fabsf(e > 0.24f ? 0 : 0.24f - e) * 2;
                        float cloth = maxf(maxf(e - 0.34f, fabsf(w - 0.30f - 0.05f * sinf(c.z * 2.2f)) - 0.03f), maxf(c.z + 0.75f, drop - c.z));
                        PUT(cloth * 0.8f, CLOTH);
                        PUT(maxf(hyp(w - 0.3f, c.z + 0.74f) - 0.05f, e - 0.44f), IRON);
                    }
                }
            }
            float ragged = c.z + (bridge ? 4.2f : 5.6f) + 3.0f * (fbm(v(p.x * .8f, p.y * .8f, 3), 3) - 0.3f);
            body = maxf(body, -ragged * 0.6f);
        }
        PUT(body * 0.8f, SIDE);
    }
    for (int i = 0; i < 2; i++) {
        const Stair *q = &stairs[i];
        float cx = (q->x0 + q->x1) / 2, w = fabsf(p.x - cx) - (q->x1 - q->x0) / 2, a = p.y - q->top, run = q->bottom - q->top;
        if (w > 1.5f || a < -1.5f || a > run + 1.5f || p.z > q->high + 1.5f || p.z < q->low - 5) {
            PUT(maxf(maxf(w, maxf(-a, a - run)), maxf(p.z - q->high, q->low - 4 - p.z)) - 0.4f, SIDE); continue; }
        int n = 11;
        float tread = run / n, rise = (q->high - q->low) / n, k = clampf(floorf(a / tread), 0, n - 1);
        float z0 = q->high - (k + 1) * rise;
        float d = minf(maxf(p.z - z0, -1), hyp(maxf(p.z - z0 - rise, 0), a - k * tread));
        float line = q->high - a * (q->high - q->low) / run;
        float under = (line - 1.0f - p.z) * 0.8f;
        PUT(maxf(maxf(d, w), maxf(maxf(-a, a - run), under)) * 0.8f, FLOOR);
        PUT(maxf(maxf(fabsf(w + 0.1f) - 0.16f, (p.z - line - 0.10f) * 0.8f), maxf(maxf(-a, a - run), (line - 1.25f - p.z) * 0.8f)), TRIM);
    }
    for (int i = 0; i < RAILS; i++) PUT(rail_line(p, &rails[i]), i < FRONT ? RAIL + i : TRIM);
    /* the great gateways */
    for (int i = 0; i < PORTALS; i++) {
        V q = to_portal(&portals[i], p);
        float far = maxf(fabsf(q.x) - 3.8f, maxf(fabsf(q.z) - 1.1f, maxf(q.y - 9.2f, -q.y)));
        if (far > 1) { PUT(far - 0.4f, GATEWAY + i); continue; }
        float u = fabsf(q.x), d = arch(q.x, q.y, HALF, SPRING, LEAN);
        PUT(maxf(maxf(maxf(d - 0.2f, q.z + 0.34f), -q.z - 0.5f), -q.y), GLASS + i);
        float band = maxf(maxf(-d, d - 0.62f), fabsf(q.z) - 0.46f);
        float mould = maxf(fabsf(d - 0.74f) - 0.15f, fabsf(q.z) - 0.62f);
        float inner = maxf(fabsf(d - 0.05f) - 0.07f, fabsf(q.z) - 0.55f);
        float g = maxf(minf(minf(band, mould), inner), -q.y);
        /* a gable over the arch */
        float slant = (u * 1.62f + q.y - 8.35f) / 1.904f;
        g = minf(g, maxf(maxf(slant, -d), maxf(fabsf(q.z) - 0.34f, SPRING + 0.4f - q.y)));
        g = minf(g, maxf(maxf(fabsf(slant) - 0.13f, fabsf(q.z) - 0.50f), SPRING + 1.5f - q.y));
        /* piers with pinnacles */
        V c = v(u - HALF - 0.95f, q.z, q.y);
        g = minf(g, box(sub(c, v(0, 0, 2.5f)), v(0.42f, 0.56f, 2.5f)) - 0.02f);
        g = minf(g, box(sub(c, v(0, 0, 0.3f)), v(0.52f, 0.68f, 0.3f)) - 0.03f);
        g = minf(g, box(sub(c, v(0, 0, 5.0f)), v(0.54f, 0.66f, 0.12f)) - 0.03f);
        g = minf(g, box(sub(c, v(0, 0, 5.5f)), v(0.26f, 0.26f, 0.45f)) - 0.02f);
        g = minf(g, maxf(maxf(fabsf(c.x), fabsf(c.y)) - 0.34f * clampf((7.3f - c.z) / 1.3f, 0, 1), fabsf(c.z - 6.63f) - 0.68f) * 0.8f);
        g = minf(g, len(sub(c, v(0, 0, 7.3f))) - 0.11f);
        g = minf(g, len(v(q.x, q.y - 8.5f, q.z)) - 0.24f);
        g = minf(g, maxf(hyp(q.x, q.z) - 0.2f * clampf((9.3f - q.y) / 0.8f, 0, 1), fabsf(q.y - 8.95f) - 0.4f) * 0.8f);
        g = minf(g, box(sub(q, v(0, 0.0f, 0.45f)), v(HALF + 0.3f, 0.07f, 0.72f)) - 0.02f);
        PUT(g * 0.9f, GATEWAY + i);
        if (with_chains && i > 0 && i < 5 && d < 0.9f && q.z > -0.4f) {
            /* a grating, and chains over it */
            float a = q.x + 10, b = q.y + 10;
            a = a - 0.7f * floorf(a / 0.7f) - 0.35f; b = b - 1.25f * floorf(b / 1.25f) - 0.625f;
            float bars = minf(hyp(a, q.z + 0.05f) - 0.062f, maxf(fabsf(b) - 0.06f, fabsf(q.z + 0.05f) - 0.05f));
            PUT(maxf(maxf(bars, d - 0.1f), 0.12f - q.y), CHAIN + i);
            V k = v(q.x, q.y, q.z - 0.34f);
            PUT(chain_line(k, v(-2.3f, 0.7f, 0), v(2.3f, 4.9f, 0)) * .8f, CHAIN + i);
            PUT(chain_line(k, v(-2.3f, 4.9f, 0.05f), v(2.3f, 0.7f, 0.05f)) * .8f, CHAIN + i);
            V l = v(q.x, q.y - 2.65f, q.z - 0.64f);
            float plate = box(l, v(0.46f, 0.42f, 0.12f)) - 0.05f;
            float hole = minf(hyp(l.x, l.y - 0.08f) - 0.12f, maxf(fabsf(l.x) - 0.05f, fabsf(l.y + 0.10f) - 0.17f));
            PUT(maxf(plate, -maxf(hole, 0.08f - l.z)), LOCK + i);
            float ring = hyp(hyp(l.x, maxf(l.y - 0.55f, 0)) - 0.27f, l.z) - 0.07f;
            PUT(maxf(ring, 0.3f - l.y), LOCK + i);
        }
    }
    /* small doors */
    for (int i = 0; i < DOORS; i++) {
        V g = sub(p, doors[i].at), q;
        if (len(g) > 5.5f) { PUT(len(g) - 4.6f, TRIM); continue; }
        if (doors[i].face == 0) q = v(g.y, g.z, g.x);
        else if (doors[i].face == 1) q = v(g.x, g.z, g.y);
        else q = v((g.x - g.y) / R2, g.z, (g.x + g.y) / R2);
        float d = arch(q.x, q.y, 0.92f, 1.55f, 0.75f);
        PUT(maxf(maxf(minf(maxf(-d, d - 0.42f), 9), fabsf(q.z) - 0.34f), -q.y) * .95f, TRIM);
        PUT(maxf(maxf(fabsf(d - 0.48f) - 0.11f, fabsf(q.z) - 0.46f), -q.y) * .95f, TRIM);
        float peak = 1.55f + sqrtf(1.67f * 1.67f - 0.5625f) + 0.55f;
        PUT(len(v(q.x, q.y - peak - 0.1f, q.z)) - 0.15f, TRIM);
        PUT(maxf(hyp(q.x, q.z) - 0.13f * clampf((peak + 0.75f - q.y) / 0.6f, 0, 1), fabsf(q.y - peak - 0.4f) - 0.36f) * .8f, TRIM);
        PUT(maxf(maxf(d - 0.05f, fabsf(q.z + 0.12f) - 0.07f), -q.y), doors[i].barred ? BARS : WOOD);
        if (doors[i].barred) {
            float a = q.x + 10.2f; a = a - 0.4f * floorf(a / 0.4f) - 0.2f;
            PUT(maxf(maxf(minf(hyp(a, q.z - 0.08f) - 0.05f, maxf(fabsf(fabsf(q.y - 1.3f) - 0.6f) - 0.05f, fabsf(q.z - 0.08f) - 0.05f)), d), -q.y), IRON);
        } else {
            PUT(maxf(maxf(fabsf(fabsf(q.y - 1.25f) - 0.62f) - 0.08f, fabsf(q.z + 0.03f) - 0.05f), d), IRON);
            PUT(hyp(hyp(q.x - 0.5f, q.y - 1.2f) - 0.12f, q.z - 0.03f) - 0.035f, IRON);
        }
    }
    for (int i = 0; i < FLOATS; i++) {
        V g = sub(p, floats[i].at);
        float far = len(g);
        if (far > 6.5f) { PUT(far - 5.3f, ROCK); continue; }
        V e = v(dot(g, floats[i].along), g.z, dot(g, floats[i].out)), q = mul(e, 1 / SMALL);
        float d = arch(q.x, q.y, HALF, SPRING, LEAN);
        PUT(maxf(maxf(d - 0.1f, fabsf(q.z) - 0.1f), -q.y) * SMALL, GLASS + PORTALS + i);
        PUT(maxf(maxf(maxf(-d, d - 0.70f), fabsf(q.z) - 0.5f), -q.y) * SMALL, TRIM);
        PUT(maxf(maxf(fabsf(d - 0.78f) - 0.16f, fabsf(q.z) - 0.66f), -q.y) * SMALL, TRIM);
        PUT(maxf(hyp(q.x, q.z) - 0.3f * clampf((8.9f - q.y) / 1.2f, 0, 1), fabsf(q.y - 8.2f) - 0.7f) * SMALL * .8f, TRIM);
        PUT(box(sub(e, v(0, -0.12f, 0.45f)), v(1.75f, 0.12f, 1.35f)), FLOOR);
        float t = clampf((-e.y - 0.2f) / 3.6f, 0, 1);
        float cone = maxf(fabsf(e.x) - 1.55f * (1 - t), fabsf(e.z - 0.45f) - 1.15f * (1 - t)) - 0.7f * (fbm(add(mul(p, 1.1f), v(i, 0, 0)), 3) - 0.42f);
        PUT(maxf(maxf(cone, e.y + 0.2f), -3.8f - e.y) * 0.5f, ROCK);
    }
    for (int i = 0; i < BRAZIERS; i++) {
        V q = sub(p, braziers[i]);
        float r = hyp(q.x, q.y), far = maxf(r - 0.7f, maxf(q.z - 2.0f, -q.z));
        if (far > 1.0f) { PUT(far - 0.2f, THING + i); continue; }
        float d = box(sub(q, v(0, 0, 0.12f)), v(0.30f, 0.30f, 0.12f)) - 0.02f;
        d = minf(d, box(sub(q, v(0, 0, 0.60f)), v(0.19f, 0.19f, 0.45f)) - 0.02f);
        d = minf(d, box(sub(q, v(0, 0, 1.10f)), v(0.28f, 0.28f, 0.07f)) - 0.02f);
        float bowl = maxf(maxf(r - 0.24f - 0.55f * (q.z - 1.2f), fabsf(q.z - 1.37f) - 0.17f), -(r - 0.14f - 0.55f * (q.z - 1.2f)) - 0.25f * (q.z < 1.3f)) * 0.8f;
        d = minf(d, bowl);
        PUT(d * 0.9f, THING + i);
    }
    for (int i = 0; i < CANDLES; i++) {
        V q = sub(p, candles[i]);
        float far = len(q);
        if (far > 2) { PUT(far - 1.3f, CANDLE); continue; }
        for (int k = 0; k < 5; k++) {
            float a = k * 2.4f + i, w = k ? 0.24f : 0;
            V c = v(q.x - w * cosf(a), q.y - w * sinf(a), q.z);
            PUT(cyl(c, 0.075f, 0, 0.75f - 0.13f * k) * .9f, CANDLE);
        }
    }
    *id = hit;
    return best;
}

static float line(float d, float w) { return 1 - step2(w * 0.5f, w, fabsf(d)); }

/* Paving: returns height of the relief, and the tone of the slab. */
static float paving(V p, float *tone, float *moss) {
    float row = p.y / 1.1f, r = floorf(row);
    float shift = hash3((int)r, 3, 9) * 2;
    float wide = 1.1f + hash3((int)r, 7, 1) * 0.6f;
    float col = (p.x + shift) / wide, k = floorf(col);
    float a = minf(col - k, 1 - col + k) * wide, b = minf(row - r, 1 - row + r) * 1.1f;
    float wob = (noise(mul(p, 3.1f)) - 0.5f) * 0.10f;
    float e = minf(a, b) + wob;
    *tone = 0.72f + 0.5f * hash3((int)k, (int)r, 5);
    float h = step2(0.015f, 0.11f, e) * 0.5f;
    h += 0.16f * fbm(mul(p, 3.5f), 4) + hash3((int)k, (int)r, 8) * 0.06f;
    float crack = fabsf(noise(v(p.x * 1.3f, p.y * 1.3f, 40)) - 0.5f);
    float where = step2(0.52f, 0.66f, noise(v(p.x * .33f, p.y * .33f, 12)));
    h -= 0.35f * where * (1 - step2(0.0f, 0.022f, crack));
    *moss = step2(0.50f, 0.72f, fbm(v(p.x * .45f, p.y * .45f, 77), 4) + 0.20f * (1 - step2(0, .15f, e)));
    return h;
}

/* The red circle on the floor of the great hall: how much paint lies on a place. */
static float seal(V p) {
    float x = p.x - 8.5f, y = p.y - 8.5f, q = hyp(x, y);
    if (q > 4.3f || fabsf(p.z) > 0.1f) return 0;
    float g = maxf(line(q - 4.05f, 0.10f), maxf(line(q - 3.35f, 0.07f), line(q - 1.35f, 0.06f)));
    for (int i = 0; i < 7; i++) { /* a star of seven points */
        float a = i * 6.2831853f / 7, d = x * cosf(a) + y * sinf(a) - 3.35f * cosf(3 * 3.14159265f / 7);
        if (q < 3.35f) g = maxf(g, line(d, 0.07f));
    }
    float a = atan2f(y, x) * 28 / 6.2831853f, k = floorf(a), u = (a - k - 0.5f) * 0.83f, w = q - 3.7f;
    if (fabsf(w) < 0.25f) { /* signs between the rings */
        float h = hash3((int)k, 2, 7);
        g = maxf(g, h < 0.33f ? line(hyp(u, w) - 0.14f, 0.06f) : h < 0.66f ? maxf(line(u, 0.06f), line(w - 0.1f, 0.06f) * (fabsf(u) < 0.18f)) : line(fabsf(u) - 0.6f * (w + 0.22f), 0.06f) * (fabsf(w) < 0.2f));
    }
    return g * (0.45f + 0.55f * step2(0.30f, 0.52f, fbm(mul(p, 2.3f), 4)));
}

typedef struct { V at, color; float reach; } Light;
static Light lights[64];
static int light_count;
static void put_light(V at, V color, float reach) {
    Light l = {at, color, reach};
    lights[light_count++] = l;
}
static void set_lights(void) {
    for (int i = 0; i < PORTALS; i++)
        put_light(add(add(portals[i].at, mul(portals[i].out, 0.6f)), v(0, 0, 2.2f)), mul(portals[i].light, portals[i].power * 0.34f), i ? 8 : 11);
    for (int i = 0; i < BRAZIERS; i++) put_light(add(braziers[i], v(0, 0, 2.15f)), v(3.7f, 1.62f, 0.50f), 7.5f);
    for (int i = 0; i < CANDLES; i++) put_light(add(candles[i], v(0, 0, 1.15f)), v(1.7f, 0.95f, 0.36f), 3.6f);
    for (int i = 0; i < FLOATS; i++) put_light(add(add(floats[i].at, mul(floats[i].out, 0.5f)), v(0, 0, 1.1f)), mul(floats[i].light, 2.0f), 3.5f);
}

static float shade_line(V p, V to) {
    V d = sub(to, p);
    float far = len(d), t = 0.06f, s = 1;
    d = mul(d, 1 / far);
    int id;
    for (int i = 0; i < 46 && t < far - 0.5f; i++) {
        float h = map_cave(add(p, mul(d, t)), &id);
        if (h < 0.004f) return 0;
        s = minf(s, 7 * h / t);
        t += clampf(h, 0.05f, 0.9f);
    }
    return s * s * (3 - 2 * s);
}

static V cave_normal(V p) {
    float e = 0.010f; int id;
    float a = map_cave(add(p, v(e, -e, -e)), &id), b = map_cave(add(p, v(-e, -e, e)), &id);
    float c = map_cave(add(p, v(-e, e, -e)), &id), d = map_cave(add(p, v(e, e, e)), &id);
    return norm(v(a - b - c + d, -a - b + c + d, -a + b - c + d));
}

/* Courses of cut stone on an upright face: relief, and the tone of the block. */
static float masonry(V p, V n, float *tone) {
    float u = (fabsf(n.x) > fabsf(n.y) ? p.y : p.x), r = p.z / 0.46f, k = floorf(r);
    u = u / 0.95f + 0.5f * ((int)k & 1);
    float c = floorf(u), e = minf(minf(r - k, k + 1 - r) * .46f, minf(u - c, c + 1 - u) * .95f);
    *tone = 0.72f + 0.56f * hash3((int)c, (int)k, 11);
    return step2(0.0f, 0.06f, e + 0.03f * (noise(mul(p, 6)) - 0.5f));
}

static V void_color(float sx, float sy) { /* violet mist, and a few faint stars */
    V p = v(sx * 0.0021f, sy * 0.0030f, 4);
    float a = fbm(p, 5), b = fbm(add(mul(p, 1.7f), v(9, 3, 1)), 4);
    V c = mix3(v(0.0040f, 0.0040f, 0.0085f), v(0.024f, 0.016f, 0.050f), step2(0.42f, 0.74f, a));
    c = add(c, mul(v(0.004f, 0.012f, 0.022f), step2(0.5f, 0.75f, b)));
    float s = hash3((int)floorf(sx / 2), (int)floorf(sy / 2), 77);
    if (s > 0.9994f) c = add(c, mul(v(0.10f, 0.10f, 0.16f), (s - 0.9994f) * 1600));
    return c;
}

static V cave_pixel(float sx, float sy, int *id) {
    /* Orthographic, along the game's own slant: a tile is 50 by 24 pixels and one
       unit of height is 31 pixels. */
    float diff = sx / 25, sum = sy / 12;
    V o = v((sum + diff) / 2, (sum - diff) / 2, 0), d = norm(v(-1, -1, -24.0f / 31)), p = o;
    V back = void_color(sx, sy);
    float t = 14.0f / d.z;
    int h = 0;
    for (int i = 0; i < 260; i++) {
        p = add(o, mul(d, t));
        float k = map_cave(p, &h);
        if (k < 0.0035f) break;
        t += k;
        if (t > 26) { h = 0; break; }
    }
    *id = h;
    if (!h) return back;
    if (h >= GLASS && h < GLASS + PORTALS + FLOATS) return v(0, 0, 0);
    V n = cave_normal(p), base, glow = v(0, 0, 0);
    float gloss = 0, e = 0.02f, grain = fbm(mul(p, 2.4f), 4), tone = 1;
    int stone = h == SIDE || h == TRIM || (h >= GATEWAY && h < THING + BRAZIERS) || (h >= RAIL && h < RAIL + FRONT);
    if (h == FLOOR && n.z > 0.7f) {
        float moss, a, b, h0 = paving(p, &tone, &moss);
        float hx = paving(add(p, v(e, 0, 0)), &a, &b), hy = paving(add(p, v(0, e, 0)), &a, &b);
        n = norm(sub(n, mul(v(hx - h0, hy - h0, 0), 0.15f / e)));
        base = mul(v(0.205f, 0.205f, 0.222f), tone * (0.45f + 1.05f * h0));
        base = mix3(base, v(0.070f, 0.090f, 0.042f), moss * 0.55f);
        base = mul(base, 0.6f + 0.8f * fbm(v(p.x * 1.1f, p.y * 1.1f, 21), 4));
        float paint = seal(p);
        base = mix3(base, v(0.36f, 0.035f, 0.022f), paint * 0.85f);
        glow = mul(v(0.13f, 0.012f, 0.006f), paint);
        gloss = 0.30f;
    } else {
        float k0 = 0.05f * fbm(mul(p, 6), 3);
        V g = v(0.05f * fbm(mul(add(p, v(e, 0, 0)), 6), 3) - k0, 0.05f * fbm(mul(add(p, v(0, e, 0)), 6), 3) - k0, 0.05f * fbm(mul(add(p, v(0, 0, e)), 6), 3) - k0);
        V flat = n;
        n = norm(sub(n, mul(g, 1 / e)));
        base = mul(v(0.200f, 0.198f, 0.212f), 0.5f + grain);
        if ((h == SIDE || (h >= GATEWAY && h < GATEWAY + PORTALS)) && fabsf(flat.z) < 0.4f) {
            int brick = h == SIDE;
            if (!brick) { V q = to_portal(&portals[h - GATEWAY], p); brick = fabsf(q.x) > HALF + 0.5f && q.y > 0.6f && q.y < 4.9f; }
            if (brick) { float m = masonry(p, flat, &tone); base = mul(base, tone * (0.25f + 0.85f * m)); }
        }
        if (h == ROCK) base = mul(v(0.115f, 0.105f, 0.135f), 0.3f + 1.4f * ridge(mul(p, 1.6f), 4));
        if (stone && flat.z > 0.5f) base = mix3(base, v(0.07f, 0.095f, 0.04f), 0.6f * step2(0.48f, 0.62f, fbm(mul(p, 1.1f), 3)));
        if (h == WOOD) {
            float u = (fabsf(flat.x) > fabsf(flat.y) ? p.y : p.x) / 0.26f, k = floorf(u), m = minf(u - k, k + 1 - u);
            base = mul(v(0.30f, 0.135f, 0.055f), (0.5f + 0.5f * hash3((int)k, 4, 4)) * (0.45f + noise(v(u * 5, p.z * 1.1f, 3))) * step2(0, 0.14f, m) + 0.05f);
        }
        if (h == BARS) { base = v(0.02f, 0.02f, 0.02f); glow = mul(mix3(v(0.42f, 0.10f, 0.05f), v(0.75f, 0.42f, 0.18f), grain), 0.35f + 0.5f * fbm(mul(p, 1.7f), 3)); }
        if (h == IRON || (h >= CHAIN && h < LOCK)) { base = mul(v(0.15f, 0.15f, 0.165f), 0.6f + grain); gloss = 1.3f; }
        if (h >= LOCK && h < ROCK) { base = mul(v(0.50f, 0.27f, 0.060f), 0.5f + grain); gloss = 1.5f; }
        if (h == CANDLE) {
            base = v(0.62f, 0.52f, 0.34f);
            float top = 1e9f;
            for (int i = 0; i < CANDLES; i++) if (len(sub(p, candles[i])) < 1.2f) top = p.z - candles[i].z;
            glow = mul(v(1.3f, 0.72f, 0.24f), 0.15f + 0.9f * clampf(top, 0, 1));
        }
        if (h == CLOTH) {
            base = mul(v(0.30f, 0.028f, 0.024f), 0.6f + 0.8f * grain);
            for (int i = 0; i < 5; i++) { /* gold hem and a diamond */
                const Hall *q = &halls[i];
                float hx = (q->x1 - q->x0) / 2, hy = (q->y1 - q->y0) / 2, cx = p.x - (q->x0 + q->x1) / 2, cy = p.y - (q->y0 + q->y1) / 2, z = p.z - q->z;
                int s = fabsf(flat.y) > fabsf(flat.x);
                float size = s ? hx : hy, u = s ? cx : cy, w = s ? fabsf(cy) - hy : fabsf(cx) - hx;
                if (fabsf(w - 0.3f) > 0.25f || fabsf(u) > size) continue;
                float pitch = size * 2 / floorf(size * 2 / 3.4f + 0.5f), k = (u + size) / pitch;
                k = (k - floorf(k + 0.5f)) * pitch;
                float gold = maxf(line(fabsf(k) - 0.28f, 0.05f), line(fabsf(k) + fabsf(z + 1.7f) * 0.7f - 0.17f, 0.06f));
                base = mix3(base, v(0.50f, 0.30f, 0.08f), gold * 0.8f);
            }
        }
        if (h >= GATEWAY && h < GATEWAY + PORTALS) {
            V q = to_portal(&portals[h - GATEWAY], p);
            float d0 = arch(q.x, q.y, HALF, SPRING, LEAN);
            float s = q.y < SPRING ? q.y : SPRING + atan2f(q.y - SPRING, fabsf(q.x) + LEAN) * (HALF + LEAN);
            if (d0 > 0.02f && d0 < 0.9f && q.y > 0.1f) {
                float j = s / 0.58f; j = fabsf(j - floorf(j) - 0.5f);
                base = mul(base, 1 - 0.6f * step2(0.43f, 0.49f, j));
            }
            /* runes cut into the face, alight where the way is open */
            if (q.z > 0.40f && d0 > 0.12f && d0 < 0.58f && q.y > 0.3f) {
                float a = s / 0.44f, k = floorf(a), u = (a - k - 0.5f) * 0.44f, w = d0 - 0.35f;
                int r = (int)(hash3((int)k, q.x > 0, 31) * 5);
                float ink = line(u, 0.05f) * (fabsf(w) < 0.15f);
                if (r == 0) ink = maxf(ink, line(w - 0.1f - u, 0.05f) * (fabsf(u) < 0.13f));
                if (r == 1) ink = maxf(line(u - w * 0.7f, 0.05f), line(u + w * 0.7f, 0.05f)) * (fabsf(w) < 0.15f);
                if (r == 2) ink = maxf(ink, line(fabsf(w) - 0.10f, 0.05f) * (u > 0 && u < 0.13f));
                if (r == 3) ink = line(fabsf(u) + fabsf(w) - 0.12f, 0.05f);
                if (r == 4) ink = maxf(line(u - 0.07f, 0.05f) * (fabsf(w) < 0.15f), line(w + u, 0.05f) * (fabsf(u) < 0.13f));
                int act = h - GATEWAY;
                if (act == 0 || act == 5) glow = add(glow, mul(act ? v(0.35f, 0.7f, 2.2f) : v(0.15f, 1.5f, 1.7f), ink));
                base = mul(base, 1 - 0.6f * ink);
            }
        }
        if (h >= THING && h < THING + BRAZIERS) {
            V q = sub(p, braziers[h - THING]);
            if (q.z > 1.2f) { base = mul(v(0.20f, 0.10f, 0.05f), 0.6f + grain); gloss = 0.8f; }
            if (q.z > 1.15f && hyp(q.x, q.y) < 0.33f && flat.z > 0.3f) glow = v(1.6f, 0.55f, 0.09f);
        }
    }
    float ao = 1, w = 1;
    int dummy;
    for (int i = 1; i <= 5; i++) {
        float q = 0.066f * i * i + 0.04f;
        ao -= clampf(q - map_cave(add(p, mul(n, q)), &dummy), 0, q) * w * 0.9f / (0.4f + q);
        w *= 0.62f;
    }
    ao = clampf(ao, 0.08f, 1);
    /* a cold moonless glimmer from the left and above */
    float side = 0.5f + 0.5f * dot(n, norm(v(0.15f, 0.75f, 0.6f)));
    V light = mul(v(0.33f, 0.34f, 0.47f), (0.30f + 0.85f * side * side) * ao), shine = v(0, 0, 0), eye = mul(d, -1);
    V from = add(p, mul(n, 0.05f));
    for (int i = 0; i < light_count; i++) {
        V l = sub(lights[i].at, p);
        float r = len(l);
        if (r > lights[i].reach) continue;
        l = mul(l, 1 / r);
        float c = dot(n, l);
        if (c <= 0) continue;
        float fade = 1 - r / lights[i].reach;
        float power = fade * fade * 2.0f / (0.9f + 0.10f * r * r);
        if (i < PORTALS) power *= 0.25f + 0.75f * clampf(dot(mul(l, -1), portals[i].out) * 1.3f + 0.25f, 0, 1);
        float s = shade_line(from, lights[i].at);
        if (s <= 0) continue;
        light = add(light, mul(lights[i].color, c * power * s * (0.35f + 0.65f * ao)));
        if (gloss > 0) {
            float k = powf(maxf(dot(n, norm(add(l, eye))), 0), 26);
            shine = add(shine, mul(lights[i].color, k * gloss * power * s * 0.5f));
        }
    }
    V color = add(add(had(base, light), mul(shine, 0.35f)), glow);
    /* what hangs deep below fades into the mist */
    float floor_z = 0;
    float nearest = 1e9f;
    for (int i = 0; i < 5; i++) {
        const Hall *q = &halls[i];
        float o2 = maxf(maxf(q->x0 - p.x, p.x - q->x1), maxf(q->y0 - p.y, p.y - q->y1));
        if (o2 < nearest) { nearest = o2; floor_z = q->z; }
    }
    float deep = step2(-6.6f, -1.2f, p.z - floor_z);
    return mix3(back, color, h == ROCK || h == FLOOR ? maxf(deep, 0.35f) : deep);
}

/* ------------------------------------------------------- what lies beyond the portals */
/* x is to the right, y away from the viewer, z up. The opening is at y = 0. */
static int act;
typedef struct { float x, y, s, k; } Spot;

static float ground(float x, float y) {
    V p = v(x, y, act * 31.0f);
    float path = 1.6f * sinf(y * 0.11f + act) * step2(3, 20, y);
    float off = fabsf(x - path);
    if (act == 1) {
        float side = step2(1.2f, 4.5f, off);
        return side * (0.25f + 0.9f * fbm(mul(p, 0.35f), 3)) + 0.06f * fbm(mul(p, 2.5f), 2)
             + step2(45, 75, y) * 34 * powf(ridge(v(x * 0.045f + 1.7f, y * 0.040f, 4), 4), 1.5f);
    }
    if (act == 2) {
        float big = 3.6f * ridge(v(x * 0.045f + y * 0.018f, y * 0.040f, 2), 2) * step2(6, 26, y + off);
        float ripple = 0.035f * sinf((y * 5.5f + x * 1.6f + 3.0f * noise(mul(p, 0.7f))));
        return big + ripple + 0.12f * noise(mul(p, .6f)) - 0.1f;
    }
    if (act == 3) {
        float river = fabsf(x - path - 1.5f - 1.3f * sinf(y * 0.23f)) - 0.9f - y * 0.018f;
        float rock = 0.25f + 1.5f * ridge(mul(p, 0.30f), 4) * step2(0.2f, 5, river) + 0.35f * ridge(mul(p, 1.3f), 3);
        float cone = 27.0f * expf(-hyp((x - 5) * 0.75f, (y - 82) * .9f) / 15.0f);
        cone = minf(cone, 16.5f + 0.8f * noise(mul(p, .6f)));
        return mixf(-0.25f, rock, step2(-0.15f, 0.55f, river + 0.5f * (noise(mul(p, 1.2f)) - .5f))) + cone;
    }
    if (act == 4) {
        float side = step2(1.5f, 7, off);
        float peaks = step2(20, 60, y) * 26 * powf(ridge(v(x * 0.030f + 3.1f, y * 0.030f, 8), 5), 1.7f);
        return side * 1.5f * fbm(mul(p, .25f), 3) + 0.08f * fbm(mul(p, 1.7f), 2) + peaks;
    }
    if (act == 6) { /* the island: a meadow that falls away to the sea */
        float side = step2(1.0f, 3.5f, off), land = 1 - step2(17, 30, y + 2.5f * noise(mul(p, .2f)));
        float h = side * (0.15f + 0.8f * fbm(mul(p, 0.35f), 3)) * step2(2.5f, 6, y) + 0.05f * fbm(mul(p, 2.5f), 2);
        static const Spot karst[] = {{-10, 62, 12, 7}, {-1, 80, 9, 6}, {10, 68, 14, 8}, {21, 80, 12, 8}, {-22, 74, 15, 9}, {3, 94, 13, 8}};
        float rock = -9;
        for (int i = 0; i < 6; i++) {
            float r = hyp(x - karst[i].x, y - karst[i].y) / karst[i].k + 0.5f * (fbm(mul(p, 0.28f), 3) - 0.44f);
            rock = maxf(rock, karst[i].s * (1 - step2(0.45f, 1.05f, r)) * (0.75f + 0.5f * noise(mul(p, .5f))) - 3.2f);
        }
        return maxf(mixf(-3.2f, h, land), rock);
    }
    float side = step2(1.3f, 3.2f, off);
    return side * (-1.5f - 3.5f * step2(2, 8, off)) + 0.10f * fbm(mul(p, 1.8f), 3) * (1 - side) + side * 1.2f * ridge(mul(p, .6f), 3);
}

static const Spot trees[] = {{-4.6f, 6.0f, 1.25f, 1}, {4.9f, 8.0f, 1.35f, 2}, {-7.6f, 11.5f, 1.5f, 3}, {7.4f, 14.5f, 1.45f, 4},
    {-5.6f, 18, 1.4f, 5}, {7.8f, 17, 1.5f, 6}, {-9, 18, 1.6f, 7}, {-7.0f, 25, 1.5f, 8}, {10, 27, 1.7f, 9}, {-13, 30, 1.8f, 10},
    {14, 36, 1.9f, 11}, {-10, 42, 2.0f, 12}, {7, 44, 1.9f, 13}, {-18, 46, 2.2f, 14}, {20, 50, 2.2f, 15}};
#define TREES 15
static const Spot pillars[] = {{-2.6f, 6.5f, 4.2f, 0}, {3.3f, 9.0f, 3.1f, 1}, {-3.9f, 13, 5.0f, 2}, {4.6f, 16, 5.2f, 3}, {-5.4f, 21, 2.4f, 4}, {6.2f, 24, 5.4f, 5}};
#define PILLARS 6
static const Spot shards[] = {{-2.5f, 4.6f, 2.0f, 0}, {-3.2f, 5.4f, 3.3f, 1}, {3.0f, 7.0f, 2.6f, 2}, {3.9f, 7.8f, 4.0f, 3}, {-5.5f, 13, 5.0f, 4}, {6.8f, 16, 5.6f, 5}, {-2.9f, 20, 2.5f, 6}, {5.0f, 27, 5.0f, 7}};
#define SHARDS 8
static const Spot towers[] = {{-7, 24, 9, 1.5f}, {7.5f, 27, 11, 1.7f}, {-3.0f, 44, 17, 2.1f}, {3.2f, 46, 21, 2.5f}, {0.3f, 40, 12, 2.3f}, {-14, 45, 14, 2.0f}, {14, 48, 15, 2.2f}, {-22, 60, 19, 2.6f}, {23, 62, 17, 2.6f}, {9, 60, 19, 2.0f}};
#define TOWERS 10

enum { G = 1, TRUNK, LEAF, STONE, ICE, TOWER, LAVA };
static float map_view(V p, int *id) {
    float best = (p.z - ground(p.x, p.y)) * (act == 4 || act == 3 ? 0.45f : 0.62f);
    int hit = G;
    if (act == 6) {
        PUT(p.z + 1.6f, LAVA); /* the sea */
        /* the mouth of the cave, with its timber frame */
        float ring = hyp(p.x / 2.95f, (maxf(p.z, 0) - 0.6f) / 6.7f) - 1;
        float rim = maxf(-ring * 1.9f + 0.9f * (fbm(mul(p, 0.9f), 4) - 0.42f) + 0.3f * (ridge(mul(p, 1.7f), 3) - .4f), fabsf(p.y - 1.2f) - 1.1f);
        PUT(rim * 0.55f, STONE);
        float post = minf(capsule(p, v(-2.28f, 2.5f, -0.2f), v(-2.14f, 2.5f, 5.55f), 0.18f), capsule(p, v(2.28f, 2.5f, -0.2f), v(2.16f, 2.5f, 5.45f), 0.18f));
        PUT(minf(post, capsule(p, v(-2.9f, 2.45f, 5.5f), v(2.9f, 2.45f, 5.35f), 0.21f)) * 0.9f, TRUNK);
        for (int i = 0; i < 4; i++) { /* coconut palms */
            static const Spot palms[] = {{-3.1f, 9, 4.9f, .5f}, {3.6f, 12, 5.6f, 3.9f}, {-5.2f, 16, 6.4f, 3.3f}, {5.9f, 19, 5.2f, 4.9f}};
            const Spot *t = &palms[i];
            float foot = 0.2f, bend = 0.9f * sinf(t->k);
            V top = v(t->x + bend, t->y, foot + t->s), q = sub(p, top);
            float r = len(q);
            float k = clampf((p.z - foot) / t->s, 0, 1);
            float d = hyp(p.x - t->x - bend * k * k, p.y - t->y) - 0.17f + 0.05f * k - 0.02f * sinf(p.z * 14);
            PUT(maxf(d, p.z - top.z) * 0.8f, TRUNK);
            if (r > 3.6f) { PUT(r - 3.0f, LEAF); continue; }
            float flat = hyp(q.x, q.y), a = atan2f(q.y, q.x) + t->k, n = 11, c = a * n / 6.2831853f;
            c = (c - floorf(c) - 0.5f) * 6.2831853f / n * maxf(flat, 0.05f); /* across the frond */
            float drop = 0.55f * sinf(minf(flat, 3) * 1.15f) - 0.16f * flat * flat;
            float wide = 0.30f * sinf(clampf(flat / 2.7f, 0, 1) * 3.0f) + 0.02f;
            float saw = 0.10f * fabsf(sinf(flat * 16));
            float leaf = maxf(maxf(fabsf(c) - wide + saw, fabsf(q.z - drop + fabsf(c) * 0.7f) - 0.035f), flat - 2.7f);
            PUT(leaf * 0.45f, LEAF);
        }
    }
    if (act == 6) {
        /* nothing else */
    } else if (act == 1) {
        for (int i = 0; i < TREES; i++) {
            const Spot *t = &trees[i];
            float dx = p.x - t->x, dy = p.y - t->y, r = hyp(dx, dy);
            if (r > 5.2f * t->s) { PUT(r - 4.4f * t->s, LEAF); continue; }
            float bend = 0.25f * sinf(p.z * 0.5f + t->k);
            float d = hyp(dx - bend, dy) - (0.20f * t->s + 0.30f * expf(-p.z * 1.5f)) - 0.07f * noise(v(p.x * 5, p.y * 5, p.z * 1.1f));
            PUT(maxf(d, p.z - 6.5f * t->s) * 0.8f, TRUNK);
            for (int k = 0; k < 6; k++) {
                float a = k * 1.1f + t->k * 2.1f, q = k == 5 ? 0 : 1.9f * t->s;
                V c = v(t->x + q * cosf(a), t->y + q * sinf(a), (5.6f + 0.75f * sinf(k * 2.3f + t->k) + (k == 5)) * t->s);
                V e = sub(p, c); e.z *= 1.45f;
                float l = len(e) - 1.75f * t->s;
                if (l < 1.0f) l += 1.25f * (fbm(mul(p, 1.6f), 3) - 0.44f) + 0.55f * (noise(mul(p, 6.5f)) - 0.5f);
                PUT(l * 0.55f, LEAF);
            }
        }
        static const Spot bushes[] = {{-2.6f, 2.6f, .55f, 0}, {2.9f, 4.0f, .65f, 1}, {-3.3f, 9.5f, .8f, 2}, {3.9f, 12, .9f, 3}, {-4.4f, 24, 1.3f, 4}, {7.2f, 25, 1.5f, 5}};
        for (int i = 0; i < 6; i++) {
            V e = sub(p, v(bushes[i].x, bushes[i].y, 0.35f + 0.3f * bushes[i].s));
            float l = len(e) - bushes[i].s;
            if (l < 0.8f) l += 0.55f * (fbm(mul(p, 3), 3) - 0.44f) + 0.25f * (noise(mul(p, 11)) - 0.5f);
            PUT(l * 0.55f, LEAF);
        }
        /* an old stone gate over the path */
        float gx = 1.6f * sinf(27 * 0.11f + 1);
        V q = v(p.x - gx, p.y - 27, p.z);
        if (len(q) < 14) {
            float d = maxf(box(sub(q, v(0, 0, 3.4f)), v(4.0f, 1.0f, 3.4f)), -arch(q.x, q.z, 1.7f, 2.7f, 0.8f));
            d = minf(d, box(sub(q, v(0, 0, 7.1f)), v(4.5f, 1.3f, 0.35f)));
            d = minf(d, box(sub(q, v(0, 0, 8.0f)), v(3.2f, 1.0f, 0.7f)));
            d = minf(d, box(sub(q, v(0, 0, 9.1f)), v(1.9f, 0.8f, 0.6f)));
            d = minf(d, box(v(fabsf(q.x) - 4.7f, q.y, q.z - 2.5f), v(0.8f, 1.2f, 2.9f)));
            PUT((d - 0.10f * noise(mul(p, 2))) * 0.8f, STONE);
        } else PUT(len(q) - 12, STONE);
    } else if (act == 2) {
        for (int i = 0; i < PILLARS; i++) {
            const Spot *t = &pillars[i];
            V q = v(p.x - t->x, p.y - t->y, p.z);
            float r = hyp(q.x, q.y);
            if (r > 2) { PUT(r - 1.3f, STONE); continue; }
            float an = atan2f(q.y, q.x), top = t->s + 0.5f * noise(v(p.x * 3, p.y * 3, i));
            float d = maxf(r - 0.44f + 0.035f * fabsf(sinf(an * 7)), q.z - top);
            d = minf(d, box(sub(q, v(0, 0, 0.3f)), v(0.66f, 0.66f, 0.5f)));
            if (i & 1) d = minf(d, box(sub(q, v(0, 0, t->s)), v(0.68f, 0.68f, 0.25f)));
            PUT((d - 0.05f * noise(mul(p, 4))) * 0.75f, STONE);
        }
        V q = v(p.x + 1.0f, p.y - 52, p.z - 2); /* a step pyramid far away */
        float d = 99;
        for (int i = 0; i < 6; i++) d = minf(d, box(sub(q, v(0, 0, i * 2.2f)), v(12 - i * 2.0f, 12 - i * 2.0f, 1.2f)));
        PUT(d * 0.9f, STONE);
    } else if (act == 3) {
        V c = v(p.x + 3.0f, p.y - 7, p.z); /* broken black crags beside the way */
        float d = (hyp(c.x, c.y) + c.z * 0.30f - 1.25f) * 0.75f - 0.5f * (ridge(mul(p, .9f), 3) - .4f);
        c = v(p.x - 5.2f, p.y - 12, p.z);
        d = minf(d, (hyp(c.x, c.y) + c.z * 0.27f - 1.6f) * 0.75f - 0.5f * (ridge(mul(p, .9f), 3) - .4f));
        c = v(p.x + 7.5f, p.y - 19, p.z);
        d = minf(d, (hyp(c.x, c.y) + c.z * 0.25f - 2.2f) * 0.75f - 0.6f * (ridge(mul(p, .8f), 3) - .4f));
        PUT(d * 0.7f, STONE);
    } else if (act == 4) {
        for (int i = 0; i < SHARDS; i++) {
            const Spot *t = &shards[i];
            V q = v(p.x - t->x, p.y - t->y, p.z + 0.3f);
            q.x -= 0.16f * q.z * (i & 1 ? 1 : -1);
            q.y -= 0.10f * q.z;
            float w = 0.16f * t->s * minf(1, (t->s * 1.15f - q.z) / (0.5f * t->s));
            float d = -9;
            for (int k = 0; k < 6; k++) { float a = k * 1.0472f + i; d = maxf(d, q.x * cosf(a) + q.y * sinf(a) - w); }
            PUT(maxf(d, q.z - t->s * 1.15f) * 0.75f, ICE);
        }
    } else {
        for (int i = 0; i < TOWERS; i++) {
            const Spot *t = &towers[i];
            V q = v(p.x - t->x, p.y - t->y, p.z);
            float r = maxf(fabsf(q.x), fabsf(q.y));
            if (r > t->k + 3) { PUT(r - t->k - 2, TOWER); continue; }
            float d = box(sub(q, v(0, 0, t->s / 2 - 3)), v(t->k * .8f, t->k * .8f, t->s / 2 + 3));
            float roof = maxf((r - t->k * 1.0f * (1 - (q.z - t->s) / (t->s * 0.45f))) * 0.85f, t->s - q.z);
            d = minf(d, roof);
            d = minf(d, box(sub(q, v(0, 0, t->s)), v(t->k * 1.02f, t->k * 1.02f, 0.25f)));
            V c = v(fabsf(q.x) - t->k * .85f, fabsf(q.y) - t->k * .85f, q.z);
            d = minf(d, maxf(maxf(fabsf(c.x), fabsf(c.y)) - 0.28f * clampf((t->s * 1.18f - c.z) / 2, 0, 1), c.z - t->s * 1.18f) * .9f);
            PUT(d * 0.9f, TOWER);
        }
        /* lamps along the causeway */
        for (int i = 0; i < 5; i++) for (int s = -1; s <= 1; s += 2) {
            float y = 4.5f + i * 5.5f, x = 1.6f * sinf(y * 0.11f + 5) * step2(3, 20, y) + s * 1.55f;
            V q = v(p.x - x, p.y - y, p.z);
            PUT(minf(box(sub(q, v(0, 0, 0.8f)), v(0.14f, 0.14f, 0.8f)), box(sub(q, v(0, 0, 0.1f)), v(0.25f, 0.25f, 0.3f))), STONE);
            PUT(len(sub(q, v(0, 0, 1.85f))) - 0.17f, LAVA);
        }
    }
    *id = hit;
    return best;
}

static V sun_of(void) {
    if (act == 6) return norm(v(0.50f, 0.18f, 0.72f));
    if (act == 1) return norm(v(0.55f, -0.42f, 0.55f));
    if (act == 2) return norm(v(-0.38f, 0.80f, 0.34f));
    if (act == 3) return norm(v(0.15f, 0.8f, 0.42f));
    if (act == 4) return norm(v(-0.65f, 0.35f, 0.50f));
    return norm(v(0.30f, 0.90f, 0.36f));
}

static V sky(V d) {
    V sun = sun_of();
    float up = clampf(d.z, 0, 1), s = maxf(dot(d, sun), 0);
    V c = mul(d, 1 / (fabsf(d.z) + 0.16f));
    float cloud = fbm(v(c.x * 1.3f + act, c.y * 1.3f, act * 3.0f), 5);
    if (act == 6) {
        V s0 = mix3(v(0.72f, 0.88f, 0.96f), v(0.12f, 0.36f, 0.72f), powf(up, 0.50f));
        return mix3(s0, v(1.15f, 1.12f, 1.05f), step2(0.46f, 0.70f, cloud) * 0.85f);
    }
    if (act == 1) {
        V s0 = mix3(v(0.90f, 0.80f, 0.52f), v(0.20f, 0.42f, 0.60f), powf(up, 0.55f));
        s0 = mix3(s0, v(1.0f, 0.95f, 0.82f), step2(0.45f, 0.72f, cloud) * 0.7f);
        return add(s0, mul(v(1.0f, 0.82f, 0.45f), powf(s, 12) * 0.7f));
    }
    if (act == 2) {
        V s0 = mix3(v(1.0f, 0.74f, 0.42f), v(0.30f, 0.42f, 0.56f), powf(up, 0.5f));
        s0 = mix3(s0, v(1.0f, 0.82f, 0.60f), step2(0.52f, 0.75f, cloud) * 0.45f);
        return add(s0, add(mul(v(1, 0.7f, 0.35f), powf(s, 9) * 0.5f), mul(v(1, .95f, .8f), step2(0.9975f, 0.9985f, s) * 3)));
    }
    if (act == 3) {
        V s0 = mix3(v(1.0f, 0.27f, 0.05f), v(0.10f, 0.022f, 0.025f), powf(up, 0.42f));
        s0 = mix3(s0, v(0.055f, 0.022f, 0.022f), step2(0.38f, 0.62f, cloud) * 0.85f);
        V to = norm(v(5, 82, 15));
        float g = maxf(dot(d, to), 0);
        return add(s0, mul(v(1.0f, 0.34f, 0.07f), powf(g, 55) * 1.3f));
    }
    if (act == 4) {
        V s0 = mix3(v(0.46f, 0.66f, 0.80f), v(0.030f, 0.075f, 0.18f), powf(up, 0.45f));
        for (int k = 0; k < 2; k++) {
            float w = d.x * (2.6f + k) + 1.2f * fbm(v(d.x * 3, d.z * 2, k * 9), 3) + k * 1.7f;
            float band = d.z - 0.42f - 0.09f * sinf(w * 2.1f) - 0.13f * k;
            float a = band > 0 ? expf(-band * 9) : expf(band * 45);
            a *= 0.55f + 0.45f * noise(v(w * 16, d.z * 1.4f, k));
            s0 = add(s0, mul(mix3(v(0.10f, 0.95f, 0.62f), v(0.35f, 0.30f, 0.95f), clampf(band * 3.5f, 0, 1)), a * 0.62f));
        }
        float star = noise(mul(d, 90));
        return add(s0, mul(v(1, 1, 1), step2(0.90f, 0.96f, star) * up * 1.4f));
    }
    V s0 = mix3(v(0.50f, 0.20f, 0.56f), v(0.035f, 0.016f, 0.085f), powf(up, 0.45f));
    s0 = mix3(s0, v(0.36f, 0.13f, 0.50f), step2(0.45f, 0.75f, cloud) * 0.45f);
    float star = noise(mul(d, 95));
    s0 = add(s0, mul(v(1, .92f, 1), step2(0.89f, 0.95f, star) * up * 1.8f));
    float moon = dot(d, sun);
    if (moon > 0.984f) {
        V m = norm(sub(d, mul(sun, moon)));
        (void)m;
        float pits = fbm(mul(sub(d, sun), 24), 4);
        V face = mul(v(1.0f, 0.90f, 0.98f), 0.72f + 0.75f * (pits - 0.25f));
        s0 = mix3(s0, face, step2(0.984f, 0.9846f, moon));
    }
    return add(s0, mul(v(0.75f, 0.45f, 0.95f), powf(s, 30) * 0.55f));
}

static V view_pixel(float wx, float wz, float eye_x) {
    /* The opening is a real window: the eye moves, the frame stays where it is. */
    V eye = v(eye_x, -6.2f, 3.1f), d = norm(sub(v(wx, 0, wz), eye));
    float t = (-3.4f - eye.y) / d.y; /* starts a little before the opening */
    int id = 0, none;
    V p = eye;
    float limit = 130;
    for (int i = 0; i < 420; i++) {
        p = add(eye, mul(d, t));
        float h = map_view(p, &id);
        if (h < 0.0016f * t * 0.5f) break;
        t += h;
        if (t > limit || p.z > 45) { id = 0; break; }
    }
    V sun = sun_of(), back = sky(d);
    if (!id) return back;
    float e = 0.0022f * t + 0.004f;
    V n = norm(v(map_view(add(p, v(e, 0, 0)), &none) - map_view(sub(p, v(e, 0, 0)), &none),
                 map_view(add(p, v(0, e, 0)), &none) - map_view(sub(p, v(0, e, 0)), &none),
                 map_view(add(p, v(0, 0, e)), &none) - map_view(sub(p, v(0, 0, e)), &none)));
    float grain = fbm(mul(p, 2.2f), 4), fine = noise(mul(p, 11));
    V base, glow = v(0, 0, 0), key, fill, haze = sky(norm(v(d.x, d.y, 0.05f)));
    float fog = 0.016f;
    if (act == 6) {
        key = v(3.0f, 2.65f, 2.0f); fill = v(0.42f, 0.55f, 0.66f); fog = 0.0045f;
        float path = fabsf(p.x - 1.6f * sinf(p.y * 0.11f + 6) * step2(3, 20, p.y));
        V grass = mix3(v(0.060f, 0.13f, 0.022f), v(0.19f, 0.27f, 0.050f), grain * 0.9f + fine * 0.35f);
        base = mix3(v(0.30f, 0.21f, 0.12f), grass, step2(0.7f, 1.7f, path + 1.2f * (grain - 0.45f)));
        base = mix3(v(0.17f, 0.155f, 0.14f), base, step2(2.3f, 3.6f, p.y + grain)); /* stone floor inside */
        if (p.y > 24 && id == G) base = mix3(v(0.50f, 0.42f, 0.28f), base, step2(-0.9f, -0.1f, p.z));
        if (p.y > 45 && id == G) base = mix3(mul(v(0.36f, 0.35f, 0.32f), 0.5f + grain), v(0.08f, 0.16f, 0.045f), step2(0.35f, 0.60f, grain + 0.35f * n.z));
        if (id == TRUNK) base = mul(p.y < 4 ? v(0.24f, 0.14f, 0.075f) : v(0.26f, 0.20f, 0.14f), 0.5f + grain);
        if (id == LEAF) base = mix3(v(0.06f, 0.14f, 0.025f), v(0.19f, 0.30f, 0.055f), fine);
        if (id == STONE) base = mul(v(0.24f, 0.22f, 0.20f), 0.35f + 1.2f * grain);
        if (id == LAVA) { /* water here */
            float w = 0.07f;
            n = norm(v(w * (noise(v(p.x * 1.3f, p.y * 0.8f, 2)) - .5f), w * (noise(v(p.x * 1.1f, p.y * .9f, 7)) - .5f), 1));
            V r = sub(d, mul(n, 2 * dot(d, n)));
            base = mix3(v(0.05f, 0.34f, 0.34f), v(0.015f, 0.12f, 0.20f), step2(28, 52, p.y));
            glow = mul(sky(norm(v(r.x, r.y, fabsf(r.z)))), 0.22f + 0.5f * powf(1 - fabsf(d.z), 6));
        }
    } else if (act == 1) {
        key = v(3.1f, 2.45f, 1.35f); fill = v(0.34f, 0.44f, 0.40f); fog = 0.0062f;
        float path = fabsf(p.x - 1.6f * sinf(p.y * 0.11f + 1) * step2(3, 20, p.y));
        V grass = mix3(v(0.07f, 0.13f, 0.030f), v(0.20f, 0.26f, 0.065f), grain * 0.9f + fine * 0.3f);
        base = mix3(v(0.26f, 0.19f, 0.115f), grass, step2(0.9f, 2.0f, path + 1.2f * (grain - 0.45f)));
        if (id == TRUNK) base = mul(v(0.20f, 0.135f, 0.085f), 0.5f + grain);
        if (id == LEAF) base = mix3(v(0.05f, 0.115f, 0.022f), v(0.21f, 0.28f, 0.055f), fine);
        if (id == STONE) base = mix3(mul(v(0.40f, 0.37f, 0.31f), 0.5f + grain), v(0.12f, 0.17f, 0.06f), step2(0.45f, 0.62f, grain) * 0.8f);
    } else if (act == 2) {
        key = v(2.5f, 1.75f, 1.0f); fill = v(0.50f, 0.42f, 0.42f); fog = 0.0065f;
        base = mul(v(0.56f, 0.37f, 0.19f), 0.80f + 0.35f * grain);
        if (id == STONE) base = mul(v(0.46f, 0.34f, 0.22f), 0.45f + 1.1f * grain);
    } else if (act == 3) {
        key = v(0.75f, 0.22f, 0.09f); fill = v(0.30f, 0.085f, 0.055f); fog = 0.011f;
        base = mul(v(0.15f, 0.12f, 0.12f), 0.35f + 1.3f * grain);
        float low = p.z - 0.02f;
        if (id == G && p.y < 66) {
            float crust = ridge(v(p.x * 1.1f, p.y * 0.8f, 5), 4);
            float hot = (1 - step2(-0.16f, 0.16f, low));
            V lava = mix3(v(1.9f, 0.26f, 0.02f), v(3.2f, 1.65f, 0.35f), step2(0.30f, 0.62f, crust));
            lava = mix3(lava, v(0.16f, 0.035f, 0.02f), step2(0.62f, 0.40f, 1 - crust) * 0);
            glow = mul(lava, hot);
            glow = add(glow, mul(v(0.85f, 0.17f, 0.02f), expf(-maxf(low, 0) * 2.3f) * (1 - hot) * 0.55f * (0.5f + 0.5f * n.z)));
        } else if (id == G) { /* streams down the volcano */
            float a = (p.x - 5) * 0.5f + 1.6f * noise(v(p.x * .3f, p.z * .35f, 1));
            float run = minf(fabsf(a - 0.6f), minf(fabsf(a + 2.6f), fabsf(a - 4.1f)));
            glow = mul(v(2.6f, 0.75f, 0.08f), (1 - step2(0.10f, 0.42f, run)) * step2(2, 8, p.z));
            glow = add(glow, mul(v(2.8f, 1.1f, 0.2f), step2(14.4f, 16.3f, p.z)));
        } else glow = mul(v(0.9f, 0.18f, 0.02f), expf(-maxf(p.z, 0) * 1.2f) * 0.5f);
    } else if (act == 4) {
        key = v(1.25f, 1.45f, 1.75f); fill = v(0.28f, 0.42f, 0.62f); fog = 0.011f;
        base = mul(v(0.66f, 0.74f, 0.82f), 0.85f + 0.3f * grain);
        float steep = step2(0.72f, 0.50f, n.z) * 0 + (1 - step2(0.50f, 0.74f, n.z));
        if (p.y > 20) base = mix3(base, v(0.13f, 0.17f, 0.24f), steep * 0.85f);
        if (id == ICE) {
            base = mix3(v(0.12f, 0.36f, 0.52f), v(0.45f, 0.78f, 0.90f), grain);
            float rim = powf(1 - fabsf(dot(n, d)), 2.0f);
            glow = add(mul(v(0.10f, 0.34f, 0.46f), 0.55f), mul(v(0.45f, 0.85f, 1.0f), rim * 0.55f));
            V r = sub(d, mul(n, 2 * dot(d, n)));
            glow = add(glow, mul(sky(norm(v(r.x, fabsf(r.y), fabsf(r.z)))), 0.30f));
        }
    } else {
        key = v(0.95f, 0.72f, 1.25f); fill = v(0.20f, 0.12f, 0.33f); fog = 0.013f;
        haze = v(0.17f, 0.065f, 0.24f);
        float a = p.x / 0.8f, b = p.y / 0.8f;
        float j = minf(minf(a - floorf(a), 1 - a + floorf(a)), minf(b - floorf(b), 1 - b + floorf(b)));
        base = mul(v(0.23f, 0.20f, 0.27f), (0.45f + grain) * (0.5f + 0.5f * step2(0.02f, 0.09f, j)));
        if (id == TOWER) {
            base = mul(v(0.15f, 0.12f, 0.19f), 0.5f + grain);
            float u = fabsf(n.x) > fabsf(n.y) ? p.y : p.x;
            float cu = u / 0.75f, cz = p.z / 1.25f;
            float fu = cu - floorf(cu) - 0.5f, fz = cz - floorf(cz);
            float on = hash3((int)floorf(cu), (int)floorf(cz), (int)(p.y / 7));
            if (fabsf(n.z) < 0.3f && arch(fu, fz, 0.17f, 0.55f, 0.1f) < 0 && fz > 0.2f && on > 0.52f)
                glow = mix3(v(2.1f, 1.15f, 0.40f), v(1.2f, 0.5f, 2.0f), on > 0.82f);
        }
        if (id == LAVA) glow = v(1.7f, 0.9f, 2.6f);
        for (int i = 0; i < 5; i++) { /* lamplight on the stones */
            float y = 4.5f + i * 5.5f, x = 1.6f * sinf(y * 0.11f + 5) * step2(3, 20, y);
            for (int s = -1; s <= 1; s += 2) {
                V l = sub(v(x + s * 1.55f, y, 1.85f), p);
                float r = len(l);
                glow = add(glow, mul(had(base, v(1.5f, 0.75f, 2.3f)), maxf(dot(n, mul(l, 1 / r)), 0.1f) * 1.3f / (0.6f + r * r)));
            }
        }
    }
    float shadow = 1;
    if (dot(n, sun) > 0) {
        float q = 0.08f + e * 3;
        for (int i = 0; i < 50 && q < 26; i++) {
            float h = map_view(add(p, mul(sun, q)), &none);
            if (h < 0.004f) { shadow = 0; break; }
            shadow = minf(shadow, 9 * h / q);
            q += clampf(h, 0.08f, 1.6f);
        }
    }
    float ao = 1, w = 1;
    for (int i = 1; i <= 4; i++) { float q = 0.16f * i; ao -= clampf(q - map_view(add(p, mul(n, q)), &none), 0, q) * w * 1.1f; w *= 0.7f; }
    ao = clampf(ao, 0.15f, 1);
    V c = had(base, add(mul(key, maxf(dot(n, sun), 0) * shadow), mul(fill, (0.6f + 0.4f * n.z) * ao)));
    if (act == 1 && id == LEAF) /* light through the leaves */
        c = add(c, had(v(0.34f, 0.42f, 0.07f), mul(key, 0.16f * ao * (0.4f + fine))));
    c = add(c, glow);
    float k = 1 - expf(-fog * maxf(t - 7, 0) * (act == 3 ? 1.0f : 1.25f));
    c = mix3(c, mix3(haze, back, 0.35f), clampf(k, 0, 1));
    return c;
}

static unsigned char tone(float x, float exposure) { /* filmic */
    x = maxf(x, 0) * exposure;
    x = x * (2.51f * x + 0.03f) / (x * (2.43f * x + 0.59f) + 0.14f);
    return (unsigned char)(255 * powf(clampf(x, 0, 1), 1 / 2.2f) + 0.5f);
}

static void save(const char *name, const char *end, const void *data, size_t size) {
    char path[600];
    snprintf(path, sizeof path, "%s%s", name, end);
    FILE *f = fopen(path, "wb");
    if (!f || fwrite(data, 1, size, f) != size) { perror(path); exit(1); }
    fclose(f);
}

int main(int count, char **args) {
    if (count < 5) return 2;
    if (!strcmp(args[1], "cave")) {
        int width = 2060, height = 1400, n = atoi(args[2]);
        float left = -960, top = -490;
        with_chains = atoi(args[3]);
        int from = 0, to = height;
        set_lights();
        unsigned char *rgb = calloc(width * height, 3), *ids = calloc((size_t)width * height, n * n);
        #pragma omp parallel for schedule(dynamic, 2)
        for (int y = from; y < to; y++) for (int x = 0; x < width; x++) {
            V sum = v(0, 0, 0);
            int solid = 0;
            for (int k = 0; k < n * n; k++) {
                int id;
                V c = cave_pixel(left + x + (k % n + 0.5f) / n, top + y + (k / n + 0.5f) / n, &id);
                ids[((size_t)y * width + x) * n * n + k] = id;
                if (id >= GLASS && id < GLASS + PORTALS + FLOATS) continue;
                sum = add(sum, v(minf(c.x, 2), minf(c.y, 2), minf(c.z, 2)));
                solid++;
            }
            sum = mul(sum, 1.0f / (solid ? solid : 1));
            unsigned char *o = rgb + ((size_t)y * width + x) * 3;
            o[0] = tone(sum.x, 1.25f); o[1] = tone(sum.y, 1.25f); o[2] = tone(sum.z, 1.25f);
        }
        save(args[4], ".rgb", rgb, (size_t)width * height * 3);
        save(args[4], ".id", ids, (size_t)width * height * n * n);
    } else {
        act = atoi(args[2]);
        int n = atoi(args[3]), width = 116, height = 272;
        float eye = atof(args[4]), wide = 25.0f;
        unsigned char *rgb = malloc(width * height * 3);
        #pragma omp parallel for schedule(dynamic, 2)
        for (int y = 0; y < height; y++) for (int x = 0; x < width; x++) {
            V sum = v(0, 0, 0);
            for (int k = 0; k < n * n; k++) {
                float a = (x + (k % n + 0.5f) / n - width / 2.0f) / wide;
                float b = (height - 2 - y - (k / n + 0.5f) / n) / 31.0f;
                V c = view_pixel(a * 1.15f, b - 0.85f, eye);
                sum = add(sum, v(minf(c.x, 2.5f), minf(c.y, 2.5f), minf(c.z, 2.5f)));
            }
            sum = mul(sum, 1.0f / (n * n));
            unsigned char *o = rgb + (y * width + x) * 3;
            float ex = act == 6 ? 0.72f : act == 2 ? 0.66f : act == 4 ? 0.62f : act == 3 ? 0.68f : act == 5 ? 0.72f : 0.85f;
            o[0] = tone(sum.x, ex); o[1] = tone(sum.y, ex); o[2] = tone(sum.z, ex);
        }
        save(args[5], ".rgb", rgb, width * height * 3);
    }
    return 0;
}
