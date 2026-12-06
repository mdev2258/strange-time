# -*- coding: utf-8 -*-
"""
strange-time: build the whole cast in MakeHuman in one go.

HOW TO RUN (MakeHuman 1.1, 1.2 or 1.3):
  1. Settings > User Plugins > Install Plugin File, pick this file, restart MakeHuman.
  2. Utilities > strange-time > Build cast.
     (Or, if you have them: Utilities > Scripting > Load + Execute, or paste
      exec(open(r"<path to this file>").read()) into Utilities > Shell.)
  3. Wait. It builds each character, dresses them, and saves them to
       <your MakeHuman documents>/models/strange-time/<name>.mhm
  4. Files > Load, open the strange-time folder: they're all there with thumbnails.

Run it as plain `python3 build_cast.py` instead and it just writes body-only .mhm
files next to itself (no hair or clothes: MakeHuman needs UUIDs for those, and only
your install knows them). Handy as a fallback.

Clothes and hair are picked by name from whatever MakeHuman has installed, first
match wins. If something isn't found it says so in the log (Utilities > Logs) and
carries on. Edit CAST below to tweak anyone.

Neil and Kane share BODY_NK on purpose. Same body, same face, same hair. Only the
clothes differ. Don't "fix" that.
"""
from __future__ import print_function

import os


# Everything lives inside _run(): MakeHuman's Execute button exec()s this script
# inside one of its own functions, where top-level defs can't see each other.
def _run(inside_makehuman):

    import io
    import os


    # Age slider: 0.5 = 25 years, 1.0 = 90 years. Below 25 it's 1..25 over 0..0.5.
    def age(years):
        if years <= 25:
            return max(0.0, (years - 1) / 48.0)
        return min(1.0, 0.5 + (years - 25) / 130.0)


    def body(gender, years, height=0.5, weight=0.5, muscle=0.5, proportions=0.5,
             caucasian=1.0, african=0.0, asian=0.0, **face):
        """gender: 1 = male, 0 = female. Everything else 0..1, 0.5 = average.
        face: modifier name -> -1..1 (underscores and dots get mapped, see FACE_ALIASES)."""
        total = caucasian + african + asian
        mods = {
            "macrodetails/Gender": gender,
            "macrodetails/Age": age(years),
            "macrodetails/Caucasian": caucasian / total,
            "macrodetails/African": african / total,
            "macrodetails/Asian": asian / total,
            "macrodetails-height/Height": height,
            "macrodetails-universal/Weight": weight,
            "macrodetails-universal/Muscle": muscle,
            "macrodetails-proportions/BodyProportions": proportions,
        }
        for k, v in face.items():
            mods[FACE_ALIASES[k]] = v
        return mods


    # Short names for the face/body sliders used below (full MakeHuman names on the right).
    FACE_ALIASES = {
        "head_fat": "head/head-fat-decr|incr",
        "head_square": "head/head-square",
        "head_round": "head/head-round",
        "head_oval": "head/head-oval",
        "head_age": "head/head-age-decr|incr",
        "jaw_width": "chin/chin-width-decr|incr",
        "chin_prominent": "chin/chin-prominent-decr|incr",
        "chin_height": "chin/chin-height-decr|incr",
        "nose_width": "nose/nose-scale-horiz-decr|incr",
        "nose_length": "nose/nose-scale-vert-decr|incr",
        "nose_hump": "nose/nose-hump-decr|incr",
        "nose_volume": "nose/nose-volume-decr|incr",
        "brow_height": "eyebrows/eyebrows-trans-down|up",
        "brow_angle": "eyebrows/eyebrows-angle-down|up",
        "mouth_width": "mouth/mouth-scale-horiz-decr|incr",
        "mouth_corners": "mouth/mouth-angles-down|up",
        "lips": "mouth/mouth-upperlip-volume-decr|incr",
        "double_chin": "neck/neck-double-decr|incr",
        "neck_thick": "neck/neck-scale-horiz-decr|incr",
        "belly": "stomach/stomach-pregnant-decr|incr",
        "vshape": "torso/torso-vshape-decr|incr",
    }

    # The one body Neil and Kane both live in. Early 30s, average height, a bit
    # underfed, tired face, mouth turned down. Unremarkable on purpose.
    BODY_NK = body(1.0, 32, height=0.55, weight=0.42, muscle=0.5,
                   head_oval=0.4, jaw_width=0.15, nose_hump=0.3, nose_length=0.15,
                   brow_height=-0.2, mouth_corners=-0.25, head_age=0.15)

    # Each character:
    #   body    modifiers (from body() above)
    #   skin    keywords for the skin file, first match wins
    #   eyes    eye colour material keyword
    #   hair, eyebrows, eyelashes   lists of name keywords, first match wins ("" = none)
    #   clothes list of slots; each slot is a list of keywords, first match per slot wins
    #   notes   what they're for in the game
    CAST = [
        {
            "name": "neil",
            "notes": "Playable. Timid, law-abiding. Beige jacket, grey trousers (personalities.gd).",
            "body": BODY_NK,
            "skin": ["young_caucasian_male", "middleage_caucasian_male", "caucasian_male"],
            "eyes": ["brown"],
            "hair": ["short02", "short01", "short"],
            "eyebrows": ["eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes01", "eyelashes"],
            "clothes": [["male_casualsuit02", "male_casualsuit01", "casualsuit"], ["shoes02", "shoes01", "shoes"]],
        },
        {
            "name": "kane",
            "notes": "Playable. Reckless. SAME BODY AS NEIL. Red jacket, dark trousers.",
            "body": BODY_NK,
            "skin": ["young_caucasian_male", "middleage_caucasian_male", "caucasian_male"],
            "eyes": ["brown"],
            "hair": ["short02", "short01", "short"],
            "eyebrows": ["eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes01", "eyelashes"],
            "clothes": [["male_casualsuit04", "male_casualsuit03", "male_casualsuit05", "casualsuit"], ["shoes06", "shoes05", "shoes"]],
        },
        {
            "name": "dodgy_dave",
            "notes": "Owes Kane 200 quid. Outside The Anchor. Big, soft, going bald.",
            "body": body(1.0, 46, height=0.45, weight=0.85, muscle=0.4,
                         head_fat=0.6, head_round=0.5, double_chin=0.6, belly=0.5,
                         nose_volume=0.4, nose_width=0.3, mouth_corners=-0.1),
            "skin": ["middleage_caucasian_male", "caucasian_male"],
            "eyes": ["blue", "brown"],
            "hair": ["short04", "short03", ""],
            "eyebrows": ["eyebrow008", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes02", "eyelashes"],
            "clothes": [["male_worksuit01", "male_casualsuit06", "casualsuit"], ["shoes01", "shoes"]],
        },
        {
            "name": "kev",
            "notes": "Neil's neighbour. Saw 'a nutter in a red jacket, built just like you'.",
            "body": body(1.0, 58, height=0.4, weight=0.3, muscle=0.35,
                         head_oval=0.5, nose_length=0.4, nose_hump=0.5,
                         brow_angle=0.3, mouth_width=-0.2, head_age=0.4),
            "skin": ["old_caucasian_male", "middleage_caucasian_male", "caucasian_male"],
            "eyes": ["lightblue", "blue", "brown"],
            "hair": ["short03", "short01", "short"],
            "eyebrows": ["eyebrow003", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes01", "eyelashes"],
            "clothes": [["male_casualsuit01", "casualsuit"], ["shoes03", "shoes"]],
        },
        {
            "name": "custody_sergeant",
            "notes": "Keeps calling you by the other name. Solid, seen-it-all.",
            "body": body(0.0, 52, height=0.55, weight=0.62, muscle=0.6,
                         jaw_width=0.3, head_square=0.4, mouth_corners=-0.3,
                         brow_height=-0.3),
            "skin": ["middleage_caucasian_female", "caucasian_female"],
            "eyes": ["grey", "blue"],
            "hair": ["bob01", "bob02", "ponytail01"],
            "eyebrows": ["eyebrow010", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes03", "eyelashes"],
            "clothes": [["female_elegantsuit01", "female_casualsuit01", "suit"], ["shoes02", "shoes"]],
        },
        {
            "name": "pc_male",
            "notes": "Bobby on foot. Faster than Neil, slower than Kane.",
            "body": body(1.0, 29, height=0.62, weight=0.5, muscle=0.62,
                         jaw_width=0.25, vshape=0.3, chin_prominent=0.2),
            "skin": ["young_caucasian_male", "caucasian_male"],
            "eyes": ["blue", "brown"],
            "hair": ["short04", "short02", "short"],
            "eyebrows": ["eyebrow002", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes01", "eyelashes"],
            "clothes": [["male_elegantsuit01", "male_worksuit01", "suit"], ["shoes01", "shoes"]],
        },
        {
            "name": "pc_female",
            "notes": "Bobby on foot.",
            "body": body(0.0, 34, height=0.55, weight=0.48, muscle=0.58,
                         african=0.6, caucasian=0.4, jaw_width=0.1),
            "skin": ["young_african_female", "middleage_african_female", "african_female"],
            "eyes": ["brown"],
            "hair": ["ponytail01", "bob02", "braid01"],
            "eyebrows": ["eyebrow006", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes04", "eyelashes"],
            "clothes": [["female_elegantsuit01", "female_casualsuit02", "suit"], ["shoes01", "shoes"]],
        },
        {
            "name": "shopkeeper_raj",
            "notes": "Corner shop. One day he'll recognise 'both' of you.",
            "body": body(1.0, 55, height=0.42, weight=0.62, muscle=0.45,
                         asian=0.85, caucasian=0.15, head_round=0.3, belly=0.25,
                         brow_angle=0.2, mouth_corners=0.2),
            "skin": ["middleage_asian_male", "asian_male", "middleage_caucasian_male"],
            "eyes": ["brown", "darkbrown"],
            "hair": ["short03", "short01", "short"],
            "eyebrows": ["eyebrow005", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes02", "eyelashes"],
            "clothes": [["male_casualsuit05", "male_casualsuit03", "casualsuit"], ["shoes04", "shoes"]],
        },
        {
            "name": "barmaid_shell",
            "notes": "Behind the bar at The Anchor. Forty, sharp, misses nothing.",
            "body": body(0.0, 41, height=0.48, weight=0.55, muscle=0.45,
                         head_oval=0.3, lips=0.3, mouth_corners=0.1, brow_angle=0.3),
            "skin": ["middleage_caucasian_female", "young_caucasian_female", "caucasian_female"],
            "eyes": ["green", "blue"],
            "hair": ["long01", "ponytail01", "bob01"],
            "eyebrows": ["eyebrow011", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes04", "eyelashes"],
            "clothes": [["female_casualsuit01", "female_casualsuit02", "casualsuit"], ["shoes03", "shoes"]],
        },
        {
            "name": "ped_lad",
            "notes": "Pedestrian. Teenage lad, hood-up energy.",
            "body": body(1.0, 18, height=0.55, weight=0.38, muscle=0.45,
                         african=0.3, caucasian=0.7, head_oval=0.3),
            "skin": ["young_caucasian_male", "caucasian_male"],
            "eyes": ["brown"],
            "hair": ["short04", "short02", "short"],
            "eyebrows": ["eyebrow002", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes01", "eyelashes"],
            "clothes": [["tshirt02", "male_casualsuit03", "casualsuit"], ["shoes06", "shoes05", "shoes"]],
        },
        {
            "name": "ped_student",
            "notes": "Pedestrian. Uni student, late for something.",
            "body": body(0.0, 20, height=0.5, weight=0.42, muscle=0.4,
                         asian=0.7, caucasian=0.3),
            "skin": ["young_asian_female", "asian_female", "young_caucasian_female"],
            "eyes": ["brown", "darkbrown"],
            "hair": ["bob02", "long01", "bob01"],
            "eyebrows": ["eyebrow009", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes03", "eyelashes"],
            "clothes": [["female_casualsuit02", "female_casualsuit01", "casualsuit"], ["shoes05", "shoes"]],
        },
        {
            "name": "ped_mum",
            "notes": "Pedestrian. Thirties, shopping bags, no time for you.",
            "body": body(0.0, 34, height=0.47, weight=0.6, muscle=0.42,
                         head_round=0.2, mouth_corners=-0.1),
            "skin": ["young_caucasian_female", "middleage_caucasian_female", "caucasian_female"],
            "eyes": ["blue", "brown"],
            "hair": ["ponytail01", "bob01", "long01"],
            "eyebrows": ["eyebrow007", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes02", "eyelashes"],
            "clothes": [["female_casualsuit01", "casualsuit"], ["shoes04", "shoes"]],
        },
        {
            "name": "ped_builder",
            "notes": "Pedestrian. Big lad in work gear.",
            "body": body(1.0, 38, height=0.6, weight=0.72, muscle=0.75,
                         neck_thick=0.4, jaw_width=0.4, head_square=0.4, belly=0.2),
            "skin": ["middleage_caucasian_male", "young_caucasian_male", "caucasian_male"],
            "eyes": ["blue", "brown"],
            "hair": ["short04", ""],
            "eyebrows": ["eyebrow004", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes01", "eyelashes"],
            "clothes": [["male_worksuit01", "male_casualsuit06", "casualsuit"], ["shoes01", "shoes"]],
        },
        {
            "name": "ped_old_man",
            "notes": "Pedestrian. Flat-cap pensioner, been here since the war (which one?).",
            "body": body(1.0, 78, height=0.38, weight=0.4, muscle=0.25,
                         head_age=0.6, nose_volume=0.5, nose_length=0.4, mouth_corners=-0.3),
            "skin": ["old_caucasian_male", "caucasian_male"],
            "eyes": ["grey", "lightblue", "blue"],
            "hair": ["short01", ""],
            "eyebrows": ["eyebrow012", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes02", "eyelashes"],
            "clothes": [["male_elegantsuit01", "male_casualsuit01", "suit"], ["fedora01", ""], ["shoes02", "shoes"]],
        },
        {
            "name": "ped_old_woman",
            "notes": "Pedestrian. Pensioner with a tartan trolley and opinions.",
            "body": body(0.0, 76, height=0.35, weight=0.58, muscle=0.25,
                         head_age=0.6, mouth_corners=-0.2, head_round=0.2),
            "skin": ["old_caucasian_female", "caucasian_female"],
            "eyes": ["blue", "grey"],
            "hair": ["bob01", "bob02", "short01"],
            "eyebrows": ["eyebrow010", "eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes02", "eyelashes"],
            "clothes": [["female_elegantsuit01", "female_casualsuit01", "suit"], ["shoes02", "shoes"]],
        },
        {
            "name": "ped_commuter",
            "notes": "Pedestrian. Suit, lanyard, dead eyes, 7:42 to Waterloo.",
            "body": body(1.0, 44, height=0.58, weight=0.55, muscle=0.45,
                         african=0.9, caucasian=0.1, head_oval=0.4, jaw_width=0.1),
            "skin": ["middleage_african_male", "young_african_male", "african_male"],
            "eyes": ["darkbrown", "brown"],
            "hair": ["short04", "short02", "short"],
            "eyebrows": ["eyebrow001", "eyebrow"],
            "eyelashes": ["eyelashes01", "eyelashes"],
            "clothes": [["male_elegantsuit01", "suit"], ["shoes02", "shoes"]],
        },
    ]


    def mhm_text(ch):
        """A body-only MHM. Hair/clothes go on afterwards, by UUID, inside MakeHuman."""
        lines = [
            "# strange-time: %s" % ch["notes"],
            "version v1.1.1",
            "name %s" % ch["name"],
            "tags strange-time",
            "camera 0.0 0.0 0.0 0.0 0.0 1.0",
        ]
        for k in sorted(ch["body"]):
            lines.append("modifier %s %.6f" % (k, ch["body"][k]))
        lines += [
            "eyes HighPolyEyes 2c12f43b-1303-432c-b7ce-d78346baf2e6",
            "clothesHideFaces True",
            "subdivide False",
        ]
        return "\n".join(lines) + "\n"


    # ---------------------------------------------------------------- inside MakeHuman

    def _files(roots, exts):
        out = []
        for root in roots:
            if not root or not os.path.isdir(root):
                continue
            for d, _, names in os.walk(root):
                for n in names:
                    if n.lower().endswith(exts):
                        out.append(os.path.join(d, n))
        return sorted(out)


    def _pick(files, keywords):
        """First keyword that matches a file's name (exact stem first, then contains)."""
        for kw in keywords:
            if kw == "":
                return ""
            kw = kw.lower()
            for f in files:
                if os.path.splitext(os.path.basename(f))[0].lower() == kw:
                    return f
            for f in files:
                if kw in os.path.basename(f).lower():
                    return f
        return None


    def _build_in_makehuman():
        import mh
        import material
        import log
        from core import G

        human = G.app.selectedHuman
        out_dir = os.path.join(mh.getPath("models"), "strange-time")
        if not os.path.isdir(out_dir):
            os.makedirs(out_dir)

        def lib(save_name):
            h = G.app.loadHandlers.get(save_name)
            return getattr(h, "__self__", None)

        def lib_files(tv):
            try:
                paths = tv.getSearchPaths()
            except Exception:
                paths = getattr(tv, "paths", [])
            return _files(paths, (".mhclo", ".mhpxy"))

        libs = {}
        for slot in ("hair", "eyebrows", "eyelashes", "clothes"):
            tv = lib(slot)
            libs[slot] = (tv, lib_files(tv) if tv else [])
            log.message("strange-time: %s library has %d files", slot, len(libs[slot][1]))

        skin_files = _files([mh.getSysDataPath("skins"), mh.getPath("data/skins")], (".mhmat",))
        eye_files = _files([mh.getSysDataPath("eyes/materials"), mh.getPath("data/eyes/materials")], (".mhmat",))

        missing = []
        for ch in CAST:
            path = os.path.join(out_dir, ch["name"] + ".mhm")
            with io.open(path, "w", encoding="utf-8") as f:
                f.write(mhm_text(ch))
            human.load(path, True)

            for slot in ("hair", "eyebrows", "eyelashes", "clothes"):
                tv, files = libs[slot]
                if not tv:
                    missing.append("%s: no %s library" % (ch["name"], slot))
                    continue
                try:
                    tv.resetSelection()
                except Exception:
                    pass
                wanted = ch[slot] if slot == "clothes" else [ch[slot]]
                for keywords in wanted:
                    f = _pick(files, keywords)
                    if f is None:
                        missing.append("%s: %s %s" % (ch["name"], slot, "/".join(keywords)))
                    elif f:
                        tv.selectProxy(f)

            skin = _pick(skin_files, ch["skin"])
            if skin:
                human.material = material.fromFile(skin)
            else:
                missing.append("%s: skin %s" % (ch["name"], "/".join(ch["skin"])))

            eye = _pick(eye_files, ch["eyes"])
            if eye and getattr(human, "eyesProxy", None):
                human.eyesProxy.object.material = material.fromFile(eye)

            human.save(path)
            log.message("strange-time: saved %s", path)

        msg = "Built %d characters in %s." % (len(CAST), out_dir)
        if missing:
            log.message("strange-time: couldn't find (skipped):\n  " + "\n  ".join(missing))
            msg += "\n\n%d bits couldn't be found and were skipped, e.g.:\n  %s" % (
                len(missing), "\n  ".join(missing[:8]))
            msg += "\n\nFull list: Utilities > Logs."
        log.message("strange-time: " + msg)
        try:
            import gui
            gui.Dialog().prompt("strange-time cast", msg, "OK")
        except Exception:
            print(msg)


    def _write_body_only():
        here = os.path.dirname(os.path.abspath(__file__))
        out = os.path.join(here, "models")
        if not os.path.isdir(out):
            os.makedirs(out)
        for ch in CAST:
            with io.open(os.path.join(out, ch["name"] + ".mhm"), "w", encoding="utf-8") as f:
                f.write(mhm_text(ch))
        print("Wrote %d body-only .mhm files to %s" % (len(CAST), out))

    if inside_makehuman:
        _build_in_makehuman()
    else:
        _write_body_only()


# Three ways in:
#   plain python3            -> body-only .mhm files next to this file
#   installed as a plugin    -> adds Utilities > strange-time with a "Build cast" button
#   Scripting tab / Shell    -> builds straight away
_this = os.path.basename(globals().get("__file__", "") or "")
_as_plugin = __name__ != "__main__" and _this.startswith("build_cast")

if _as_plugin:
    def load(app):
        import gui3d
        import gui

        class CastTaskView(gui3d.TaskView):
            def __init__(self, category):
                gui3d.TaskView.__init__(self, category, "strange-time")
                box = self.addLeftWidget(gui.GroupBox("strange-time cast"))
                self.button = box.addWidget(gui.Button("Build cast"))

                @self.button.mhEvent
                def onClicked(event):
                    _run(True)

        category = app.getCategory("Utilities")
        category.addTask(CastTaskView(category))

    def unload(app):
        pass
else:
    try:
        from core import G as _G  # only importable inside MakeHuman
        _inside = _G.app is not None
    except Exception:
        _inside = False

    if _inside or __name__ == "__main__":
        _run(_inside)
