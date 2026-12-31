# MAGI — Unlimited Blender Engine

**An autonomous loop that turns a text brief into a live Blender diorama, then keeps adding detail until you tell it to stop.**

[Python](https://img.shields.io/badge/Python-3.10-blue)
[Blender](https://img.shields.io/badge/Blender-4.5-orange)
[Playwright](https://img.shields.io/badge/Playwright-Chromium-green)
[Platform](https://img.shields.io/badge/Platform-Windows-lightgrey)

MAGI drives the Gemini web UI with Playwright, extracts the Blender Python it writes, validates that code, and executes it inside a running Blender instance over a local socket bridge. The result appears directly in the Blender viewport — there is **no rendering and no screenshot capture** anywhere in the pipeline. After the first build, MAGI reads back a snapshot of the scene, asks for one small group of new details, and repeats. If the generated code fails validation or crashes in Blender, the error is sent back to Gemini for repair and the loop continues.

The built-in scene brief is a cute miniature Korean corner store (행복슈퍼) on an infinite pastel-pink void: clay/resin collectible style, isometric framing, procedural geometry only, no external assets.

<!-- TODO: Add a viewport screenshot or GIF here, e.g. ![MAGI diorama](docs/demo.png) -->

## Highlights

- **Live viewport construction** — objects appear in Blender as they are created, via injected `rt_link` / `rt_redraw` / `rt_boolean` helpers. No render step, no image feedback.
- **Self-repair loop** — static validation failures and Blender runtime tracebacks are packaged into a repair prompt and sent back automatically.
- **Incremental detailing** — after the initial build, each iteration adds only 2–5 new details (milk crates, string lights, an outdoor AC unit, guttering, …) instead of rebuilding the scene.
- **Scene awareness** — every improvement prompt includes a snapshot of existing object names, types, and locations, so Gemini can avoid duplicating what is already there.
- **Resume support** — if Blender already contains the store, MAGI detects it, infers the next iteration number from existing `IMP_<n>_` object names, and offers to continue where it left off.
- **Sign-in prompt handling** — a background watcher dismisses Gemini/Google "Not now" style prompts (English and Korean labels) so they do not block the loop.
- **Full audit trail** — every accepted script, repair attempt, error, and log line is saved to disk.
- **Single file** — the entire engine, including the Blender-side bridge script it generates at runtime, lives in one Python file.

## How it works

```mermaid
flowchart TD
    A[Master prompt:<br/>full store brief] --> B[Gemini web UI<br/>via Playwright]
    B --> C[Extract code from<br/>new &lt;pre&gt; blocks]
    C --> D{Static validation<br/>AST + forbidden patterns}
    D -- fail --> E[Repair prompt<br/>with error]
    E --> B
    D -- pass --> F[Socket bridge<br/>127.0.0.1:47821]
    F --> G[Blender main thread<br/>exec with rt_* helpers]
    G -- runtime error --> E
    G -- success --> H[Scene snapshot<br/>names / types / locations]
    H --> I[Improvement prompt:<br/>one small detail group]
    I --> B
```

1. **First build.** A detailed master prompt specifies the whole diorama: coordinate system (store front faces `-Y`, right side faces `+X`), exact dimensions, hex colors, materials, lighting, and camera. Gemini must return exactly one self-contained Blender Python script.
2. **Extraction.** MAGI watches the Gemini page for new `<pre>` code blocks created after the prompt was sent, and accepts a candidate only once it stops changing across repeated checks, so partially streamed code is never executed.
3. **Validation.** The candidate must contain `import bpy`, parse as valid Python, and avoid forbidden patterns (rendering, quitting Blender, `sys.exit`, `to_track_vec`, …). Incremental code is additionally forbidden from clearing the scene.
4. **Execution.** Valid code is sent to Blender through the bridge and executed on Blender's main thread with the realtime helpers injected, so construction is visible step by step in the viewport.
5. **Improvement.** MAGI requests a scene snapshot, then asks for one small, not-yet-present detail group under strict rules: under 90 lines, `IMP_<iteration>_` name prefix, duplicate checks before creating objects, no scene clearing, no rendering.
6. **Repair.** Any validation or runtime failure becomes a repair prompt containing the error and the failed code. The loop retries until it succeeds or you stop it.

## The scene it builds

**First build** — the complete diorama, specified down to coordinates and colors in the master prompt:

- One-story Korean corner store (2.2 × 1.9 × 1.5 m) with display window, glass door, side window, and wall lamp
- Turquoise gable roof with corrugation bump, ridge cap, rust patches, and rooftop succulents
- Green-and-white striped scalloped awning and a 3D "행복슈퍼" sign (uses the Windows Malgun Gothic font when available)
- A leafy tree, a cherry-blossom tree with scattered petals, and a utility pole with bevelled-curve wires
- Bench with a chibi clay character, plant pots, moss patches, cardboard box, newspaper, and a glossy puddle
- Pastel pink floor and world background (`#FFAEBE`) with no horizon line, three area lights, and a 70 mm camera for framing reference

**Later iterations** — one detail group at a time, chosen from a task list in the improvement prompt (milk crates with bottles, A-frame menu board, hanging flower baskets, string lights, poster frames, stepping stones, delivery cart, price-tag cards, and more), skipping anything already present in the snapshot.

## Requirements

| Requirement | Notes |
| --- | --- |
| Windows | Paths and the optional Korean font are Windows-specific as shipped |
| Python 3.10 | The version used during development |
| Blender 4.5 | The prompts target the Blender 4.5 API and Principled BSDF socket names |
| Playwright + Chromium | Drives the Gemini web UI |
| Gemini web access | Uses `gemini.google.com` in a visible browser window, **not** the Gemini API |

## Setup

Install Playwright and its Chromium build:

```powershell
pip install playwright
playwright install chromium
```

Then open `MAGI-Blender-Engine-FINAL-V2.py` and adjust the paths at the top of the file to match your machine. **You must set `PROJECT_DIR` yourself before running** — fill in your own folder after `C:\`:

```python
BLENDER_EXE = r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"
PROJECT_DIR = Path(r"C:\<your-folder>")   # <-- set this yourself
```

For example, `Path(r"C:\BlenderProjects")`. The working folder (`Magi_Blender_Auto`) will be created inside whatever folder you put there, so do not leave the `<your-folder>` placeholder in place.

## Usage

```powershell
python "MAGI-Blender-Engine-FINAL-V2.py"
```

What happens next:

1. If a MAGI bridge is already reachable, the open Blender instance is reused. Otherwise Blender is launched with the generated bridge script.
2. A Chromium window opens on Gemini with a persistent profile, so login state survives between runs. If you are not logged in, log in manually — MAGI waits up to 300 seconds for the message composer to appear.
3. **Select "General" in Gemini yourself**, then return to the terminal and press **ENTER**. MAGI deliberately does not click this for you.
4. If an existing store scene is detected in Blender, choose: **ENTER** to keep adding detail to it, or **R + ENTER** to delete it and rebuild from scratch.
5. Watch the diorama build in the Blender viewport. Iterations continue indefinitely.

### Controls

| Input | When | Effect |
| --- | --- | --- |
| **ENTER** | After selecting General in Gemini | Starts the engine |
| **ENTER** | Existing scene detected | Continues adding detail to the existing scene |
| **R + ENTER** | Existing scene detected | Rebuilds the store from scratch |
| **E + ENTER** | Any time after startup | Requests a stop; Blender stays open with the scene intact |

Stopping is cooperative: the stop flag is checked between stages, so a Gemini response or Blender execution already in progress may finish first. MAGI never saves a `.blend` file — save manually in Blender if you want to keep the scene.

## Generated files

Everything MAGI creates at runtime goes under `PROJECT_DIR`:

```text
Magi_Blender_Auto/
├── bridge/
│   └── blender_bridge.py      # Blender-side socket bridge, regenerated each run
├── scripts/
│   ├── iteration_000001.py    # accepted code for each iteration
│   └── iteration_000002_repair_000001.py
├── errors/
│   └── iteration_000002_repair_000001.txt   # error + failed code
├── logs/
│   └── engine.log
└── gemini_profile/            # persistent Chromium profile (login session)
```

> **Do not commit `gemini_profile/`** — it contains your browser session. A minimal `.gitignore`:
>
> ```gitignore
> Magi_Blender_Auto/
> __pycache__/
> ```

## Configuration

Constants at the top of the file:

| Constant | Default | Meaning |
| --- | --- | --- |
| `BLENDER_EXE` | `C:\Program Files\Blender Foundation\Blender 4.5\blender.exe` | Blender executable |
| `PROJECT_DIR` | — (set it yourself) | Root folder for all generated files; you must fill in your own path after `C:\` |
| `HOST` / `PORT` | `127.0.0.1` / `47821` | Blender bridge address |
| `GEMINI_TIMEOUT` | `300` | Seconds to wait for Gemini to return code |
| `BLENDER_START_TIMEOUT` | `60` | Seconds to wait for the bridge after launching Blender |
| `REPAIR_DELAY` | `1.0` | Pause before retrying a failed Gemini request |

To build a different scene, edit `MASTER_PROMPT` (the first-build brief) and the task list in `build_improvement_prompt`. Keep the coordinate-system and no-render rules if you want the improvement and repair prompts to stay consistent with the new brief.

## Architecture notes

### Blender bridge

Blender's Python API is not thread-safe, so the bridge splits work across two threads. A socket server thread accepts connections and queues requests; a `bpy.app.timers` callback drains the queue on Blender's main thread every 0.05 s and executes the code there. Messages are length-prefixed JSON (4-byte big-endian header) with two commands:

- `PING` — returns Blender version and a scene snapshot (object count, all names, and the last 60 objects with type and location)
- `EXECUTE` — runs the supplied code with the realtime helpers prepended, returning success or the full traceback, plus a fresh snapshot

### Realtime helpers

Injected before every execution, so generated code can use them without defining them:

| Helper | Purpose |
| --- | --- |
| `rt_link(obj, collection_name=None)` | Links a manually created object into the scene, redraws the viewport, and pauses briefly so the object visibly appears |
| `rt_redraw()` | Forces a viewport redraw (`redraw_timer`, with `tag_redraw` fallback) |
| `rt_boolean(target, cutter, 'DIFFERENCE')` | Applies an exact-solver boolean with a visible pause, then removes the cutter |

### Validation and repair

Validation is a static check, not a sandbox: `import bpy` must be present, the code must parse with `ast`, and patterns such as `bpy.ops.render.render`, `write_still`, `bpy.ops.wm.quit_blender`, `sys.exit(`, `os._exit(`, and `to_track_vec(` are rejected. Incremental iterations also may not combine `select_all` with `bpy.ops.object.delete`. Failures — static or runtime — are turned into repair prompts that include the error, the failed code (truncated), the iteration context, and Blender 4.5 API reminders. There is no maximum repair count; the loop runs until it succeeds or you press **E**.

### Resume detection

On startup MAGI runs a small check inside Blender: if an object named `STORE_BODY` exists and the scene has more than 20 objects, the store is considered present. The next iteration number is inferred from the highest existing `IMP_<n>_` prefix, passed back through a temporary hidden marker object, and the improvement loop continues from there.

## Safety notes

- MAGI **executes LLM-generated Python inside Blender** with full access to your system. The validation blocklist reduces accidents; it does not make untrusted code safe. Only run it with prompts and a Gemini session you control, and review saved scripts in `scripts/` if anything looks off.
- The bridge listens on `127.0.0.1` only, but it is unauthenticated: any local process can connect and execute code in Blender. Do not port-forward or otherwise expose port `47821`.
- Keep `gemini_profile/` out of version control, as noted above.

## Limitations

- **Windows-only as shipped** — Blender path, project path, and the optional Korean font path are hardcoded.
- **Web UI automation is inherently brittle** — code extraction depends on Gemini's page structure (`<pre>` blocks, composer selectors). A Gemini UI change can break extraction until the selectors are updated.
- **Manual steps remain** — login (first run) and selecting "General" are done by hand, by design.
- **One fixed scene brief** — the store, its improvement tasks, and the resume check (`STORE_BODY`) are baked into the prompts.
- **No built-in saving** — the scene lives in the open Blender instance until you save it yourself.

## Troubleshooting

| Symptom | Likely cause / fix |
| --- | --- |
| `Blender not found` | `BLENDER_EXE` does not match your install; fix the path at the top of the file |
| `Blender bridge did not start` | Port `47821` is already in use (another MAGI or Blender bridge instance), or Blender failed to launch |
| A second Blender window opens | The already-open Blender was not running the bridge, so MAGI launched its own instance |
| `Gemini composer not found` | Not logged in yet, or the page has not finished loading; log in in the Chromium window within the wait window |
| `Gemini did not return Blender Python code` | Gemini did not finish, returned no code block, or "General" was not selected; check the browser window |
| Existing scene is not detected | Resume requires `STORE_BODY` plus more than 20 objects in the bridge-connected Blender instance |

## Future work

- Move paths and timeouts to a config file or environment variables, and support macOS/Linux
- Optional official Gemini API backend alongside the web UI driver
- Accept a user-supplied scene brief from the command line instead of a fixed master prompt
- Cap repair attempts per iteration and add tests for validation and code extraction
- Optional `.blend` checkpoint saving after each successful iteration


