// Wet asphalt with puddles. Uses the Poly Haven asphalt textures, then lays
// near-mirror puddles over the top so screen-space reflections catch the lamps.
shader_type spatial;

uniform sampler2D asphalt_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D asphalt_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D asphalt_rough : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D puddle_noise : repeat_enable, filter_linear_mipmap;
uniform float tile_size = 3.0;
uniform float puddle_threshold = 0.58;
uniform float wet_darken = 0.75;

varying vec3 world_pos;

void vertex() {
    world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
    vec2 uv = world_pos.xz / tile_size;
    float p = texture(puddle_noise, world_pos.xz * 0.025).r;
    float puddle = smoothstep(puddle_threshold, puddle_threshold + 0.05, p);
    vec3 base = texture(asphalt_albedo, uv).rgb * wet_darken;
    float rough = texture(asphalt_rough, uv).r;
    ALBEDO = mix(base, base * 0.5, puddle);
    ROUGHNESS = mix(rough * 0.8, 0.02, puddle);
    NORMAL_MAP = mix(texture(asphalt_normal, uv).rgb, vec3(0.5, 0.5, 1.0), puddle);
    SPECULAR = 0.5;
}
