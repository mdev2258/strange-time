"""Find every voiced line in the game and work out who says it.

Nothing in the missions is tagged by hand: a line's speaker is already written into
it (`Kane: "Come on, mate."`), so this reads the scripts the way the game does.

    say("...") / line("...") / Voice.say("...")   first argument, a string literal,
                                                  an array of them, or a const array
    data/voices/barks.json                        the world's one-liners

A line splits into segments: speech (`Name: "words"`) and narration (everything
else). Narration is a thought, voiced by whoever you're playing. scripts/voice.gd
does exactly the same split at runtime; tools/test/voice_keys.gd checks they agree.
Change one, change the other.
"""

import hashlib
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "scripts")
CAST_PATH = os.path.join(ROOT, "data", "voices", "cast.json")
BARKS_PATH = os.path.join(ROOT, "data", "voices", "barks.json")
OUT_DIR = os.path.join(ROOT, "assets", "voices")

THOUGHT = "~"                 # narration: whoever's active
SOMEONE = "someone"           # a bare quote with no name on it

# Keep these two in step with scripts/voice.gd.
SPEECH = re.compile(r"(?:^|(?<=\s))((?:%s|[A-Z][A-Za-z']*(?: [A-Za-z']+){0,2})): \"([^\"]*)\"")
BARE = re.compile(r"^\s*\"([^\"]*)\"\s*$")

CALL = re.compile(r"(?:(?<![\w.])|Voice\.)(say|line)\(")
CONST = r"const\s+%s\s*:?=\s*\["


def act_of(index):
    """The act a story mission index (0-based) is in: same thresholds as runner.gd."""
    if index < 6:
        return 1
    if index < 16:
        return 2
    if index < 20:
        return 3
    return 4


def acts_for_file(path):
    """Which acts a script's lines can play in (so Kane's are baked at the right disguise)."""
    name = os.path.basename(path)
    m = re.match(r"m(\d\d)_", name)
    if m:
        return [act_of(int(m.group(1)) - 1)]
    if name.startswith("job_"):
        return [2, 3, 4]                  # the odd jobs open up from Act 2
    return [1, 2, 3, 4]


def norm(text):
    return re.sub(r"\s+", " ", text).strip()


def segments(text):
    """[(speaker, spoken)]: speaker is a name, THOUGHT or SOMEONE."""
    m = BARE.match(text)
    if m:
        return [(SOMEONE, norm(m.group(1)))] if norm(m.group(1)) else []
    out = []
    pos = 0
    for m in SPEECH.finditer(text):
        before = norm(text[pos:m.start()])
        if before:
            out.append((THOUGHT, before))
        spoken = norm(m.group(2))
        if spoken:
            out.append((m.group(1), spoken))
        pos = m.end()
    after = norm(text[pos:])
    if after:
        out.append((THOUGHT, after))
    return out


def key(voice, spoken):
    return hashlib.md5((voice + "|" + spoken).encode("utf-8")).hexdigest()[:16]


def rel_path(voice, spoken):
    """Where the clip lives, under assets/voices/ (without the extension)."""
    return "%s/%s" % (voice, key(voice, spoken))


def bakeable(spoken):
    # Anything still holding a format code is filled in at runtime (names, money,
    # times): there's nothing fixed to bake, so it stays subtitles-only.
    return "%" not in spoken


# ---------------------------------------------------------------- reading GDScript

def _unescape(s):
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            out.append({"n": "\n", "t": "\t", '"': '"', "'": "'", "\\": "\\"}.get(n, n))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _string_at(src, i):
    """Parse a "..." literal starting at src[i]. Returns (text, index after it)."""
    assert src[i] == '"'
    j = i + 1
    while j < len(src):
        if src[j] == "\\":
            j += 2
            continue
        if src[j] == '"':
            return _unescape(src[i + 1:j]), j + 1
        j += 1
    raise ValueError("unterminated string")


def _strings_in_array(src, i):
    """Every string literal in the [...] starting at src[i]."""
    assert src[i] == "["
    depth = 0
    out = []
    j = i
    while j < len(src):
        c = src[j]
        if c == '"':
            s, j = _string_at(src, j)
            out.append(s)
            continue
        if c == "#":                      # a comment: skip to the end of the line
            j = src.find("\n", j)
            if j < 0:
                break
            continue
        if c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                return out
        j += 1
    return out


def _skip_ws(src, i):
    while i < len(src) and src[i] in " \t\r\n":
        i += 1
    return i


def texts_in_script(path):
    """Every literal first argument to say()/line() in one script."""
    with open(path, encoding="utf-8") as f:
        src = f.read()
    found = []
    for m in CALL.finditer(src):
        # Not the definitions themselves.
        line_start = src.rfind("\n", 0, m.start()) + 1
        if src[line_start:m.start()].strip().startswith("func"):
            continue
        i = _skip_ws(src, m.end())
        if i >= len(src):
            continue
        if src[i] == '"':
            found.append(_string_at(src, i)[0])
        elif src[i] == "[":
            found.extend(_strings_in_array(src, i))
        else:
            ident = re.match(r"[A-Z_][A-Z0-9_]*(?=\[)", src[i:])
            if ident:
                c = re.search(CONST % re.escape(ident.group(0)), src)
                if c:
                    found.extend(_strings_in_array(src, c.end() - 1))
    return found


def script_files():
    for dirpath, _dirs, files in os.walk(SCRIPTS):
        for f in sorted(files):
            if f.endswith(".gd"):
                yield os.path.join(dirpath, f)


# ---------------------------------------------------------------- the plan

def load_cast():
    with open(CAST_PATH, encoding="utf-8") as f:
        return json.load(f)


def load_barks():
    with open(BARKS_PATH, encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


def voices_for(speaker, acts, cast):
    """The voice ids a segment needs baking in."""
    if speaker == THOUGHT:
        return ["neil"] + ["kane%d" % a for a in acts]
    if speaker == SOMEONE:
        v = cast["someone_voice"]
    else:
        v = cast["speakers"].get(speaker, cast["default_voice"])
    if v == "kane":
        return ["kane%d" % a for a in acts]
    return [v]


def plan():
    """Everything to bake: {(voice, spoken): [where it's from, ...]}, plus warnings."""
    cast = load_cast()
    jobs = {}
    warnings = []

    def add(voice, spoken, where):
        if voice not in cast["voices"]:
            warnings.append("%s: no voice called %r in cast.json" % (where, voice))
            return
        jobs.setdefault((voice, spoken), []).append(where)

    for path in script_files():
        rel = os.path.relpath(path, ROOT)
        acts = acts_for_file(path)
        for text in texts_in_script(path):
            for speaker, spoken in segments(text):
                if not bakeable(spoken):
                    continue
                if speaker not in (THOUGHT, SOMEONE, "%s") and speaker not in cast["speakers"]:
                    warnings.append("%s: %r isn't in cast.json, so they get the default voice" % (rel, speaker))
                for v in voices_for(speaker, acts, cast):
                    add(v, spoken, rel)

    for kind, b in load_barks().items():
        for v in b["voices"]:
            vs = ["kane1", "kane2", "kane3", "kane4"] if v == "kane" else [v]
            for vv in vs:
                for l in b["lines"]:
                    add(vv, norm(l), "barks:" + kind)
    return jobs, warnings


def all_texts():
    """Every literal line in the scripts (for the parity test)."""
    out = []
    for path in script_files():
        out.extend(texts_in_script(path))
    return out
