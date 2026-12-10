"""Pull the per-pass GPU times out of a game log: the ProfileGPU dump the bench asks for
at the end of its run (BenchSubsystem.cpp). Prints every pass over a threshold, indented.

    python Scripts/gpu_profile.py Saved/Logs/StrangeTime.log [--min-ms 0.25]
"""
import re
import sys


def passes(lines, min_ms):
    start = max((i for i, l in enumerate(lines) if "GPU Profile for Frame" in l), default=None)
    if start is None:
        return
    for line in lines[start:]:
        if "LogRHI" not in line:
            break
        cells = line.split("┃")          # the table's heavy vertical bar
        if len(cells) < 4:
            continue
        m = re.search(r"([\d.]+) ms", cells[2])   # inclusive time
        if not m:
            continue
        name = cells[3].rstrip()
        depth = (len(name) - len(name.lstrip())) // 3
        ms = float(m.group(1))
        if ms >= min_ms and depth <= 9:
            yield ms, depth, name.strip()


def main():
    path = sys.argv[1]
    min_ms = float(sys.argv[sys.argv.index("--min-ms") + 1]) if "--min-ms" in sys.argv else 0.25
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    rows = list(passes(lines, min_ms))
    if not rows:
        print("no GPU profile in the log")
    for ms, depth, name in rows:
        print(f"{ms:7.2f}  {'  ' * max(depth - 1, 0)}{name[:90]}")


if __name__ == "__main__":
    main()
