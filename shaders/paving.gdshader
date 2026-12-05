// Pavement slabs, damp.
shader_type spatial;

uniform vec3 base_color : source_color = vec3(0.45, 0.45, 0.46);
uniform float slab = 0.6;

varying vec3 world_pos;

void vertex() {
    world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

void fragment() {
    vec2 uv = world_pos.xz / slab;
    vec2 id = floor(uv);
    vec2 f = fract(uv);
    float line = max(1.0 - step(0.035, f.x), 1.0 - step(0.035, f.y));
    float v = hash(id);
    float aa = clamp(length(fwidth(uv)) * 1.5, 0.0, 1.0);
    line = mix(line, 0.1, aa);
    v = mix(v, 0.5, aa);
    ALBEDO = base_color * (0.85 + 0.3 * v) * (1.0 - line * 0.45);
    ROUGHNESS = mix(0.35 + 0.4 * v, 0.9, line);
}
