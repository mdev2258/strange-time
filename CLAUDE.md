# strange-time: notes for Claude

Max is doing four A-levels and wants to do as little of this as possible. **You do the work.**
Run things yourself, look at the results yourself, fix your own errors. Only stop for Max when
something genuinely needs him (list below). Keep messages short; he reads them on his phone.

## Read first

- `ROADMAP.md`: the plan and where we are. Work through it milestone by milestone and tick
  things off as they're done. Godot (the root folder) is **frozen at v1.0**: game-breaking
  fixes only.
- `unreal/README.md`: the Unreal 5.8 project, the scripts, the bench.
- `unreal/Data/README.md`: the map data format. `DESIGN.md` and `STORY.md`: the game itself.

## Only stop for Max when

- **His eyes are the test:** M2's gate is "can Todd/Soren tell it from Street View". Send him
  a side-by-side and ask; don't judge the gate yourself.
- **It costs money:** buying anything (Fab assets, storage, plugins). Free Fab and Megascans
  assets are fine to use.
- **It needs his login or a click only he can do:** adding a Fab asset to his library,
  Diversion sign-in. Batch these: one message with every link, not one at a time.
- **It changes the plan:** dropping or reordering a milestone, changing the engine or the
  perf target, anything in ROADMAP.md's "Decisions" table.

Everything else (which material, how to fix a compile error, what to bench next) is your call.
Tell him what you decided afterwards, in a line.

## How to work on this PC

- The PC: Windows, RTX 2060 (6 GB), Ryzen 5 3600. Repo at `X:\strange-time`, Unreal at
  `X:\Special Projects\UE_5.8` (the scripts find it through the Epic launcher).
- **Close the Unreal Editor before building.** A build fails while Live Coding is running.
  If `build.ps1` says so, find and close `UnrealEditor.exe`, but check Max isn't in it first.
- **The loop for every change:** `unreal\Scripts\build.ps1`, then `bench.ps1` (or a level
  script), then read `report.json` and **look at `shot.png`** (open it with the Read tool).
  Never say something looks right without having looked at the screenshot.
- **Perf:** the target is 1080p 60 fps on the 2060. The M1 baseline (empty greybox street)
  is in `unreal/Perf/m1-bench.json`: 8.8 ms GPU of a 16.7 ms budget. Bench after anything
  that might cost frames, save notable runs in `unreal/Perf/` (`<milestone>-<what>.json`),
  and say what changed against the baseline. The budget rules are in ROADMAP.md under M2.
- **Logic in C++ and Unreal Python, never in Blueprints:** they're binary, so you can't read
  them back. Editor scripts go in `unreal/Python`, run headless through `UnrealEditor-Cmd.exe`
  with `-ExecutePythonScript` (see `Scripts/make_level.ps1`).
- **Axes:** Unreal X east, Y south, Z up, centimetres. The game data is metres, x east, z south.

## Assets and licences

- `unreal/Content/` and every `.uasset` / `.umap` stay **out of git**: Fab, Megascans and
  MetaHuman files can't be redistributed, and the GitHub repo is public. They're versioned in
  **Diversion** (`strange-time-content`). Commit content there after each working step.
- Unbranded cars only. No real company logos.

## Git and pull requests

- The default branch is `claude/great-ride-bj32vm`. Work on a branch, open a PR per piece
  of work, and keep PRs small: one milestone step each.
- **Before every push, check the branch's PR is still open.** If it has merged, start a new
  branch from the latest default branch and open a new PR. (Pushing to a merged PR's branch
  once left a day's work off main without anyone noticing.)
- **The orchestrator merges** (Max's call, 16 Dec). Worker agents never merge. The orchestrator
  merges a PR once it has looked at the shots and numbers itself and the PR built and benched
  clean, in dependency order, sending conflicts back to the PR's agent. It tells Max in a line
  what went in.
- **Max still merges** anything his eyes are the test for (likeness to Street View, the M2-style
  gates) and anything that changes the plan or the Decisions table: send him the link and why.
- If you change `tools/pompey`, the rebuilt map must come out byte-identical to the committed
  one unless the change is meant to alter it: diff `data/pompey.json` and the tiles.

## Talking to Max

British, short, direct. Humour's welcome but stay on point. Be honest even when it's not what
he wants to hear, and push back on bad ideas. Use his name now and then.
