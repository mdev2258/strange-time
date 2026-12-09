extends Node
## Voices. Every line of dialogue and narration, and the world's barks, played from
## the clips tools/voices/make_voices.py bakes into assets/voices/. A line with no
## clip yet just stays a subtitle, so nothing breaks before anyone's recorded.
##
## Nobody tags lines by hand. A line's speaker is already in it, `Kane: "Mate."`,
## so it's split into segments the same way the bake tool does (tools/voices/lines.py;
## tools/test/voice_keys.gd checks they agree):
##   Name: "words"      that character, in their voice (data/voices/cast.json)
##   everything else    narration: a thought, in the voice of whoever you're playing
##
## Kane is Neil doing his dead brother, and he gives himself away by degrees:
##   - his voice: kane1..kane4 by act, each one less disguised, until Act 4 is
##     Neil's own voice (that's all baked; here we just pick the act's clip);
##   - where it comes from: Act 1 from his body like anyone's, then a little more
##     of it from inside your head each act (dry, centred), until Act 4 is all head
##     (kane_head in cast.json);
##   - in Act 1, people in the street react to Neil when Kane talks. Never to Kane.
##
## F6 cycles voices + subtitles / voices only / subtitles only.

const DIR := "res://assets/voices/"
const CAST_PATH := "res://data/voices/cast.json"
const BARKS_PATH := "res://data/voices/barks.json"
const SETTINGS_PATH := "user://voice.cfg"
const THOUGHT := "~"
const SOMEONE := "someone"
const GAP := 0.25              # between segments of one line
const BARK_RANGE := 32.0       # further from the camera than this, don't bother
const BARK_GAP := 1.4          # between any two barks
const BARK_POOL := 4

enum Mode { BOTH, VOICES_ONLY, SUBS_ONLY }
const MODE_NAMES := ["Voices and subtitles", "Voices only", "Subtitles only"]

static var me = null

var main = null
var mode := Mode.BOTH

var _cast := {}
var _barks := {}
var _speech := RegEx.new()
var _bare := RegEx.new()
var _ws := RegEx.new()
var _cache := {}               # "voice/key" -> AudioStream or null

# The line being spoken: a queue of segments, played one after another.
var _queue: Array = []         # [{stream, node, head}]
var _seg_end := 0.0            # when the current segment finishes (seconds, _clock)
var _seg_node = null           # who it's coming from, if anyone (followed while it plays)
var _talk_until := 0.0         # when the whole line's done
var _line_p2d: AudioStreamPlayer
var _line_p3d: AudioStreamPlayer3D

var _bark_p2d: Array = []
var _bark_p3d: Array = []
var _bark_follow: Array = []   # node each 3D bark player is following
var _next_bark := 0
var _bark_free_at := 0.0
var _last_line := {}           # kind -> last line index, so it doesn't repeat itself
var _who_pending := -1.0       # when to have someone react to Neil talking to nobody
var _buddy_timer := 30.0
var _clock := 0.0              # real seconds (the clips don't care about time_scale)
var _last_spoke := -99.0       # when the last line finished
var _rng := RandomNumberGenerator.new()


# ---------------------------------------------------------------- static helpers

## Speak a line (and show it, depending on the subtitle mode). `hint` is shown
## under it but never spoken: controls, "Press Tab". Returns how long the voice
## takes (0 if there's no clip), so line() can wait for it.
static func say(text: String, seconds := 4.0, hint := "") -> float:
    if me == null:
        return 0.0
    return me.speak(text, seconds, hint)


## A one-liner from the world: kind is a key in barks.json, from is who says it.
## who: their name or voice id, if they have one ("kane" for Kane). Returns the line
## picked (even if it wasn't played: too far, too soon, no clip yet), or "".
static func bark(kind: String, from: Node3D, who := "") -> String:
    if me == null:
        return ""
    return me._bark(kind, from, who)


static func talking() -> bool:
    return me != null and me._clock < me._talk_until


# ---------------------------------------------------------------- setup

func setup(the_main) -> void:
    main = the_main
    me = self
    _clock = Time.get_ticks_usec() / 1000000.0
    _rng.randomize()
    _speech.compile("(?:^|(?<=\\s))((?:%s|[A-Z][A-Za-z']*(?: [A-Za-z']+){0,2})): \"([^\"]*)\"")
    _bare.compile("^\\s*\"([^\"]*)\"\\s*$")
    _ws.compile("\\s+")
    _cast = _read_json(CAST_PATH)
    _barks = _read_json(BARKS_PATH)
    _make_buses()
    _line_p2d = AudioStreamPlayer.new()
    _line_p2d.bus = "Voice"
    add_child(_line_p2d)
    _line_p3d = _new_3d()
    for i in BARK_POOL:
        var p := AudioStreamPlayer.new()
        p.bus = "Voice"
        add_child(p)
        _bark_p2d.append(p)
        _bark_p3d.append(_new_3d())
        _bark_follow.append(null)
    var cfg := ConfigFile.new()
    if cfg.load(SETTINGS_PATH) == OK:
        mode = clampi(int(cfg.get_value("voice", "mode", Mode.BOTH)), 0, 2)


func _exit_tree() -> void:
    if me == self:
        me = null


func _new_3d() -> AudioStreamPlayer3D:
    var p := AudioStreamPlayer3D.new()
    p.bus = "VoiceWorld"
    p.unit_size = 7.0
    p.max_distance = 60.0
    p.attenuation_filter_cutoff_hz = 9000.0
    add_child(p)
    return p


## Voice: dry, for thoughts and Kane in your head. VoiceWorld: out in the street,
## with a bit of room on it.
func _make_buses() -> void:
    for b in ["Voice", "VoiceWorld"]:
        if AudioServer.get_bus_index(b) >= 0:
            continue
        AudioServer.add_bus()
        var i := AudioServer.bus_count - 1
        AudioServer.set_bus_name(i, b)
        AudioServer.set_bus_send(i, "Master")
        AudioServer.set_bus_volume_db(i, 0.0)
        if b == "VoiceWorld":
            var rev := AudioEffectReverb.new()
            rev.room_size = 0.35
            rev.damping = 0.7
            rev.wet = 0.12
            rev.dry = 1.0
            AudioServer.add_bus_effect(i, rev)


func _read_json(path: String) -> Dictionary:
    if not FileAccess.file_exists(path):
        push_warning("No %s" % path)
        return {}
    var d = JSON.parse_string(FileAccess.get_file_as_string(path))
    return d if typeof(d) == TYPE_DICTIONARY else {}


func _unhandled_input(event: InputEvent) -> void:
    if event.is_action_pressed("cycle_voice"):
        mode = (mode + 1) % 3
        if mode == Mode.SUBS_ONLY:
            stop()
        var cfg := ConfigFile.new()
        cfg.set_value("voice", "mode", mode)
        cfg.save(SETTINGS_PATH)
        if main != null and main.hud != null:
            main.hud.show_message(MODE_NAMES[mode], 1.5)


# ---------------------------------------------------------------- lines

## [[speaker, spoken], ...]. Same as segments() in tools/voices/lines.py.
func segments(text: String) -> Array:
    var out: Array = []
    var b := _bare.search(text)
    if b != null:
        var s := norm(b.get_string(1))
        if s != "":
            out.append([SOMEONE, s])
        return out
    var pos := 0
    for m in _speech.search_all(text):
        var before := norm(text.substr(pos, m.get_start() - pos))
        if before != "":
            out.append([THOUGHT, before])
        var spoken := norm(m.get_string(2))
        if spoken != "":
            out.append([m.get_string(1), spoken])
        pos = m.get_end()
    var after := norm(text.substr(pos))
    if after != "":
        out.append([THOUGHT, after])
    return out


func norm(s: String) -> String:
    return _ws.sub(s, " ", true).strip_edges()


## The clip's name: same as key() in lines.py.
static func clip_key(voice: String, spoken: String) -> String:
    return (voice + "|" + spoken).md5_text().substr(0, 16)


func speak(text: String, seconds: float, hint := "") -> float:
    stop()
    var segs := []
    var all_voiced := true
    for s in segments(text):
        var seg = _resolve(s[0], s[1])
        if seg == null:
            all_voiced = false
        else:
            segs.append(seg)
    var total := 0.0
    if mode != Mode.SUBS_ONLY:
        for seg in segs:
            total += seg["stream"].get_length() + GAP
        _queue = segs
        _seg_end = _clock
        _talk_until = _clock + total
        _last_spoke = _talk_until
    var shown := text
    if mode == Mode.VOICES_ONLY and all_voiced:
        shown = ""
    if hint != "":
        shown = hint if shown == "" else shown + "\n" + hint
    if shown != "" and main != null and main.hud != null:
        main.hud.show_message(shown, maxf(seconds, total + 0.4))
    return total


func stop() -> void:
    _queue.clear()
    _line_p2d.stop()
    _line_p3d.stop()
    _seg_node = null
    _talk_until = _clock


## A segment, ready to play: {stream, node, head}, or null if there's no clip.
func _resolve(speaker: String, spoken: String):
    var voices: Array = []
    var node = null
    var head := 0.0
    var is_kane := false
    if speaker == THOUGHT:
        var a = _active()
        is_kane = a != null and a == main.kane
        voices = [_kane_voice() if is_kane else "neil"]
        head = 1.0
    else:
        var v: String = _cast.get("someone_voice", "extra_m") if speaker == SOMEONE \
                else _cast.get("speakers", {}).get(speaker, _cast.get("default_voice", "extra_m"))
        if v == "kane":
            is_kane = true
            v = _kane_voice()
        voices = [v, _cast.get("default_voice", "extra_m")]
        node = _find_speaker(speaker)
        if is_kane:
            head = _kane_head()
    for v in voices:
        var st = _stream(v, spoken)
        if st != null:
            return {"stream": st, "node": node, "head": head, "kane": is_kane}
    return null


func _stream(voice: String, spoken: String):
    var k := voice + "/" + clip_key(voice, spoken)
    if _cache.has(k):
        return _cache[k]
    var s = null
    for ext in [".ogg", ".wav"]:
        if ResourceLoader.exists(DIR + k + ext):
            s = load(DIR + k + ext)
            break
    _cache[k] = s
    return s


## Whoever's saying it, if they're about: Neil, Kane, or someone the mission spawned.
func _find_speaker(speaker: String):
    if main == null:
        return null
    var n = null
    match speaker:
        "Neil":
            n = main.neil
        "Kane", "Danny":
            n = main.kane
        _:
            var r = main.missions
            var pool: Array = []
            if r != null:
                if r.current != null:
                    pool.append_array(r.current._spawned)
                pool.append(r.dave)
            for c in pool:
                if is_instance_valid(c) and c is Node3D and _same_person(str(c.get("display_name")), speaker):
                    n = c
                    break
    if n == null or not is_instance_valid(n) or not n.is_inside_tree():
        return null
    if "present" in n and not n.present:
        return null
    # Too far off to hear (a phone call, a mission that's moved on): play it flat.
    var cam := get_viewport().get_camera_3d()
    if cam != null and cam.global_position.distance_to(n.global_position) > 25.0:
        return null
    return n


## "Dave" is "Dodgy Dave"; "Custody Sergeant" is "Sergeant".
func _same_person(a: String, b: String) -> bool:
    return a == b or a.ends_with(" " + b) or b.ends_with(" " + a)


# ---------------------------------------------------------------- the act

func act() -> int:
    var st = main.story if main != null else null
    if st == null:
        return 1
    if st.ending != "":
        return 4
    var i: int = st.mission_index
    if i < 6:
        return 1
    if i < 16:
        return 2
    if i < 20:
        return 3
    return 4


func _kane_voice() -> String:
    return "kane%d" % act()


func _kane_head() -> float:
    var h: Array = _cast.get("kane_head", [0.0, 0.33, 0.66, 1.0])
    return float(h[clampi(act() - 1, 0, h.size() - 1)])


func _active():
    if main == null or main.switcher == null:
        return null
    return main.switcher.get_active()


# ---------------------------------------------------------------- playing

func _process(_delta: float) -> void:
    var delta := Time.get_ticks_usec() / 1000000.0 - _clock
    _clock += delta
    # The line: next segment when this one's done.
    if _clock >= _seg_end and not _queue.is_empty():
        var seg: Dictionary = _queue.pop_front()
        _play_on(_line_p2d, _line_p3d, seg)
        _seg_node = seg["node"]
        _seg_end = _clock + seg["stream"].get_length() + GAP
        if seg["kane"]:
            _kane_spoke(seg["stream"].get_length())
    if _seg_node != null and is_instance_valid(_seg_node) and _line_p3d.playing:
        _line_p3d.global_position = _mouth(_seg_node)
    for i in BARK_POOL:
        var f = _bark_follow[i]
        if f != null and is_instance_valid(f) and _bark_p3d[i].playing:
            _bark_p3d[i].global_position = _mouth(f)
    _people_react()
    _buddy_chatter(delta)


## Kane's split between his body (3D) and your head (flat, dry) by `head`.
func _play_on(p2d: AudioStreamPlayer, p3d: AudioStreamPlayer3D, seg: Dictionary) -> void:
    var head: float = seg["head"]
    var node = seg["node"]
    if node == null:
        head = 1.0
    p2d.stop()
    p3d.stop()
    if head > 0.01:
        p2d.stream = seg["stream"]
        p2d.volume_db = linear_to_db(head)
        p2d.play()
    if head < 0.99:
        p3d.stream = seg["stream"]
        p3d.volume_db = linear_to_db(1.0 - head) + 3.0
        p3d.global_position = _mouth(node)
        p3d.play()


func _mouth(n: Node3D) -> Vector3:
    return n.global_position + Vector3.UP * 1.6


# ---------------------------------------------------------------- barks

func _bark(kind: String, from: Node3D, who: String) -> String:
    var b: Dictionary = _barks.get(kind, {})
    var lines: Array = b.get("lines", [])
    if lines.is_empty():
        return ""
    var i := _rng.randi() % lines.size()
    if lines.size() > 1 and i == int(_last_line.get(kind, -1)):
        i = (i + 1) % lines.size()
    var text: String = lines[i]
    if mode == Mode.SUBS_ONLY or from == null or not is_instance_valid(from) or not from.is_inside_tree():
        return text
    if _clock < _bark_free_at or talking():
        return text
    var cam := get_viewport().get_camera_3d()
    if cam != null and cam.global_position.distance_to(from.global_position) > BARK_RANGE:
        return text
    var voice := _bark_voice(b.get("voices", []), from, who)
    var st = _stream(voice, norm(text))
    if st == null:
        return text
    _last_line[kind] = i
    var is_kane := voice.begins_with("kane")
    var seg := {"stream": st, "node": from, "head": _kane_head() if is_kane else 0.0, "kane": is_kane}
    var slot := _next_bark
    _next_bark = (_next_bark + 1) % BARK_POOL
    _play_on(_bark_p2d[slot], _bark_p3d[slot], seg)
    _bark_follow[slot] = from
    _bark_free_at = _clock + st.get_length() + BARK_GAP
    if is_kane:
        _kane_spoke(st.get_length())
    return text


## Their own voice if the bark's baked in it, else one of the bark's, always the
## same one for the same person.
func _bark_voice(voices: Array, from: Node3D, who: String) -> String:
    var list: Array = []
    for v in voices:
        if v == "kane":
            list.append(_kane_voice())
        else:
            list.append(v)
    var own := who
    if own == "kane" or own == "Kane":
        own = _kane_voice()
    elif _cast.get("speakers", {}).has(own):
        own = _cast["speakers"][own]
        if own == "kane":
            own = _kane_voice()
    elif from.has_meta("voice"):
        own = from.get_meta("voice")
    if list.has(own):
        return own
    if list.is_empty():
        return _cast.get("default_voice", "extra_m")
    return list[absi(hash(from.get_instance_id())) % list.size()]


# ---------------------------------------------------------------- Kane, out loud

## Act 1: Kane says something out loud with people about, and they look at Neil.
func _kane_spoke(length: float) -> void:
    if act() != 1 or main == null or main.switcher == null:
        return
    if main.switcher.mode != main.switcher.Mode.BUDDY:
        return
    var st = main.story
    var chance: float = 0.3 + 0.1 * (st.mission_index if st != null else 0)
    if _rng.randf() < chance:
        _who_pending = _clock + length + 0.5


func _people_react() -> void:
    if _who_pending < 0.0 or _clock < _who_pending:
        return
    _who_pending = -1.0
    var neil = main.neil if main != null else null
    if neil == null or not neil.present:
        return
    var best = null
    var best_d := 14.0
    for p in get_tree().get_nodes_in_group("pedestrians"):
        var d: float = p.global_position.distance_to(neil.global_position)
        if d < best_d and p.get("state") == 0:     # out walking, not running off
            best = p
            best_d = d
    if best != null:
        _bark_free_at = 0.0
        bark("ped_who", best)


## Act 1, walking about together: Kane talks. Out loud.
func _buddy_chatter(delta: float) -> void:
    if main == null or main.switcher == null or main.kane == null:
        return
    if main.switcher.mode != main.switcher.Mode.BUDDY or not main.kane.present or main.switcher.busy:
        return
    _buddy_timer -= delta
    # Not in the middle of a scene: only once nobody's said anything for a bit.
    if _buddy_timer > 0.0 or talking() or _clock - _last_spoke < 12.0:
        return
    _buddy_timer = _rng.randf_range(35.0, 70.0)
    bark("kane_buddy", main.kane, "kane")
