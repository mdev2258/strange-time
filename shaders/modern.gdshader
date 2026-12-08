// Gunwharf Quays: glass, white panels and shopfronts instead of brick terraces.
// Same inputs as building.gdshader:
//   UV    = (metres along this wall, height in metres)
//   UV2   = (wall length, building height); height < 0 means a parapet
//   COLOR = (per-building random, style / 3, chance a window is lit, unused)
//   style: 0 glass offices, 1 white-panelled flats, 2 shops, 3 the Lipstick
shader_type spatial;

uniform float ground = 0.12;
uniform float lit_energy = 1.8;
uniform float lights_on = 1.0;    // set by scripts/sky_cycle.gd

const vec3 FASCIAS[7] = vec3[](vec3(0.04), vec3(0.75, 0.08, 0.1), vec3(0.06, 0.18, 0.4), vec3(0.85, 0.85, 0.82),
                               vec3(0.1, 0.35, 0.3), vec3(0.6, 0.45, 0.2), vec3(0.35, 0.1, 0.35));
const vec3 PANELS[4] = vec3[](vec3(0.9, 0.9, 0.88), vec3(0.78, 0.8, 0.82), vec3(0.62, 0.45, 0.3), vec3(0.42, 0.47, 0.52));

float hash(vec2 p) {
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}

// Glazing: dark tinted glass that reflects the sky, or a lit office/flat behind it.
void glass(float cell, float fl, float seed, float lit, float x01, float y01,
           inout vec3 albedo, inout vec3 emit, inout float rough, inout float metal) {
    float r = hash(vec2(cell + seed * 17.0, fl * 7.0 + seed));
    if (r < lit * lights_on) {
        // Ceiling lights in rows, a bit of furniture below.
        float rows = step(0.85, y01) * step(0.5, fract(x01 * 3.0));
        vec3 c = mix(vec3(0.95, 0.95, 1.0), vec3(1.0, 0.85, 0.6), step(0.5, fract(r * 11.0)));
        emit = c * lit_energy * (0.35 + 0.65 * rows) * mix(0.6, 1.0, y01);
        albedo = vec3(0.02);
        rough = 0.15;
        metal = 0.0;
    } else {
        albedo = vec3(0.05, 0.08, 0.1);
        rough = 0.04;
        metal = 0.75;
        // Blinds part-drawn in some.
        if (fract(r * 23.0) < 0.25 && y01 > 0.55) {
            albedo = vec3(0.55, 0.55, 0.52) * (0.85 + 0.15 * step(0.5, fract(y01 * 40.0)));
            rough = 0.7;
            metal = 0.0;
        }
    }
}

void fragment() {
    float u = UV.x;
    float y = UV.y;
    float len = UV2.x;
    float height = UV2.y;
    float seed = floor(COLOR.r * 255.0 + 0.5);
    int style = int(floor(COLOR.g * 3.0 + 0.5));
    float lit = COLOR.b;
    float h = y - ground;

    vec3 albedo = vec3(0.85);
    vec3 emit = vec3(0.0);
    float rough = 0.6;
    float metal = 0.0;

    if (height < 0.0) {
        // Parapet / coping.
        albedo = style == 3 ? vec3(0.55, 0.1, 0.08) : vec3(0.7, 0.72, 0.74);
        rough = 0.4;
        metal = 0.3;
    } else if (style == 0 || style == 3) {
        // Curtain wall: glass between slab bands, mullions every 1.5 m.
        float storey = 3.3;
        float fl = floor(h / storey);
        float k = h - fl * storey;
        float mull = abs(fract(u / 1.5 + 0.5) - 0.5) * 1.5;
        float band = style == 3 ? 0.75 : 0.5;
        float top = height - ground;
        if (style == 3 && h > top - 14.0) {
            // The Lipstick's red crown.
            albedo = vec3(0.62, 0.2, 0.14) * (0.85 + 0.15 * step(0.5, fract(h / 1.1)));
            rough = 0.35;
            metal = 0.2;
            if (mull < 0.035) albedo *= 0.6;
        } else if (k < band) {
            albedo = style == 3 ? vec3(0.58, 0.24, 0.17) : vec3(0.2, 0.22, 0.24);
            rough = 0.45;
            metal = 0.3;
        } else if (mull < 0.04) {
            albedo = vec3(0.6, 0.62, 0.64);
            rough = 0.3;
            metal = 0.6;
        } else if (h < 4.0 && style == 0) {
            glass(floor(u / 1.5), -1.0, seed, 0.7, fract(u / 1.5), (k - band) / (storey - band), albedo, emit, rough, metal);
        } else {
            glass(floor(u / 1.5), fl, seed, lit, fract(u / 1.5), (k - band) / (storey - band), albedo, emit, rough, metal);
        }
    } else if (style == 1) {
        // White panels with seams, ribbon windows, glass balconies on alternate bays.
        float storey = 3.0;
        float fl = floor(h / storey);
        float k = h - fl * storey;
        float bay_w = 3.4;
        float bay = floor(u / bay_w);
        float bx = u - bay * bay_w;
        vec3 panel = PANELS[int(seed) % 4];
        if (int(fl + bay + seed) % 5 == 0) panel = PANELS[(int(seed) + 2) % 4];
        albedo = panel;
        rough = 0.5;
        float seam = min(abs(fract(u / 1.2 + 0.5) - 0.5) * 1.2, abs(k - 0.02));
        if (seam < 0.012) albedo *= 0.7;
        bool win = bx > 0.4 && bx < bay_w - 0.4 && k > 0.9 && k < 2.6;
        bool balcony = int(bay + seed) % 2 == 0 && fl >= 1.0;
        if (h < 0.0) {
            albedo = vec3(0.3);
        } else if (fl < 1.0 && k < 3.0) {
            // Ground floor: darker plinth with full-height glazing.
            if (bx > 0.3 && bx < bay_w - 0.3 && k > 0.15 && k < 2.7) {
                glass(bay, fl, seed, lit * 0.6, bx / bay_w, k / 2.7, albedo, emit, rough, metal);
            } else {
                albedo = vec3(0.25, 0.26, 0.28);
            }
        } else if (balcony && bx > 0.15 && bx < bay_w - 0.15 && k > 0.05 && k < 1.1) {
            // Glass balustrade with a steel rail, door behind.
            albedo = mix(vec3(0.05, 0.08, 0.1), vec3(0.55, 0.65, 0.7), 0.35);
            rough = 0.08;
            metal = 0.4;
            if (k > 1.02) { albedo = vec3(0.7); metal = 0.8; rough = 0.3; }
        } else if (win || (balcony && bx > 0.4 && bx < bay_w - 0.4 && k > 0.05 && k < 2.6)) {
            float frame = min(min(bx - 0.4, bay_w - 0.4 - bx), min(k - (balcony ? 0.05 : 0.9), 2.6 - k));
            if (frame < 0.05) {
                albedo = vec3(0.2);
                rough = 0.4;
            } else {
                glass(bay, fl, seed, lit, (bx - 0.4) / (bay_w - 0.8), (k - 0.9) / 1.7, albedo, emit, rough, metal);
            }
        }
    } else {
        // Shops: glass shopfronts under coloured fascias, panelled storey above.
        float unit_w = 9.0;
        float unit = floor(u / unit_w);
        float ux = u - unit * unit_w;
        float top = height - ground;
        if (h < 0.0) {
            albedo = vec3(0.3);
        } else if (h < 4.2) {
            bool pier = ux < 0.45;
            float mull = abs(fract(ux / 2.2 + 0.5) - 0.5) * 2.2;
            if (pier) {
                albedo = vec3(0.72, 0.72, 0.7);
                rough = 0.7;
            } else if (mull < 0.04 || abs(h - 3.4) < 0.05 || h < 0.15) {
                albedo = vec3(0.12);
                rough = 0.4;
                metal = 0.5;
            } else {
                float open_r = hash(vec2(unit + seed * 3.0, 5.0));
                vec3 glow = open_r < 0.5 ? vec3(1.0, 0.92, 0.8) : vec3(0.85, 0.92, 1.0);
                float shelf = step(0.8, fract(h * 1.7));
                float goods = hash(vec2(floor(u * 2.5) + seed, floor(h * 1.7)));
                float lum = mix(0.35, 0.85, goods) * (1.0 - shelf * 0.7);
                if (h > 3.4) lum = 0.9;                 // the bright bulkhead behind the transom
                albedo = glow * lum * 0.12;
                emit = glow * lum * 0.45;
                rough = 0.05;
                metal = 0.3;
            }
        } else if (h < 5.2) {
            // Fascia with a lit name across the middle.
            vec3 f = FASCIAS[int(hash(vec2(unit + seed, 11.0)) * 7.0)];
            albedo = f;
            rough = 0.3;
            if (ux > 0.45 && abs(h - 4.7) < 0.18 && abs(ux - unit_w * 0.5) < unit_w * 0.28 && fract(u * 1.8) < 0.65) {
                vec3 ink = dot(f, vec3(0.33)) > 0.5 ? vec3(0.05) : vec3(1.0, 0.97, 0.9);
                albedo = ink;
                emit = ink * 0.6 * step(0.5, ink.r);
            }
        } else {
            // Upper storey: cedar slats or pale panels, a few tall windows.
            bool cedar = int(seed) % 3 == 0;
            albedo = cedar ? vec3(0.55, 0.38, 0.24) * (0.85 + 0.15 * step(0.5, fract(u * 6.0))) : vec3(0.88, 0.88, 0.86);
            rough = cedar ? 0.8 : 0.5;
            float wx = abs(ux - unit_w * 0.5);
            if (wx < 2.2 && h > 5.9 && h < top - 0.8) {
                float frame = min(2.2 - wx, min(h - 5.9, top - 0.8 - h));
                if (frame < 0.06) {
                    albedo = vec3(0.15);
                } else {
                    glass(unit, 1.0, seed, lit * 0.5, (ux - unit_w * 0.5 + 2.2) / 4.4, (h - 5.9) / (top - 6.7), albedo, emit, rough, metal);
                }
            }
        }
    }
    ALBEDO = albedo;
    EMISSION = emit;
    ROUGHNESS = rough;
    METALLIC = metal;
    SPECULAR = 0.5;
}
