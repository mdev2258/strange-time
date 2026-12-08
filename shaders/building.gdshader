// Every building wall in Pompey. The map builder gives each wall quad:
//   UV    = (metres along this wall, height in metres)
//   UV2   = (wall length, building height). A negative length means the house
//           kit has a window or door pocket in every opening of this wall, so
//           close up we cut a real hole there and the pocket fills it.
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

uniform float ground = 0.12;
uniform float window_spacing = 2.6;
uniform float lit_energy = 2.2;
uniform float shops_open = 0.6;   // fraction of shops open (scripts/sky_cycle.gd)
uniform float cut_dist = 55.0;    // real holes nearer than this (the kit's pockets reach further)
global uniform vec3 view_origin;  // the camera, for every pass (scripts/kit_streamer.gd)

#include "res://shaders/grime.gdshaderinc"
#include "res://shaders/wall.gdshaderinc"

varying vec3 wpos;

void vertex() {
    wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

const vec3 FASCIAS[6] = vec3[](vec3(0.05, 0.12, 0.3), vec3(0.4, 0.05, 0.05), vec3(0.05, 0.25, 0.12), vec3(0.04), vec3(0.45, 0.35, 0.05), vec3(0.3, 0.08, 0.3));
const vec3 TAGS[5] = vec3[](vec3(0.03), vec3(0.6, 0.6, 0.62), vec3(0.55, 0.06, 0.08), vec3(0.08, 0.15, 0.5), vec3(0.75, 0.55, 0.1));

float hash(vec2 p) {
    return whash(p);
}

float box(vec2 p, vec2 half_size) {
    vec2 d = abs(p) - half_size;
    return max(d.x, d.y);   // < 0 inside
}

void fragment() {
    float u = UV.x;
    float y = UV.y;
    float len = abs(UV2.x);
    bool cut = UV2.x < 0.0 && distance(wpos, view_origin) < cut_dist;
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
    float litq = floor(bb / 16.0);
    bool bay = kind > 1.5 && kind < 2.5;
    bool shop = kind > 0.5 && kind < 1.5;

    vec3 base;
    vec3 nrm;
    float grime = house_grime(wpos, seed);
    vec3 gm = grime_at(wpos);
    float damp = gm.g;
    vec2 wq = vec2(u + len_id * 3.7, y);          // wall-space coordinates for the dirt
    wall_base(seed, brick, grime, vec2(u, y), wq, base, nrm);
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
                    if (cut) {
                        discard;       // the kit's pocket is right behind
                    }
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
                            uint dh = ihash(uint(seed), uint(cell), 1000u, uint(len_id));
                            albedo = (pane ? DOORS[int(dh % 6u)] : vec3(0.75)) * shade;
                            // Door panels.
                            vec2 pp = vec2(abs(x) - half_w * 0.5, local.y + 0.35);
                            if (pane && abs(pp.x) < half_w * 0.36 && abs(abs(pp.y) - 0.33) < 0.24 && local.y < hh - 0.45) {
                                albedo *= 0.75;
                            }
                            // Fanlight over the door, sometimes lit from the hall.
                            if (pane && local.y > hh - 0.35 && abs(x) < half_w - 0.06) {
                                bool hall = (ihash(uint(seed), uint(len_id), 1001u, 0u) & 1023u) < 410u;
                                albedo = vec3(0.02);
                                emit = hall ? vec3(1.0, 0.8, 0.5) * 1.2 * night : vec3(0.0);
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
                            float r10 = float(ihash(uint(seed), uint(cell), uint(floor_i), uint(len_id)) & 1023u);
                            vec2 q = vec2(x, local.y);
                            bool sash = abs(local.y) < 0.03 || abs(x) < 0.025;
                            if (window_boarded(r10, grime)) {
                                float grain = g_noise(vec2(local.x * 3.0, local.y * 40.0) + seed);
                                albedo = vec3(0.5, 0.4, 0.27) * (0.75 + 0.35 * grain) * (0.7 + 0.3 * step(0.02, fract(local.y / 1.2)));
                                rough = 0.85;
                                nrm = flat_n;
                            } else if (sash) {
                                albedo = vec3(0.78) * shade;
                                rough = 0.6;
                            } else {
                                vec4 dress = window_dressing(r10, q, vec2(half_w, hh));
                                bool on = window_lit(r10, litq);
                                vec3 lamp = on ? room_lamp(r10, seed) * lit_energy : vec3(0.0);
                                vec3 room = lamp * 0.55 + vec3(0.05, 0.045, 0.04) * daylight;
                                albedo = dress.rgb * dress.a * 0.6 * shade;
                                emit = mix(room, dress.rgb * (lamp * 0.45 + 0.02 * daylight), dress.a) * shade;
                                rough = mix(0.05, 0.8, dress.a);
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
