extends Node
## The car radio: your own music. Drop .mp3 or .ogg files in the music/ folder
## (next to project.godot, or next to the game's .exe once it's exported) and
## they play whenever you're in a car, GTA user-tracks style.
##
## music/ is git-ignored on purpose: what you put there stays on your machine. Only
## commit music you own outright (see music/README.md).
##
## R (or D-pad right) changes track: 1, 2, ... then off, then back round. The radio
## keeps its place while you're out of the car.

const EXTS := ["mp3", "ogg"]
## Play your tracks on foot too, not just in a car.
const ON_FOOT := false

var main = null
var tracks: Array[String] = []     # absolute paths
var index := 0                     # tracks.size() means off
var _player: AudioStreamPlayer
var _level := 0.0                  # 0..1, faded in and out
var _was_on := false


func setup(the_main) -> void:
    main = the_main
    _player = AudioStreamPlayer.new()
    _player.bus = "Music"
    _player.volume_db = -80.0
    _player.finished.connect(_next.bind(false))
    add_child(_player)
    tracks = _find_tracks()
    tracks.shuffle()
    if not tracks.is_empty():
        print("Radio: %d track(s)" % tracks.size())


## Is the radio what you're hearing right now? (The score backs off when it is.)
func playing() -> bool:
    return _level > 0.05


func _find_tracks() -> Array[String]:
    var found: Array[String] = []
    var dirs := [ProjectSettings.globalize_path("res://music"),
            OS.get_executable_path().get_base_dir().path_join("music"),
            ProjectSettings.globalize_path("user://music")]
    for dir in dirs:
        var da := DirAccess.open(dir)
        if da == null:
            continue
        for f in da.get_files():
            var path: String = dir.path_join(f)
            if f.get_extension().to_lower() in EXTS and not path in found:
                found.append(path)
    found.sort()
    return found


func _load(path: String) -> AudioStream:
    var bytes := FileAccess.get_file_as_bytes(path)
    if bytes.is_empty():
        return null
    if path.get_extension().to_lower() == "mp3":
        var mp3 := AudioStreamMP3.new()
        mp3.data = bytes
        return mp3
    return AudioStreamOggVorbis.load_from_buffer(bytes)


func _title(path: String) -> String:
    return path.get_file().get_basename().replace("_", " ")


func _start(at := 0.0) -> void:
    if index >= tracks.size():
        _player.stop()
        return
    var s := _load(tracks[index])
    if s == null:
        push_warning("Radio: can't read %s" % tracks[index])
        tracks.remove_at(index)
        if index < tracks.size():
            _start()
        return
    _player.stream = s
    _player.play(at)
    _player.stream_paused = false


## Next track. `by_hand` cycles through "off" too; a track ending just moves on.
func _next(by_hand: bool) -> void:
    if tracks.is_empty():
        return
    var slots := tracks.size() + (1 if by_hand else 0)
    index = (index + 1) % slots
    if not by_hand and index >= tracks.size():
        index = 0
    _start()
    if by_hand and main.hud != null:
        main.hud.show_message("Radio: %s" % ("off" if index >= tracks.size() else _title(tracks[index])), 2.5)


func _unhandled_input(event: InputEvent) -> void:
    if event.is_action_pressed("radio_next") and _listening():
        if tracks.is_empty():
            main.hud.show_message("Radio: nothing in the music folder", 2.5)
        else:
            _next(true)


func _listening() -> bool:
    var active = main.switcher.get_active() if main.switcher != null else null
    return active != null and (ON_FOOT or active.vehicle != null)


func _process(delta: float) -> void:
    if main == null or tracks.is_empty():
        return
    var on: bool = _listening() and index < tracks.size() and main.audio.music_on
    if on and not _was_on:
        main.hud.show_message("Radio: %s" % _title(tracks[index]), 2.5)
        if _player.stream == null:
            _start()
        _player.stream_paused = false
    _was_on = on
    _level = move_toward(_level, 1.0 if on else 0.0, delta * (2.0 if on else 3.0))
    _player.volume_db = linear_to_db(_level) + 3.0 if _level > 0.001 else -80.0
    # Out of the car the track stops where it was, and carries on when you get back in.
    if _level <= 0.001 and _player.playing and not _player.stream_paused:
        _player.stream_paused = true
