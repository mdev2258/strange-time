// Shared by the wall shader (building.gdshader) and the house kit's window and
// door pockets (window.gdshader, reveal.gdshader), so a window looks the same
// painted on a far wall as it does modelled up close: same bricks, same lit
// rooms, same curtains.

uniform sampler2D brick_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D brick_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D render_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D render_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float brick_size = 1.0;
uniform float render_size = 2.23;
// Two more bricks: yellow/red London stock and an older, sootier red.
uniform sampler2D brick2_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D brick2_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D brick3_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D brick3_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float brick2_size = 2.0;
uniform float brick3_size = 2.5;
// Stained, tired render for the grimy streets.
uniform sampler2D dirty_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float dirty_size = 1.0;

// Set by scripts/sky_cycle.gd as the day goes round.
global uniform float lights_on;    // scales the chance a window is lit (0 at noon, ~1.5 at teatime)
global uniform float night;        // porch lights and hall lights on
global uniform float daylight;     // 0 at night, 1 at noon: how bright it is indoors

const vec3 BRICKS[4] = vec3[](vec3(1.0), vec3(0.92, 0.84, 0.8), vec3(0.78, 0.72, 0.7), vec3(1.0, 0.9, 0.8));
const vec3 RENDERS[5] = vec3[](vec3(1.0, 0.97, 0.88), vec3(0.93), vec3(0.84, 0.92, 0.87), vec3(0.85, 0.89, 1.0), vec3(1.0, 0.87, 0.84));
const vec3 LIT[4] = vec3[](vec3(1.0, 0.75, 0.42), vec3(1.0, 0.84, 0.6), vec3(1.0, 0.68, 0.4), vec3(1.0, 0.6, 0.35));
// Front doors, the same colours as tools/pompey/kit_place.py DOOR_PAL.
const vec3 DOORS[6] = vec3[](vec3(0.4, 0.05, 0.05), vec3(0.07, 0.13, 0.3), vec3(0.07, 0.2, 0.12), vec3(0.05), vec3(0.85, 0.85, 0.83), vec3(0.45, 0.3, 0.12));
const vec3 SILL = vec3(0.72, 0.7, 0.64);
// Curtain fabrics.
const vec3 FABRIC[6] = vec3[](vec3(0.45, 0.1, 0.1), vec3(0.75, 0.68, 0.5), vec3(0.15, 0.25, 0.4), vec3(0.3, 0.35, 0.22), vec3(0.6, 0.6, 0.58), vec3(0.4, 0.22, 0.35));

// Inputs are whole numbers, so this is the same for every pixel of a window.
float whash(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

// A 32-bit integer hash. tools/pompey/kit_place.py has the same one, so the map
// builder knows which window is which before the GPU does.
uint ihash(uint a, uint b, uint c, uint d) {
    uint h = (a * 73856093u) ^ (b * 19349663u) ^ (c * 83492791u) ^ (d * 1640531527u);
    h ^= h >> 16u;
    h *= 2146121005u;
    h ^= h >> 15u;
    h *= 1274126177u;
    h ^= h >> 16u;
    return h;
}

// The k-th random number of window r10 (0..1023).
float wr(float r10, uint k) {
    return float(ihash(uint(r10), k, 7u, 3u) & 65535u) / 65536.0;
}

// How grimy a building is: the area's level, nudged per street and per house.
float house_grime(vec3 p, float seed) {
    vec3 gm = grime_at(p);
    return clamp(gm.r + (gm.b - 0.5) * 0.5 + (whash(vec2(seed, 91.0)) - 0.5) * 0.45, 0.0, 1.0);
}

// The wall's own brick or render at wall coordinates t (metres along, height),
// tinted per house: base colour and tangent-space normal.
void wall_base(float seed, bool brick, float grime, vec2 t, vec2 wq, out vec3 base, out vec3 nrm) {
    vec3 tint = brick ? BRICKS[int(seed) % 4] : RENDERS[int(seed * 7.0) % 5];
    if (brick) {
        // The grimier the area, the more sooty old reds and London stocks.
        float pick = whash(vec2(seed, 17.0));
        if (pick < 0.5 - 0.25 * grime) {
            base = texture(brick_albedo, t / brick_size).rgb * tint;
            nrm = texture(brick_normal, t / brick_size).rgb;
        } else if (pick < 0.78) {
            base = texture(brick2_albedo, t / brick2_size).rgb * mix(tint, vec3(1.0), 0.5);
            nrm = texture(brick2_normal, t / brick2_size).rgb;
        } else {
            base = texture(brick3_albedo, t / brick3_size).rgb * mix(tint, vec3(1.0), 0.5);
            nrm = texture(brick3_normal, t / brick3_size).rgb;
        }
    } else {
        base = texture(render_albedo, t / render_size).rgb * tint;
        nrm = texture(render_normal, t / render_size).rgb;
        // Stained patches of tired render.
        float stain = smoothstep(0.4, 0.7, g_fbm(wq * 0.45 + seed) + grime * 0.25 - 0.1);
        vec3 dirty = texture(dirty_albedo, t / dirty_size).rgb;
        base = mix(base, dirty * mix(tint, vec3(1.0), 0.4) * 0.95, stain * grime);
    }
}

// Who's in: is window r10 lit, with this lit level (0..15)?
bool window_lit(float r10, float litq) {
    return r10 / 1024.0 < (0.04 + 0.02 * litq) * lights_on;
}

// A boarded-up window, now and then, on the worst streets.
bool window_boarded(float r10, float grime) {
    return grime > 0.6 && wr(r10, 6u) < 0.05 * (grime - 0.5);
}

// The lamp in a lit room (or the telly).
vec3 room_lamp(float r10, float seed) {
    vec3 c = LIT[int(wr(r10, 5u) * 4.0) % 4];
    if (wr(r10, 4u) < 0.18) {
        // Someone's watching telly: cold flicker.
        float t = floor(TIME * 6.0 + wr(r10, 8u) * 50.0);
        c = vec3(0.45, 0.6, 1.0) * (0.45 + 0.55 * whash(vec2(t, seed + r10)));
    }
    return c;
}

// What hangs in the window, at pane coordinates q (metres from the pane's
// centre) for a pane of half size hs: x = how much it covers (0..1), rgb its colour.
// Curtains to the sides (or drawn), nets, venetian blinds.
vec4 window_dressing(float r10, vec2 q, vec2 hs) {
    float style = wr(r10, 1u);
    vec3 fabric = FABRIC[int(wr(r10, 3u) * 6.0) % 6];
    float folds = 0.82 + 0.18 * sin(q.x * 38.0 + wr(r10, 9u) * 6.0);
    if (style < 0.42) {
        // Curtains open, hanging at the sides.
        float open_w = hs.x * mix(0.45, 0.8, wr(r10, 10u));
        float c = step(open_w, abs(q.x - (wr(r10, 11u) - 0.5) * 0.15));
        return vec4(fabric * folds, c);
    } else if (style < 0.55) {
        // Drawn, a crack of light down the middle.
        return vec4(fabric * folds, step(0.03, abs(q.x - (wr(r10, 11u) - 0.5) * 0.2)));
    } else if (style < 0.75) {
        // Net curtains over the lower part.
        float mesh = 0.7 + 0.3 * step(0.5, fract(q.x * 40.0)) * step(0.5, fract(q.y * 40.0));
        float top = mix(0.1, 0.9, wr(r10, 12u)) * hs.y;
        return vec4(vec3(0.85, 0.85, 0.8) * mesh, step(q.y, top) * 0.7);
    } else if (style < 0.88) {
        // Venetian blind down to here.
        float bottom = mix(-0.6, 0.7, wr(r10, 13u)) * hs.y;
        float slat = 0.75 + 0.25 * step(0.35, fract(q.y * 18.0));
        return vec4(vec3(0.82, 0.8, 0.74) * slat, step(bottom, q.y));
    }
    return vec4(0.0);
}
