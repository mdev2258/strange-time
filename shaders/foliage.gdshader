// Hedges and potted shrubs: clipped privet and laurel. The model gives the
// lumps; this gives the leaves: small clusters picked out in light and dark,
// a fresher green on top where it's been clipped, the odd dead brown patch,
// darker in the hollows, and every hedge a slightly different green.
shader_type spatial;

#include "res://shaders/grime.gdshaderinc"

varying vec3 wpos;
varying vec3 wn;
varying flat float tint;

void vertex() {
    wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    wn = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
    vec3 o = MODEL_MATRIX[3].xyz;
    tint = g_hash(floor(o.xz * 0.7));
}

vec2 f_hash2(vec2 p) {
    p = vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)));
    return fract(sin(p) * 43758.5453);
}

// One leaf per Voronoi cell: x = how near the leaf's middle (1 centre, 0 edge),
// y = that leaf's own shade.
vec2 leaf_cells(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    float d1 = 8.0;
    float d2 = 8.0;
    float id = 0.0;
    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            vec2 g = vec2(float(x), float(y));
            vec2 o = f_hash2(i + g);
            vec2 r = g + o - f;
            r.x *= 1.6;   // leaves are longer than they are wide
            float d = dot(r, r);
            if (d < d1) {
                d2 = d1;
                d1 = d;
                id = o.x;
            } else if (d < d2) {
                d2 = d;
            }
        }
    }
    return vec2(smoothstep(0.0, 0.12, sqrt(d2) - sqrt(d1)), id);
}

// Triplanar leaves, blended by the surface normal.
vec2 leaves_v(vec3 p, vec3 n) {
    vec3 w = pow(abs(n), vec3(4.0));
    w /= w.x + w.y + w.z;
    return leaf_cells(p.zy * 26.0) * w.x + leaf_cells(p.xz * 26.0 + 7.3) * w.y + leaf_cells(p.xy * 26.0 + 3.7) * w.z;
}

void fragment() {
    vec2 lv = leaves_v(wpos, wn);
    // Past ~12 m the leaves are smaller than a pixel: their edges and shades only
    // shimmer and average to a dark blotch, so fade them to an even, lighter green
    // and soften the gaps, or a hedge looks like a row of dark bricks from up the road.
    float far = smoothstep(10.0, 35.0, length(VERTEX));
    lv = mix(lv, vec2(0.9, 0.55), far);
    float l = lv.y;
    // Clumps of leaves with deep shady gaps between them.
    float clump = g_fbm(wpos.xz * 3.0 + wpos.y * 3.0 + tint * 5.0);
    vec3 dark = mix(vec3(0.06, 0.11, 0.035), vec3(0.08, 0.12, 0.04), tint);
    vec3 lite = mix(vec3(0.22, 0.36, 0.09), vec3(0.3, 0.38, 0.1), tint);
    vec3 c = mix(dark, lite, l * 0.8 + 0.2 * clump);
    // Leaf edges catch shadow.
    c *= mix(0.78, 1.0, lv.x);
    // Clipped tops are a fresher, lighter green.
    c = mix(c, c * vec3(1.25, 1.3, 1.0), smoothstep(0.5, 0.9, wn.y));
    // Dead patches.
    float dead = smoothstep(0.72, 0.8, g_fbm(wpos.xz * 0.9 + wpos.y * 0.5 + tint * 9.0));
    c = mix(c, vec3(0.22, 0.17, 0.08) * (0.7 + 0.6 * l), dead * 0.7);
    // Deep gaps between clumps, and the shady bottom.
    float gap = smoothstep(0.42, 0.25, clump);
    c *= mix(1.0, mix(0.45, 0.75, far), gap);
    c *= mix(0.55, 1.0, smoothstep(0.0, 0.5, wpos.y));
    // Grime settles on hedges in the grim streets too.
    vec3 gm = grime_at(wpos);
    c *= 1.0 - 0.25 * gm.r;
    // Each leaf tilts its own way.
    vec3 tilt = (vec3(f_hash2(vec2(l * 91.0, 3.1)), fract(l * 47.0)) - 0.5) * 0.9 * lv.x * (1.0 - far);
    NORMAL = normalize(NORMAL + (VIEW_MATRIX * vec4(tilt, 0.0)).xyz);
    ALBEDO = c * mix(1.0, 0.8, wetness);
    ROUGHNESS = mix(0.85, 0.5, wetness);
    SPECULAR = 0.15;
    BACKLIGHT = c * 0.6;
}
