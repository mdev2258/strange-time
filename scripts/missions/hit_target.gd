extends Node3D
## An invisible thing you can punch (the locked bedroom door). Lives in the
## "damageable" group like everyone else, and passes the damage to on_hit.

var on_hit: Callable


func _ready() -> void:
    add_to_group("damageable")


func take_hit(damage: float, _from_dir: Vector3) -> void:
    if on_hit.is_valid():
        on_hit.call(damage)
