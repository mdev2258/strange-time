// Every building wall in Pompey. The map builder gives each wall quad:
//   UV    = (metres along this wall, height in metres)
//   UV2   = (wall length, building height)
//   COLOR bytes (tools/pompey/kit_place.py, wall_colour):
//     r  per-building random
//     g  128 if brick + number of window columns (0: work it out from the length)
//     b  16 * lit level + storey code (storey = 2.5 + 0.1 * code; 0 means 2.8 m)
//     a  64 * kind (3 ordinary wall, 2 bay window, 1 shopfront) + door code:
//        0 none, 1..31 one door in column code - 1, 32..63 a terrace row:
//        a door every 2 + (code - 32) / 4 columns from column (code - 32) % 4
//   The map builder puts the house kit's 3D sills, lintels and door cases on
//   the same grid, so the painted windows and the 3D parts line up.
// From that we paint brick or render, sash windows with stone sills and lintels
// (one row per storey), a front door with the odd porch light, rain
// streaks and damp, and on shop streets a ground-floor shopfront.
shader_type spatial;

uniform sampler2D brick_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D brick_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D render_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D render_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float brick_size = 1.0;
uniform float render_size = 2.23;
uniform float ground = 0.12;
uniform float window_spacing = 2.6;
uniform float lit_energy = 2.2;
// Set by scripts/sky_cycle.gd as the day goes round.
uniform float lights_on = 1.0;    // scales the chance a window is lit (0 at noon, ~1.5 at teatime)
uniform float shops_open = 0.6;   // fraction of shops open
uniform float night = 1.0;        // porch lights and hall lights on
// Two more bricks: yellow/red London stock and an older, sootier red.
uniform sampler2D brick2_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D brick2_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D brick3_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D brick3_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float brick2_size = 2.0;
uniform float brick3_size = 2.5;
// Stained, tired render for the grimy streets.
uniform sampler2D dirty_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float dirty_size = 1.0;

#include "res://shaders/grime.gdshaderinc"

varying vec3 wpos;

void vertex() {
    wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

const vec3 BRICKS[4] = vec3[](vec3(1.0), vec3(0.92, 0.84, 0.8), vec3(0.78, 0.72, 0.7), vec3(1.0, 0.9, 0.8));
const vec3 RENDERS[5] = vec3[](vec3(1.0, 0.97, 0.88), vec3(0.93), vec3(0.84, 0.92, 0.87), vec3(0.85, 0.89, 1.0), vec3(1.0, 0.87, 0.84));
const vec3 LIT[4] = vec3[](vec3(1.0, 0.75, 0.42), vec3(1.0, 0.84, 0.6), vec3(1.0, 0.68, 0.4), vec3(1.0, 0.6, 0.35));
const vec3 DOORS[6] = vec3[](vec3(0.42, 0.06, 0.06), vec3(0.07, 0.13, 0.3), vec3(0.07, 0.2, 0.12), vec3(0.04), vec3(0.8, 0.8, 0.76), vec3(0.45, 0.3, 0.12));
const vec3 FASCIAS[6] = vec3[](vec3(0.05, 0.12, 0.3), vec3(0.4, 0.05, 0.05), vec3(0.05, 0.25, 0.12), vec3(0.04), vec3(0.45, 0.35, 0.05), vec3(0.3, 0.08, 0.3));
const vec3 SILL = vec3(0.72, 0.7, 0.64);
const vec3 TAGS[5] = vec3[](vec3(0.03), vec3(0.6, 0.6, 0.62), vec3(0.55, 0.06, 0.08), vec3(0.08, 0.15, 0.5), vec3(0.75, 0.55, 0.1));

// Inputs are whole numbers, so this is the same for every pixel of a window.
float hash(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

float box(vec2 p, vec2 half_size) {
    vec2 d = abs(p) - half_size;
    return max(d.x, d.y);   // < 0 inside
}

void fragment() {
    float u = UV.x;
    float y = UV.y;
    float len = UV2.x;
    float height = UV2.y;
    float seed = floor(COLOR.r * 255.0 + 0.5);      // 0..255, per building
    float len_id = floor(len * 4.0 + 0.5);
    float gb = floor(COLOR.g * 255.0 + 0.5);
    float bb = floor(COLOR.b * 255.0 + 0.5);
    float ab = floor(COLOR.a * 255.0 + 0.5);
    float kind = floor(ab / 64.0);
    float door_code = ab - kind * 64.0;
    bool brick = gb >= 128.0;
    float cols_set = mod(gb, 128.0);
    float storey_code = mod(bb, 16.0);
    float storey = storey_code > 0.5 ? 2.5 + 0.1 * storey_code : 2.8;
    float lit_chance = (0.04 + 0.02 * floor(bb / 16.0)) * lights_on;
    bool bay = kind > 1.5 && kind < 2.5;
    bool shop = kind > 0.5 && kind < 1.5;

    vec3 tint = brick ? BRICKS[int(seed) % 4] : RENDERS[int(seed * 7.0) % 5];
    vec3 base;
    vec3 nrm;
    // How grimy this building is: the area's level, nudged per street and per house.
    vec3 gm = grime_at(wpos);
    float grime = clamp(gm.r + (gm.b - 0.5) * 0.5 + (hash(vec2(seed, 91.0)) - 0.5) * 0.45, 0.0, 1.0);
    float damp = gm.g;
    vec2 wq = vec2(u + len_id * 3.7, y);          // wall-space coordinates for the dirt
    if (brick) {
        // The grimier the area, the more sooty old reds and London stocks.
        float pick = hash(vec2(seed, 17.0));
        if (pick < 0.5 - 0.25 * grime) {
            vec2 t = vec2(u, y) / brick_size;
            base = texture(brick_albedo, t).rgb * tint;
            nrm = texture(brick_normal, t).rgb;
        } else if (pick < 0.78) {
            vec2 t = vec2(u, y) / brick2_size;
            base = texture(brick2_albedo, t).rgb * mix(tint, vec3(1.0), 0.5);
            nrm = texture(brick2_normal, t).rgb;
        } else {
            vec2 t = vec2(u, y) / brick3_size;
            base = texture(brick3_albedo, t).rgb * mix(tint, vec3(1.0), 0.5);
            nrm = texture(brick3_normal, t).rgb;
        }
    } else {
        vec2 t = vec2(u, y) / render_size;
        base = texture(render_albedo, t).rgb * tint;
        nrm = texture(render_normal, t).rgb;
        // Stained patches of tired render.
        float stain = smoothstep(0.4, 0.7, g_fbm(wq * 0.45 + seed) + grime * 0.25 - 0.1);
        vec3 dirty = texture(dirty_albedo, vec2(u, y) / dirty_size).rgb;
        base = mix(base, dirty * mix(tint, vec3(1.0), 0.4) * 0.95, stain * grime);
    }
    vec3 albedo = base;
    float rough = 0.9;
    vec3 emit = vec3(0.0);
    vec3 flat_n = vec3(0.5, 0.5, 1.0);

    float h = y - ground;
    // Damp creeping up from the pavement, and a painted plinth on rendered houses.
    albedo *= mix(0.55, 1.0, smoothstep(0.0, 1.1, h));
    if (!brick && h < 0.45) {
        albedo = mix(albedo, vec3(0.12, 0.12, 0.13), 0.8);
    }

    float floor_i = floor(h / storey);
    float in_storey = h - floor_i * storey;
    float cells = len < 0.6 ? 0.0 : (cols_set > 0.5 ? cols_set : max(1.0, floor(len / window_spacing)));

    // ---- shopfront: the whole ground floor is glass under a painted fascia
    if (shop && h < 3.35 && len > 2.0) {
        // A row of shops: one per two window columns, each with its own fascia.
        float units = cols_set > 0.5 ? max(1.0, floor(cols_set / 2.0)) : 1.0;
        float unit_w = len / units;
        float unit = min(floor(u / unit_w), units - 1.0);
        float row_u = u;
        u -= unit * unit_w;
        len = unit_w;
        float pil = 0.35;                                       // brick piers at each end
        bool inner = u > pil && u < len - pil;
        vec3 fascia = FASCIAS[int(seed * 5.0 + len_id + unit * 7.0) % 6];
        float open_r = hash(vec2(seed + 7.0 + unit, len_id + 3.0));
        if (h > 2.75 && inner) {
            albedo = fascia;                                    // the sign board
            rough = 0.4;
            nrm = flat_n;
            // A lit strip of "lettering" in the middle.
            if (abs(h - 3.05) < 0.11 && abs(u - len * 0.5) < len * 0.3 && fract(u * 2.3) < 0.7) {
                vec3 ink = mix(vec3(1.0, 0.95, 0.85), FASCIAS[(int(seed) + 3) % 6] * 2.5 + 0.3, 0.5);
                emit = ink * (open_r < shops_open ? 0.8 : 0.12);
            }
        } else if (h > 0.45 && h < 2.75 && inner) {
            float door_x = len < 5.0 ? len - pil - 0.55 : len * 0.5;
            bool is_door = abs(u - door_x) < 0.45 && h < 2.3;
            bool mullion = fract((u - pil) / 1.3) < 0.04 || abs(h - 2.3) < 0.04;
            nrm = flat_n;
            if (mullion || (is_door && abs(abs(u - door_x) - 0.45) < 0.05)) {
                albedo = vec3(0.12);
                rough = 0.4;
            } else if (open_r < shops_open) {
                // Open: warm or fluorescent glow, with shelves.
                vec3 glow = open_r < 0.3 ? vec3(1.0, 0.85, 0.6) : vec3(0.8, 0.92, 1.0);
                // Shelves of stuff: dark bands and blocks of goods, brighter near the top.
                float shelf = step(0.82, fract(h * 2.2));
                float goods = hash(vec2(floor(row_u * 3.0) + seed, floor(h * 2.2)));
                float lum = mix(0.25, 0.75, goods) * (1.0 - shelf * 0.8) * mix(0.7, 1.0, h / 2.75);
                albedo = vec3(0.0);
                emit = glow * lum;
                rough = 0.1;
            } else {
                // Shut: roller shutter.
                albedo = vec3(0.42, 0.43, 0.45) * (0.8 + 0.2 * step(0.5, fract(h * 12.0)));
                rough = 0.6;
                // Tags: scribbled lines in spray paint, lots on the grim streets.
                float tag = hash(vec2(floor(row_u * 0.7) + seed, 9.0));
                if (h > 0.3 && h < 1.8 && tag < 0.05 + 0.4 * grime) {
                    float scrib = abs(sin(row_u * 6.5 + sin(h * 6.0 + tag * 50.0) * 2.2 + h * 4.0 * (tag - 0.2)));
                    float body = smoothstep(0.45, 0.6, g_noise(vec2(row_u * 1.1, h * 1.6) + tag * 37.0));
                    vec3 paint = TAGS[int(tag * 997.0) % 5];
                    albedo = mix(albedo, paint, step(scrib, 0.18) * body * 0.9);
                }
            }
        } else if (h <= 0.45 && inner) {
            albedo = vec3(0.15, 0.15, 0.16);                    // stall riser
            nrm = flat_n;
        }
        if (emit == vec3(0.0) && rough > 0.3) {
            // Grubby shutters, faded fascias, dirt splashed up from the pavement.
            float sd = g_fbm(wq * 0.9 + seed);
            float ss = smoothstep(0.35, 0.75, g_noise(vec2(wq.x * 2.5, wq.y * 0.12 + seed)) * g_noise(vec2(wq.x * 6.0, 3.0 + seed)));
            albedo *= 1.0 - clamp(grime * (0.15 * sd + 0.35 * ss + 0.3 * smoothstep(0.6, 0.0, h)) + 0.05 * sd, 0.0, 0.5);
            albedo = mix(albedo, vec3(dot(albedo, vec3(0.333))), grime * 0.25);
        }
        albedo *= mix(1.0, 0.8, wetness * step(0.3, rough));
        ALBEDO = albedo; ROUGHNESS = rough; NORMAL_MAP = nrm; EMISSION = emit; SPECULAR = 0.5;
    } else {
        // ---- the bits that make a wall a house front
        float to_top = height - ground - h;
        bool house_wall = kind > 2.5 && height < 13.0 && height > 3.0 && len > 2.4;
        if (house_wall && h > 0.0 && to_top > 0.0) {
            // Drainpipe down the party wall, with brackets.
            float dp = abs(u - 0.14);
            if (dp < 0.045) {
                albedo = vec3(0.05) * (0.6 + 0.8 * (1.0 - dp / 0.045));
                rough = 0.35;
                nrm = flat_n;
                if (fract(h / 1.4) < 0.03) {
                    albedo = vec3(0.03);
                }
            }
        }
        if (to_top >= 0.0 && floor_i >= 1.0 && in_storey < 0.14 && to_top > 0.4 && height < 20.0) {
            // String course between storeys.
            albedo = mix(albedo, brick ? SILL * 0.8 : albedo * 0.85, 0.75);
            nrm = flat_n;
        }
        if (to_top >= 0.0 && to_top < 0.4) {
            albedo *= mix(0.4, 1.0, to_top / 0.4);              // shadow under the eaves
        }

        if (cells >= 1.0 && h > 0.0) {
            float cw = len / cells;
            float cell = floor(u / cw);
            float x = u - (cell + 0.5) * cw;                    // metres from cell centre
            bool door_col = door_code < 31.5 ? cell == door_code - 1.0
                          : mod(cell, 2.0 + floor((door_code - 32.0) / 4.0)) == mod(door_code - 32.0, 4.0);
            bool is_door = !bay && floor_i < 0.5 && door_col && cw > 1.4;
            float half_w = bay ? cw * 0.38 : (is_door ? 0.5 : min(0.55, cw * 0.32));
            float y0 = is_door ? 0.0 : 0.85;
            float y1 = is_door ? 2.1 : storey - 0.55;
            bool fits = floor_i * storey + y1 + 0.25 < height - ground;
            vec2 local = vec2(x, in_storey - (y0 + y1) * 0.5);
            float hh = (y1 - y0) * 0.5;
            float fr = 0.07;                                    // frame width
            if (fits) {
                vec2 hole = vec2(half_w + fr, hh + fr);         // the opening in the wall
                bool sill = !is_door && abs(x) < half_w + 0.16 && in_storey > y0 - fr - 0.1 && in_storey < y0 - fr;
                bool under_sill = !is_door && abs(x) < half_w + 0.16 && in_storey > y0 - fr - 0.2 && in_storey <= y0 - fr - 0.1;
                bool lintel = abs(x) < half_w + 0.1 && in_storey > y1 + fr && in_storey < y1 + fr + 0.16 && brick;
                // Rain streaks washing down from each sill.
                if (abs(x) < half_w && in_storey < y0 - fr - 0.2) {
                    float streak = hash(vec2(floor((x + half_w) * 9.0) + seed, cell + floor_i * 7.0));
                    albedo *= 1.0 - 0.25 * step(0.6, streak) * smoothstep(-1.2, y0 - fr - 0.2, in_storey);
                }
                if (box(local, hole) < 0.0) {
                    // Looking into the opening. Windows sit back in the wall, doors
                    // further still: follow the view ray in to find what it hits.
                    vec3 nw = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
                    vec3 tw = normalize(vec3(-nw.z, 0.0, nw.x));
                    vec3 ray = normalize((INV_VIEW_MATRIX * vec4(-VIEW, 0.0)).xyz);
                    float rn = min(dot(ray, nw), -0.08);
                    vec2 par = vec2(dot(ray, tw), ray.y) / -rn;
                    float depth = is_door ? 0.24 : 0.14;
                    vec2 hit = local + par * depth;
                    if (box(hit, hole) > 0.0) {
                        // The reveal: the side of the hole. Top's in shadow, bottom catches light.
                        float k = hit.y > hole.y ? 0.35 : (hit.y < -hole.y ? 0.85 : 0.6);
                        albedo = (brick ? base : base * 0.9) * k;
                        nrm = flat_n;
                        rough = 0.9;
                        emit = vec3(0.0);
                    } else {
                        local = hit;
                        x = hit.x;
                        float d = box(local, vec2(half_w, hh));
                        bool pane = d < 0.0;
                        // Recess shadow: darker towards the top of the opening.
                        float shade = 1.0 - 0.5 * (1.0 - smoothstep(0.0, 0.25, hole.y - local.y));
                        nrm = flat_n;
                        if (is_door) {
                            rough = 0.5;
                            albedo = (pane ? DOORS[int(hash(vec2(seed + cell * 3.1, len_id + 5.0)) * 6.0) % 6] : vec3(0.75)) * shade;
                            // Door panels.
                            vec2 pp = vec2(abs(x) - half_w * 0.5, local.y + 0.35);
                            if (pane && abs(pp.x) < half_w * 0.36 && abs(abs(pp.y) - 0.33) < 0.24 && local.y < hh - 0.45) {
                                albedo *= 0.75;
                            }
                            // Fanlight over the door, sometimes lit from the hall.
                            if (pane && local.y > hh - 0.35 && abs(x) < half_w - 0.06) {
                                float hall = hash(vec2(seed + 2.0, len_id));
                                albedo = vec3(0.02);
                                emit = hall < 0.4 ? vec3(1.0, 0.8, 0.5) * 1.2 * night : vec3(0.0);
                                rough = 0.1;
                            }
                            // Brass knocker and letterbox.
                            if (abs(local.y + 0.05) < 0.03 && abs(x) < 0.15) {
                                albedo = vec3(0.6, 0.45, 0.15);
                                rough = 0.3;
                            }
                        } else if (!pane) {
                            albedo = vec3(0.8, 0.8, 0.77) * shade;      // white painted frame
                            rough = 0.6;
                        } else {
                            float r = hash(vec2(cell + seed * 31.0 + 3.0, floor_i * 13.0 + len_id));
                            // Now and then, on the worst streets, a boarded-up window.
                            bool boarded = grime > 0.6 && fract(r * 53.0) < 0.05 * (grime - 0.5);
                            bool sash = abs(local.y) < 0.03 || abs(x) < 0.025
                                     || (fract(r * 29.0) < 0.5 && abs(abs(x) - half_w * 0.5) < 0.015);
                            if (boarded) {
                                float grain = g_noise(vec2(local.x * 3.0, local.y * 40.0) + seed);
                                albedo = vec3(0.5, 0.4, 0.27) * (0.75 + 0.35 * grain) * (0.7 + 0.3 * step(0.02, fract(local.y / 1.2)));
                                rough = 0.85;
                                nrm = flat_n;
                            } else if (sash) {
                                albedo = vec3(0.78) * shade;
                                rough = 0.6;
                            } else if (r < lit_chance) {
                                vec3 c = LIT[int(r * 97.0) % 4];
                                float tv = hash(vec2(r * 991.0, seed));
                                if (tv < 0.18) {
                                    // Someone's watching telly: cold flicker.
                                    float t = floor(TIME * 6.0 + tv * 50.0);
                                    float f = 0.45 + 0.55 * hash(vec2(t, seed + cell));
                                    c = vec3(0.45, 0.6, 1.0) * f;
                                }
                                // Curtains: a darker band down one side, nets on others.
                                float curtain = step(half_w * 0.55, abs(x + (fract(r * 7.0) - 0.5) * 0.4));
                                float nets = fract(r * 13.0) < 0.3 ? 0.75 + 0.25 * step(0.5, fract(x * 30.0)) : 1.0;
                                albedo = vec3(0.0);
                                emit = c * lit_energy * mix(1.0, 0.3, curtain) * nets * shade;
                                rough = 0.2;
                            } else {
                                // Dark glass catches reflections; some have blinds drawn.
                                float blind = fract(r * 17.0);
                                albedo = blind < 0.3 ? vec3(0.25, 0.22, 0.2) * (0.8 + 0.2 * step(0.5, fract(local.y * 14.0)))
                                                     : vec3(0.02, 0.025, 0.03);
                                rough = blind < 0.3 ? 0.7 : 0.05;
                                albedo *= shade;
                            }
                        }
                    }
                } else if (sill || lintel) {
                    albedo = SILL * (brick ? 1.0 : 0.95);
                    rough = 0.8;
                    nrm = flat_n;
                } else if (under_sill) {
                    albedo *= 0.45;                              // the sill's shadow
                } else if (is_door && in_storey > y1 + fr + 0.2 && in_storey < y1 + fr + 0.36 && abs(x) < 0.1) {
                    // Porch light above some doors.
                    float porch = hash(vec2(seed + 4.0, len_id + 1.0));
                    if (porch < 0.35 * night) {
                        albedo = vec3(0.0);
                        emit = vec3(1.0, 0.75, 0.45) * 3.0;
                    }
                }
            }
        }
        // ---- grime: soot, streaks, green algae, blown render. Not on glass or lights.
        if (emit == vec3(0.0) && rough > 0.45) {
            float to_top2 = height - ground - h;
            float dirt = g_fbm(wq * 0.7 + seed * 1.3);
            float streaks = g_noise(vec2(wq.x * 2.5, wq.y * 0.12 + seed)) * g_noise(vec2(wq.x * 6.0, 3.0 + seed));
            float soot = smoothstep(3.0, 0.0, to_top2);
            // Streaks are the strong part, so the wall reads as dirty, not just dark.
            float sharp = smoothstep(0.35, 0.75, streaks);
            float k = grime * (0.12 * dirt + 0.4 * sharp + 0.3 * soot * dirt) + 0.05 * dirt;
            albedo *= 1.0 - clamp(k, 0.0, 0.5);
            albedo = mix(albedo, vec3(dot(albedo, vec3(0.333))) * vec3(1.0, 0.95, 0.86), grime * 0.15);
            // Green algae: up from the pavement and down from leaky gutters.
            float green = damp * smoothstep(1.4, 0.0, h) * g_fbm(wq * 1.3 + 5.0);
            green += damp * 0.8 * streaks * smoothstep(0.55, 0.85, g_noise(wq * 0.35 + 9.0 + seed));
            albedo = mix(albedo, albedo * vec3(0.55, 0.7, 0.4), clamp(green * (brick ? 0.5 : 0.9), 0.0, 0.5));
            if (!brick && h > 0.2) {
                // Render blown off in patches, brick showing through.
                float blown = g_fbm(wq * 0.8 + seed * 3.1);
                float thr = 1.0 - 0.3 * grime * step(0.3, hash(vec2(seed, 5.0)));
                if (blown > thr) {
                    albedo = texture(brick_albedo, wq / brick_size).rgb * 0.75;
                    nrm = texture(brick_normal, wq / brick_size).rgb;
                    rough = 0.9;
                } else if (blown > thr - 0.015) {
                    albedo *= 0.55;
                }
            }
        }
        // Rain soaks render and brick darker and a bit shinier; glass is glass.
        float soak = wetness * step(0.15, rough);
        ALBEDO = albedo * mix(1.0, 0.72, soak);
        ROUGHNESS = mix(rough, rough * 0.6, soak);
        NORMAL_MAP = nrm;
        EMISSION = emit;
        SPECULAR = 0.5;
    }
}
