// The house kit's parts (sills, door cases, bays, porches, chimneys, clutter) and
// other small outdoor things: a plain or textured material that gets as grimy as
// the area (shaders/grime.gdshaderinc). Dirt settles on anything facing up (sills,
// copings, bay tops) and runs down in streaks below; paint flakes on the worst
// streets; green creeps up from the ground where it's damp; rain darkens it all.
shader_type spatial;

uniform vec4 base_color : source_color = vec4(1.0);
uniform bool use_vertex_color = false;     // the kit's per-instance colours
uniform bool use_texture = false;
uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float tex_size = 1.0;
uniform float roughness_value = 0.8;
uniform float metallic_value = 0.0;
uniform float dirt_show = 1.0;             // how much the dirt shows (white paint: lots)
uniform bool painted = false;              // flakes on grim streets
uniform bool nine_slice = false;           // window frames: shaders/pocket.gdshaderinc

#include "res://shaders/grime.gdshaderinc"
#include "res://shaders/pocket.gdshaderinc"

varying vec3 wpos;
varying vec3 wn;

void vertex() {
    if (nine_slice) {
        vec2 s = pocket_scale(MODEL_MATRIX);
        vec3 m = nine_slice_m(VERTEX, s);
        VERTEX = vec3(m.x / s.x, m.y / s.y, m.z);
    }
    wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    wn = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

vec3 triplanar(vec3 p, vec3 n) {
    vec3 w = pow(abs(n), vec3(4.0));
    w /= (w.x + w.y + w.z);
    return texture(albedo_tex, p.zy / tex_size).rgb * w.x
         + texture(albedo_tex, p.xz / tex_size).rgb * w.y
         + texture(albedo_tex, p.xy / tex_size).rgb * w.z;
}

void fragment() {
    vec3 albedo = base_color.rgb;
    if (use_vertex_color) {
        albedo *= COLOR.rgb;
    }
    if (use_texture) {
        albedo *= triplanar(wpos, wn);
    }
    float rough = roughness_value;
    vec3 gm = grime_at(wpos);
    float grime = clamp(gm.r + (gm.b - 0.5) * 0.5 + (g_hash(floor(wpos.xz / 5.0)) - 0.5) * 0.4, 0.0, 1.0);
    float damp = gm.g;

    vec2 side = abs(wn.x) > abs(wn.z) ? wpos.zy : wpos.xy;
    float up = smoothstep(0.4, 0.9, wn.y);
    float dirt = g_fbm((up > 0.5 ? wpos.xz : side) * 2.0);
    float streak = (1.0 - up) * smoothstep(0.4, 0.8, g_noise(vec2(side.x * 8.0, side.y * 0.6)));
    float k = grime * dirt_show * (0.12 + 0.25 * dirt + 0.35 * up * dirt + 0.3 * streak) + 0.04 * dirt;
    albedo *= 1.0 - clamp(k, 0.0, 0.6);
    albedo = mix(albedo, vec3(dot(albedo, vec3(0.333))) * vec3(1.0, 0.94, 0.84), grime * 0.2 * dirt_show);

    if (painted && grime > 0.45) {
        float flake = g_fbm(side * 6.0 + 3.0);
        if (flake > 1.0 - 0.25 * (grime - 0.45)) {
            albedo = vec3(0.32, 0.29, 0.25) * (0.7 + 0.5 * g_noise(side * 30.0));
            rough = 0.9;
        }
    }
    float green = damp * smoothstep(1.0, 0.1, wpos.y) * g_fbm(side * 3.0 + 9.0);
    albedo = mix(albedo, albedo * vec3(0.55, 0.7, 0.4), clamp(green, 0.0, 0.5));

    albedo *= mix(1.0, 0.75, wetness);
    rough = mix(rough, rough * 0.5, wetness);
    ALBEDO = albedo;
    ROUGHNESS = rough;
    METALLIC = metallic_value;
}
