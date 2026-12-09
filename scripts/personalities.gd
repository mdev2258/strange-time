extends RefCounted
## The two of them. Edit names, stats and clothes here.
## Note what's NOT here: height, build, face. They share those. On purpose.

const NEIL := {
    "display_name": "Neil",
    "walk_speed": 1.5,          # a real walk. Shift is his jog: he doesn't sprint.
    "sprint_speed": 5.0,
    "jump_velocity": 3.8,
    "can_climb": false,         # the railway fence: not a chance
    "punch_damage": 6.0,
    "punch_cooldown": 0.8,
    "drive_power": 0.6,
    "top_speed": 13.4,          # 30 mph. Neil does not speed.
    "jacket_color": Color(0.36, 0.4, 0.46),   # slate tee: beige read as bare skin
    "trouser_color": Color(0.32, 0.32, 0.36),
    "person": "neil",           # same body, face and hair as kane: only the clothes differ
}

const KANE := {
    "display_name": "Kane",
    "walk_speed": 1.7,          # quicker swagger than Neil's
    "sprint_speed": 8.0,
    "jump_velocity": 5.0,
    "can_climb": true,          # over the railway fence like it isn't there
    "punch_damage": 30.0,
    "punch_cooldown": 0.45,
    "drive_power": 1.0,
    "top_speed": 34.0,          # ~76 mph. Kane does.
    "jacket_color": Color(0.62, 0.12, 0.1),
    "trouser_color": Color(0.1, 0.1, 0.12),
    "person": "kane",
}
