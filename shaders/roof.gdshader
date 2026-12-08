// Pitched roofs. Each house-width strip of a terrace gets its own covering, as
// in real life where every house has been re-roofed at a different time: Welsh
// slate, mossy concrete interlocking tiles, or old red clay. Then moss and lichen
// where it's damp, soot and streaks where it's grimy, and wet darkening.
// The texture follows the slope, so tile rows run along the eaves.
shader_type spatial;

uniform sampler2D slate_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D slate_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D tile_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D tile_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D clay_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D clay_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float slate_size = 3.0;
uniform float tile_size = 3.0;
uniform float clay_size = 2.0;
uniform float house_width = 5.0;

#include "res://shaders/grime.gdshaderinc"

varying vec3 wpos;
varying vec3 along;     // along the eaves (model space = world space: tiles only move)
varying vec3 down;      // down the slope

void vertex() {
    wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    vec3 n = normalize(NORMAL);
    along = abs(n.y) < 0.97 ? normalize(cross(vec3(0.0, 1.0, 0.0), n)) : vec3(1.0, 0.0, 0.0);
    down = normalize(cross(n, along));
    TANGENT = along;
    BINORMAL = down;
}

void fragment() {
    vec2 q = vec2(dot(wpos, along), dot(wpos, down));
    vec3 gm = grime_at(wpos);
    float grime = clamp(gm.r + (gm.b - 0.5) * 0.5, 0.0, 1.0);
    float damp = gm.g;

    // Which house this bit of roof belongs to, and what it's been roofed with.
    float house = floor(q.x / house_width);
    float h = g_hash(vec2(house, floor(dot(wpos.xz, vec2(0.013, 0.017)))));
    vec3 albedo;
    vec3 nrm;
    if (h < 0.5) {
        albedo = texture(slate_albedo, q / slate_size).rgb * (0.8 + 0.3 * g_hash(vec2(house, 3.0)));
        nrm = texture(slate_normal, q / slate_size).rgb;
    } else if (h < 0.88) {
        albedo = texture(tile_albedo, q / tile_size).rgb * 0.85;
        nrm = texture(tile_normal, q / tile_size).rgb;
    } else {
        albedo = texture(clay_albedo, q / clay_size).rgb * 0.8;
        nrm = texture(clay_normal, q / clay_size).rgb;
    }
    float rough = 0.8;

    // Moss in clumps, lichen spots, soot, streaks running down the slope.
    float moss = smoothstep(0.5, 0.75, g_fbm(q * 0.7 + house * 3.0)) * damp;
    albedo = mix(albedo, vec3(0.16, 0.19, 0.06) * (0.8 + 0.4 * g_noise(q * 6.0)), moss * 0.8);
    float lichen = step(0.93 - 0.05 * damp, g_noise(q * 9.0 + 7.0));
    albedo = mix(albedo, vec3(0.62, 0.62, 0.5), lichen * 0.5);
    float streak = g_noise(vec2(q.x * 5.0, q.y * 0.3 + house));
    albedo *= 1.0 - grime * (0.15 + 0.25 * streak * g_fbm(q * 0.4));

    albedo *= mix(1.0, 0.7, wetness);
    rough = mix(rough, 0.35, wetness);
    ALBEDO = albedo;
    ROUGHNESS = rough;
    NORMAL_MAP = nrm;
}
