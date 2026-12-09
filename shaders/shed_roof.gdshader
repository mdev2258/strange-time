// The sheds' roofs (tools/pompey/sheds.py): profiled steel or old corrugated asbestos
// cement, laid eaves to ridge, with strips of milky rooflights that glow when the unit's
// working late. Flat roofs are grey membrane with seams and puddles.
//   UV    = (metres along the eaves, metres up the slope); flat roofs: world x, z
//   UV2   = (slope length, span); a negative span means a flat roof
//   COLOR = (seed, ...)
shader_type spatial;

uniform float open = 0.0;      // working hours (scripts/sky_cycle.gd)
global uniform float night;

#include "res://shaders/grime.gdshaderinc"

varying vec3 wpos;
varying vec3 along_w;
varying float ny;

void vertex() {
    wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    vec3 n = normalize(NORMAL);
    ny = n.y;
    along_w = abs(n.y) < 0.999 ? normalize(cross(vec3(0.0, 1.0, 0.0), n)) : vec3(1.0, 0.0, 0.0);
}

const vec3 STEEL[5] = vec3[](vec3(0.6, 0.62, 0.61), vec3(0.3, 0.33, 0.36), vec3(0.2, 0.3, 0.25),
                             vec3(0.34, 0.36, 0.26), vec3(0.22, 0.28, 0.37));

float hs(float seed, float k) {
    return g_hash(vec2(seed * 1.31 + k * 7.7, k * 3.1 + 0.5));
}

void fragment() {
    float seed = floor(COLOR.r * 255.0 + 0.5);
    float x = UV.x;
    float v = UV.y;
    float slope = UV2.x;
    bool flat_roof = UV2.y < 0.0;
    vec3 gm = grime_at(wpos);
    float grime = clamp(gm.r + (gm.b - 0.5) * 0.5, 0.0, 1.0);
    float damp = gm.g;
    vec3 albedo;
    vec3 emit = vec3(0.0);
    float rough = 0.5;
    float metal = 0.0;
    float tilt = 0.0;
    float aa = clamp(1.0 - fwidth(x) * 6.0, 0.0, 1.0);

    if (ny < 0.0) {
        // Underneath the overhang.
        albedo = vec3(0.25);
        rough = 0.8;
    } else if (flat_roof) {
        albedo = vec3(0.2, 0.2, 0.21) * (0.85 + 0.25 * g_noise(wpos.xz * 0.3));
        if (fract(x / 1.0) < 0.03 * aa) albedo *= 0.75;                 // membrane seams
        rough = 0.75;
        float pond = smoothstep(0.55, 0.7, g_fbm(wpos.xz * 0.08 + seed)) * wetness;
        albedo = mix(albedo, vec3(0.03), pond);
        rough = mix(rough, 0.05, pond);
        metal = 0.0;
        // Rooflight domes in a grid.
        vec2 g = fract(wpos.xz / 9.0);
        if (hs(seed, 5.0) < 0.6 && abs(g.x - 0.5) < 0.07 && abs(g.y - 0.5) < 0.07) {
            albedo = vec3(0.7, 0.72, 0.66) * (1.0 - grime * 0.4);
            emit = vec3(0.9, 0.9, 0.8) * 0.4 * open * night;
            rough = 0.3;
        }
    } else {
        bool old = hs(seed, 1.0) < 0.3;
        if (old) {
            // Big six corrugated cement: wide ribs, mossy, lichen spots.
            float t = fract(x / 0.146);
            float c = 0.5 + 0.5 * cos(t * 6.2832);
            albedo = vec3(0.55, 0.55, 0.5) * (0.85 + 0.2 * c * aa + 0.1 * aa);
            tilt = sin(t * 6.2832) * 0.5 * aa;
            if (fract(v / 2.4) < 0.025) albedo *= 0.7;                    // laps
            rough = 0.92;
            float li = g_noise(vec2(x, v) * 2.5 + seed);
            if (li > 0.72) albedo = mix(albedo, vec3(0.78, 0.76, 0.58), 0.6);
            float moss = damp * g_fbm(vec2(x, v) * 0.8 + seed) * (1.0 - smoothstep(0.0, slope, v) * 0.6);
            albedo = mix(albedo, vec3(0.16, 0.22, 0.08), clamp(moss * 1.4, 0.0, 0.7));
        } else {
            albedo = STEEL[int(hs(seed, 2.0) * 5.0) % 5];
            float t = fract(x / 0.333);
            float crown = t < 0.12 ? 1.0 : 0.0;
            albedo *= mix(0.9, 1.06, crown * aa + (1.0 - aa) * 0.3);
            tilt = (t > 0.12 && t < 0.18 ? 0.6 : (t > 0.94 ? -0.6 : 0.0)) * aa;
            metal = 0.35;
            rough = 0.45;
        }
        // Rooflights: every few sheets, staggered runs up the slope.
        float sheet = floor(x / 1.0);
        float every = 3.0 + floor(hs(seed, 3.0) * 3.0);
        float run = floor(v / 3.2);
        bool rl = mod(sheet + mod(run, 2.0) * floor(every * 0.5), every) < 0.5 && v > 1.2 && v < slope - 1.0
                  && fract(v / 3.2) > 0.08 && hs(seed, 4.0) < 0.85;
        if (rl) {
            albedo = vec3(0.68, 0.72, 0.66) * (1.0 - grime * 0.45);
            albedo = mix(albedo, vec3(0.3, 0.35, 0.2), damp * 0.4);       // green with algae
            rough = 0.35;
            metal = 0.0;
            emit = vec3(0.9, 0.92, 0.85) * 0.35 * open * night;
        }
        // Dirt washing down the slope, worse at the eaves.
        float wash = g_noise(vec2(x * 1.5, v * 0.15 + seed));
        albedo *= 1.0 - grime * (0.15 + 0.25 * smoothstep(0.5, 0.9, wash)) * (1.0 - smoothstep(0.0, slope, v) * 0.5);
    }
    albedo *= mix(1.0, 0.7, wetness);
    rough = mix(rough, rough * 0.4, wetness);
    if (tilt != 0.0) {
        NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(along_w, 0.0)).xyz * tilt);
    }
    ALBEDO = albedo;
    EMISSION = emit;
    ROUGHNESS = rough;
    METALLIC = metal;
}
