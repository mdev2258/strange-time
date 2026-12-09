## Day, night and the weather. Reads the HUD clock (one real second is one game
## minute) and moves the sun where it really is over Portsmouth in early December:
## up at about 08:00, no higher than 16 degrees at noon, gone by about 16:00.
## The weather is a little Markov chain: clear, cloudy, overcast, drizzle, rain,
## a downpour, fog. Each spell lasts 40 minutes to 3 hours of game time, and
## everything eases between them. Rain soaks the roads, walls and pavements,
## then they take hours to dry.
##
## F9 jumps an hour, F10 moves to the next spell of weather (debug).
## Missions can call set_weather("rain", true) to force it.
extends Node

const LAT := 50.8
const DECL := -23.4          # the sun in December
const SOLAR_NOON := 11.93    # GMT, at Portsmouth's longitude
const MOON_DECL := 22.0      # a high winter full moon

const WEATHERS := {
    "clear":    {"word": "Clear",    "cloud": 0.1,  "rain": 0.0,  "fog": 0.1,  "next": {"cloudy": 3, "clear": 1, "fog": 1}},
    "cloudy":   {"word": "Cloudy",   "cloud": 0.55, "rain": 0.0,  "fog": 0.15, "next": {"clear": 2, "overcast": 3, "cloudy": 1}},
    "overcast": {"word": "Overcast", "cloud": 0.92, "rain": 0.0,  "fog": 0.25, "next": {"cloudy": 2, "drizzle": 3, "rain": 1}},
    "drizzle":  {"word": "Drizzle",  "cloud": 0.96, "rain": 0.2,  "fog": 0.4,  "next": {"overcast": 2, "rain": 2}},
    "rain":     {"word": "Rain",     "cloud": 1.0,  "rain": 0.55, "fog": 0.4,  "next": {"drizzle": 2, "downpour": 1, "overcast": 1}},
    "downpour": {"word": "Pouring",  "cloud": 1.0,  "rain": 1.0,  "fog": 0.55, "next": {"rain": 3}},
    "fog":      {"word": "Fog",      "cloud": 0.95, "rain": 0.0,  "fog": 1.0,  "next": {"cloudy": 2, "overcast": 1}},
}
const ORDER := ["clear", "cloudy", "overcast", "drizzle", "rain", "downpour", "fog"]

# Sky colours: [zenith, horizon].
const NIGHT := [Color(0.012, 0.016, 0.035), Color(0.05, 0.06, 0.09)]
const DUSK := [Color(0.09, 0.1, 0.17), Color(0.55, 0.36, 0.26)]
const DAY := [Color(0.26, 0.4, 0.66), Color(0.62, 0.7, 0.8)]
const GREY_DAY := [Color(0.42, 0.44, 0.47), Color(0.56, 0.57, 0.58)]
const GREY_NIGHT := [Color(0.05, 0.045, 0.045), Color(0.17, 0.11, 0.075)]   # the town's orange glow

# Hour of day -> how many windows are lit / shops are open.
const WINDOWS := [[0.0, 0.7], [1.0, 0.4], [2.0, 0.2], [5.5, 0.2], [7.0, 0.9], [9.0, 0.5],
    [15.5, 0.9], [17.0, 1.5], [22.0, 1.3], [24.0, 0.7]]
const SHOPS := [[0.0, 0.12], [5.0, 0.05], [7.0, 0.3], [9.0, 0.75], [17.5, 0.7], [19.0, 0.35],
    [22.0, 0.2], [24.0, 0.12]]
# The industrial estates: shutters up and offices lit from half seven till half five.
const WORK := [[0.0, 0.03], [6.5, 0.05], [7.5, 0.6], [8.5, 1.0], [16.5, 1.0], [17.5, 0.45],
    [19.0, 0.12], [24.0, 0.03]]

var weather := "drizzle"
var cloud := 0.96
var rain := 0.2
var fog := 0.4
var wetness := 0.85          # 0 dry .. 1 soaked
var puddles := 0.7
var sun_elevation := 0.0     # degrees, for anyone who wants to know

var _left := 90.0            # game minutes until the weather changes
var _hud
var _rig: Node
var _env: Environment
var _sky: ProceduralSkyMaterial
var _sun: DirectionalLight3D
var _lamps
var _lamp_glow: StandardMaterial3D
var _road: ShaderMaterial
var _walls: ShaderMaterial
var _modern: ShaderMaterial
var _sheds: Array = []    # the industrial estates' walls and roofs: lights on in working hours
var _soakers := []           # [material, dry albedo, dry roughness]
var _rng := RandomNumberGenerator.new()
var _last := -1.0


func setup(hud, locs: Dictionary, rig: Node) -> void:
    _hud = hud
    _rig = rig
    _env = locs.get("environment")
    _sky = locs.get("sky_material")
    _sun = locs.get("sun")
    _lamps = locs.get("lamp_lights")
    _lamp_glow = locs.get("lamp_glow")
    var mats: Dictionary = locs.get("map_materials", {})
    _road = mats.get("road")
    _walls = mats.get("walls")
    _modern = mats.get("modern")
    for key in ["shed", "shed_roof"]:
        if mats.get(key) is ShaderMaterial:
            _sheds.append(mats[key])
    for key in ["pave", "kerb", "roof", "roof_flat", "seawall"]:
        var m = mats.get(key)
        if m is StandardMaterial3D:
            _soakers.append([m, m.albedo_color, m.roughness])
    _rng.seed = 1704
    if _sky != null:
        _sky.sky_cover = _cloud_texture()
    apply()


func _process(delta: float) -> void:
    if _hud == null:
        return
    var now: float = _hud.clock_minutes
    var dm := delta if _last < 0.0 else now - _last
    _last = now
    # A mission jumping the clock (or F9) shouldn't make it rain for an hour at once.
    dm = clampf(dm, 0.0, 5.0)
    _left -= dm
    if _left <= 0.0:
        _advance()
    _ease(dm)
    apply()
    _hud.weather_word = WEATHERS[weather]["word"]


func _unhandled_input(event: InputEvent) -> void:
    if event.is_action_pressed("debug_hour") and _hud != null:
        _hud.clock_minutes += 60.0
        _hud.show_who(2.0)
    elif event.is_action_pressed("debug_weather"):
        set_weather(ORDER[(ORDER.find(weather) + 1) % ORDER.size()], true)
        if _hud != null:
            _hud.show_who(2.0)


## Start a spell of `name`. With `instant` it's like that already, puddles and all.
func set_weather(name: String, instant := false, minutes := -1.0) -> void:
    if not WEATHERS.has(name):
        push_warning("No such weather: %s" % name)
        return
    weather = name
    _left = minutes if minutes > 0.0 else _rng.randf_range(40.0, 180.0)
    if instant:
        var w: Dictionary = WEATHERS[name]
        cloud = w["cloud"]
        rain = w["rain"]
        fog = w["fog"]
        if rain > 0.0:
            wetness = 1.0
            puddles = maxf(puddles, clampf(rain * 1.6, 0.4, 1.0))
    apply()


func _advance() -> void:
    var next: Dictionary = WEATHERS[weather]["next"]
    var total := 0
    for k in next:
        total += next[k]
    var pick := _rng.randi_range(1, total)
    for k in next:
        pick -= next[k]
        if pick <= 0:
            weather = k
            break
    _left = _rng.randf_range(40.0, 180.0)


## Drift towards the current weather over a quarter of an hour; wet up in rain,
## dry out slowly (slower still at night, it's December).
func _ease(dm: float) -> void:
    var w: Dictionary = WEATHERS[weather]
    var k := clampf(dm / 15.0, 0.0, 1.0)
    cloud = lerpf(cloud, w["cloud"], k)
    rain = lerpf(rain, w["rain"], k)
    fog = lerpf(fog, w["fog"], k)
    if rain > 0.05:
        wetness = minf(1.0, wetness + rain * dm / 8.0)
        if rain > 0.3:
            puddles = minf(1.0, puddles + (rain - 0.3) * dm / 20.0)
    else:
        var drying := 1.0 if sun_elevation > 0.0 else 0.4
        wetness = maxf(0.0, wetness - dm * drying / 300.0)
        puddles = maxf(0.0, puddles - dm * drying / 400.0)
    wetness = maxf(wetness, puddles * 0.8)


## Where the sun (or the moon) is, as a unit vector towards it. -Z is north.
static func body_direction(hours: float, decl_deg: float, offset_h := 0.0) -> Vector3:
    var phi := deg_to_rad(LAT)
    var dec := deg_to_rad(decl_deg)
    var h := deg_to_rad(15.0 * (hours - SOLAR_NOON - offset_h))
    var e := asin(sin(phi) * sin(dec) + cos(phi) * cos(dec) * cos(h))
    var az := atan2(sin(h), cos(h) * sin(phi) - tan(dec) * cos(phi)) + PI
    return Vector3(sin(az) * cos(e), sin(e), -cos(az) * cos(e))


func _curve(points: Array, hours: float) -> float:
    for i in range(points.size() - 1):
        var a: Array = points[i]
        var b: Array = points[i + 1]
        if hours <= b[0]:
            return lerpf(a[1], b[1], smoothstep(a[0], b[0], hours))
    return points[-1][1]


func apply() -> void:
    var hours := fposmod((_hud.clock_minutes if _hud != null else 17.0 * 60.0) / 60.0, 24.0)
    var sun_dir := body_direction(hours, DECL)
    var elev := rad_to_deg(asin(sun_dir.y))
    sun_elevation = elev
    var clear := 1.0 - cloud

    # How much "day" there is: 0 in the dark, 1 with the sun a few degrees up.
    var day := smoothstep(-6.0, 6.0, elev)
    var dusk := clampf(1.0 - absf(elev + 1.0) / 7.0, 0.0, 1.0) * (1.0 - cloud * 0.75)

    # ---- the light: the sun, or the moon through any gaps in the cloud
    if _sun != null:
        var sun_w := smoothstep(-2.0, 3.0, elev)
        var moon_dir := body_direction(hours, MOON_DECL, 12.0)
        var moon_w := smoothstep(-3.0, -9.0, elev) * smoothstep(0.0, 0.15, moon_dir.y) * clear
        var dir := sun_dir if elev > -2.5 else moon_dir
        if absf(dir.y) < 0.999:
            _sun.global_basis = Basis.looking_at(-dir, Vector3.UP)
        if elev > -2.5:
            var low := smoothstep(0.0, 12.0, elev)
            var col := Color(1.0, 0.55, 0.32).lerp(Color(1.0, 0.92, 0.82), low)
            _sun.light_color = col.lerp(Color(0.85, 0.87, 0.9), cloud * 0.8)
            # Under thick cloud there's no sun to speak of: soft light, no hard shadows.
            var thick := smoothstep(0.75, 0.95, cloud)
            _sun.light_energy = sun_w * lerpf(1.25, 0.2, cloud) * lerpf(0.55, 1.0, low) * (1.0 - 0.8 * thick)
        else:
            _sun.light_color = Color(0.62, 0.72, 1.0)
            _sun.light_energy = 0.2 * moon_w
        _sun.shadow_enabled = _sun.light_energy > 0.03 and cloud < 0.9
        _sun.light_volumetric_fog_energy = lerpf(0.3, 0.05, cloud)

    # ---- the sky
    var top := _sky_colour(0, day, dusk)
    var hor := _sky_colour(1, day, dusk)
    if _sky != null:
        _sky.sky_top_color = top
        _sky.sky_horizon_color = hor
        _sky.ground_horizon_color = hor.darkened(0.4)
        _sky.ground_bottom_color = hor.darkened(0.8)
        # The cloud texture is added on top of the sky, so keep it subtle: broken
        # cloud shows most; under full overcast the sky is already grey.
        var lit := lerpf(0.05, 0.55, day)
        var cover := Color(lit, lit, lit).lerp(hor, 0.5)
        cover.a = clampf(cloud * 1.6, 0.0, 1.0) * (1.0 - 0.8 * smoothstep(0.6, 1.0, cloud))
        _sky.sky_cover_modulate = cover
        _sky.sun_angle_max = lerpf(20.0, 4.0, cloud)

    # ---- ambient, exposure, fog
    if _env != null:
        # A night sky is nearly black, so give the dark a floor you can still see
        # by: moonlit blue on clear nights, sodium-orange glow under cloud.
        var floor_col := Color(0.26, 0.29, 0.4).lerp(Color(0.36, 0.27, 0.19), cloud)
        # (A flat colour rather than the sky itself, so the floor can be set.)
        var sky_avg := top.lerp(hor, 0.6)
        _env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
        _env.ambient_light_color = floor_col.lerp(sky_avg, day)
        _env.ambient_light_energy = lerpf(1.0, 0.95, day)
        _env.tonemap_exposure = lerpf(1.5, 0.95, day)
        _env.fog_density = 0.0015 + 0.018 * fog * fog
        _env.fog_light_color = hor.lerp(Color(0.5, 0.5, 0.52) * lerpf(0.25, 1.0, day), 0.5)
        _env.volumetric_fog_density = 0.008 + 0.03 * fog
        _env.volumetric_fog_albedo = Color(0.7, 0.7, 0.75)

    # ---- street lamps: on at sunset, earlier under heavy cloud
    var lamps := 1.0 - smoothstep(-1.0, 4.0, elev - cloud * 3.0)
    if _lamps != null:
        _lamps.level = lamps
    if _lamp_glow != null:
        _lamp_glow.emission_energy_multiplier = 6.0 * lamps

    # ---- the buildings: who's home, who's open
    var night := 1.0 - day
    var windows := lerpf(0.2 + 0.4 * cloud, _curve(WINDOWS, hours), night)
    if _walls != null:
        _walls.set_shader_parameter("shops_open", _curve(SHOPS, hours))
    # Shader globals: the walls and the house kit's windows both read these.
    RenderingServer.global_shader_parameter_set("lights_on", windows)
    RenderingServer.global_shader_parameter_set("night", night)
    RenderingServer.global_shader_parameter_set("daylight", day * lerpf(1.0, 0.6, cloud))
    if _modern != null:
        _modern.set_shader_parameter("lights_on", windows)
    var work := _curve(WORK, hours)
    for m in _sheds:
        m.set_shader_parameter("open", work)

    # ---- wet ground
    # Shader globals (project.godot): every grimy surface reads these.
    RenderingServer.global_shader_parameter_set("wetness", wetness)
    RenderingServer.global_shader_parameter_set("puddles", puddles)
    RenderingServer.global_shader_parameter_set("rain", rain)
    for s in _soakers:
        var m: StandardMaterial3D = s[0]
        m.albedo_color = (s[1] as Color) * lerpf(1.0, 0.68, wetness)
        m.roughness = float(s[2]) * lerpf(1.0, 0.45, wetness)

    # ---- the rain itself: three layers of drops
    if _rig != null:
        var drops := _rig.get_node_or_null("Rain")
        if drops != null:
            var on := [rain > 0.04, rain > 0.35, rain > 0.75]
            for i in range(drops.get_child_count()):
                var p := drops.get_child(i) as CPUParticles3D
                if p != null and p.emitting != on[min(i, 2)]:
                    p.emitting = on[min(i, 2)]


func _sky_colour(i: int, day: float, dusk: float) -> Color:
    var c: Color = (NIGHT[i] as Color).lerp(DAY[i], day)
    c = c.lerp(DUSK[i], dusk)
    var grey: Color = (GREY_NIGHT[i] as Color).lerp(GREY_DAY[i], day)
    return c.lerp(grey, cloud)


func _cloud_texture() -> NoiseTexture2D:
    var noise := FastNoiseLite.new()
    noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
    noise.frequency = 0.012
    noise.fractal_octaves = 5
    var tex := NoiseTexture2D.new()
    tex.width = 1024
    tex.height = 512
    tex.seamless = true
    tex.noise = noise
    var ramp := Gradient.new()
    ramp.set_color(0, Color(1, 1, 1, 0))     # alpha is the cloud
    ramp.set_color(1, Color(1, 1, 1, 1))
    ramp.set_offset(0, 0.35)
    ramp.set_offset(1, 0.7)
    tex.color_ramp = ramp
    return tex
