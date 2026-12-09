// The walls of the industrial estates' sheds (tools/pompey/sheds.py): profiled steel
// cladding (or old asbestos-cement sheeting) over a blockwork or brick plinth, roller
// shutters with their box housings and floodlights, a steel side door, a two-storey
// office or a shop front at one end of the front, a sign board, and the grime.
//   UV    = (metres along this wall, height in metres)
//   UV2   = (wall length, eaves height); a negative height means trim (copings, gutters)
//   COLOR = (seed, role / 8, shutters / 8, office or shop length / 32)
//     role: 0 side, 1 front, 2 front with an office, 3 front with a shop, 4 gable, 8 trim
// Where the shutters go is the same sum as sheds.py (shutter_size, shutters), so the
// bollards, vans and trailers it puts out front line up with them.
shader_type spatial;

uniform float ground = 0.06;
uniform float open = 0.0;      // working hours, 0..1 (scripts/sky_cycle.gd)
global uniform float lights_on;
global uniform float night;

#include "res://shaders/grime.gdshaderinc"

varying vec3 wpos;
varying vec3 along_w;

void vertex() {
    wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
    vec3 n = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
    along_w = vec3(-n.z, 0.0, n.x);
}

// Cladding: goosewing grey, merlin grey, olive, juniper green, slate blue, silver, anthracite, hamlet red.
const vec3 CLAD[8] = vec3[](vec3(0.62, 0.64, 0.63), vec3(0.3, 0.33, 0.36), vec3(0.34, 0.36, 0.26),
                            vec3(0.2, 0.3, 0.25), vec3(0.22, 0.28, 0.37), vec3(0.78, 0.79, 0.78),
                            vec3(0.16, 0.17, 0.18), vec3(0.45, 0.22, 0.16));
// Trims, doors and signs: poppy red, ultramarine, black, white, olive, safety yellow.
const vec3 TRIM[6] = vec3[](vec3(0.55, 0.06, 0.05), vec3(0.06, 0.13, 0.42), vec3(0.04, 0.04, 0.045),
                            vec3(0.85, 0.86, 0.85), vec3(0.28, 0.31, 0.2), vec3(0.8, 0.6, 0.06));
const vec3 BRICK[4] = vec3[](vec3(0.45, 0.2, 0.14), vec3(0.38, 0.22, 0.16), vec3(0.62, 0.5, 0.36), vec3(0.3, 0.16, 0.12));
const vec3 SIGNS[6] = vec3[](vec3(0.85, 0.86, 0.85), vec3(0.06, 0.13, 0.42), vec3(0.55, 0.06, 0.05),
                             vec3(0.05, 0.3, 0.15), vec3(0.04), vec3(0.85, 0.65, 0.05));

float hs(float seed, float k) {
    return g_hash(vec2(seed * 1.31 + k * 7.7, k * 3.1 + 0.5));
}

// A profiled sheet: 1 on the crowns, 0 in the troughs, plus which way the face tilts.
vec2 profile(float x, float period) {
    float t = fract(x / period);
    if (t < 0.28) return vec2(1.0, 0.0);
    if (t < 0.38) return vec2(0.6, 1.0);
    if (t < 0.9) return vec2(0.0, 0.0);
    return vec2(0.6, -1.0);
}

// Glass: dark and reflective, or lit from inside.
void glazing(float cell, float lit_p, float lit_k, vec2 q, inout vec3 albedo, inout vec3 emit, inout float rough, inout float metal) {
    float r = g_hash(vec2(cell, 17.0));
    if (r < lit_p) {
        float strip = step(0.82, q.y) * step(0.4, fract(q.x * 2.0));
        vec3 c = vec3(0.92, 0.96, 1.0);
        emit = c * lit_k * (0.4 + 0.6 * strip);
        albedo = vec3(0.03);
        rough = 0.12;
        metal = 0.0;
    } else {
        albedo = vec3(0.05, 0.07, 0.08);
        rough = 0.05;
        metal = 0.7;
        if (fract(r * 31.0) < 0.35 && q.y > 0.5) {      // vertical blinds
            albedo = vec3(0.6, 0.6, 0.57) * (0.85 + 0.15 * step(0.5, fract(q.x * 12.0)));
            rough = 0.75;
            metal = 0.0;
        }
    }
}

void fragment() {
    float u = UV.x;
    float y = UV.y;
    float L = UV2.x;
    float H = UV2.y;
    float h = y - ground;
    float seed = floor(COLOR.r * 255.0 + 0.5);
    int role = int(floor(COLOR.g * 8.0 + 0.5));
    int ndoor = int(floor(COLOR.b * 8.0 + 0.5));
    float off = COLOR.a * 32.0;
    bool trim_only = role == 8 || H < 0.0;

    // ---- this shed's look
    bool old = hs(seed, 1.0) < 0.25;                      // asbestos-cement sheets, 1970s
    bool vert = old || hs(seed, 2.0) < 0.6;               // ribs up and down, or along
    vec3 clad = CLAD[int(hs(seed, 3.0) * 8.0) % 8];
    vec3 clad2 = CLAD[int(hs(seed, 4.0) * 8.0) % 8];
    bool two_tone = !old && hs(seed, 5.0) < 0.35;
    vec3 trim = TRIM[int(hs(seed, 6.0) * 6.0) % 6];
    if (old) {
        clad = vec3(0.6, 0.6, 0.56) * (0.9 + 0.15 * hs(seed, 7.0));
        trim = mix(trim, vec3(0.3), 0.4);
    }
    float pk = hs(seed, 8.0);
    float plinth = pk < 0.45 ? 2.0 : (pk < 0.75 ? 2.0 : (pk < 0.85 ? 3.0 : 0.15));
    bool block = pk < 0.45 || pk >= 0.85;
    vec3 brick = BRICK[int(hs(seed, 9.0) * 4.0) % 4];
    bool galv = hs(seed, 10.0) < 0.55;                     // galvanised shutters, or painted
    vec3 shutter_col = galv ? vec3(0.58, 0.6, 0.61) : (hs(seed, 11.0) < 0.5 ? trim : vec3(0.82, 0.83, 0.82));

    vec3 albedo = clad;
    vec3 emit = vec3(0.0);
    float rough = 0.45;
    float metal = old ? 0.0 : 0.35;
    float tilt = 0.0;          // + along the wall (vertical ribs) or up (horizontal)
    bool tilt_up = false;
    bool clad_here = true;     // cladding (gets the ribs, rust and streaks)
    float aa_u = clamp(1.0 - fwidth(u) * 6.0, 0.0, 1.0);
    float aa_y = clamp(1.0 - fwidth(y) * 6.0, 0.0, 1.0);

    if (trim_only) {
        albedo = old ? clad * 0.8 : trim;
        if (hs(seed, 12.0) < 0.4 && !old) albedo = clad;
        rough = 0.4;
        metal = 0.3;
        clad_here = false;
    } else {
        // ---- cladding
        if (two_tone && h < min(H * 0.45, 3.6)) albedo = clad2;
        if (old) {
            vec2 pr = profile(u, 0.146);
            albedo *= mix(0.9, 1.05, pr.x * aa_u);
            tilt = pr.y * 0.5 * aa_u;
            // Sheet laps every metre or so, and the odd replaced sheet.
            vec2 sheet = vec2(floor(u / 1.016), floor(h / 2.44));
            if (fract(h / 2.44) < 0.04 * aa_y) albedo *= 0.7;
            float rep = g_hash(sheet + seed);
            if (rep < 0.12) albedo = mix(albedo, vec3(0.72, 0.72, 0.68), 0.6);
            if (rep > 0.96) albedo = mix(albedo, vec3(0.1), 0.85);      // a broken one, black hole
            rough = 0.9;
        } else if (vert) {
            vec2 pr = profile(u, 0.25);
            albedo *= mix(0.88, 1.04, pr.x * aa_u + (1.0 - aa_u) * 0.5);
            tilt = pr.y * 0.6 * aa_u;
        } else {
            vec2 pr = profile(h, 0.25);
            albedo *= mix(0.88, 1.04, pr.x * aa_y + (1.0 - aa_y) * 0.5);
            tilt = pr.y * 0.6 * aa_y;
            tilt_up = true;
        }
        // Corner flashings.
        if ((u < 0.1 || u > L - 0.1) && role != 4) {
            albedo = old ? clad * 0.85 : (hs(seed, 12.0) < 0.5 ? clad * 0.92 : trim);
            tilt = 0.0;
            clad_here = false;
        }
        // ---- plinth: blockwork or brick, with a drip flashing on top
        if (h < plinth && role != 4) {
            clad_here = false;
            tilt = 0.0;
            metal = 0.0;
            rough = 0.9;
            if (block) {
                float row = floor(h / 0.225);
                float bx = u / 0.45 + 0.5 * mod(row, 2.0);
                vec2 cell = vec2(floor(bx), row);
                albedo = vec3(0.52, 0.52, 0.49) * (0.85 + 0.2 * g_hash(cell + seed));
                if (hs(seed, 13.0) < 0.3) albedo = mix(albedo, trim, 0.75);            // painted
                if (fract(h / 0.225) < 0.05 * aa_y || fract(bx) < 0.025 * aa_u) albedo *= 0.75;
            } else {
                float row = floor(h / 0.075);
                float bx = u / 0.225 + 0.5 * mod(row, 2.0);
                vec2 cell = vec2(floor(bx), row);
                albedo = brick * (0.8 + 0.35 * g_hash(cell + seed));
                if (fract(h / 0.075) < 0.14 * aa_y || fract(bx) < 0.045 * aa_u) albedo = vec3(0.5, 0.48, 0.44);
            }
            if (h < 0.15 && plinth < 1.0) albedo = vec3(0.45, 0.45, 0.43);        // concrete kicker
        } else if (h < plinth + 0.07 && role != 4) {
            albedo = old ? clad * 0.8 : trim * 0.9 + 0.05;
            rough = 0.4;
            tilt = 0.0;
            clad_here = false;
        }

        // ---- office, or shop front, at the start of the front wall
        if ((role == 2 || role == 3) && u < off) {
            clad_here = false;
            tilt = 0.0;
            float ux = u;
            if (role == 2) {
                bool panels = hs(seed, 14.0) < 0.5;
                albedo = panels ? vec3(0.8, 0.81, 0.8) : brick * (0.8 + 0.3 * g_hash(vec2(floor(u / 0.225 + 0.5 * mod(floor(h / 0.075), 2.0)), floor(h / 0.075)) + seed));
                metal = panels ? 0.25 : 0.0;
                rough = panels ? 0.4 : 0.9;
                if (panels && (fract(u / 1.2) < 0.01 || fract(h / 1.0) < 0.012)) albedo *= 0.75;
                if (!panels && (fract(h / 0.075) < 0.14 * aa_y)) albedo = vec3(0.5, 0.48, 0.44);
                float top = H - ground;
                for (int fl = 0; fl < 2; fl++) {
                    float w0 = fl == 0 ? 0.9 : 3.9;
                    float w1 = w0 + 1.4;
                    if (fl == 1 && top < 6.0) break;
                    if (h > w0 && h < w1 && ux > 0.6 && ux < off - 0.6) {
                        float mull = abs(fract((ux - 0.6) / 1.2 + 0.5) - 0.5) * 1.2;
                        if (mull < 0.04 || h < w0 + 0.06 || h > w1 - 0.06) {
                            albedo = vec3(0.12);
                            metal = 0.4;
                            rough = 0.4;
                        } else {
                            float lit_p = max(open * 0.85, lights_on * 0.12);
                            glazing(floor((ux - 0.6) / 1.2) + float(fl) * 31.0 + seed, lit_p, 1.4,
                                    vec2(fract((ux - 0.6) / 1.2), (h - w0) / 1.4), albedo, emit, rough, metal);
                        }
                    }
                }
                // Glazed entrance in the middle, with a canopy line.
                float ec = off * 0.5;
                if (abs(ux - ec) < 1.0 && h < 2.5) {
                    if (abs(ux - ec) > 0.94 || h > 2.44 || abs(ux - ec) < 0.03) {
                        albedo = vec3(0.12);
                    } else {
                        glazing(seed + 99.0, open * 0.9, 1.2, vec2(0.5, h / 2.5), albedo, emit, rough, metal);
                    }
                } else if (abs(ux - ec) < 1.4 && h > 2.55 && h < 2.75) {
                    albedo = trim;
                    rough = 0.4;
                }
            } else {
                // Trade counter / big shed shop: glazing under a fascia.
                if (h < 3.6 && ux > 0.4 && ux < off - 0.4) {
                    float mull = abs(fract((ux - 0.4) / 2.0 + 0.5) - 0.5) * 2.0;
                    if (mull < 0.05 || h < 0.3 || abs(h - 2.4) < 0.04) {
                        albedo = vec3(0.12);
                        metal = 0.4;
                        rough = 0.4;
                    } else {
                        float lum = 0.5 + 0.5 * g_hash(vec2(floor(ux * 1.5), floor(h * 1.6)) + seed);
                        float o = clamp(open * 1.2, 0.0, 1.0);
                        albedo = mix(vec3(0.04, 0.05, 0.06), vec3(0.08), o);
                        emit = vec3(1.0, 0.96, 0.9) * lum * 0.7 * o;
                        rough = 0.06;
                        metal = 0.5 * (1.0 - o);
                    }
                } else if (h > 3.7 && h < 5.0) {
                    vec3 f = SIGNS[int(hs(seed, 15.0) * 6.0) % 6];
                    albedo = f;
                    rough = 0.35;
                    float mid = abs(ux - off * 0.5);
                    if (mid < off * 0.3 && abs(h - 4.35) < 0.3 && fract(u * 1.3) < 0.62) {
                        vec3 ink = dot(f, vec3(0.33)) > 0.5 ? vec3(0.05, 0.1, 0.35) : vec3(0.97);
                        albedo = ink;
                        emit = ink * 0.8 * night * step(0.5, ink.r);
                    }
                } else if (h < 5.0) {
                    albedo = vec3(0.2);
                }
            }
        }

        // ---- roller shutters, side door, floodlights
        if (ndoor > 0 && role != 4) {
            bool big = H > 6.5;
            float sw = big ? 4.2 : 3.2;
            float sh = min(H - 1.2, big ? 5.0 : 3.6);
            float slot = (L - off) / float(ndoor);
            float i = clamp(floor((u - off) / slot), 0.0, float(ndoor - 1));
            float c = off + slot * (i + 0.5);
            float dx = u - c;
            float ax = abs(dx);
            if (u > off) {
                if (ax < sw * 0.5 && h < sh) {
                    clad_here = false;
                    tilt = 0.0;
                    float up = hs(seed + i, 20.0) < open * 0.6 ? 0.85 + 0.15 * hs(seed + i, 21.0) : 0.0;
                    float gap = sh * up;
                    if (h < gap) {
                        // Open: the inside of the unit, racking and strip lights.
                        float rack = step(0.85, fract(h / 1.1)) + step(0.92, fract(u / 2.7));
                        albedo = vec3(0.025) + vec3(0.05, 0.04, 0.03) * g_hash(vec2(floor(u * 2.0), floor(h / 1.1)) + seed) * (1.0 - rack);
                        emit = vec3(0.9, 0.92, 0.85) * 0.25 * (0.3 + 0.7 * smoothstep(gap * 0.6, gap, h)) * (1.0 - 0.6 * rack);
                        rough = 0.9;
                        metal = 0.0;
                    } else {
                        float slat = fract(h / 0.09);
                        albedo = shutter_col * (slat < 0.15 ? 0.6 : 0.95 + 0.05 * slat);
                        tilt = (slat < 0.15 ? -0.5 : 0.1) * aa_y;
                        tilt_up = true;
                        if (h - gap < 0.08) albedo = vec3(0.05);           // bottom rail
                        metal = galv ? 0.7 : 0.25;
                        rough = galv ? 0.35 : 0.5;
                        // Tags on the shutters where it's rough.
                        vec3 gmx = grime_at(wpos);
                        float tag = g_fbm(vec2(u * 0.8, h * 1.6) + seed);
                        if (gmx.r > 0.55 && hs(seed + i, 22.0) < 0.5 && h > 0.4 && h < 2.2 && abs(tag - 0.55) < 0.035) {
                            albedo = SIGNS[int(hs(seed + i, 23.0) * 6.0) % 6] * 0.9;
                            metal = 0.0;
                        }
                    }
                } else if (ax < sw * 0.5 + 0.13 && h < sh) {
                    albedo = galv ? vec3(0.35, 0.36, 0.37) : trim * 0.8;   // guide channels
                    clad_here = false;
                    tilt = 0.0;
                    metal = 0.5;
                    if (h < 1.0) albedo = fract(h * 4.0 + dx * 0.0) < 0.5 ? vec3(0.8, 0.6, 0.05) : vec3(0.04);
                } else if (ax < sw * 0.5 + 0.22 && h >= sh && h < sh + 0.5) {
                    albedo = galv ? vec3(0.5, 0.52, 0.53) : trim;          // the box the shutter rolls into
                    clad_here = false;
                    tilt = 0.0;
                    metal = 0.5;
                    rough = 0.4;
                    if (h > sh + 0.46) albedo *= 0.6;
                } else if (ax < 0.24 && h > sh + 0.72 && h < sh + 0.95 && h < H - ground - 0.2) {
                    albedo = vec3(0.08);                                   // floodlight
                    clad_here = false;
                    tilt = 0.0;
                    if (h < sh + 0.8 && hs(seed + i, 24.0) < 0.85) emit = vec3(1.0, 0.93, 0.8) * 5.0 * night;
                }
            }
            // Steel side door just past the office (or the wall's start), fire exit sign, bulkhead light.
            float dc = off + 1.3;
            float ad = abs(u - dc);
            if (ad < 0.58 && h < 2.2) {
                clad_here = false;
                tilt = 0.0;
                albedo = ad > 0.5 || h > 2.12 ? vec3(0.1) : trim * 0.9 + 0.03;
                metal = 0.3;
                rough = 0.5;
                if (abs(u - dc + 0.1) < 0.08 && h > 1.3 && h < 1.9 && ad < 0.5) albedo = vec3(0.05, 0.07, 0.08);
                if (abs(u - dc - 0.35) < 0.07 && abs(h - 1.05) < 0.03) albedo = vec3(0.7);
            } else if (ad < 0.22 && h > 2.25 && h < 2.4) {
                albedo = vec3(0.05, 0.45, 0.15);
                emit = vec3(0.1, 0.9, 0.3) * 0.6 * night;
                clad_here = false;
                tilt = 0.0;
            } else if (ad < 0.13 && h > 2.5 && h < 2.7) {
                albedo = vec3(0.85, 0.85, 0.8);
                emit = vec3(1.0, 0.9, 0.7) * 2.5 * night;
                clad_here = false;
                tilt = 0.0;
            }
        }

        // ---- the sign board on the front
        if ((role == 1 || role == 2) && L >= 8.0) {
            float sc = role == 2 ? off * 0.5 : L * 0.5;
            float sy = role == 2 ? (H - ground > 6.0 ? 5.6 : 2.9) : 2.6;
            if (role == 1 && ndoor > 1) {
                sc = off + (L - off) / float(ndoor) * floor(float(ndoor) * 0.5);   // between two shutters
            } else if (role == 1 && ndoor == 1) {
                sy = H - ground - 1.15;                                            // over the shutter, if there's room
                if (sy < min(H - 1.2, H > 6.5 ? 5.0 : 3.6) + 1.0) sy = 99.0;
            }
            float shw = min(1.9, L * 0.2);
            if (abs(u - sc) < shw && h > sy && h < sy + 1.0 && sy + 1.0 < H - ground - 0.1 && hs(seed, 30.0) < 0.85) {
                vec3 bg = SIGNS[int(hs(seed, 31.0) * 6.0) % 6];
                vec3 ink = dot(bg, vec3(0.33)) > 0.45 ? SIGNS[1 + int(hs(seed, 32.0) * 5.0) % 5] : vec3(0.95);
                float sx = (u - sc + shw) / (2.0 * shw);
                float sy01 = (h - sy) / 1.0;
                albedo = bg;
                rough = 0.35;
                metal = 0.1;
                clad_here = false;
                tilt = 0.0;
                if (sx < 0.24 && sy01 > 0.15 && sy01 < 0.85) {
                    albedo = ink;                                          // logo
                    if (length(vec2((sx - 0.12) * 2.0, sy01 - 0.5)) < 0.2) albedo = bg;
                } else if (sx > 0.3 && sx < 0.94 && ((sy01 > 0.52 && sy01 < 0.78) || (sy01 > 0.24 && sy01 < 0.36 && sx < 0.75))) {
                    if (fract(sx * 14.0 + hs(seed, 33.0)) < 0.7) albedo = ink;   // lettering
                }
                if (sx < 0.015 || sx > 0.985 || sy01 < 0.03 || sy01 > 0.97) albedo = vec3(0.6);
            }
        }
    }

    // ---- weather and grime
    vec3 gm = grime_at(wpos);
    float grime = clamp(gm.r + (gm.b - 0.5) * 0.5 + (g_hash(floor(wpos.xz / 7.0)) - 0.5) * 0.3, 0.0, 1.0);
    float damp = gm.g;
    float top = max(H, 1.0);
    float k = 0.06 + grime * 0.25;
    // Streaks running down from the eaves and from every fixing.
    float streak = smoothstep(0.45, 0.85, g_noise(vec2(u * 3.0, h * 0.12 + seed)));
    k += streak * grime * (old ? 0.55 : 0.35) * smoothstep(0.0, top, h + top * 0.3);
    // Road dirt splashed up the bottom metre.
    k += (1.0 - smoothstep(0.0, 1.0, h)) * 0.25;
    albedo *= 1.0 - clamp(k, 0.0, 0.7);
    if (clad_here && !old && grime > 0.45) {
        // Rust coming through on cut edges, laps and the bottom of the sheets.
        float rr = g_fbm(vec2(u * 1.7, h * 2.3) + seed);
        float edge = 1.0 - smoothstep(plinth + 0.05, plinth + 0.7, h);
        float lap = smoothstep(1.3, 1.5, abs(fract(h / 3.0) - 0.5) * 3.0);     // sheet end laps
        if (rr > 1.18 - (grime - 0.45) * 0.6 - edge * 0.3 - lap * 0.12) {
            albedo = mix(albedo, vec3(0.33, 0.16, 0.07) * (0.7 + 0.5 * g_noise(vec2(u, h) * 20.0)), 0.65);
            rough = 0.9;
            metal = 0.0;
        }
    }
    if (old) {
        // Lichen on the asbestos sheets.
        float li = g_noise(vec2(u, h) * 3.0 + seed);
        if (li > 0.78) albedo = mix(albedo, vec3(0.75, 0.75, 0.6), 0.5);
    }
    float green = damp * (1.0 - smoothstep(0.0, 1.5, h)) * g_fbm(vec2(u, h) * 3.0 + 9.0);
    albedo = mix(albedo, albedo * vec3(0.55, 0.7, 0.4), clamp(green, 0.0, 0.5));
    albedo *= mix(1.0, 0.72, wetness);
    rough = mix(rough, rough * 0.45, wetness);

    if (tilt != 0.0) {
        vec3 dir = tilt_up ? (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz : (VIEW_MATRIX * vec4(along_w, 0.0)).xyz;
        NORMAL = normalize(NORMAL + dir * tilt);
    }
    ALBEDO = albedo;
    EMISSION = emit;
    ROUGHNESS = rough;
    METALLIC = metal;
}
