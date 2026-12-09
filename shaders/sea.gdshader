// The Solent: a dark, glossy plane at sea level (scripts/world_builder.gd _sea).
// It leaves out the railway cuttings' boxes (data/pompey.json "cuttings"), which
// run below sea level, so you see the track and not the sea.
shader_type spatial;

uniform vec4 water_color : source_color = vec4(0.05, 0.075, 0.085, 1.0);
uniform vec4 holes[8];      // x0, z0, x1, z1 in world space; unused ones far away

varying vec3 wpos;

void vertex() {
    wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
    for (int i = 0; i < 8; i++) {
        vec4 h = holes[i];
        if (wpos.x > h.x && wpos.x < h.z && wpos.z > h.y && wpos.z < h.w) {
            discard;
        }
    }
    ALBEDO = water_color.rgb;
    ROUGHNESS = 0.06;
    METALLIC = 0.15;
}
