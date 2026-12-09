extends SceneTree
## Checks the game finds the voice clips the bake tool makes: scripts/voice.gd must
## split every line into the same segments, and name each clip the same, as
## tools/voices/lines.py. If they ever disagree, lines go quietly unvoiced.
##
##   python3 tools/voices/make_voices.py --dump-segments /tmp/segments.json
##   godot --headless --path . --script res://tools/test/voice_keys.gd -- /tmp/segments.json
##
## If any clips have been baked it also plays a few lines through the real thing and
## checks each one has a clip (bake with --engine test to try it with no GPU).
## Prints PASS or FAIL lines and exits non-zero on failure.

const Voice := preload("res://scripts/voice.gd")

var fails := 0


func _initialize() -> void:
    _run.call_deferred()


func _run() -> void:
    var path := ""
    for a in OS.get_cmdline_user_args():
        path = a
    if path == "" or not FileAccess.file_exists(path):
        print("FAIL: give the --dump-segments file: -- /path/to/segments.json")
        quit(1)
        return
    var data = JSON.parse_string(FileAccess.get_file_as_string(path))
    var v = Voice.new()
    root.add_child(v)
    v.setup(null)

    var checked := 0
    for entry in data["lines"]:
        var want: Array = entry["segments"]
        var got: Array = v.segments(entry["text"])
        if str(got) != str(want):
            fails += 1
            print("FAIL segments: %s\n   python: %s\n   godot:  %s" % [entry["text"].c_escape(), want, got])
        checked += 1
    print("%s %d lines split the same" % ["PASS" if fails == 0 else "FAIL", checked])

    var key_fails := 0
    for k in data["keys"]:
        if Voice.clip_key(k[0], k[1]) != k[2]:
            key_fails += 1
            print("FAIL key: %s | %s: python %s, godot %s" % [k[0], k[1], k[2], Voice.clip_key(k[0], k[1])])
    fails += key_fails
    print("%s %d clip names match" % ["PASS" if key_fails == 0 else "FAIL", data["keys"].size()])

    # With clips baked: a few lines through the real lookup (no main: thoughts are Neil's, Act 1).
    if DirAccess.dir_exists_absolute("res://assets/voices/neil"):
        for line in ["Kane: \"Come on, mate. Let's get a pint.\"", "Neil orders two pints.",
                "Sergeant: \"Course it was.\" He doesn't write anything down."]:
            var t: float = v.speak(line, 3.0)
            if t <= 0.0:
                fails += 1
                print("FAIL no clip for: %s" % line)
            else:
                print("PASS %.1fs voiced: %s" % [t, line])
    else:
        print("SKIP playback: nothing baked yet")

    print("PASS" if fails == 0 else "FAIL (%d)" % fails)
    quit(1 if fails > 0 else 0)
