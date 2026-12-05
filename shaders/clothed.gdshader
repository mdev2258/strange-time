shader_type spatial;
// Dresses a Quaternius base body: the skin texture shows where there's skin,
// flat cloth colours where there are clothes. The cloth mask lives in the
// vertex colours (R jacket, G trousers, B shoes), baked from bone weights in humanoid.gd.

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap, repeat_enable;
uniform sampler2D rough_tex : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform vec4 rough_channel = vec4(0.0, 1.0, 0.0, 0.0);
uniform vec3 skin_tint : source_color = vec3(1.0);
uniform vec3 jacket_col : source_color = vec3(0.3);
uniform vec3 trousers_col : source_color = vec3(0.15);
uniform vec3 shoes_col : source_color = vec3(0.05);

varying vec3 mask;

void vertex() {
	mask = COLOR.rgb;
}

void fragment() {
	float j = smoothstep(0.3, 0.7, mask.r);
	float t = smoothstep(0.3, 0.7, mask.g);
	float s = smoothstep(0.3, 0.7, mask.b);
	float cloth = clamp(j + t + s, 0.0, 1.0);
	vec3 cloth_col = (jacket_col * j + trousers_col * t + shoes_col * s) / max(j + t + s, 0.001);

	vec3 skin = texture(albedo_tex, UV).rgb * skin_tint;
	// Cheap fabric: a faint weave so it isn't plastic.
	float weave = 0.94 + 0.06 * sin(UV.x * 900.0) * sin(UV.y * 900.0);
	ALBEDO = mix(skin, cloth_col * weave, cloth);

	vec3 n = texture(normal_tex, UV).rgb;
	NORMAL_MAP = mix(n, vec3(0.5, 0.5, 1.0), cloth * 0.7);
	float r = dot(texture(rough_tex, UV), rough_channel);
	ROUGHNESS = mix(r, mix(0.9, 0.45, s), cloth);
}
