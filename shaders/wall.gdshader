// Building walls. World-space, so any box gets bricks without UVs.
// brick = 1: running-bond brick with mortar. brick = 0: painted render / pebbledash.
// Grime builds up towards the pavement. Flat tops get roof colour.
shader_type spatial;

uniform vec3 base_color : source_color = vec3(0.5, 0.3, 0.24);
uniform float brick = 1.0;
uniform vec3 mortar_color : source_color = vec3(0.42, 0.41, 0.38);
uniform vec3 roof_color : source_color = vec3(0.17, 0.18, 0.21);

varying vec3 world_pos;
varying vec3 world_normal;

void vertex() {
    world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float value_noise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    float a = hash(i);
    float b = hash(i + vec2(1.0, 0.0));
    float c = hash(i + vec2(0.0, 1.0));
    float d = hash(i + vec2(1.0, 1.0));
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

void fragment() {
    vec3 n = abs(normalize(world_normal));
    if (n.y > 0.7) {
        ALBEDO = roof_color;
        ROUGHNESS = 0.5;
    } else {
        vec2 uv = n.x > n.z ? world_pos.zy : world_pos.xy;
        float grime = clamp(1.0 - world_pos.y * 0.3, 0.0, 1.0) * 0.35
            + value_noise(vec2(uv.x * 1.5, uv.y * 0.12)) * 0.15;
        vec3 col;
        float rough;
        if (brick > 0.5) {
            vec2 b = uv / vec2(0.225, 0.075);
            float row = floor(b.y);
            b.x += mod(row, 2.0) * 0.5;
            vec2 id = floor(b);
            vec2 f = fract(b);
            float m = max(1.0 - step(0.05, f.x), 1.0 - step(0.14, f.y));
            float v = hash(id);
            // Fade the pattern out in the distance so it doesn't shimmer.
            float aa = clamp(length(fwidth(b)) * 1.2, 0.0, 1.0);
            m = mix(m, 0.2, aa);
            v = mix(v, 0.5, aa);
            col = mix(base_color * (0.8 + 0.4 * v), mortar_color, m);
            rough = 0.85;
        } else {
            vec2 s_uv = uv * 18.0;
            float speck = value_noise(s_uv);
            float aa = clamp(length(fwidth(s_uv)) * 0.8, 0.0, 1.0);
            speck = mix(speck, 0.5, aa);
            col = base_color * (0.88 + 0.24 * speck);
            rough = 0.92;
        }
        ALBEDO = col * (1.0 - grime);
        ROUGHNESS = rough;
    }
}
