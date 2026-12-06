// Every building wall in Pompey. The map builder gives each wall quad:
//   UV    = (metres along this wall, height in metres)
//   UV2   = (wall length, building height)
//   COLOR = (per-building random, brick? 1/0, chance a window is lit, 1)
// From that we paint brick or render, then a grid of sash windows (one row per
// 2.8 m storey, roughly one every 2.6 m along), some lit, and a door per wall.
shader_type spatial;

uniform sampler2D brick_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D brick_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D render_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D render_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float brick_size = 1.0;
uniform float render_size = 2.23;
uniform float ground = 0.12;
uniform float storey = 2.8;
uniform float window_spacing = 2.6;
uniform float lit_energy = 2.2;

const vec3 BRICKS[4] = vec3[](vec3(1.0), vec3(0.92, 0.84, 0.8), vec3(0.78, 0.72, 0.7), vec3(1.0, 0.9, 0.8));
const vec3 RENDERS[5] = vec3[](vec3(1.0, 0.97, 0.88), vec3(0.93), vec3(0.84, 0.92, 0.87), vec3(0.85, 0.89, 1.0), vec3(1.0, 0.87, 0.84));
const vec3 LIT[4] = vec3[](vec3(1.0, 0.75, 0.42), vec3(1.0, 0.84, 0.6), vec3(0.6, 0.7, 1.0), vec3(1.0, 0.6, 0.35));
const vec3 DOORS[5] = vec3[](vec3(0.42, 0.06, 0.06), vec3(0.07, 0.13, 0.3), vec3(0.07, 0.2, 0.12), vec3(0.04), vec3(0.8, 0.8, 0.76));

// Inputs are whole numbers (see below), so this is the same for every pixel of
// a window. A sin() hash on raw interpolated values flickers pixel to pixel.
float hash(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

void fragment() {
    float u = UV.x;
    float y = UV.y;
    float len = UV2.x;
    float height = UV2.y;
    float seed = floor(COLOR.r * 255.0 + 0.5);      // 0..255, per building
    float len_id = floor(len * 4.0 + 0.5);
    bool brick = COLOR.g > 0.5;

    vec3 tint = brick ? BRICKS[int(seed) % 4] : RENDERS[int(seed * 7.0) % 5];
    vec3 base;
    vec3 nrm;
    if (brick) {
        vec2 t = vec2(u, y) / brick_size;
        base = texture(brick_albedo, t).rgb * tint;
        nrm = texture(brick_normal, t).rgb;
    } else {
        vec2 t = vec2(u, y) / render_size;
        base = texture(render_albedo, t).rgb * tint;
        nrm = texture(render_normal, t).rgb;
    }
    vec3 albedo = base;
    float rough = 0.9;
    vec3 emit = vec3(0.0);

    // Grime: darker near the pavement.
    albedo *= mix(0.6, 1.0, smoothstep(0.0, 1.2, y - ground));

    float h = y - ground;
    float floor_i = floor(h / storey);
    float in_storey = h - floor_i * storey;
    float cells = floor(len / window_spacing);
    if (cells >= 1.0 && h > 0.0) {
        float cw = len / cells;
        float cell = floor(u / cw);
        float x = u - (cell + 0.5) * cw;              // metres from cell centre
        float door_cell = floor(hash(vec2(seed + 0.5, len_id + 17.0)) * cells);
        bool is_door = floor_i < 0.5 && cell == door_cell;
        float half_w = is_door ? 0.5 : min(0.55, cw * 0.32);
        float y0 = is_door ? 0.0 : 0.85;
        float y1 = is_door ? 2.1 : 2.25;
        bool fits = floor_i * storey + y1 + 0.25 < height - ground;
        float fr = 0.07;                               // frame width
        if (fits && abs(x) < half_w + fr && in_storey > y0 - fr && in_storey < y1 + fr) {
            bool pane = abs(x) < half_w && in_storey > y0 && in_storey < y1;
            if (is_door) {
                albedo = pane ? DOORS[int(seed * 3.0) % 5] : vec3(0.75);
                rough = 0.5;
                nrm = vec3(0.5, 0.5, 1.0);
            } else if (!pane) {
                albedo = vec3(0.78, 0.78, 0.75);       // white painted frame
                rough = 0.6;
                nrm = vec3(0.5, 0.5, 1.0);
            } else {
                float r = hash(vec2(cell + seed * 31.0 + 3.0, floor_i * 13.0 + len_id));
                bool sash = abs(in_storey - (y0 + y1) * 0.5) < 0.03 || abs(x) < 0.025;
                nrm = vec3(0.5, 0.5, 1.0);
                if (sash) {
                    albedo = vec3(0.75);
                    rough = 0.6;
                } else if (r < COLOR.b) {
                    vec3 c = LIT[int(r * 97.0) % 4];
                    // Curtains: a darker band down one side.
                    float curtain = step(half_w * 0.55, abs(x + (fract(r * 7.0) - 0.5) * 0.4));
                    albedo = vec3(0.0);
                    emit = c * lit_energy * mix(1.0, 0.35, curtain);
                    rough = 0.2;
                } else {
                    albedo = vec3(0.02, 0.025, 0.03);
                    rough = 0.05;                      // dark glass catches reflections
                }
            }
        }
    }
    ALBEDO = albedo;
    ROUGHNESS = rough;
    NORMAL_MAP = nrm;
    EMISSION = emit;
    SPECULAR = 0.5;
}
