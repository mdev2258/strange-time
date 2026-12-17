# Sun/weather sweep (Walmer Road, Renny Road walker + 1 officer, 1080p, sun step 0.5, GPU ms)

| hour | clear | overcast |
|---|---|---|
| 08:00 | 12.47 | **12.85** |
| 10:00 | 12.59 | 12.44 (one 65 ms hitch frame) |
| 12:00 | 12.55 | 11.54 |
| 14:00 | 12.67 | 12.82 |
| 15:30 (dusk) | 12.38 | 12.37 |
| 16:00 | 12.53 | 10.85 |

Spread is about 0.4 ms for clear and up to 2 ms for overcast (the sky changes how much is lit), so the bench pins the worst
measured: 08:00, overcast. `-Live` lets the cycle run.

Live cycle before/after the sun step (same run, ~13:00 game time): `m3-sun-before.json` (st.SunStep 0: 14.04 ms GPU, 15.1 frame),
`m3-sun-after.json` (0.5 degrees: 12.73 GPU, 13.8 frame), `m3-sun-pinned.json` (st.Hour 13: 12.78 GPU).

## Pop test: 0.5 or 0.25 degrees (Walmer Road, clear, 1080p, 16 Dec)

The sun moves 0.229 degrees per real second at the default day length (one game minute a second), at any hour, so a
**0.5 degree step lands every 2.18 s and a 0.25 step every 1.09 s**.

At 08:00 in December the sun is still 0.5 degrees *below* the horizon (it rises about 08:00 GMT at Portsmouth), and by 09:00
(6 degrees up) the whole street is in a terrace's shadow, so there's no edge to see. Where there is one is noon (15.8 degrees):
a terrace's shadow edge on the facade opposite (about 12 m away) moves D x sec^2(E) x dE = **about 11 cm per 0.5 degree step, 5.5 cm per 0.25**.

Frames either side of a step (`st.SunStep 0`, `st.Hour` 0.5 / 0.25 degrees apart, same view; `Bench/WalmerRoad-20261216-2252*`, `-2254*`, `-2255*`):
0.5 degree: mean difference 1.00/255, 0.81% of pixels off by more than 20 levels (0.26% by more than 50);
0.25 degree: mean 0.96/255, 0.31% (0.08%). A small hop on one facade edge and the contact shadows, nothing across the whole picture, but a
visible tick every two seconds, so the default is now **0.25**. `Perf/m3-sun-pop-diff.png` is the 0.5 difference x6.

Live cycle, same run conditions (`m3-sun-step-*.json`): step 0.5 **10.41 ms GPU**, step 0.25 **10.55 ms** (+0.14), step 0 (every frame) 11.68.
