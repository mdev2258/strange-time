// Asphalt, wet or dry, as grimy as the area (shaders/grime.gdshaderinc). Poly Haven
// asphalt, then on top: trench repairs and pothole patches in newer, smoother
// tarmac with a black bitumen seam; oil drips; general wear. When it has rained
// (scripts/sky_cycle.gd) the road darkens, goes glossy and grows near-mirror puddles
// in the dips so screen-space reflections catch the lamps, and while it is still
// raining, drops ring the puddles.
shader_type spatial;

uniform sampler2D asphalt_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D asphalt_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D asphalt_rough : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D patch_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D patch_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D puddle_noise : repeat_enable, filter_linear_mipmap;
uniform float tile_size = 3.0;
uniform float patch_size = 3.0;
uniform float puddle_threshold = 0.58;
uniform float wet_darken = 0.75;

#include "res://shaders/grime.gdshaderinc"

varying vec3 world_pos;

void vertex() {
    world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

// One raindrop ring per cell, each on its own clock. Returns a normal offset.
vec2 ripples(vec2 p, float t) {
    vec2 cell = floor(p);
    vec2 f = fract(p);
    float h = g_hash(cell);
    float age = fract(t + h);
    vec2 centre = vec2(g_hash(cell + 1.7), g_hash(cell + 4.3)) * 0.6 + 0.2;
    vec2 d = f - centre;
    float r = length(d) + 1e-4;
    float ring = exp(-pow((r - age * 0.35) * 28.0, 2.0)) * (1.0 - age);
    return d / r * ring;
}

// Patches: rough-edged rectangles on a jittered grid, more of them where it's grim.
// Returns (inside 0..1, seam 0..1).
vec2 patches(vec2 p, float amount) {
    vec2 cell = floor(p / 6.0);
    vec2 f = p - cell * 6.0;
    float h = g_hash(cell + 31.0);
    if (h > amount) {
        return vec2(0.0);
    }
    vec2 c = vec2(g_hash(cell + 2.0), g_hash(cell + 5.0)) * 2.0 + 2.0;
    vec2 half_size = vec2(0.6 + 2.2 * g_hash(cell + 7.0), 0.5 + 1.6 * g_hash(cell + 9.0));
    vec2 d = abs(f - c) - half_size + (g_noise(p * 2.5) - 0.5) * 0.25;
    float inside_d = max(d.x, d.y);
    return vec2(step(inside_d, 0.0), 1.0 - smoothstep(0.0, 0.06, abs(inside_d)));
}

void fragment() {
    vec2 xz = world_pos.xz;
    vec2 uv = xz / tile_size;
    vec3 gm = grime_at(world_pos);
    float grime = clamp(gm.r + (gm.b - 0.5) * 0.6, 0.0, 1.0);

    // The Poly Haven asphalt is a fresh, pale grey; worn British tarmac in full sun is
    // darker than that, or the road glares brighter than the pavement.
    vec3 base = texture(asphalt_albedo, uv).rgb * 0.8;
    float rough = texture(asphalt_rough, uv).r;
    vec3 nrm = texture(asphalt_normal, uv).rgb;

    // Repairs.
    vec2 pt = patches(xz, 0.08 + 0.35 * grime);
    if (pt.x > 0.5) {
        // Newer is darker: never paler than the worn road round it.
        float shade = 0.4 + 0.3 * g_hash(floor(xz / 6.0) + 11.0);
        base = texture(patch_albedo, xz / patch_size).rgb * shade;
        nrm = texture(patch_normal, xz / patch_size).rgb;
        rough = 0.75;
    }
    base = mix(base, vec3(0.02), pt.y * 0.85);                   // bitumen seam
    // Oil drips and general grot.
    float oil = smoothstep(0.62, 0.8, g_fbm(xz * 0.35 + 40.0)) * (0.3 + 0.7 * grime);
    base *= 1.0 - 0.45 * oil;
    rough = mix(rough, 0.35, oil * 0.6);
    base *= 1.0 - 0.25 * grime * g_fbm(xz * 0.12);
    base = mix(base, base * vec3(1.0, 0.96, 0.9), grime * 0.4);

    // Wet: darker, glossier, and puddles fill from the deepest dips outwards.
    base *= mix(1.0, wet_darken, wetness);
    rough = mix(min(1.0, rough * 1.1), rough * 0.75, wetness);
    float p = texture(puddle_noise, xz * 0.025).r + grime * 0.04;
    float thr = mix(1.06, puddle_threshold, puddles);
    float puddle = smoothstep(thr, thr + 0.05, p) * step(0.01, puddles);

    vec3 flat_n = vec3(0.5, 0.5, 1.0);
    if (rain > 0.01 && puddle > 0.01) {
        vec2 w = ripples(xz * 3.0, TIME * 1.3) + ripples(xz * 4.1 + 17.0, TIME * 1.7);
        flat_n.xy += w * 0.5 * rain;
    }
    ALBEDO = mix(base, base * 0.5, puddle);
    ROUGHNESS = mix(rough, 0.02, puddle);
    NORMAL_MAP = mix(nrm, flat_n, puddle);
    SPECULAR = 0.5;
}
