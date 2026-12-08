// The house kit's window and door pockets (tools/kit/make_kit.py, pk_*): one
// model per kind of window, made for a POCKET_W x POCKET_H hole, stretched to
// each hole by its instance scale. A plain stretch would fatten the frames, so
// this "9-slice" keeps everything near an edge (frames, sills, the fanlight)
// its real size and only moves it with that edge; things in the middle (the
// meeting rail, glazing bars) stay in the middle. Doors are never stretched.
//
// Instance custom data (scripts/kit_streamer.gd):
//   x  seed + 256 * brick      y  window random (0..1023)
//   z  lit level + 16 * door + 32 * hall light

const vec2 POCKET_SIZE = vec2(1.24, 1.54);   // tools/pompey/kit_place.py POCKET_W, POCKET_H

// Model-space vertex -> where it goes, in metres (x along, y up, z into the wall).
vec3 nine_slice_m(vec3 v, vec2 s) {
    vec2 hs = POCKET_SIZE * 0.5;
    float x = v.x < -hs.x + 0.3 ? -hs.x * s.x + (v.x + hs.x)
            : (v.x > hs.x - 0.3 ? hs.x * s.x + (v.x - hs.x) : v.x);
    float y = v.y < 0.3 ? v.y
            : (v.y > POCKET_SIZE.y - 0.45 ? POCKET_SIZE.y * s.y + (v.y - POCKET_SIZE.y) : hs.y * s.y + (v.y - hs.y));
    return vec3(x, y, v.z);
}

vec2 pocket_scale(mat4 m) {
    return vec2(length(m[0].xyz), length(m[1].xyz));
}
