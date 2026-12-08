extends SceneTree
## Cheats through the whole story (the runner's auto_play: every objective comes
## true by itself, twice a second) to catch missions that error or get stuck.
##
##   godot --headless --path . --script res://tools/test/playthrough.gd [-- from=N]
##
## Wipes the save first. Prints each mission as it starts and how long it took; exits
## non-zero if one doesn't finish in MAX_SECONDS of game time.

const MAX_SECONDS := 600.0

var main: Node


func _initialize() -> void:
    # A fresh story: the last run's save (ending and all) would be loaded at start.
    var save: String = load("res://scripts/story.gd").SAVE_PATH
    if FileAccess.file_exists(save):
        DirAccess.remove_absolute(ProjectSettings.globalize_path(save))
    main = (load("res://scenes/main.tscn") as PackedScene).instantiate()
    root.add_child(main)
    current_scene = main          # the tyre smoke hangs off the current scene
    _run.call_deferred()


func _run() -> void:
    for i in range(10):
        await process_frame
    var r = main.missions
    var from := 0
    for a in OS.get_cmdline_user_args():
        if a.begins_with("from="):
            from = int(a.substr(5))
    main.story.wipe()
    main.story.mission_index = from
    r._after_mission()
    r.auto_play = true
    Engine.time_scale = 4.0
    var total: int = r.MISSIONS.size()
    var last := ""
    var started: float = r.game_time
    var fails := 0
    var was := ""
    while main.story.mission_index < total:
        await process_frame
        var now: String = r.current.title if r.current != null else ""
        var st := "mode %d kane %s idx %d cur %s" % [main.switcher.mode, main.kane.present, main.story.mission_index, now]
        if st != was and OS.get_environment("PLAY_DEBUG") != "":
            print("  ", st)
            was = st
        if now != last and now != "":
            print("mission %d: %s" % [main.story.mission_index + 1, now])
            started = r.game_time
        last = now if now != "" else last
        if r.game_time - started > MAX_SECONDS:
            print("STUCK in %s: %s" % [last, r.current.obj_text if r.current != null else "(between missions)"])
            var a = main.switcher.get_active()
            print("  playing %s at %s, mode %d; Neil present %s at %s; Kane present %s at %s; next: %s at %s" % [
                a.display_name, a.global_position, main.switcher.mode, main.neil.present, main.neil.global_position,
                main.kane.present, main.kane.global_position,
                r._pending.title if r._pending != null else "-", r._pending.start_pos() if r._pending != null else "-"])
            fails += 1
            break
    print("DONE: reached mission %d of %d, %d stuck" % [main.story.mission_index, total, fails])
    quit(1 if fails > 0 else 0)
