"""What the Godot car (scripts/car.gd) does in a straight line, for tuning the Unreal one against.

    python tools/cars/cargd_ref.py

car.gd's longitudinal model, stepped at 60 Hz on flat ground: the engine (grip-limited launch,
then constant power past power_knee), its limiter, drag, rolling resistance, and brakes capped
by each tyre's grip. Prints 0-60 mph, top speed (free, Kane, Neil) and the stop from 30 mph.
ponytail: straight line only; no load transfer, so braking is slightly front-grip-limited
where the real car.gd (with pitch) would get a touch more from the fronts.
"""
G, M, DT = 9.8, 1100.0, 1 / 60
GRIP, LAUNCH, KNEE, BRAKE_G, BRAKE_FRONT = 1.15, 5.2, 12.0, 1.0, 0.62
DRAG, DOWNFORCE, MODEL_TOP = 0.42, 1.5, 45.0
MPH = 0.44704


def tyre_cap(v, share):
    """Most force one tyre on an axle with this share of the weight can give (N)."""
    load = M * G * share / 2 + min(DOWNFORCE * v * v, M * G * 0.6) / 4
    return GRIP * min(load, M * G * share / 2 * 2.5)


def accelerate(top, power=1.0, until=None, seconds=60.0):
    v = t = 0.0
    while t < seconds:
        if until is not None and v >= until:
            return t
        f = M * LAUNCH * power * min(1.0, KNEE / max(v, 0.1))
        f *= min(max((min(top, MODEL_TOP) - v) / 2.5, 0.0), 1.0)
        f = min(f, 2 * tyre_cap(v, 0.5))                       # rear-wheel drive
        f -= DRAG * v * v + 0.012 * M * G
        v += f / M * DT
        t += DT
    return v


def stop_from(v0):
    v, d = v0, 0.0
    while v > 0.0:
        f = 0.0
        for share, part in ((0.5, BRAKE_FRONT), (0.5, 1 - BRAKE_FRONT)):
            f += 2 * min(BRAKE_G * M * G * part * 0.5, tyre_cap(v, share))
        f += DRAG * v * v + 0.012 * M * G
        d += v * DT
        v -= f / M * DT
    return d


if __name__ == "__main__":
    t60 = accelerate(99, until=60 * MPH)
    print(f"0-60 mph: {t60:.1f} s")
    for who, top, power in (("free", 99, 1.0), ("Kane", 34.0, 1.0), ("Neil", 13.4, 0.6)):
        v = accelerate(top, power)
        print(f"top speed ({who}): {v:.1f} m/s = {v / MPH:.0f} mph")
    print(f"stop from 30 mph: {stop_from(30 * MPH):.1f} m")
    assert 5.0 < t60 < 12.0 and 9.0 < stop_from(30 * MPH) < 12.0
