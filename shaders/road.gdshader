// Wet asphalt with puddles. Puddles are near-mirror smooth so screen-space
// reflections pick up the street lamps and windows.
shader_type spatial;

uniform vec3 asphalt : source_color = vec3(0.11, 0.11, 0.12);
uniform sampler2D puddle_noise : repeat_enable, filter_linear_mipmap;
uniform sampler2D grain_noise : repeat_enable, filter_linear_mipmap;
uniform float puddle_threshold = 0.58;

varying vec3 world_pos;

void vertex() {
    world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
    float grain = texture(grain_noise, world_pos.xz * 0.4).r;
    float p = texture(puddle_noise, world_pos.xz * 0.025).r;
    float puddle = smoothstep(puddle_threshold, puddle_threshold + 0.05, p);
    vec3 col = asphalt * (0.75 + 0.5 * grain);
    ALBEDO = mix(col, asphalt * 0.45, puddle);
    ROUGHNESS = mix(0.45 + 0.35 * grain, 0.02, puddle);
    SPECULAR = 0.5;
}
