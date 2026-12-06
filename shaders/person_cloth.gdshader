shader_type spatial;
// Clothes on the MakeHuman people. Keeps the cloth texture's light and shade but can
// re-dye the top and/or the trousers, so one outfit gives a street full of different
// people. COLOR is baked from the bone weights: R = top (spine/arms), G = legs.

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic;
uniform bool has_normal = false;
uniform vec4 top_col : source_color = vec4(1.0);
uniform float top_amount = 0.0;
uniform vec4 legs_col : source_color = vec4(1.0);
uniform float legs_amount = 0.0;

vec3 dye(vec3 c, vec3 col) {
    // Brightness of the cloth (folds, seams, stitching) times the new colour.
    float l = dot(c, vec3(0.299, 0.587, 0.114));
    return col * clamp(l * 1.35, 0.0, 1.25);
}

void fragment() {
    vec3 c = texture(albedo_tex, UV).rgb;
    c = mix(c, dye(c, top_col.rgb), clamp(COLOR.r, 0.0, 1.0) * top_amount);
    c = mix(c, dye(c, legs_col.rgb), clamp(COLOR.g, 0.0, 1.0) * legs_amount);
    ALBEDO = c;
    ROUGHNESS = 0.85;
    SPECULAR = 0.3;
    if (has_normal) {
        NORMAL_MAP = texture(normal_tex, UV).rgb;
    }
}
