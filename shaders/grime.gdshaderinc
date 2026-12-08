// Shared by every outdoor surface: where Pompey is grimy (tools/pompey/grime_map.py)
// and how wet it is (scripts/sky_cycle.gd). Globals live in project.godot.
global uniform sampler2D grime_map;
global uniform vec4 grime_rect;      // x0, z0, width, depth of the map in metres
global uniform float wetness;        // 0 dry .. 1 soaked
global uniform float puddles;        // 0 none .. 1 after a downpour
global uniform float rain;           // how hard it's raining right now

// R grime, G damp, B street-to-street noise.
vec3 grime_at(vec3 wp) {
    return texture(grime_map, (wp.xz - grime_rect.xy) / grime_rect.zw).rgb;
}

float g_hash(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float g_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(g_hash(i), g_hash(i + vec2(1.0, 0.0)), u.x),
               mix(g_hash(i + vec2(0.0, 1.0)), g_hash(i + vec2(1.0, 1.0)), u.x), u.y);
}

float g_fbm(vec2 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 4; i++) {
        v += a * g_noise(p);
        p = p * 2.03 + 17.1;
        a *= 0.5;
    }
    return v;
}
