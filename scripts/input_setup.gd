extends RefCounted
## Builds the input map in code so project.godot stays readable.
## Keyboard + mouse first, basic controller support on top.


static func setup() -> void:
    _keys("move_forward", [KEY_W, KEY_UP])
    _keys("move_back", [KEY_S, KEY_DOWN])
    _keys("move_left", [KEY_A, KEY_LEFT])
    _keys("move_right", [KEY_D, KEY_RIGHT])
    _keys("jump", [KEY_SPACE])            # also handbrake in a car
    _keys("sprint", [KEY_SHIFT])
    _keys("interact", [KEY_E, KEY_F])     # get in / out of cars
    _keys("switch_character", [KEY_TAB])
    _keys("toggle_mouse", [KEY_ESCAPE])
    _keys("toggle_graphics", [KEY_F3])
    _keys("toggle_music", [KEY_F4])
    _keys("radio_next", [KEY_R])          # car radio: next track / off
    _keys("camera_view", [KEY_V])         # on a train: orbit / out of the window
    _keys("toggle_map", [KEY_M])
    _keys("show_help", [KEY_F1])
    _keys("skip_mission", [KEY_F8])
    _keys("restart_story", [KEY_F7])
    _keys("debug_hour", [KEY_F9])         # clock on an hour
    _keys("debug_weather", [KEY_F10])     # next weather
    _keys("look_left", [])
    _keys("look_right", [])
    _keys("look_up", [])
    _keys("look_down", [])
    _mouse("punch", MOUSE_BUTTON_LEFT)

    # Controller
    _joy_axis("move_left", JOY_AXIS_LEFT_X, -1.0)
    _joy_axis("move_right", JOY_AXIS_LEFT_X, 1.0)
    _joy_axis("move_forward", JOY_AXIS_LEFT_Y, -1.0)
    _joy_axis("move_back", JOY_AXIS_LEFT_Y, 1.0)
    _joy_axis("look_left", JOY_AXIS_RIGHT_X, -1.0)
    _joy_axis("look_right", JOY_AXIS_RIGHT_X, 1.0)
    _joy_axis("look_up", JOY_AXIS_RIGHT_Y, -1.0)
    _joy_axis("look_down", JOY_AXIS_RIGHT_Y, 1.0)
    _joy_button("jump", JOY_BUTTON_A)
    _joy_button("punch", JOY_BUTTON_X)
    _joy_button("interact", JOY_BUTTON_Y)
    _joy_button("sprint", JOY_BUTTON_LEFT_STICK)
    _joy_button("switch_character", JOY_BUTTON_DPAD_DOWN)
    _joy_button("toggle_map", JOY_BUTTON_BACK)
    _joy_button("radio_next", JOY_BUTTON_DPAD_RIGHT)
    _joy_button("camera_view", JOY_BUTTON_RIGHT_STICK)


static func _ensure(action: String) -> void:
    if not InputMap.has_action(action):
        InputMap.add_action(action, 0.25)


static func _keys(action: String, keys: Array) -> void:
    _ensure(action)
    for k in keys:
        var ev := InputEventKey.new()
        ev.physical_keycode = k
        InputMap.action_add_event(action, ev)


static func _mouse(action: String, button: MouseButton) -> void:
    _ensure(action)
    var ev := InputEventMouseButton.new()
    ev.button_index = button
    InputMap.action_add_event(action, ev)


static func _joy_axis(action: String, axis: JoyAxis, value: float) -> void:
    _ensure(action)
    var ev := InputEventJoypadMotion.new()
    ev.axis = axis
    ev.axis_value = value
    InputMap.action_add_event(action, ev)


static func _joy_button(action: String, button: JoyButton) -> void:
    _ensure(action)
    var ev := InputEventJoypadButton.new()
    ev.button_index = button
    InputMap.action_add_event(action, ev)
