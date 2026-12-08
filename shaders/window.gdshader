// Glass in the house kit's window and door pockets. Behind it, a room (a box
// traced per pixel, "interior mapping"), lit when someone's in, with curtains,
// nets or blinds in front: the same rooms the wall shader paints on far walls
// (shaders/wall.gdshaderinc), so nothing changes as you walk up to a house.
// Doors: the fanlight, lit when the hall light's on.
shader_type spatial;

uniform float lit_energy = 2.2;

#include "res://shaders/grime.gdshaderinc"
#include "res://shaders/wall.gdshaderinc"
#include "res://shaders/pocket.gdshaderinc"

varying vec3 lp;            // metres: x along, y up from the hole's bottom, z into the wall
varying vec3 wpos;
varying flat vec4 data;
varying flat vec2 hsize;    // half size of the hole

void vertex() {
    vec2 s = pocket_scale(MODEL_MATRIX);
    lp = nine_slice_m(VERTEX, s);
    vec3 v = vec3(lp.x / s.x, lp.y / s.y, lp.z);
    wpos = (MODEL_MATRIX * vec4(v, 1.0)).xyz;
    VERTEX = v;
    data = INSTANCE_CUSTOM;
    hsize = POCKET_SIZE * s * 0.5;
}

void fragment() {
    float seed = mod(data.x, 256.0);
    float r10 = data.y;
    float litq = mod(data.z, 16.0);
    bool door = mod(floor(data.z / 16.0), 2.0) > 0.5;
    bool hall = data.z >= 32.0;
    vec3 origin = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
    float grime = house_grime(origin, seed);
    vec3 albedo = vec3(0.0);
    vec3 emit = vec3(0.0);
    float rough = 0.04;

    if (door) {
        // Fanlights and door glass: reeded, a bit frosted, the hall behind.
        float reed = 0.85 + 0.15 * sin(lp.x * 160.0);
        albedo = vec3(0.04) * reed;
        rough = 0.22;
        emit = hall ? vec3(1.0, 0.8, 0.5) * 1.1 * night * reed : vec3(0.03, 0.028, 0.025) * daylight;
    } else if (window_boarded(r10, grime)) {
        float grain = g_noise(vec2(lp.x * 3.0, lp.y * 40.0) + seed);
        albedo = vec3(0.5, 0.4, 0.27) * (0.75 + 0.35 * grain) * (0.7 + 0.3 * step(0.02, fract(lp.y / 1.2)));
        rough = 0.85;
    } else {
        // The room: from the pane, follow the view ray into a box behind the wall.
        vec3 ax = normalize(MODEL_MATRIX[0].xyz);
        vec3 az = normalize(MODEL_MATRIX[2].xyz);
        vec3 d = normalize(wpos - CAMERA_POSITION_WORLD);
        vec3 rd = vec3(dot(d, ax), d.y, max(dot(d, az), 0.02));
        float half_w = max(hsize.x + 0.7, 1.7);
        float fl = -0.78;                                   // floor (the sill is 0.85 up)
        float ce = 2.0 * hsize.y + 0.5;                     // ceiling
        float depth = 3.2 + wr(r10, 14u) * 1.5;
        float tx = (sign(rd.x) * half_w - lp.x) / (abs(rd.x) > 1e-4 ? rd.x : 1e-4);
        float ty = ((rd.y > 0.0 ? ce : fl) - lp.y) / (abs(rd.y) > 1e-4 ? rd.y : 1e-4);
        float tz = (depth - lp.z) / rd.z;
        float t = min(min(abs(tx), abs(ty)), tz);
        vec3 h = vec3(lp.xy, lp.z) + rd * t;
        vec3 wallpaper = mix(vec3(0.75, 0.7, 0.6), FABRIC[int(wr(r10, 15u) * 6.0) % 6] + 0.25, 0.35);
        vec3 c;
        if (t == tz) {
            c = wallpaper;
            // A picture or a telly on the back wall, a door through.
            vec2 bw = vec2(h.x - (wr(r10, 16u) - 0.5) * half_w, h.y - 1.0);
            if (abs(bw.x) < 0.35 && abs(bw.y) < 0.25) {
                c = vec3(0.08);
            }
        } else if (t == abs(ty)) {
            c = rd.y > 0.0 ? vec3(0.85, 0.84, 0.8) : (wr(r10, 17u) < 0.5 ? vec3(0.3, 0.2, 0.12) : vec3(0.35, 0.3, 0.28));
        } else {
            c = wallpaper * 0.85;
        }
        bool on = window_lit(r10, litq);
        vec3 lamp = on ? room_lamp(r10, seed) * lit_energy : vec3(0.0);
        // A ceiling light in the middle of the room.
        vec3 lamp_pos = vec3(0.0, ce - 0.2, depth * 0.5);
        float fall = 1.0 / (1.0 + 0.25 * dot(h - lamp_pos, h - lamp_pos));
        vec3 room = c * (lamp * 0.5 * fall + vec3(0.07, 0.068, 0.065) * daylight * smoothstep(depth, 0.0, h.z));
        // Curtains, nets and blinds, just behind the glass.
        vec4 dress = window_dressing(r10, vec2(lp.x, lp.y - hsize.y), hsize);
        albedo = dress.rgb * dress.a * 0.6;
        emit = mix(room, dress.rgb * (lamp * 0.45 + 0.02 * daylight), dress.a);
        rough = mix(0.04, 0.8, dress.a);
        // Grubby glass on grubby streets.
        float film = grime * 0.5 * g_fbm(lp.xy * 3.0 + seed);
        albedo = mix(albedo, vec3(0.3, 0.28, 0.25), film * 0.3);
        rough = mix(rough, 0.35, film);
    }
    ALBEDO = albedo;
    EMISSION = emit;
    ROUGHNESS = rough;
    SPECULAR = 0.5;
}
