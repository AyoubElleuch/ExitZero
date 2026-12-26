# ExitZero — Demo, Recording & Launch Plan

Linked from [`PLAN.md`](./PLAN.md). Implements tasks `P5-T4`, `P6-T1`…`P6-T5` in [`TASKS.md`](./TASKS.md).

---

## 1. Demo Thesis & Non-Fake Storytelling Contract

**The story in one line:**
> A viral AI launch video showed a gorgeous "1 orchestrator + 10 Flash subagents" mission-control HUD — a scripted concept animation. In 7 days I rebuilt it as **ExitZero**, where every wire, hexagon, log line, and dollar is wired to real parallel model calls and verified by `pytest` — and you can click through real recorded runs yourself in your browser, no backend attached.

**Tone: confident, builder-to-builder, generous to the original creator (zero drama-bait).**
- The original animation is a beautifully art-directed concept visual. Say *"scripted concept animation"* and *"concept HUD"* (accurate and respectful) — credit `@0xAIGOAT` for the video post and Moonshot AI for the design/model inspiration, and state clearly we are **not affiliated** with either.
- Do not accuse anyone of scamming. The hook is the engineering gap between a motion-graphics concept and deterministic software truth: *"Concept visuals look like this. Making them true means a hexagon can't turn green until pytest exits 0."* Constructive posts get more organic shares from engineering communities and brand accounts.
- Rebrand cleanly: our product is **ExitZero** (`EZ | ExitZero`), original logo, original task suite (`core-72`), original code. We adapt HUD layout DNA and motifs, not Kimi trademarks.

**The honesty contract (never break on camera or in captions):**
1. Never show `LIVE` badge over a replay. Live local runs show emerald `LIVE`; recorded runs show amber `REPLAY` (or `STATIC REPLAY` on public site) with recorded UTC timestamp and speed factor.
2. Never speed up footage silently. Either run real-time at `1×` (`{{RECORDING_NOTE}}` states `1.0x`) or use `FIT 45s` on replay where the HUD itself displays the real multiplier (`FIT 45s · rate 1.38x`).
3. Never hide red hexagons or failures. Retry rescues and remaining red failures are the proof that dots mean something.
4. Every metric quoted in posts comes from `scripts/launch_facts.py` reading the **deployed public replay's `manifest.json` / `overview.json` / `bench.json`** — README facts block and posts are auto-filled and checked by script (`TASKS.md` `P6-T4`).
5. Never claim Kimi K3.2 Flash executed if hero ran another model. Templates always use `{{MODEL_LABEL}}` / `{{MODEL_ID}}` for the executing model and mention K3.2 Flash separately (and truthfully) only as design inspiration unless it actually ran.

---

## 2. Pre-Baked (Pre-Curated, Never Scripted) Demo Scenario

We do not script failures or inject fake sleeps. Instead we **curate from real runs** on a task pack engineered to surface genuine model edge-case mistakes, and we measure baselines honestly.

### 2.1 What produces natural, legible drama on `core-72`

18 real coding specs × 4 pre-written tests = 72 pytest checks. Several specs have classic boundary traps where Flash-class models genuinely fail attempt 1 at `effort="low"` without any artificial sabotage:

| High-drama candidate tasks | Tag pill on HUD | Why models stumble on R1 (real logic traps) | Visual story when retry succeeds |
| --- | --- | --- | --- |
| `semver` | `SEMVER` | Caret ranges on `0.x` (`^0.2.3` locks minor, `^0.0.3` locks patch), strict leading-zero rejection | Hexes 2 red → R2 repair diff highlights version-range logic → all 4 emerald |
| `json_patch` | `JSON-PATCH` | JSON Pointer unescape order, sequential array index shifts across ops, `add` vs `replace` missing key | Inspector diff clearly shows index adjustment + pointer helper fix |
| `cron_next` | `CRON` | Day-of-month / day-of-week OR rule, wrap-around month/hour stepping, strictly-after `dt` | Long R1 reasoning → red R1 → concise R2 diff passes boundary tests |
| `lru_ttl` | `LRU-TTL` | Expired entries must not count toward capacity during eviction; `get` recency updates | Great Inspector "Code & Diff" proof — real eviction logic change |
| `expr_eval` | `CALC` | `**` right-associativity, unary minus precedence, Python floor `//` on negatives without `eval` | Shows model rewriting parser precedence logic on R2 |

### 2.2 Hero run selection (objective script, fixed before looking)

`python scripts/pick_hero.py` (`P6-T1`) scores completed local runs with fixed weights:
- Must have `status == "completed"`, `lane_count == 10`, clean-room review run, `checks_passed >= 68` (72 strongly preferred), `retry_success_tasks >= 1` (at least one task failed then passed), `retries_used >= 2`, `wall_time_ms` in `25s..75s`.
- Score: `(checks_passed / 72)*40 + min(retry_success_tasks, 4)*8 + first_pass_tasks*0.5 - abs(wall_time_ms - 45000)/1000`.
- **Ideal hero profile:** `72/72` checks verified after clean-room review, **2–5 tasks rescued on retry**, ~6–11 tasks passing first try, wall time **38–52s** (so `1.0x` real-time recording fits a 40–60s clip with minimal or zero compression!), cost on Flash-class model around `$0.02–$0.12`.
- **Disclosure note:** hero is a curated recorded run chosen from N real runs (not a claim that every run gets 72/72 or that retries always rescue). Posts say "selected recorded run from our runs on core-72" and link the replay itself so anyone can watch the whole thing and inspect all 18 tasks including any failed ones.

### 2.3 Baselines — measured, never "est. 40 hours by hand"

1. **Measured 1-lane sequential baseline (`P6-T1` `race_suite.py --baseline-runs 1`):** run exact same `pack_hash`, model, `effort`, `max_output_tokens` through `RunEngine` with `lane_count=1` (`--lanes 1` in CLI).
   - It is a real recorded run (`run_id`, timestamps, `wall_time_ms`, events.jsonl).
   - Exported alongside hero in `replays/` so `selectBaselineComparison` finds it automatically and HUD Bar A reads **`Sequential measured (1 lane)`** with real speedup `baseline.wall_time_ms / parallel.wall_time_ms`, and clicking Bar A lets anyone watch the 1-lane run replay!
   - Gallery row for `lane_count === 1` displays a `BASELINE · 1 LANE` badge (`P4-T6`) so nobody mistakes it for a broken slow run.
2. **Expected realistic speedup:** LLM calls are I/O-bound, so 10 lanes overlap inference and test time, but staggered retries create a tail on slow tasks → measured speedups typically land around **2.5x–6x**, not a magical 10x. That is a *better* post ("measured 4.3x wall-clock speedup — parallel inference is real, and the tail is retries") because engineers trust believable Amdahl numbers and can verify them.
3. **Fallback when no baseline exists:** bar labeled `Σ task durations (1-lane equiv.)` — explicitly the sum of measured per-task durations, never invented hours.

### 2.4 Prompt-cache warm-up (real optimization — disclose it)

- Moonshot context caching is automatic (5-minute TTL default, cache-hit input $0.006/M). Running one normal `core-72` warm-up run **60–120 seconds before** a hero recording run warms the shared system prompt prefix cache across all lanes.
- This is a genuine engineering feature of our prompt design (byte-identical system prompt prefix, §6.3 of `ARCHITECTURE.md`), not fakery — and we state it plainly in README and notes: *"Prompt prefix cache warmed by a preceding run (standard provider caching); token/cost numbers on screen are exact billed usage from API responses."*
- Warm-up command (uses existing CLI from `P1-T8`, also yields an extra hero candidate run):
  ```powershell
  python -m backend.cli run --pack core-72 --model <HERO_MODEL_ID> --effort low --max-tokens 4096 --lanes 10 --concurrency 10
  ```
  Run this, then immediately launch the recorded live run via `start.bat` chromeless window within the 5-minute cache window.

### 2.5 Clear winner model comparisons — anti-cherry-picking methodology

- `race_suite.py` runs **`n=3` heats per model sequentially** (one heat at a time so each heat's 10 parallel lanes aren't competing with another heat's 30 LLM calls → clean latency measurements and fewer 429s) on the identical `core-72` `pack_hash`.
- Recommended race lineup (adjusted to P0 verified availability):
  1. Hero Flash model (`moonshotai/kimi-k3.2-flash` if OpenRouter calls verified in P0; else `deepseek/deepseek-v4.1-flash-1214` as primary Flash default).
  2. Competitor #1: `deepseek/deepseek-v4.1-flash-1214` ($0.02/$0.10 — extreme cost/throughput contender).
  3. Competitor #2: `minimax/minimax-m3.1-flash` ($0.15/$0.60) or `minimax/minimax-m4` ($0.80/$3.10, matches video label — only include if actually run; 3 upstream endpoints so watch 429s).
  4. Optional frontier reference: `openai/gpt-6.2-sol` ($2/$10, `n=3` heats adds ~$2–$5 — include only if within budget; its bar on `bench` next to Flash models is a strong visual even if pass rates tie).
- **Claims rule:**
  - All 3 heats per model are exported into public `replays/` so `bench.json` on public site has `n_runs=3` and every bar click opens a real heat (`P6-T1`).
  - In posts, quote **medians and mean cost with `n=3` explicitly labeled** (from `{{BENCH_LINES}}` auto-generated from `bench.json`).
  - Say *"on our 72-test stdlib coding pack (n=3 runs/model), [model] won on median verified checks / cost per verified check"* — never *"model A is better than model B at coding"* in general from one micro-benchmark. Scope every claim to `core-72` and `n=3`.
  - If there is a tie (`72/72` for multiple models), the "winner" framing becomes **cost & speed efficiency winner**: e.g. *"DeepSeek and K3.2 both hit 72/72; here is what each cost and how long it took."* Never declare a winner that numbers don't support.

---

## 3. First Recording — 40–60s Hero of the Chromeless `--app=` Window

Goal: looks like native mission-control software running real work. Window opened via `start.bat` / `msedge --app=http://localhost:8741` — **no browser tabs, no address bar**.

### 3.1 Mode choice decision tree (choose ONE mode per continuous take — never switch mid-take)

```
Do we have a fresh LIVE local run that naturally hits hero criteria?
  (>=1 retry->pass rescue, good wall 30-60s, clean-room review passes)
        |
   YES  |----------------------------------------> OPTION A: LIVE hero recording
   NO   |                                           - Emerald `LIVE` badge
        v                                           - Click RUN on camera (or press Enter in command bar)
Have 2+ recorded hero runs meeting criteria (from         (or use pre-staged runDraft so no menu fumbling)
race suite / warm-up runs)?                     - Risk: model randomness may not retry on camera.
        |                                       - Solution: do 2-3 takes across real runs; each take is
   YES  |---> OPTION B: REPLAY of curated hero     a genuine unedited live execution! Keep best.
        |        - Amber `REPLAY` badge + recorded
        v          timestamp on screen, 100% honest.
   NO        - Can use 1x real time if run is 38-52s,
              or FIT 45s (shows real rate multiplier).
              - Pair with a separate 12-15s pure `LIVE`
                clip in X reply 3/ to prove live works.

Never label a replay `LIVE`. Never splice two runs inside one continuous HUD shot.
```

**Recommended strategy on Day 7:**
- Try **Option A (LIVE)** for 3 takes first (each real run is only ~$0.04–$0.10). If at least one take has natural red→green retry drama and ends cleanly, **use it** — `LIVE` badge + unedited clock is unbeatable against "fake" accusations.
- If live randomness gives either 0 retries (boring) or persistent failures (messy), use **Option B (`REPLAY` of curated hero run at `1×` if duration ≤52s else `FIT 45s`)** for the polished 40–60s hero, and record a separate **12–15s `LIVE` real-run burst clip** for X thread reply `3/` showing real-time dispatch → live wires → first hexes turning green with `LIVE` badge. Both together tell the whole truth with maximum polish.

### 3.2 Pre-recording checklist & OBS settings

**System & window hygiene (5 minutes before recording):**
- [ ] Turn Windows notifications off (Focus Assist: `Win+A` quick settings → Notifications off / Do Not Disturb on). Even with Window Capture, Focus Assist prevents system sounds/toasts.
- [ ] Close Slack/Outlook/Teams or set offline; quit Steam/game launchers. No notification pop sounds during take.
- [ ] Launch app via `start.bat` (no other dev servers running — verify port `8741` single PID via `Get-NetTCPConnection -LocalPort 8741 -State Listen`). Close extra browser tabs.
- [ ] In HUD chromeless window: press `Ctrl+0` (100% zoom), toggle stage mode to **`16:9`** (`1600×900` virtual) — use `1:1` square mode **only** for side-by-side scene.
- [ ] Pre-set `runDraft` model & `effort=low`, `max_output_tokens=4096`, `budget_usd=$2.00` before recording (so on-camera start is one click on the Run button or typing `/run` + Enter — no scrolling dropdowns mid-shot).
- [ ] Ensure `bench` already has real runs loaded (we ran race suite + baseline in `P6-T1`, so `bench` bars are already populated with real `n=3` model comparisons from second 0 — never show empty bench at start!). Verify `bench` shows real model bars before pressing record.
- [ ] Mouse cursor: hide desktop behind maximized chromeless Edge window; move cursor deliberately in straight paths, pause 0.3s before clicking (readable cursor motion in OBS, no frantic circling). Enable OBS cursor highlight optional (OBS doesn't have built-in cursor ring — keep cursor default clean arrow; smooth deliberate motion is enough).
- [ ] Fonts & rendering: `LOW FX` off for beauty (verify `?fps=1` p95 <20ms during rehearsal **without** `fps=1` query visible on recording — test FPS in rehearsal window, then open clean `http://localhost:8741` without query string for recording!).
- [ ] Prompt prefix cache warm-up run done 60–120s prior (§2.4) if doing Option A live.

**OBS Studio configuration (`C:\Program Files\obs-studio\bin\64bit\obs64.exe`):**
- [ ] Video: Base (Canvas) `1920x1080`, Output (Scaled) `1920x1080`, FPS `60`. (If monitor native 1600×900 window, Window Capture scaled cleanly to 1920×1080 — check text sharpness in preview; native 1920×1080 monitor maximized window is sharpest.)
- [ ] Output: Recording Format **`mkv`** (crash-safe; remux to `.mp4` afterwards via OBS **File → Remux Recordings** — lossless, instant). Recording Quality: **Indistinguishable Quality, Large File Size** (or High Quality for smaller master — storage is cheap). Encoder: hardware NVENC/AMF/QSV if available, else `x264` `veryfast`.
- [ ] Scene `Hero-Chromeless`: **Window Capture** source targeting exact `msedge.exe` window titled `ExitZero` — **Window Capture, not Display Capture**, with `Capture Cursor = Yes`, `Compatibility mode` off unless preview black (if black preview, toggle compatibility/WGC capture method — Windows 10 19045 supports Windows Graphics Capture `Method: Windows 10 (1903 and up)` which captures Edge cleanly without cursor artifacts). Window Capture protects against any unexpected non-HUD window appearing on screen.
- [ ] Audio: disable microphone & desktop audio tracks in mixer (mute both sliders — silent crisp MP4 loops cleanly on X muted autoplay and avoids keyboard clicks/fan noise).
- [ ] **Hotkeys (critical so you never alt-tab to OBS during a take!):** Settings → Hotkeys:
  - Start Recording: `Ctrl+Alt+R`
  - Stop Recording: `Ctrl+Alt+S`
  - Save Replay Buffer (not used — leave unbound).
  Test hotkeys once before filming: focus Edge HUD window, press `Ctrl+Alt+R`, verify OBS indicator dot turns red via a tiny OBS preview check on second monitor or system tray — simplest verify by doing a 3-second test recording and playing file.

### 3.3 Shot-by-shot storyboard (target total `48–54s` for Option A live at `1x`; `46–52s` for Option B replay)

Timing for **Option A (LIVE at 1x)** is a choreography guide — **never force events to fit timestamps**; let run events drive, and use your cursor clicks to frame them cleanly. Approximate expected phase timing on Flash at `low` effort: `spawn` ~0.2s, first generation wave `3–10s`, pytest waves & retries `8–35s`, clean-room `review` `~35–44s`, `done` `~38–52s`. Below is the choreography assuming hero run lands ~45–50s; adjust cursor dwell, not data.

| Shot | Time window | Cursor & window action (deliberate, smooth) | What must be visibly happening on HUD (real state) | Caption / VO beat (pure ASCII text; `{{...}}` from facts script or fixed truthful line) |
| --- | --- | --- | --- | --- |
| **S1 — Establish & launch** | `0.0–5.5s` | Start on clean idle HUD (`READY` badge, `bench` bars already populated with real model races). At `t≈1.0s` glide cursor to header `RUN` button (or bottom command bar pre-typed `/run` and press Enter at `t≈1.5s`). Hands off keyboard/mouse after click for 2s. | `ModeBadge` flips `READY` → **`LIVE`** (emerald dot, `localhost:8741 · run <run_id>`); `STAGE` pill `live` → **`spawn`** → **`run`**. `plan_created` fills orchestrator queue; 10 `worker_spawned` rows appear (`exec-01`..`exec-10` `● running` / `queued` for backlog lanes); **blue bezier wires from `DISPATCH` fan out to all 10 lanes and light up with traveling packets**. | `0.0s:` (no text for first 1s — let HUD speak) `1.5s:` `Real local run. One orchestrator, 10 parallel lanes, 72 real pytest checks.` |
| **S2 — Parallel wave & first pass wave** | `5.5–15s` | Slow deliberate cursor drift along left `orchestrator` dot-matrix and price bars (no clicking yet — let viewer read numbers). Brief hover over `price` cached bar to show tooltip (`$0.006` `-98%` on K3.2 pricing or real cached price of active model). | Left `model` effort `low` & context/output readouts visible; `worker_status` phases cycle `generating` (blue wires flowing proportional to real stream chars) → `testing` (`pytest` subprocess running, hexes pulsing blue rings). First `check_passed` events land → **first emerald hexagons fill into `assemble` honeycomb**, right-side `MERGE` wires emit bright packets toward hex grid. `meter` `COST` KPI starts ticking real `$` (`$0.00xx`), `run log` scrolls `exec-XX ... exit=...` lines, ticker updates with real check passes. | `The wires carry real work: live LLM requests on the left, verified test results merging on the right.` |
| **S3 — The red dots (failure truth)** | `15–23s` | Watch for first `check_failed` hexes turning **red**. Move cursor to one of the red hexagons on a task that is about to retry (or already retrying — pre-familiarize with top drama candidates `semver`/`json_patch` positions: hex indices grouped by task `i*4..i*4+3`; red hexes are unmistakable visually, click a red one cleanly). | Red solid hexagons among emerald ones; lane's Attempt 1 small hex icon turns **red**; `run log` line `exec-XX ... R1 exit=1 (3/4)` in red/amber; right wire gives brief red pulse instead of green. Click red hex at `t≈20s` → **Inspector drawer slides in**. | `Not mock data: red means a real pytest test failed. Click it to see why.` |
| **S4 — Clickable receipt #1 (real failure)** | `23–30s` (if live timing slightly shifted, hold Inspector 5–7s while run continues behind it) | Inside Inspector (`Pytest` tab auto-opened with clicked test highlighted): hover/select `Attempts` list or click `Code & Diff` → switch attempt pill to `R1` and sub-view `Code` briefly (2s) so code + real traceback are both on camera. Keep cursor steady over failing assertion line — no frantic scrolling. | Inspector shows real task spec/tag, `R1` code, specific failing `test_name` red badge with real `AssertionError: ...` message, `pytest_output` tracebacks with `<run>` normalized paths, `pytest exit_code = 1`, real `provider_request_id` (proof of live API call in `Prompt & Cost` tab if you flash it for 1s — optional). Behind drawer edge / when closed next shot, retry is happening on lane (`retry_scheduled` amber packets). | `Real code. Real pytest traceback. Real provider request ID.` |
| **S5 — Retry rescue (close & watch turn green)** | `30–39s` | Press `Esc` (or click `✕`) to close drawer so full HUD is unobstructed during rescue/review. Glide cursor near lanes still amber `R2 repair` and highlight honeycomb. Do not click anything for 3–4s. | `STAGE` pill `run` lanes in amber `repair` phase: Attempt 2 icon pulsing blue, **amber retry packets travel on left bezier wires** (`retry_scheduled` → repair LLM stream). As R2 finishes: **red hexagons flip to solid emerald**, Attempt 2 hex icon turns emerald, `first-pass`/`retries` counters update, `run log` shows `R2 4/4` and `merge <task> → assemble`. | `Failed tests feed back into the next attempt - max 2 retries. Watch red turn green when pytest passes.` |
| **S6 — Optional second receipt: the fix diff (quick, crisp)** | `39–45s` (do S6 right after an R2 rescue completes; if run already in `review` at `39s`, still open Inspector quickly on that rescued task — clean-room runs continue behind) | Click an emerald hexagon belonging to a task that passed on R2 (red→green task you watched) → Inspector opens → click `R2` pill (`Code & Diff` defaults to `Diff vs prev` on retry!) → hold 4s showing green `+` and red `-` diff lines. Press `Esc` at end of window. | Inspector `Diff vs prev` view shows exact unified diff between R1 failing code and R2 passing code (`diff_from_prev` real `difflib` output), 4 test rows green `PASS`, `totals` shows real cumulative task cost & `attempts: 2`. Closing returns to full HUD. | `Every rescue has a receipt: here is the exact diff that fixed it.` |
| **S7 — Review stage (clean-room truth)** | `45–51s` | Leave full HUD unobstructed; cursor rests cleanly near `assemble` or `verify` panel (still, no fidgeting). | `STAGE` pill steps into **`review`** (blue highlight on `review`). Clean-room pytest subprocesses re-run pristine tests in fresh dirs (`check_started` `suite="review"` → blue pulse rings across verified tasks' hexes → `review_task_result` emerald bursts on right `MERGE` wires → `verify` ASCII bar fills `#################### →`, `{clean_room_ok} clean-room` counter climbs). | `Before done: clean-room review re-runs pristine tests in fresh processes.` |
| **S8 — Done & payoff hold** | `51–56s` (trim cleanly to total `<=60s`, aim `52–58s`) | On `done`, move cursor once to `meter` and click `CHECKS` tab then `COST` tab (or leave on `COST` — choose one clean click: click `COST` to display huge `$` spend) → then **completely still hold for 3 seconds** on final frame before pressing OBS stop hotkey (`Ctrl+Alt+S` — hotkey doesn't move cursor or show any UI!). | `STAGE` pill lands on **`done`** (`status: "completed"`). Huge final counts locked: `{checks_passed}/72`, `{tasks_verified}/18`, `meter` huge `$0.0xxx` real spend + `{llm_calls} calls`, comparison bars show `Parallel wall` vs real baseline + measured speedup `x` badge, `run log` final `review ... ok`, `clock ...`, `tokens ...` lines. | `Final: {{CHECKS}} verified, {{WALL_S}} wall time, {{COST}} - and every number is inspectable.` (for Option B replay note playback speed is already shown on HUD) |

**Notes on pacing & trimming:**
- Target final cut **50–56 seconds** (comfortably inside 40–60s window and well under X's 2:20 limit and LinkedIn sweet spot).
- For **Option B (`REPLAY`)**: open replay via gallery before recording (`REPLAY` badge visible at S1), seek to `0`, and simply press `Space` to start playing at `1×` (if hero `wall_s` in `38–52s`) or click `FIT 45s` at start if `wall_s` in `45–68s` (HUD shows real rate `FIT 45s · rate X.XXx` — no hidden speedup!). Execute the same cursor choreography at the same relative beats; total recording is naturally `45s` + final 3s hold + 3s intro = ~**50s**.
- Captions: cleanest high-craft option is **burned-in lower-third mono captions** added in Clipchamp (Windows built-in) using exact strings above with `{{...}}` replaced by `launch_facts.json` values — white `JetBrains Mono` 20–22px on semi-transparent `#0A0C10CC` strip at bottom margin (over padding/ticker edge, never covering `assemble` hexes or `meter`). Alternative zero-post option: OBS Text (GDI+) source switched at beat boundaries via manual edit — Clipchamp subtitle track is easier to time precisely after the fact. **Never cover ModeBadge or `STAGE` pill with captions — viewers need to see `LIVE`/`REPLAY` badge continuously!**

### 3.4 Pass/fail selection rubric (pick winning take by this list)

Reject any take that fails **any** hard item. Among takes passing all hard items, pick smoothest cursor choreography:

**Hard requirements (all must be true):**
- [ ] Duration after optional head/tail trim is **40–60 seconds** and resolution is sharp (1080p output, text crisp when paused).
- [ ] Mode badge is **continuously visible** and honest: emerald `LIVE` if genuinely live execution, or amber `REPLAY` with recorded timestamp if replay — **never** mislabeled, never hidden behind captions.
- [ ] `STAGE` pill visibly steps through **`spawn` → `run` → `review` → `done`** on camera (or `spawn` → `run` → `review` all clearly shown and `done` landed by end hold).
- [ ] Bezier wires visibly light up and carry moving light packets synced with lane work, and brighten on merge/pass events.
- [ ] At least **one red hexagon turns green via a real retry** (or red hexes are inspected with real failure then resolved) — retry drama visible and legible.
- [ ] At least **one Inspector click-through** clearly shows real code/diff AND real pytest test result/failure output (text legible when paused at 100%, no overlapping drawer glitches).
- [ ] `meter` shows real dollar cost and final big KPI readout (`CHECKS` or `COST`) is held cleanly for ≥3 seconds at the end.
- [ ] Background `bench` bars show real model runs (no empty "No recorded heats" state in hero video).

**Quality tie-breakers (all should pass):**
- [ ] Zero window flicker, zero horizontal/vertical scrollbar flashes inside HUD stage, zero background window scroll jumps when clicking Inspector tests.
- [ ] Cursor moves smoothly without hovering offscreen or hovering over stop/start controls that reveal OS chrome.
- [ ] Zero notifications, personal tabs, usernames in title bars (`ExitZero` window title clean), `C:\Users\...` paths in Inspector (already `<run>`-relativized per `P6-T2` `relativize_paths` — verify on take playback!).
- [ ] No stretched aspect ratio (honeycomb hexes regular, text unsquashed).

Record verification result in `docs/phase-gates.md` alongside chosen take's raw OBS filename, exported `docs/media/hero.mp4` path, duration, and whether mode was `LIVE` or `REPLAY` (sets `--recorded-rate` argument for `launch_facts.py` in `P6-T4`: pass `1.0` for `1x` recording, or actual `FIT 45s` multiplier e.g. `1.28` printed on replay bar!).

---

## 4. Second Recording — 20–30s Public Website Working (Zero Backend Proof)

Goal: prove beyond doubt that the LinkedIn/X link is **real interactive software running in a browser**, not a pre-rendered video. Deliberate visual contrast with hero clip: **show the real `https://` address bar** and real DevTools network filters.

### 4.1 Clean browser setup & launch command

Use a **clean temporary browser profile** so URL bar autocomplete shows **zero personal browsing history, email addresses, or internal URLs**, and hide bookmarks bar. Use Edge (preinstalled) — chromeless is **OFF** here (normal window with address bar).

Run in PowerShell before recording (substitute real deployed URL from `P5-T2`):

```powershell
$profileDir = Join-Path $env:TEMP ("exitzero-demo-profile-" + [guid]::NewGuid().ToString('N').Substring(0,8))
$url = "https://<YOUR-PROJECT>.pages.dev/?replay=<HERO_SLUG>&autoplay=0"
Start-Process "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" -ArgumentList @(
  "--user-data-dir=`"$profileDir`"",
  "--no-first-run",
  "--no-default-browser-check",
  "--window-size=1920,1080",
  "--window-position=0,0",
  "`"$url`""
)
```
After window opens:
1. Press `Ctrl+Shift+B` if bookmarks bar visible (temp profile default hidden — ensure hidden so maximum vertical space).
2. Press `Ctrl+0` to ensure 100% zoom.
*(After closing this demo Edge window, clean up the temp profile directory: `Remove-Item -Recurse -Force $profileDir`.)*
3. Open DevTools (`F12`) **docked to bottom or right** *before* starting recording; go to **Network** tab; check `Preserve log` **OFF** (so initial load noise clears cleanly on filter change — click 🚫 Clear button right before take so Network panel starts empty and every request shown is caused by your on-camera clicks!).
4. Because our HUD runs inside `StageFrame` (virtual `1600×900` uniformly scaled to fit window), docking DevTools on the right simply scales the HUD uniformly without breaking any grid columns. Set DevTools dock width to ~38% of window (`Network` panel wide enough to read URLs like `replays/k3-2-flash-hero/events.jsonl`) leaving ~62% left for HUD — OR better for cleanest visual: record **Phase W1–W3 & W5 without DevTools full-viewport**, then for **W4 (5s DevTools proof)** pre-dock DevTools via `F12` hotkey? Pressing `F12` on camera smoothly docks DevTools in 0.3s — that transition on camera is actually great because it shows nothing was hidden! Pre-position DevTools docked right at narrow width and toggle with `F12` at beat W4/W5 (`F12` closes cleanly back to full-width HUD). Test `F12` toggle once in rehearsal to confirm HUD rescales smoothly and hexagon click positions still hit accurately after rescale (StageFrame scales via CSS transform — hit targets transform correctly automatically, just aim after 0.5s settle).
5. Use OBS scene `Public-Site-Browser` (**Window Capture** of that specific Edge window with URL bar — capture includes title/address bar so `https://...pages.dev` is visible!). Mute audio tracks. Use `Ctrl+Alt+R` / `Ctrl+Alt+S` hotkeys.

### 4.2 Shot-by-shot storyboard (target `26s`)

| Shot | Time | Action on camera | What viewer sees & proof it provides | Caption (burn-in, pure ASCII) |
| --- | --- | --- | --- | --- |
| **W1 — Real public URL** | `0.0–4.0s` | Clean browser window, mouse moves slowly away from address bar so URL unobstructed. | Address bar clearly reads **`https://<your-project>.pages.dev/?replay=<hero-slug>`** (public HTTPS host, not `localhost`). Header badge shows amber **`STATIC REPLAY`** + `browser playback · recorded <date> · no backend`, with `Run locally` button in header. Press `Space` (or click Play in ReplayBar) at `t≈2.5s`. | `Real public URL. Zero backend. Everything runs in your browser.` |
| **W2 — Replay & gallery switch** | `4.0–10.0s` | Watch 2s of wires & hexes filling, then click `Replays ▾` gallery in header and select a **different model** heat (e.g. switch from hero model to `deepseek/deepseek-v4.1-flash` heat). Press `2×` speed pill or Play. | Dropdown lists curated replays with real models, costs & pass counts; selecting second heat **immediately** switches model label on lanes/price bars, re-loads its real `events.jsonl` from static `/replays/<slug>/` (no page reload spinner!), and replay plays that model's real run (different pass pattern & cost!). | `Switch between recorded model runs - all real logs bundled with the static site.` |
| **W3 — Clickable hexagons** | `10.0–16.0s` | Switch back to hero via gallery (or stay on current — staying is faster: click a **red** or **emerald** hexagon, inspect 3s, click `◀` / `→` next hex or click a second hex of different task). | Inspector drawer opens immediately with real generated Python code, `Diff vs prev` (switch to `Diff` for 2s if on attempt 2), `Pytest` tab with real `pytest` stdout and pass/fail per-test badges, `Prompt & Cost` showing real tokens/cost/`provider_request_id`. Zero network page load delay. | `Click any dot: real code, real diff, real pytest output.` |
| **W4 — Network proof (`WS` = 0)** | `16.0–22.0s` | Press `F12` to open pre-configured DevTools Network panel → filter box type `WS` (or click `WS` filter pill) → click Clear 🚫 so list is visibly **empty** → press `Space` to play replay & click 2–3 hexagons on left HUD while DevTools `WS` stays **empty (0 requests)**. Then click `Fetch/XHR` filter pill at `t≈20.5s` to flash static `.json` / `events.jsonl` URLs. | DevTools Network `WS` filter shows **zero WebSocket connections** throughout 4+ seconds of active animation & inspector clicks. Switching to `Fetch/XHR` shows only static `GET` requests to `https://<...>.pages.dev/replays/...` (200 responses from CDN) — **zero `/api/` calls**. | `Proof in DevTools: 0 WebSockets, 0 API calls - just static JSON.` |
| **W5 — Close cleanly + CTA** | `22.0–26.5s` | Press `F12` to close DevTools (full-width HUD restored), click header `Run locally` button → modal opens with copyable `git clone` / `start.bat` commands & real GitHub link → hold 3s. | Full chromeless-like HUD resumes in background; `Run ExitZero locally` modal explains live execution stays local, shows exact one-command `start.bat` instructions, real GitHub repo link and `exported_events_sha256` hash proof field. | `Live runs stay on your machine: github.com/... - clone and press start.bat` |

### 4.3 Pass criteria for `docs/media/public-replay.mp4`

- [ ] Length **20–30 seconds**.
- [ ] Real public `https://<project>.pages.dev` URL legible in address bar in first 3 seconds (pause frame test: someone can read domain without squinting).
- [ ] Amber `STATIC REPLAY` badge visible, never `LIVE`.
- [ ] At least 3 hexagons clicked across session with code and pytest output clearly rendered on camera.
- [ ] DevTools segment visibly shows `WS` filter with zero WebSocket requests during active clicks/playback, and `Fetch/XHR` showing only `/replays/` static file requests (no `/api/`).
- [ ] Zero personal history autocomplete, bookmarks, email avatars, or OS notifications on screen (`Run locally` modal shows real GitHub repo URL, not `YOUR_GITHUB_USER`).

---

## 5. Side-by-Side Concept Video (Original Tweet Left · Our Real Software Right)

Length target: **32–40 seconds** — great as X reply `2/` or `3/` media (or standalone quote-post of original tweet) and LinkedIn comment/follow-up asset.

### 5.1 Rights, attribution & framing

- Original MP4 downloaded **locally only** to `assets/reference/original_concept.mp4` (gitignored — **do not commit third-party video into our public repo**).
- Credit in caption text of any post carrying side-by-side:
  `Original concept clip: @0xAIGOAT / Moonshot AI K3.2 Flash launch visual. Right side: ExitZero (my code, original branding, real pytest runs).`
- Label corners directly in video so even a repost without caption retains context:
  - Top-left over original: `CONCEPT ANIMATION (scripted)`
  - Top-right over ours: `EXITZERO (real pytest runs)` (plus our HUD's own `LIVE` or `REPLAY` badge is visible on the right — double honesty).
- Choose for right side either:
  - a **live local run** (`LIVE` badge on right — most dramatic claim *"on the right is a live run happening right now"*) if duration lands ~35–45s, OR
  - replay of hero (`REPLAY` badge visible) if you want the exact curated retry drama on right. Both honest because labels on right clearly state which.

### 5.2 Primary zero-install method — OBS live composite scene (recommended)

No ffmpeg, no video editor, no export render pass — OBS composites original MP4 and our live HUD window into one 60fps MP4 directly.

1. Ensure `assets/reference/original_concept.mp4` exists and plays (`P5-T4` verified MP4 `ftyp` header).
2. Open our chromeless app (`start.bat`) → press header `1:1` toggle so HUD enters `SQUARE` virtual stage `1280×1280` (layout designed for square!). Size/position Edge window so square stage fills most of window cleanly.
3. In OBS create Scene **`SideBySide`** and set **Settings → Video**: Base (Canvas) **`1440x720`**, Output (Scaled) **`1440x720`**, FPS `60` (if already 1920×1080 for hero, create a dedicated OBS Profile `ExitZero-SideBySide-1440x720` via OBS menu **Profile → New** so switching profiles restores exact canvas without disturbing hero settings — cleaner than resizing base canvas mid-session!).
4. Add left source: **Media Source** (`OriginalConcept`):
   - Local File: `<full path>\assets\reference\original_concept.mp4`
   - `Loop`: **ON** (keeps left side alive even if our run takes 50s while original is ~40s — left loops seamlessly or holds concept loop).
   - `Restart playback when source becomes active`: **ON**
   - Position & size: right-click source → Transform → Edit Transform → Position `(0, 0)`, Size `(720, 720)` (or set scale to exact fit square).
5. Add right source: **Window Capture** (`ExitZeroWindow`) targeting the `msedge.exe` `--app=` window:
   - Position `(720, 0)`, scale to fit `720×720` box (crop `Alt+drag` left/right black borders in preview so square HUD stage fills `720×720` edge-to-edge).
6. Add two **Text (GDI+)** overlays (top layer in source list so drawn on top):
   - Left label text `CONCEPT ANIMATION (scripted)` — font `Consolas` Bold 16px, white text, background color black at ~70% opacity — positioned at `(12, 12)` inside left square.
   - Right label text `EXITZERO (real pytest)` — same style — positioned at `(732, 12)` (top-right square left edge `720+12`), and nudge down to `y=56` or bottom-left `(732, 676)` if overlapping our header's left logo — place labels at **bottom corners** `(12, 680)` and `(732, 680)` so neither covers our header `STAGE` pill or ModeBadge! Bottom corner over run log edge with dark backing = clean & legible.
7. Add scene hotkeys or simply switch scene: go to `SideBySide` scene → press OBS Start Recording hotkey `Ctrl+Alt+R` **first**, then switch scene to `SideBySide` via hotkey (bind `Ctrl+Alt+9` to Activate Scene `SideBySide` in Settings → Hotkeys so switching scenes triggers `Restart playback when source becomes active` cleanly at frame 0 while recording!).
   - Timing sync trick: bind hotkey `Ctrl+Alt+9` to activate `SideBySide`. Press `Ctrl+Alt+R` (start OBS recording on a 2s clean slate) then `Ctrl+Alt+9` — original MP4 starts frame 0 at the moment scene appears; at that exact moment press `Space` in our HUD replay (focused Edge window) to start our replay from `0` (`1×` real speed!) or click `RUN` for a live run. Both start within ~0.3s of each other with zero post-sync needed!
8. Record **35–40s** (press `Ctrl+Alt+S` to stop). If right side hasn't reached `done` by 38s that's fine (`review` or late `run` visible) — or let run reach `done` (~50s) and export full 40–55s side-by-side (X allows up to 2:20!). Prefer letting right side reach **`done`** naturally so side-by-side ends on our full `72/72` payoff even if 45–52s long.
9. Remux MKV → MP4 via **File → Remux Recordings** and place/compress to `docs/media/side-by-side.mp4` (<10 MB target — 720×720 per side at CRF 23 compresses tiny).

### 5.3 Alternative post-compose with ffmpeg (if you prefer pre-recorded perfect runs)

Only needed if you want to composite two separately recorded perfect takes (**manual human step only** — never run `winget` autonomously from an AI coding agent). Install ffmpeg once via `winget install --id Gyan.FFmpeg -e` (then open a fresh PowerShell so PATH refreshes, verify `ffmpeg -version`). To avoid Windows PowerShell quoting traps, run via a small Python wrapper script saved in temp (or `python -c` using single-quoted PowerShell here-string):

```powershell
@'
import subprocess
cmd = [
    "ffmpeg", "-y",
    "-i", "assets/recordings/ours_square.mp4",          # our HUD recorded in 1:1 stage mode (trimmed to content)
    "-i", "assets/reference/original_concept.mp4",      # original concept video
    "-filter_complex",
    (
        "[0:v]scale=720:720:force_original_aspect_ratio=decrease,"
        "pad=720:720:(ow-iw)/2:(oh-ih)/2:color=0x0A0C10,setsar=1,format=yuv420p[r];"
        "[1:v]scale=720:720:force_original_aspect_ratio=decrease,"
        "pad=720:720:(ow-iw)/2:(oh-ih)/2:color=0x0A0C10,setsar=1,tpad=stop_mode=clone:stop_duration=60,"
        "format=yuv420p[l];"
        "[l][r]hstack=inputs=2,format=yuv420p[v]"
    ),
    "-map", "[v]",
    "-t", "50",                                         # adjust to exact duration of right clip (or shortest=1)
    "-c:v", "libx264", "-preset", "slow", "-crf", "21",
    "-pix_fmt", "yuv420p", "-movflags", "+faststart",
    "docs/media/side-by-side.mp4",
]
print(" ".join(cmd))
subprocess.run(cmd, check=True)
'@ | python -
```
- Note `tpad=stop_mode=clone:stop_duration=60` clones the original's final frame if original is shorter than our clip (so left holds its final concept frame while our right side finishes `done` — clean and never freezes ours!). Set `-t` to our clip's exact length (or remove `-t` and `tpad` if equal lengths).
- Labels are already built into our HUD and can be added as `-vf drawtext` or recorded via OBS text overlays — since our right side HUD itself has `ExitZero` title and `LIVE`/`REPLAY` badge, and X post caption labels left/right, labels inside frames via OBS remain simplest.

---

## 6. Draft Posts (X & LinkedIn) — Honest, Measured, Auto-Filled

### 6.1 Canonical fact tokens (`launch_facts.py` dictionary contract)

`scripts/launch_facts.py` builds a `FACT_TOKENS: dict[str, str]` mapping **every key below** and replaces tokens in `posts/*.template.md` and README's `<!-- FACTS:START -->...<!-- FACTS:END -->` block during `--fill`. `--check` fetches public URLs again, recomputes `FACT_TOKENS`, and asserts:
1. Zero `{{` or `}}` remain anywhere in rendered files.
2. All rendered post files are **pure ASCII** (`.isascii()` — guaranteed by templates below) and each X post block's length (`len` after replacing every `https?://\S+` URL with 23-char `https://t.co/xxxxxxxxxxx`) is **≤ 280**.
3. README `FACTS` block content equals freshly computed block, and key metrics strings (`{{CHECKS}}`, `{{WALL_S}}`, `{{COST}}`) appear verbatim in posts.

| Token | Exact value computed by `launch_facts.py` | Example (illustrative format only — real values come from script) |
| --- | --- | --- |
| `{{MODEL_LABEL}}` | Human label from `config/models.json` `label` for hero `executor_model` (fallback `model_id`) | `Kimi K3.2 Flash` or `DeepSeek V4.1 Flash 1214` |
| `{{MODEL_ID}}` | Exact executor model ID string from manifest | `moonshotai/kimi-k3.2-flash` |
| `{{MODEL_SHORT}}` | Short model label from `models.json` `short_label` | `k3.2-flash` |
| `{{CHECKS}}` | `{checks_passed}/{check_count}` (verified `passed` count after review / 72) | `72/72` |
| `{{WALL_S}}` | `wall_time_ms / 1000` rounded to 1 decimal + `s` (e.g. `38.4s`) | `38.4s` |
| `{{COST}}` | Formatted `cost_usd` (`${v:.4f}` if `<1` else `${v:.2f}`), prefixed `≈` if `exact_cost_ratio < 1` | `$0.0412` or `≈$0.0412` |
| `{{TASKS_VERIFIED}}` | `{tasks_verified}/{task_count}` | `18/18` |
| `{{RETRY_SUCC}}` | Integer `retry_success_tasks` (tasks that failed an attempt and ended verified) | `5` |
| `{{RETRIES_USED}}` | Integer `retries_used` (total extra attempts beyond attempt 1) | `9` |
| `{{FIRST_PASS}}` | `round(first_pass_tasks / task_count * 100)` + `%` | `67%` |
| `{{PUBLIC_URL}}` | Canonical public static origin, **no trailing slash** (`https://<project>.pages.dev`) | `https://exitzero.pages.dev` |
| `{{PUBLIC_HERO_URL}}` | Deep link straight into hero replay: `{PUBLIC_URL}/?replay={HERO_SLUG}` | `https://exitzero.pages.dev/?replay=k32-hero` |
| `{{REPO_URL}}` | Public GitHub repo URL (no `.git` suffix, no trailing slash) | `https://github.com/<owner>/ExitZero` |
| `{{HERO_SLUG}}` | Hero replay slug string | `k32-hero` |
| `{{MANIFEST_URL}}` | `{PUBLIC_URL}/replays/{HERO_SLUG}/manifest.json` (public URL to inspect metadata) | `https://exitzero.pages.dev/replays/k32-hero/manifest.json` |
| `{{EVENTS_URL}}` | `{PUBLIC_URL}/replays/{HERO_SLUG}/events.jsonl` (public URL to raw scrubbed log for hash check) | `https://exitzero.pages.dev/replays/k32-hero/events.jsonl` |
| `{{SPEEDUP_TEXT}}` | Full honest speedup phrase: if matching measured 1-lane baseline in exported `index.json` (`lane_count==1`, same `pack_hash`/model/effort): `f"{ratio:.2f}x faster wall-clock than our measured 1-lane run of the same pack ({base_s:.1f}s sequential vs {par_s:.1f}s parallel)"` where `ratio = base_ms / par_ms`. Else: `f"{ratio:.2f}x wall-clock vs summed task durations ({sum_s:.1f}s sum of task times vs {par_s:.1f}s parallel; not a separate sequential run)"` | `4.12x faster wall-clock than our measured 1-lane run of the same pack (158.0s sequential vs 38.4s parallel)` |
| `{{RECORDING_NOTE}}` | Built from `--recorded-rate` CLI float: if `abs(rate - 1.0) < 0.005` → `"Shown at 1.0x real-time playback speed."` else `f"Playback speed: {rate:.2f}x on replay (run itself took {wall_s:.1f}s at 1x; speed factor shown on screen)."` — note for Option A live pass `--recorded-rate 1.0` and pass `--live-recording` flag so text instead reads `"Recorded live in real time (1.0x), not a replay."` — add `--live-recording` boolean flag to script CLI for that exact distinction! | `Recorded live in real time (1.0x), not a replay.` |
| `{{BENCH_LINES}}` | Compact multi-line ASCII string built from public `bench.json` `models` (**top 4 models max**, sorted by `median_checks_passed` desc then `mean_cost_usd` asc) using `short_label` from `models.json` (fallback `model_id.split('/')[-1]`, truncate label to ≤14 chars): line format `- {short_label}: {median_checks}/72 / {median_wall_s}s / ${mean_cost:.4f}` joined by `\n` (compact `median_checks` = int if integer else 1dp; `median_wall_s` = `median_wall_time_ms/1000` 1dp). Designed with post `5/` header to stay ≤260 chars for 4 models. | `- ds-v4.1-flash: 72/72 / 29.4s / $0.0041` |

**Additional tokens for `Run locally` / model labels inside LinkedIn:** keep to exact tokens above only — do not introduce new `{{...}}` names in templates outside this table (the `--check` leftover-brace assertion will catch any typo immediately).

### 6.2 Media placement & link strategy on X (important for reach)

- **Main post `1/`: attach `docs/media/hero.mp4` natively** (full-screen HUD — hexagons and numbers remain legible on mobile phones, which drive most X impressions). **Do NOT put external URLs in post `1/`** (X downranks posts with external links). Keep hook punchy + verified metrics.
- **Reply `2/` (immediate):** the interactive public link `{{PUBLIC_HERO_URL}}` on its own line + repo link `{{REPO_URL}}` — this is where clickers go to play. Attach **no** video here (keeps link card clean and clickable).
- **Reply `3/`:** attach **`side-by-side.mp4`** natively with comparison caption + original credit.
- **Reply `4/`:** attach **`public-replay.mp4`** natively (proof of zero-backend interactivity & hexagon inspector).
- **Reply `5/`:** model race results from `bench` (`{{BENCH_LINES}}`) — if you also have `12–15s` extra live-run burst clip recorded under Option B fallback (`P6-T2` §3.1), attach it to reply `5/` (or `3/`/`6/` slot); otherwise text-only reply is fine.
- Pin main post `1/` to profile. Later (2–4 hours after posting, only if traction good or as next-day quote post): quote-tweet original `@0xAIGOAT` tweet with `side-by-side.mp4` and respectful credit — organic cross-pollination without hijacking.

### 6.3 `posts/x_thread.template.md` (canonical template — pure ASCII by design)

Save exact block below into `posts/x_thread.template.md` during `P6-T4` (each post separated by a line containing only `---` so `--fill`/`--check` splits cleanly on `\n---\n` or lines that are exactly `---` — implement splitter `re.split(r"(?m)^---\s*$", text)` and `.strip()` each chunk; there are 8 chunks `1/`..`8/`):

```text
1/ This mission-control HUD was a scripted animation in a viral AI launch video. I spent 7 days turning it into real software.

{{CHECKS}} checks verified by pytest in {{WALL_S}} for {{COST}}. Ten parallel workers, real retries, and a clickable receipt behind every dot.
---
2/ Press Play and click any hexagon - you get the real code, attempt diffs, and pytest output. Zero backend: it replays recorded runs 100% in your browser.

Interactive demo: {{PUBLIC_HERO_URL}}

Repo (MIT): {{REPO_URL}}
---
3/ Left: the scripted concept animation. Right: ExitZero running real pytest checks on {{MODEL_LABEL}}.

{{SPEEDUP_TEXT}}

Left clip credit: @0xAIGOAT / Moonshot AI
---
4/ Proof the public link isn't a video: click hexagons, switch model runs, and scrub time with zero WebSockets and zero API calls.

Recorded straight from the public site with DevTools Network open:
---
5/ Same 72-check pack, n=3 heats/model. Lines: model: median checks / wall / mean $ per run:

{{BENCH_LINES}}
---
6/ Green never means "the model says it finished."

A hexagon turns green only when pytest marks that test passed. Before the run is done, a review stage re-runs passing solutions in fresh folders against pristine tests. Any regression flips back to red.
---
7/ The workers never get a shell. They return one Python file, pass an AST import/call guard, and run under Windows Job Objects (hard timeout, process-tree kill, 512MB memory cap) with API keys stripped from their environment.
---
8/ Built in 7 days with Python + FastAPI + React. Every run writes a JSONL log you can hash-check yourself:

{{EVENTS_URL}}

Run locally on Windows (start.bat): {{REPO_URL}}

Independent project - not affiliated with Moonshot AI or @0xAIGOAT.
```

**Length verification of post `1/`:** with realistic values (`72/72`, `38.4s`, `$0.0412`) the filled `1/` body is ~255 characters (<280; verified during planning — `launch_facts.py --check` enforces it on real values automatically and fails loudly if a long model string ever pushes it over — note `1/` uses `{{CHECKS}}`, `{{WALL_S}}`, `{{COST}}` which are all short fixed-width strings, never model IDs, so length is structurally guaranteed `<265`).

### 6.4 `posts/linkedin.template.md` (canonical template — pure ASCII)

Save into `posts/linkedin.template.md` during `P6-T4`. Format note: `{{PUBLIC_URL}}` and `{{REPO_URL}}` are placed in the post body at the bottom (interactive demo CTR is the goal; LinkedIn displays links at bottom cleanly — and add public link to profile **Featured** section in `P6-T5`). ~230 words — crisp, skimmable, specific.

```text
A viral AI launch video showed a stunning "1 orchestrator + 10 Flash subagents" mission-control dashboard.

It was a scripted animation. I spent 7 days turning it into working software.

It's called ExitZero. Every pixel that looks alive is tied to real backend events, and "done" means pytest proved it.

What actually happens when you press Run:
- One local scheduler (LPT queue from historical task runtimes) dispatches coding specs to 10 parallel worker lanes calling real models.
- Each worker gets at most 3 attempts: generate one Python file, pass a static AST safety guard, run pre-written pytest suites in isolated Windows process sandboxes, and feed real test tracebacks back on failure.
- A green hexagon means that exact unit test passed pytest. A red one opens the real traceback.
- Before a run finishes, a clean-room review stage re-runs passing code in fresh folders against pristine test files.

Real recorded numbers from the run in this video ({{MODEL_LABEL}}, {{MODEL_ID}}):
- {{CHECKS}} checks verified and {{TASKS_VERIFIED}} task specs passing
- {{WALL_S}} parallel wall time ({{SPEEDUP_TEXT}})
- {{COST}} API spend, {{RETRY_SUCC}} tasks rescued on retry, {{FIRST_PASS}} first-pass rate

{{RECORDING_NOTE}} Green dots only ever reflect executed tests - never what the model claims it finished.

You don't need to take my word for it:
1. Click through the real recorded runs right in your browser (zero backend, zero WebSockets - press Play and click any dot):
{{PUBLIC_HERO_URL}}
2. Clone it and run locally on Windows with one command (start.bat opens a chromeless Edge window on localhost):
{{REPO_URL}}

Built with Python, FastAPI, React, Windows Job Objects, and pytest. Local code execution only - the public site is static replay.

Inspired by the HUD visual language from @0xAIGOAT's post and Moonshot AI's K3.2 Flash launch. Independent project, not affiliated with either.
```

### 6.5 If K3.2 Flash was NOT the hero model — what to say (honest framing that still hits)

- Our headline hook ("this mission-control HUD was a scripted animation... turned it into real software") is **100% true regardless** of which model powers the hero run.
- If `moonshotai/kimi-k3.2-flash` wasn't reachable by API at build time:
  - The canonical templates in §6.3 and §6.4 **already name `{{MODEL_LABEL}}` as the executing model and never claim K3.2 Flash ran** — no template edit needed. Add one honest context sentence to reply `5/` (before `{{BENCH_LINES}}`) stating the exact route that actually worked (e.g. *"Note on K3.2 Flash access: Moonshot's direct API docs still list k3.2-flash as contact-sales gated, so this pack ran on our OpenAI-compatible provider config with model IDs from env."*) and use playbook answer #2 in §8.2 when asked. Never pretend DeepSeek or MiniMax outputs came from K3.2 Flash.

---

## 7. README Outline (implement in `P5-T3`, media/facts links finalized in `P6-T4`)

Write `README.md` at repo root with these exact sections in order. Keep top visual and links above the fold.

1. **Title & badges block:**
   ```markdown
   # ExitZero

   **Exit code 0, or it didn't happen.** A real, verifiable parallel LLM coding swarm behind the HUD from a viral concept animation.

   [![Interactive Replay](https://img.shields.io/badge/Live_Interactive_Replay-Open_demo-2E7CF6?style=for-the-badge)](https://<project>.pages.dev)
   [![License: MIT](https://img.shields.io/badge/License-MIT-26D07C?style=flat-square)](LICENSE)
   ![Verified by pytest](https://img.shields.io/badge/green_hexagons-verified_pytest_pass-26D07C?style=flat-square)
   ```
   (Note `img.shields.io` external badge images are standard & fine on README — hosted static site itself loads zero third-party assets.)
   Hero media embed (works automatically via relative repo paths — no manual drag-drop required):
   ```markdown
   [![ExitZero hero run](docs/media/hero-poster.png)](docs/media/hero.mp4)

   [Watch hero run (MP4)](docs/media/hero.mp4) | [Interactive public replay (zero backend)](https://<project>.pages.dev) | [Side-by-side vs concept](docs/media/side-by-side.mp4) | [Proof public site needs no backend](docs/media/public-replay.mp4)
   ```
   Plus instructions comment in README source (`<!-- Optional: drag docs/media/hero.mp4 into a GitHub issue/README edit box and replace the link above with the https://github.com/user-attachments/assets/... URL to play inline directly on the README page -->`). User can do that optional 1-minute upgrade in `P6-T4` — also support committing user-attachments URL if user provides it.

2. **One-paragraph pitch & origin story** (what video inspired it — link `https://x.com/0xAIGOAT/status/2135340826373013958` and blog `https://kimi.ai/blog/kimi-k3-2-flash`, non-affiliation sentence, what makes ours real).
3. **Auto-generated measured facts block** between markers:
   ```markdown
   ## Measured results (verified from public replay)

   <!-- FACTS:START -->
   (Populated automatically by `python scripts/launch_facts.py --fill` from public replay JSON - includes model ID, effort, checks/72, tasks/18, wall s, baseline comparison, cost & cost_source, tokens, cache hit %, and model race table with n=3 runs.)
   <!-- FACTS:END -->
   ```
4. **`LIVE` vs `REPLAY` vs `STATIC REPLAY` — the honesty contract** (table from `PLAN.md` §5.1 condensed; screenshot or bullet explaining emerald = JUnit `passed`, clean-room review stage, SHA-256 provenance).
5. **Quickstart — Windows (one command, one process, one port):**
   - Prerequisites: Windows 10/11, Python 3.10+ (`python` on PATH — note do not rely on `py` launcher), Node.js 20+ (`node`/`npm`), Edge or Chrome.
   - Setup: clone repo → copy `.env.example` to `.env` → add `OPENROUTER_API_KEY` (or `MOONSHOT_API_KEY`) into `.env` (never commit `.env`). *Note: `.env` not required just to open app and watch built-in static? Local app `runs/` starts empty in fresh clone so local live app Replay gallery reads local `runs/` — for fresh-clone user without key they can run `verify-pack` or start app and see HUD + `Run locally`? **Fresh clone local app without `runs/` shows `READY` HUD and honest empty bench** — replay gallery local shows recorded runs from `runs/`; bundled public replays in `frontend/public/replays/` are ALSO served by FastAPI static mount (files inside `dist/replays/` after build)! Point out in README: local app can also open bundled curated replays via Replay gallery — make `LiveApiSource.listRuns()` merge local `/api/runs` with bundled `replays/index.json`? Simpler for P5-T3 README: document that local app runs live runs with a key, and the **public replay URL** (also playable offline via `python -m http.server` on `dist-static`) has curated replays with zero key — accurate and no extra code needed!). Document both.
   - Run: double-click **`start.bat`**, or run `npm start`, or `.\start.ps1` (`-NoOpen` flag supported). Explain `start.mjs` auto-runs `npm --prefix frontend ci` if `node_modules` missing and builds `dist` if stale, starts single uvicorn on `127.0.0.1:8741`, opens Edge `--app=` (fallback Chrome `--app=`, fallback default browser). Stop via `stop.bat` / `npm run stop` or Ctrl+C in console.
   - Verify-pack zero-spend check: `python -m backend.cli verify-pack core-72` → `72/72`.
   - Dev with hot reload: `npm run dev` → backend `8741` + Vite `5173` proxying `/api` and `/ws` (`http://localhost:5173`). Debug console at `/debug`, fixture preview at `/hud-preview`.
6. **Architecture diagram (Mermaid)** — paste exact block below (renders natively on GitHub):

   ````markdown
   ```mermaid
   flowchart LR
     subgraph Local["Local machine only (127.0.0.1:8741)"]
       UI["React HUD (Vite build)<br/>Zustand + pure reducer"] -->|REST /api| API["FastAPI server.py"]
       API -->|WebSocket /ws/runs/id| UI
       API --> MGR["EngineManager"]
       MGR --> ENG["RunEngine<br/>LPT planner + 10 lanes"]
       ENG --> LLM["OpenAI-compatible LLM client<br/>httpx SSE + AIMD 429 backoff"]
       ENG --> SB["AST guard + Windows Job Objects<br/>clean env (no API keys), timeout tree-kill"]
       SB --> PT["pytest subprocess<br/>JUnit XML per-test results"]
       ENG --> REC["RunRecorder WAL<br/>events.jsonl + artifacts"]
       REC -->|persist before broadcast| WS["WebSocket Hub"]
       WS --> UI
     end
     UI --> INS["Artifact Inspector<br/>code / diffs / pytest / cost"]
     API --> INS
     REC --> EXP["export.py + scrub.py<br/>fail-closed privacy audit + SHA-256"]
     EXP --> PUB["Static JSON + JSONL bundles<br/>in frontend/public/replays"]
     PUB --> PAGES["Cloudflare Pages ($0)<br/>static-replay mode (zero backend)"]
   ```
   ````
7. **`.env` configuration table:**
   Columns `Variable | Required | Default | Description` — rows `OPENROUTER_API_KEY`, `MOONSHOT_API_KEY`, `EXECUTOR_MODEL` (default from `config/models.json` set in P0), `ORCHESTRATOR_MODEL`, `RUN_BUDGET_USD` (`2.0`), `PORT` (`8741`), `VITE_REPO_URL` (`https://github.com/<owner>/ExitZero`), `PUBLIC_SITE_URL` (public pages.dev URL). Plus sub-table of **verified model IDs & prices** (from `PLAN.md` §1.3 table — real prices + warning OpenRouter prices vary by upstream provider so meter prefers `usage.cost`!) and **K3.2 Flash parameter gotchas** (`reasoning_effort` upstream default `max` — we send `low` explicitly; omit `temperature`; `max_tokens` vs `max_completion_tokens` handled by profiles; Moonshot direct docs sales-gate note as of Dec 26 2026 with links).
8. **Task pack `core-72` & determinism:** 18 stdlib tasks × 4 tests = 72 checks (table of 18 task IDs & tags — copy from `ARCHITECTURE.md` §4.3), `pack_hash` integrity (bench & baselines only compare matching `pack_hash`), why retries capped at 2, baseline math (`Sequential measured (1 lane)` real run vs `Σ task durations` labeled honestly).
9. **Local code execution & security boundaries:** sandbox features list (AST guard allowlist, single fixed `solution.py` filename, pristine tests re-copied each run & clean-room review, Job Object `KILL_ON_JOB_CLOSE` + memory/process caps + `TerminateJobObject`, secret-free minimal env, `127.0.0.1` bind, `TrustedHostMiddleware` + `Origin` checks + no CORS + strict Pydantic request bodies rejecting `base_url`/shell strings) + **explicit honest limitations paragraph** (not a hardened multi-tenant VM against determined adversarial bytecode escapes; only run curated packs / trusted specs locally; public site never executes code). Also mention `.env` keys never passed to subprocess env.
10. **Replay, export & scrubbing CLI:**
    - Commands (`python -m backend.cli run ...`, `export <run_id> --slug ... --featured`, `export-verify`, `python -m backend.cli list`).
    - Static bundle file layout (`replays/index.json`, `bench.json`, `site-config.json`, `<slug>/{manifest.json, events.jsonl, overview.json, tasks/*.json}`).
    - What scrubber strips (paths `C:\Users\...`, username, machine hostname, git name/email, env secret values, token patterns) and fail-closed audit behavior.
    - **Verify a replay yourself** instructions (download `events.jsonl` link or click link in post; run `certutil -hashfile events.jsonl SHA256` on Windows and compare to `provenance.exported_events_sha256` in `manifest.json` — exact match proves unaltered replay log!).
11. **Local replay & public static build:**
    - Local replay: in live app click `Replays` dropdown (select recorded run from `runs/`), or Replay Mode transport bar controls (`0.5x`, `1x`, `2x`, `4x`, `FIT 45s`, scrubber, `⏭ retry` jump).
    - Build static site locally & test zero-backend: `npm run build:static` then `python -m http.server 8090 --directory frontend/dist-static` → open `http://localhost:8090`.
    - Deploy to Cloudflare Pages (**manual user-approved step**): build command `cd frontend && npm ci && npm run build:static`, output `frontend/dist-static`, env `NODE_VERSION=24` and `VITE_REPO_URL=...` (also note pinned `npx wrangler@<pinned-version> pages deploy frontend/dist-static` Direct Upload alternative — never unpinned `@latest` — and `frontend/vercel.json` Vercel fallback).
12. **Testing & verification commands:** `python -m pytest tests -q`, `npm --prefix frontend run test`, `typecheck`, `scripts/e2e_check.mjs`, `scripts/check_public_tree.py`, cross-language reducer golden parity test explanation (Python & TS reducers checked against same fixture JSON).
13. **Optional learned router section (only include if `P5-T5` actually built & verified — else omit entirely, no "coming soon" vaporware):** methodology (`GroupKFold` by task ID, full-factorial counterfactual OOF evaluation, fixed `alpha` utility) and exact script-verified held-out numbers from `docs/router_report.json` with reproduction command.
14. **Credits, license & non-affiliation:** link to original X post & `@0xAIGOAT`, Moonshot AI K3.2 Flash tech blog, disclaimer ("Not affiliated with or endorsed by Moonshot AI, Kimi, or @0xAIGOAT. Original code, branding, and task suites; HUD layout inspired by a concept animation."). MIT license link.

---

## 8. Launch Runbook & Skeptic Response Playbook

### 8.1 Timeline (Day 7 — `P6-T5`)

> **Human-Only Gate:** Public `git push`, Cloudflare Pages deployment, and X/LinkedIn posting are **explicitly manual human steps**. An AI coding agent must stop after running local verification checks and never publish externally without explicit user confirmation.

**T-30 min — pre-flight gate (do not skip):**
1. Run `python -m pytest tests -q`, `npm --prefix frontend run test`, `python -m backend.cli export-verify`, `python scripts/check_public_tree.py` → all exit `0`.
2. Run `python scripts/launch_facts.py --check --site https://<project>.pages.dev` → exits `0` (prints per-post char counts all ≤280 and confirms README/post numbers match live public JSON).
3. Phone on **cellular data (Wi-Fi off)** + desktop incognito window:
   - Open `https://<project>.pages.dev` → hero autoplays (or press Play), click 3 hexagons → real code/pytest opens.
   - Open `https://github.com/<owner>/ExitZero` logged-out → repo **Public**, hero poster renders & links to `hero.mp4`, README quickstart & `.env.example` present, `v1.0.0` tag visible under tags.
4. Have ready locally to upload (never link local files — upload native MP4s):
   - `docs/media/hero.mp4` (40–60s)
   - `docs/media/side-by-side.mp4` (~35–52s)
   - `docs/media/public-replay.mp4` (20–30s)
5. Open `posts/x_thread.md` and `posts/linkedin.md` rendered copies side-by-side (ASCII clean, all `{{...}}` gone).

**T-0 — Post X thread (exact order):**
1. Post `1/` text + native upload `hero.mp4` (no URLs in `1/`). Verify video preview thumbnail looks sharp before hitting Post.
2. Immediately reply `2/` (public interactive deep link `{{PUBLIC_HERO_URL}}` + GitHub `{{REPO_URL}}` — plain text rendered by X as clickable links; if X link card takes 3–5s to render, that's fine).
3. Reply `3/` + native upload `side-by-side.mp4`.
4. Reply `4/` + native upload `public-replay.mp4`.
5. Reply `5/`, `6/`, `7/`, `8/` text in order (or `5/` with optional extra live clip if recorded).
6. Pin post `1/` to your profile (`...` menu → Pin to profile).

**T+5 min — Post LinkedIn:**
1. Create post → native video upload `docs/media/hero.mp4` (select `hero.mp4` — clean full-HUD video; LinkedIn processes HD in ~30–120s, wait for "HD processing" or video preview to appear before publishing).
2. Paste body from `posts/linkedin.md` (links included at bottom). Add alt-context first comment optional with `manifest.json` link (`{{MANIFEST_URL}}`) for technical readers who want raw metadata.
3. Add public replay URL (`{{PUBLIC_HERO_URL}}`) to LinkedIn profile **Featured** section (pin to Featured) — drives durable clicks after feed velocity slows.

**T+10 min — post-publish verification:**
- Open your own X thread and LinkedIn post from an **incognito (logged-out)** browser window (or second device):
  - Both native videos play inline (check X video didn't fail transcode — X sometimes takes 1–2 min to finish HD transcode; reload after 2 min).
  - Click `{{PUBLIC_HERO_URL}}` from X reply `2/` — opens public replay, loads fast, no login wall.
  - Click repo link — opens public GitHub repo.
- Save real post URLs into `docs/launch_urls.json` (`{"x_thread": "https://x.com/...", "linkedin": "https://www.linkedin.com/posts/..."}`) so we can reference/verify them in follow-ups.

**T+1h / T+6h / T+24h — monitoring & logging:**
- Record metrics in `docs/launch_metrics.md` table (`time`, `X impressions`, `X video views`, `X profile/link clicks`, `GitHub stars`, `LinkedIn impressions/reactions/comments`). Only real observed numbers.
- Spend 20–30 min in first hour replying to thoughtful questions (use playbook below — short, concrete, link-backed replies outperform essays).
- Optional Day+1 follow-up (only if genuine news): *"24 hours later: [real numbers] people watched, repo got [real stars]. Biggest surprise from running Flash models in parallel: [one real measured insight from `runs/` data, e.g. retry tail vs cache hit %]."* Never invent engagement numbers.

### 8.2 Canned honest replies for predictable skeptic questions (short, non-defensive, link-backed)

1. **"How do we know this isn't just another animation / video overlay?"**
   > Fair question - that's why the public link runs in your browser with no backend attached. Open DevTools Network -> WS: 0 WebSockets. Click any hexagon to open its real code, diff, and pytest output, or open `manifest.json` and download `events.jsonl`. On Windows run `certutil -hashfile events.jsonl SHA256` and compare it to `provenance.exported_events_sha256` in `manifest.json` - they match. Here is `manifest.json` for the run in the video: `{{MANIFEST_URL}}`

2. **"K3.2 Flash isn't on the public API - did you actually run it?"**
   (Pick truthful variant based on P0 results — **if K3.2 ran via OpenRouter:**)
   > Correct that Moonshot's own platform docs still say "contact sales" for `kimi-k3.2-flash`. I ran it via OpenRouter's `moonshotai/kimi-k3.2-flash` route (listed Dec 25, upstream `Moonshot AI`, $0.30/$1.20 per MTok). Every API call's `provider_request_id` is in the Inspector's Prompt & Cost tab. That can vary by account/region over time, so model IDs are env-configurable.
   (Variant **if hero used fallback model instead:**)
   > I didn't run K3.2 Flash for that clip - it ran on {{MODEL_LABEL}} (`{{MODEL_ID}}`). Moonshot's direct docs list K3.2 Flash API as sales-gated and OpenRouter access depends on availability, so I built the backend provider-agnostic: model IDs, base URLs, and effort params live in `config/models.json` and `.env`, and the HUD labels the actual model that ran.

3. **"Your speedup / comparison bars are made up."**
   > Never quote vendor slide numbers. Every bar comes from recorded runs on the same `core-72` pack hash. The sequential bar is either a real 1-lane run you can watch (`lane_count: 1` tagged `BASELINE` in the replay gallery) or explicitly labeled `sum of task durations`. Here is the baseline run replay: `{{PUBLIC_URL}}/?replay=<baseline-slug>` (or open Gallery -> baseline). And all 3 heats per model behind `bench` are in the gallery.

4. **"Letting an LLM write code on Windows is a security nightmare."**
   > That's why models never get a shell. They return one `solution.py` file; an AST guard blocks `os`, `subprocess`, `open`, `eval`, network imports, dunder attributes, and frame/code introspection escapes (`gi_frame`, `f_builtins`, `f_globals`, `tb_frame`, etc.) before anything runs; pytest runs in a fresh folder with API keys stripped from its environment under a Windows Job Object (fail-closed Job assignment, hard timeout, atomic process-tree kill, 512MB job & process memory cap, process count cap of 2, below-normal CPU priority). Passing code is then re-run in a fresh clean-room folder. Also strictly `127.0.0.1` bind only (never `0.0.0.0`), Host + Origin checks, path containment, React-only rendering with CSP, and the API never accepts base URLs or shell strings. Honest caveat in README: it's local-tool hardening for curated packs, not a multi-tenant cloud microVM.

5. **"Cherry-picked model winner."**
   > The hero replay is one selected run (labeled `REPLAY` when played from recording), not a model ranking. For model comparisons I ran n=3 heats per model back-to-back on the identical pack hash and plotted median verified checks and mean cost with `n=` shown on each bar - and all 9 heats are in the public gallery so you can watch every one, including failures. Scope of claim is `core-72`, not "which model is best at everything."

6. **"Why 10 lanes if rate limits throttle you?"**
   > Upstream concurrency cap is tunable and adapts down on HTTP 429 via AIMD + `Retry-After` backoff. When the limiter holds a lane, that lane honestly shows `queued` (and `llm_throttled` events appear in the run log) instead of pretending to run. On the single-upstream K3.2 Flash route on OpenRouter that's a real constraint we measured and handled rather than hid.

7. **(Stretch only) "Did your router overfit / leak test tasks into training?"**
   > Evaluation uses GroupKFold split by `task_id` so no held-out task's spec is ever in the training fold. Because we ran every task on all 3 models (full-factorial dataset), we know the true outcome of whichever model the router picks on held-out tasks - exact off-policy evaluation without importance weighting. Report is in `docs/router_report.json`.
