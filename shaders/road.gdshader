// Asphalt, wet or dry. Uses the Poly Haven asphalt textures. When it has rained
// (scripts/sky_cycle.gd sets the uniforms) the road darkens, goes glossy and grows
// near-mirror puddles in the dips so screen-space reflections catch the lamps;
// while it is still raining, drops ring the puddles.
shader_type spatial;

uniform sampler2D asphalt_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D asphalt_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D asphalt_rough : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D puddle_noise : repeat_enable, filter_linear_mipmap;
uniform float tile_size = 3.0;
uniform float puddle_threshold = 0.58;
uniform float wet_darken = 0.75;
uniform float wetness = 1.0;    // 0 bone dry .. 1 soaked
uniform float puddles = 1.0;    // 0 none .. 1 after a proper downpour
uniform float rain = 0.0;       // 0 .. 1, how hard it is raining now

varying vec3 world_pos;

void vertex() {
    world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float hash(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

// One raindrop ring per cell, each on its own clock. Returns a normal offset.
vec2 ripples(vec2 p, float t) {
    vec2 cell = floor(p);
    vec2 f = fract(p);
    float h = hash(cell);
    float age = fract(t + h);
    vec2 centre = vec2(hash(cell + 1.7), hash(cell + 4.3)) * 0.6 + 0.2;
    vec2 d = f - centre;
    float r = length(d) + 1e-4;
    float ring = exp(-pow((r - age * 0.35) * 28.0, 2.0)) * (1.0 - age);
    return d / r * ring;
}

void fragment() {
    vec2 uv = world_pos.xz / tile_size;
    float p = texture(puddle_noise, world_pos.xz * 0.025).r;
    // Puddles fill from the deepest dips outwards.
    float thr = mix(1.02, puddle_threshold, puddles);
    float puddle = smoothstep(thr, thr + 0.05, p) * step(0.01, puddles);
    vec3 base = texture(asphalt_albedo, uv).rgb * mix(1.0, wet_darken, wetness);
    float rough = texture(asphalt_rough, uv).r;
    rough = mix(min(1.0, rough * 1.1), rough * 0.8, wetness);
    vec3 nrm = texture(asphalt_normal, uv).rgb;

    vec3 flat_n = vec3(0.5, 0.5, 1.0);
    if (rain > 0.01 && puddle > 0.01) {
        vec2 w = ripples(world_pos.xz * 3.0, TIME * 1.3) + ripples(world_pos.xz * 4.1 + 17.0, TIME * 1.7);
        flat_n.xy += w * 0.5 * rain;
    }
    ALBEDO = mix(base, base * 0.5, puddle);
    ROUGHNESS = mix(rough, 0.02, puddle);
    NORMAL_MAP = mix(nrm, flat_n, puddle);
    SPECULAR = 0.5;
}
