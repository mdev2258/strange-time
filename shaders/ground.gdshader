// Pavements and kerbs, as grimy as the area (shaders/grime.gdshaderinc).
// Pavements: some streets have concrete slabs, some (more of them in the grim
// bits) plain tarmac; slab pavements have tarmac patches where they've been dug
// up. Then stains, chewing gum, moss in the joints where it's damp, and wet
// darkening with small puddles. Kerbs: weathered concrete, dirtier at the gutter.
// The prom: big pale concrete slabs along Clarence Esplanade; east of South Parade
// Pier, red block paving in buff-edged panels, as it really is. Sand blown over both.
// And what's been left on it: utility covers, weeds in the joints, cracks in the
// tarmac, December's leaves, fag ends and litter (more of it where it's grim).
shader_type spatial;

uniform int kind = 0;               // 0 pavement, 1 kerb, 2 the seafront prom
uniform float red_x = 1.0e9;        // prom: pale concrete west of this, red and buff panels east of it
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
    } else if (kind == 2) {
        vec3 s = texture(slab_albedo, wpos.xz / (slab_size * 1.6)).rgb;
        nrm = texture(slab_normal, wpos.xz / (slab_size * 1.6)).rgb;
        if (wpos.x < red_x) {
            // Pale concrete, sun-bleached, a shade off slab to slab.
            albedo = mix(vec3(0.62, 0.6, 0.56), s * 0.95, 0.5) * (0.92 + 0.12 * g_hash(floor(wpos.xz / 2.9)));
        } else {
            // Red blocks in panels, buff borders and a buff band every few metres.
            vec2 cell = wpos.xz / vec2(3.6, 3.6);
            vec2 f = abs(fract(cell) - 0.5);
            float border = step(0.43, max(f.x, f.y));
            vec2 bk = fract(wpos.xz / vec2(0.2, 0.1) + vec2(0.5 * step(0.5, fract(wpos.z / 0.2)), 0.0));
            float joint = 1.0 - step(0.08, min(bk.x, bk.y));
            vec3 red = vec3(0.4, 0.2, 0.17) * (0.85 + 0.3 * g_hash(floor(wpos.xz / vec2(0.2, 0.1))));
            vec3 buff = vec3(0.66, 0.57, 0.44) * (0.9 + 0.15 * g_hash(floor(wpos.xz / 0.3)));
            albedo = mix(red, buff, border) * (1.0 - 0.25 * joint);
        }
        // Sand and grit blown up off the beach, thicker in drifts.
        float sand = smoothstep(0.55, 0.85, g_fbm(wpos.xz * 0.25 + 9.0));
        albedo = mix(albedo, vec3(0.62, 0.55, 0.42), sand * 0.45);
        rough = 0.88;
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
            albedo = s * 0.72;
            nrm = texture(slab_normal, wpos.xz / slab_size).rgb;
            // Moss and dirt in the joints (the dark lines of the slab texture).
            float joint = smoothstep(0.42, 0.3, dot(s, vec3(0.333)));
            albedo = mix(albedo, mix(vec3(0.1, 0.09, 0.08), vec3(0.12, 0.16, 0.06), damp), joint * (0.4 + 0.5 * grime));
            // The odd cracked or sunken slab, a shade off.
            albedo *= 0.85 + 0.25 * g_hash(floor(wpos.xz / 0.9));
        }
        // Cracks in the tarmac, weeds pushing up the joints and the cracks.
        if (tarmac || dug > 0.5) {
            float cr = g_fbm(wpos.xz * 0.6 + g_fbm(wpos.xz * 2.0) * 0.8);
            // Hairline, breaking up along its length; a darker core with a dusty edge.
            float wid = 0.0025 + 0.004 * g_noise(wpos.xz * 4.0);
            float line = smoothstep(wid, 0.0, abs(cr - 0.5)) * smoothstep(0.45, 0.75, g_noise(wpos.xz * 0.3 + 7.0))
                    * smoothstep(0.25, 0.5, g_noise(wpos.xz * 2.5 + 3.0));
            albedo *= 1.0 - 0.45 * line;
        } else {
            float joint = smoothstep(0.42, 0.3, dot(texture(slab_albedo, wpos.xz / slab_size).rgb, vec3(0.333)));
            float weed = joint * smoothstep(0.55, 0.8, g_noise(wpos.xz * 3.0 + 11.0)) * (0.3 + damp);
            albedo = mix(albedo, vec3(0.1, 0.17, 0.05) * (0.7 + 0.6 * g_noise(wpos.xz * 40.0)), clamp(weed, 0.0, 1.0));
        }
        // Utility covers: water, gas, phone, the odd manhole, in their frames.
        vec2 cc = floor(wpos.xz / 6.0);
        if (g_hash(cc + 31.0) < 0.22) {
            vec2 c = (cc + 0.2 + 0.6 * vec2(g_hash(cc + 32.0), g_hash(cc + 33.0))) * 6.0;
            vec2 d = wpos.xz - c;
            float kindc = g_hash(cc + 34.0);
            vec2 half_size = kindc < 0.5 ? vec2(0.32, 0.22) : (kindc < 0.8 ? vec2(0.15) : vec2(0.35, 0.35));
            vec2 e = abs(d) - half_size;
            float box_d = max(e.x, e.y);
            if (kindc > 0.9) {
                box_d = length(d) - 0.33;          // round manhole
            }
            if (box_d < 0.0) {
                float hatch = step(0.5, fract((d.x + d.y) * 14.0)) * step(0.5, fract((d.x - d.y) * 14.0));
                albedo = mix(vec3(0.16, 0.16, 0.17), vec3(0.24, 0.23, 0.22), hatch) * (box_d > -0.03 ? 0.7 : 1.0);
                albedo *= 1.0 - 0.3 * grime * g_noise(d * 20.0);
                nrm = vec3(0.5, 0.5, 1.0);
                rough = 0.5;
            } else if (box_d < 0.025) {
                albedo *= 0.5;                       // the gap round the frame
            }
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
    if (kind == 0) {
        // Fallen leaves, blown into drifts: two scattered layers, each leaf jittered,
        // sized and turned its own way, pointed at the tip, and trodden flat and dull.
        float drift = smoothstep(0.55, 0.85, g_fbm(wpos.xz * 0.35 + 21.0));
        for (int layer = 0; layer < 2; layer++) {
            float cell = layer == 0 ? 0.11 : 0.17;
            vec2 lc = floor(wpos.xz / cell) + float(layer) * 57.0;
            if (g_hash(lc + 41.0) < 0.5 * drift + 0.015) {
                vec2 c = (floor(wpos.xz / cell) + 0.2 + 0.6 * vec2(g_hash(lc + 45.0), g_hash(lc + 46.0))) * cell;
                float a = g_hash(lc + 42.0) * 6.283;
                vec2 d = mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * (wpos.xz - c);
                float sz = 0.025 + 0.025 * g_hash(lc + 47.0);
                // Leaf outline: an ellipse that narrows to a point at one end.
                vec2 u = d / vec2(sz, sz * 0.55);
                float taper = 1.0 - 0.45 * clamp(u.x, 0.0, 1.0);
                if (length(vec2(u.x, u.y / taper)) < 1.0) {
                    float t = g_hash(lc + 43.0);
                    vec3 leaf = mix(vec3(0.22, 0.13, 0.05), vec3(0.36, 0.25, 0.08), t);
                    if (t > 0.8) {
                        leaf = vec3(0.1, 0.075, 0.045);    // rotten, mushed into the slab
                    }
                    leaf *= 0.7 + 0.3 * g_hash(lc + 44.0);
                    leaf *= 1.0 - 0.3 * step(abs(u.y), 0.08);   // the midrib
                    albedo = mix(albedo, leaf, 0.85);
                    nrm = vec3(0.5, 0.5, 1.0);
                    rough = 0.75;
                }
            }
        }
        // Fag ends.
        vec2 fc = floor(wpos.xz / 0.4);
        if (g_hash(fc + 51.0) < 0.012 + 0.05 * grime) {
            vec2 c = (fc + 0.2 + 0.6 * vec2(g_hash(fc + 52.0), g_hash(fc + 53.0))) * 0.4;
            float a = g_hash(fc + 54.0) * 6.283;
            vec2 d = mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * (wpos.xz - c);
            if (abs(d.x) < 0.015 && abs(d.y) < 0.004) {
                albedo = d.x > 0.006 ? vec3(0.75, 0.5, 0.25) : vec3(0.8, 0.78, 0.72);
                rough = 0.8;
            }
        }
        // Litter: crisp packets, cans, a receipt.
        vec2 tc = floor(wpos.xz / 2.0);
        if (g_hash(tc + 61.0) < 0.02 + 0.12 * grime) {
            vec2 c = (tc + 0.2 + 0.6 * vec2(g_hash(tc + 62.0), g_hash(tc + 63.0))) * 2.0;
            float a = g_hash(tc + 64.0) * 6.283;
            vec2 d = mat2(vec2(cos(a), sin(a)), vec2(-sin(a), cos(a))) * (wpos.xz - c);
            float t = g_hash(tc + 65.0);
            vec2 hs = t < 0.5 ? vec2(0.09, 0.06) : (t < 0.8 ? vec2(0.06, 0.033) : vec2(0.05, 0.08));
            if (abs(d.x) < hs.x && abs(d.y) < hs.y) {
                vec3 cols[5] = vec3[](vec3(0.1, 0.2, 0.6), vec3(0.65, 0.08, 0.06), vec3(0.75, 0.75, 0.72),
                                      vec3(0.85, 0.65, 0.1), vec3(0.15, 0.45, 0.15));
                albedo = cols[int(g_hash(tc + 66.0) * 5.0) % 5] * (0.75 + 0.25 * sin(d.x * 90.0));
                if (t > 0.8) {
                    albedo = vec3(0.85, 0.84, 0.8);   // receipt
                }
                rough = t >= 0.5 && t < 0.8 ? 0.3 : 0.55;
                nrm = vec3(0.5, 0.5, 1.0);
            }
        }
    }
    // Stains and general grot.
    vec3 st = texture(stain_albedo, q / stain_size).rgb;
    float stain_amt = grime * 0.8 * smoothstep(0.35, 0.65, g_fbm(q * 0.15 + 3.0));
    albedo *= mix(vec3(1.0), st / 0.45, stain_amt * 0.6);
    albedo *= 1.0 - 0.2 * grime * g_fbm(q * 0.5);

    // Wet: darker, glossier, small puddles on flat bits.
    // (Damp, not polished: a glossy slab mirrors the whole bright sky and reads as snow.)
    albedo *= mix(1.0, 0.68, wetness);
    rough = mix(rough, max(rough * 0.65, 0.42), wetness);
    float puddle = 0.0;
    if (abs(wnrm.y) > 0.7) {
        float p = texture(puddle_noise, wpos.xz * 0.04 + 0.3).r;
        float thr = mix(1.06, 0.72, puddles);
        puddle = smoothstep(thr, thr + 0.04, p) * step(0.01, puddles) * 0.8;
    }
    ALBEDO = mix(albedo, albedo * 0.35, puddle);
    ROUGHNESS = mix(rough, 0.12, puddle);
    SPECULAR = mix(0.3, 0.5, puddle);
    NORMAL_MAP = mix(nrm, vec3(0.5, 0.5, 1.0), puddle);
}
