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
