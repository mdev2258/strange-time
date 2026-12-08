// The sides of a window or door opening in the house kit's pockets: the wall's
// own brick or render (shaders/wall.gdshaderinc) turning the corner into the
// hole, with a stone sill (or doorstep) at the bottom.
shader_type spatial;

#include "res://shaders/grime.gdshaderinc"
#include "res://shaders/wall.gdshaderinc"
#include "res://shaders/pocket.gdshaderinc"

varying vec3 lp;
varying vec3 wpos;
varying vec3 ln;            // model-space normal
varying flat vec4 data;

void vertex() {
    vec2 s = pocket_scale(MODEL_MATRIX);
    lp = nine_slice_m(VERTEX, s);
    vec3 v = vec3(lp.x / s.x, lp.y / s.y, lp.z);
    wpos = (MODEL_MATRIX * vec4(v, 1.0)).xyz;
    ln = NORMAL;
    VERTEX = v;
    data = INSTANCE_CUSTOM;
}

void fragment() {
    float seed = mod(data.x, 256.0);
    bool brick = data.x >= 256.0;
    bool door = mod(floor(data.z / 16.0), 2.0) > 0.5;
    float grime = house_grime(wpos, seed);
    // Wall coordinates that carry the courses round the corner.
    vec2 t = abs(ln.x) > 0.5 ? vec2(lp.z + lp.x, wpos.y) : vec2(lp.x, wpos.y + lp.z);
    vec3 base;
    vec3 nrm;
    wall_base(seed, brick, grime, t, t, base, nrm);
    float up = ln.y;
    if (up > 0.5 || (door && lp.y < 0.125)) {
        base = SILL * (0.85 + 0.15 * g_noise(lp.xz * 9.0 + seed));        // sill, doorstep
    } else if (up < -0.5) {
        base *= 0.8;                                                        // soffit
    }
    // Darker deeper in, dirtier with the area.
    base *= mix(1.0, 0.7, clamp(lp.z / 0.3, 0.0, 1.0));
    base *= 1.0 - grime * 0.25 * g_fbm(t * 1.5 + seed);
    ALBEDO = base * mix(1.0, 0.72, wetness);
    ROUGHNESS = mix(0.9, 0.55, wetness);
}
