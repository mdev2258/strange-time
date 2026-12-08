// Pavements and kerbs, as grimy as the area (shaders/grime.gdshaderinc).
// Pavements: some streets have concrete slabs, some (more of them in the grim
// bits) plain tarmac; slab pavements have tarmac patches where they've been dug
// up. Then stains, chewing gum, moss in the joints where it's damp, and wet
// darkening with small puddles. Kerbs: weathered concrete, dirtier at the gutter.
shader_type spatial;

uniform int kind = 0;               // 0 pavement, 1 kerb
uniform sampler2D slab_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D slab_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D tarmac_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D tarmac_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D stain_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D kerb_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D kerb_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D puddle_noise : repeat_enable, filter_linear_mipmap;
uniform float slab_size = 1.8;
uniform float tarmac_size = 3.0;
uniform float stain_size = 3.0;
uniform float kerb_size = 2.5;

#include "res://shaders/grime.gdshaderinc"

varying vec3 wpos;
varying vec3 wnrm;

void vertex() {
    wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
    if (abs(NORMAL.y) > 0.7) {
        TANGENT = vec3(1.0, 0.0, 0.0);
        BINORMAL = vec3(0.0, 0.0, 1.0);
    } else {
        TANGENT = normalize(vec3(-NORMAL.z, 0.0, NORMAL.x));
        BINORMAL = vec3(0.0, -1.0, 0.0);
    }
}

// Planar on flat ground, wall-planar on the kerb faces.
vec2 face_uv(vec3 p, vec3 n) {
    if (abs(n.y) > 0.7) {
        return p.xz;
    }
    vec3 t = normalize(vec3(-n.z, 0.0, n.x));
    return vec2(dot(p, t), -p.y);
}

void fragment() {
    vec3 gm = grime_at(wpos);
    float grime = clamp(gm.r + (gm.b - 0.5) * 0.6, 0.0, 1.0);
    float damp = gm.g;
    vec2 q = face_uv(wpos, wnrm);
    vec3 albedo;
    vec3 nrm;
    float rough = 0.85;

    if (kind == 1) {
        albedo = texture(kerb_albedo, q / kerb_size).rgb * 0.95;
        nrm = texture(kerb_normal, q / kerb_size).rgb;
        // Gutter grime at the bottom of the kerb face.
        float low = smoothstep(0.12, 0.0, wpos.y);
        albedo *= 1.0 - (0.25 + 0.35 * grime) * low;
    } else {
        // Slab or tarmac, by street (40 m patches of the island).
        float street = g_hash(floor(wpos.xz / 40.0) + 3.0);
        bool tarmac = street < 0.25 + 0.5 * grime;
        // Dug-up-and-tarmacked strips across slab pavements.
        float dug = smoothstep(0.7, 0.72, g_noise(wpos.xz * vec2(0.08, 0.5)) + grime * 0.1);
        if (tarmac || dug > 0.5) {
            albedo = texture(tarmac_albedo, wpos.xz / tarmac_size).rgb * (tarmac ? 0.62 : 0.45);
            nrm = texture(tarmac_normal, wpos.xz / tarmac_size).rgb;
            rough = 0.8;
        } else {
            vec3 s = texture(slab_albedo, wpos.xz / slab_size).rgb;
            albedo = s * 0.9;
            nrm = texture(slab_normal, wpos.xz / slab_size).rgb;
            // Moss and dirt in the joints (the dark lines of the slab texture).
            float joint = smoothstep(0.42, 0.3, dot(s, vec3(0.333)));
            albedo = mix(albedo, mix(vec3(0.1, 0.09, 0.08), vec3(0.12, 0.16, 0.06), damp), joint * (0.4 + 0.5 * grime));
            // The odd cracked or sunken slab, a shade off.
            albedo *= 0.85 + 0.25 * g_hash(floor(wpos.xz / 0.9));
        }
        // Gum: pale and black spots, thickest on the grim high streets.
        vec2 gc = floor(wpos.xz / 0.3);
        float gh = g_hash(gc + 71.0);
        if (gh < 0.05 * grime) {
            vec2 c = (gc + 0.3 + 0.4 * vec2(g_hash(gc + 1.0), g_hash(gc + 2.0))) * 0.3;
            float r = 0.012 + 0.02 * g_hash(gc + 3.0);
            if (length(wpos.xz - c) < r) {
                albedo = g_hash(gc + 4.0) < 0.6 ? vec3(0.42, 0.42, 0.4) : vec3(0.06);
                rough = 0.6;
            }
        }
    }
    // Stains and general grot.
    vec3 st = texture(stain_albedo, q / stain_size).rgb;
    float stain_amt = grime * 0.8 * smoothstep(0.35, 0.65, g_fbm(q * 0.15 + 3.0));
    albedo *= mix(vec3(1.0), st / 0.45, stain_amt * 0.6);
    albedo *= 1.0 - 0.2 * grime * g_fbm(q * 0.5);

    // Wet: darker, glossier, small puddles on flat bits.
    albedo *= mix(1.0, 0.68, wetness);
    rough = mix(rough, rough * 0.45, wetness);
    float puddle = 0.0;
    if (abs(wnrm.y) > 0.7) {
        float p = texture(puddle_noise, wpos.xz * 0.04 + 0.3).r;
        float thr = mix(1.06, 0.72, puddles);
        puddle = smoothstep(thr, thr + 0.04, p) * step(0.01, puddles) * 0.8;
    }
    ALBEDO = mix(albedo, albedo * 0.35, puddle);
    ROUGHNESS = mix(rough, 0.12, puddle);
    NORMAL_MAP = mix(nrm, vec3(0.5, 0.5, 1.0), puddle);
}
