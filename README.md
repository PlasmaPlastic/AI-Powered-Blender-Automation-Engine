# Unlimited Blender Engine

**An AI-powered Blender automation engine that transforms natural-language instructions into live 3D scenes, continuously adding details through an iterative generation and self-repair loop.**

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10-blue?logo=python" alt="Python 3.10">
  <img src="https://img.shields.io/badge/Blender-4.5-orange?logo=blender" alt="Blender 4.5">
  <img src="https://img.shields.io/badge/Playwright-Chromium-green?logo=playwright" alt="Playwright">
  <img src="https://img.shields.io/badge/Platform-Windows-lightgrey?logo=windows" alt="Windows">
</p>

---

## Overview

Unlimited Blender Engine is an AI-driven 3D scene generation system that connects Gemini with Blender through browser automation and a local socket bridge.

Using Playwright, the engine interacts with the Gemini web interface, extracts generated Blender Python scripts, validates them, and executes them inside a running Blender instance.

Unlike conventional AI 3D workflows, the system constructs objects directly in the Blender viewport. **It does not rely on rendering or screenshot-based feedback.**

After the initial scene is generated, the engine analyzes the existing scene, requests additional details, and progressively expands the environment. If generated code fails validation or encounters a runtime error, the error is sent back to Gemini for automatic repair.

### Demonstration

<!-- Add a Blender viewport screenshot or demonstration GIF here -->

<p align="center">
  <i>Live procedural scene construction inside Blender.</i>
</p>

---

## Key Features

- **Live Viewport Construction** — Creates objects directly inside Blender, making each construction step visible in real time.
- **Automatic Code Repair** — Detects static validation errors and Blender runtime exceptions, then requests corrected code from Gemini.
- **Incremental Scene Generation** — Adds small groups of new details instead of rebuilding the entire environment.
- **Scene Awareness** — Reads existing object names, types, and locations to reduce unnecessary duplication.
- **Resume Support** — Detects an existing scene and continues the incremental generation process.
- **Browser Automation** — Uses Playwright to interact with Gemini through a persistent Chromium browser session.
- **Execution Logging** — Records accepted scripts, repair attempts, errors, and execution logs.
- **Single-File Architecture** — The main engine and its runtime-generated Blender bridge are managed through one Python file.

---

## System Architecture

```mermaid
flowchart TD
    A["Scene Description"] --> B["Gemini Web Interface"]
    B --> C["Playwright Automation"]
    C --> D["Extract Generated Python"]
    D --> E{"Static Validation"}

    E -->|Invalid| F["Generate Repair Request"]
    F --> B

    E -->|Valid| G["Local Socket Bridge"]
    G --> H["Blender Main Thread"]
    H --> I{"Execution Result"}

    I -->|Error| F
    I -->|Success| J["Scene Snapshot"]

    J --> K["Analyze Existing Objects"]
    K --> L["Generate Additional Details"]
    L --> B
```

### Generation Pipeline

**1. Initial Generation**

A master prompt defines the complete scene, including dimensions, coordinate systems, colors, materials, lighting, and camera configuration.

**2. Code Extraction**

Playwright monitors Gemini's web interface and extracts newly generated Python code blocks. A candidate is accepted only after its content stops changing across repeated checks.

**3. Static Validation**

The extracted code is parsed using Python's AST module and checked against predefined restrictions before execution.

**4. Live Execution**

Validated scripts are transmitted through a local socket bridge and executed on Blender's main thread.

**5. Incremental Improvement**

The engine retrieves a scene snapshot and asks Gemini to generate additional details that are not already present.

**6. Automatic Repair**

If validation or execution fails, the engine sends the error and relevant code context back to Gemini for correction.

---

## Example Scene

The current built-in scene prompt generates a miniature Korean convenience store called **행복슈퍼**.

The environment uses a collectible clay/resin aesthetic with an isometric composition and procedural geometry.

### Initial Environment

- One-story Korean convenience store.
- Display windows, glass entrance, and exterior lighting.
- Turquoise gable roof with corrugation details.
- Green-and-white striped awning.
- Three-dimensional Korean store signage.
- Leafy tree and cherry-blossom tree.
- Utility pole with curved electrical wires.
- Bench, miniature character, plants, and environmental props.
- Pastel-pink floor and background.
- Area lighting and a 70 mm camera.

### Incremental Details

Subsequent iterations can introduce additional elements, including:

- Milk crates and bottles.
- Outdoor menu boards.
- Hanging flower baskets.
- Decorative string lights.
- Poster frames.
- Stepping stones.
- Delivery carts.
- Price-tag cards.

Each iteration is designed to add a limited group of details while preserving the existing scene.

---

## Requirements

| Component | Requirement |
|---|---|
| Operating System | Windows |
| Python | 3.10 |
| Blender | 4.5 |
| Browser Automation | Playwright |
| Browser | Chromium |
| AI Backend | Gemini Web Interface |

**Important:** This project uses Gemini through its web interface, not the official Gemini API.

---

## Installation

### 1. Install Dependencies

```powershell
pip install playwright
playwright install chromium
```

### 2. Configure Paths

Open the main Python file and configure the paths according to your system.

You must set `PROJECT_DIR` yourself before running.

```python
BLENDER_EXE = r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"

PROJECT_DIR = Path(r"C:\YourFolder")
```

Replace `C:\YourFolder` with an existing directory or a location where the engine can create its working directory.

### 3. Launch

```powershell
python "Unlimited-Blender-Engine.py"
```

---

## Usage

After launching the engine:

1. If an existing Blender bridge is available, the engine attempts to reuse it. Otherwise, Blender is launched with the generated bridge script.
2. A Chromium window opens with the Gemini web interface.
3. Sign in manually if necessary.
4. Select **General** in Gemini.
5. Return to the terminal and press `ENTER`.
6. The engine begins generating the scene inside Blender.

### Controls

| Input | Action |
|---|---|
| `ENTER` | Start the generation process |
| `ENTER` | Continue an existing scene |
| `R + ENTER` | Rebuild the scene from scratch |
| `E + ENTER` | Request a controlled stop |

The engine does not automatically save `.blend` files. Save your scene manually inside Blender when needed.

---

## Project Structure

All runtime-generated files are stored under the configured `PROJECT_DIR`.

```text
Blender_Auto/
│
├── bridge/
│   └── blender_bridge.py
│
├── scripts/
│   ├── iteration_000001.py
│   └── iteration_000002_repair_000001.py
│
├── errors/
│   └── iteration_000002_repair_000001.txt
│
├── logs/
│   └── engine.log
│
└── gemini_profile/
```

**Security note:** Never commit `gemini_profile/` to version control. It contains persistent browser session information.

Recommended `.gitignore`:

```gitignore
Blender_Auto/
__pycache__/
*.pyc
.env
```

---

## Configuration

The main configuration constants are located near the beginning of the Python file.

| Constant | Default | Description |
|---|---|---|
| `BLENDER_EXE` | Blender 4.5 executable path | Blender installation location |
| `PROJECT_DIR` | User-defined | Root directory for generated files |
| `HOST` | `127.0.0.1` | Local socket bridge host |
| `PORT` | `47821` | Socket bridge port |
| `GEMINI_TIMEOUT` | `300` | Maximum wait time for Gemini responses |
| `BLENDER_START_TIMEOUT` | `60` | Maximum wait time for Blender bridge startup |
| `REPAIR_DELAY` | `1.0` | Delay between repair attempts |

To customize the generated environment, modify `MASTER_PROMPT` and the task list inside `build_improvement_prompt`.

---

## Technical Architecture

### 1. Blender Socket Bridge

Blender's Python API is not thread-safe. Therefore, the bridge separates network communication from Blender execution.

- A socket server thread receives incoming requests.
- Requests are placed in a queue.
- A `bpy.app.timers` callback processes the queue on Blender's main thread.
- Responses are returned through a length-prefixed JSON protocol.

The bridge supports two primary commands:

| Command | Description |
|---|---|
| `PING` | Returns Blender version and a scene snapshot |
| `EXECUTE` | Executes supplied Python code and returns execution status, traceback, and scene information |

### 2. Realtime Helpers

The engine injects helper functions before executing generated scripts.

| Helper | Function |
|---|---|
| `rt_link()` | Links objects into the scene and triggers a viewport update |
| `rt_redraw()` | Forces a viewport redraw |
| `rt_boolean()` | Performs a Boolean operation and removes the cutter object |

These helpers allow generated objects and geometry operations to become visible during construction.

### 3. Validation and Repair

Before execution, generated scripts undergo static validation.

The validation process includes:

- Checking for the required `import bpy` statement.
- Parsing the generated code using Python AST.
- Rejecting predefined prohibited patterns.
- Preventing scene-clearing operations in incremental iterations.
- Detecting Blender runtime exceptions.

When an error occurs, the engine packages the error message and failed code into a repair request.

**Note:** Static validation is not a security sandbox.

### 4. Scene Resume Detection

The engine checks whether an existing store scene is present.

The current detection logic uses:

- The existence of an object named `STORE_BODY`.
- A minimum scene object count.
- Existing `IMP_<n>_` object names to infer the next iteration number.

If the scene is recognized, the generation process can continue from its existing state.

---

## Safety and Security

This project executes AI-generated Python code inside Blender.

Although static validation helps prevent certain unwanted operations, it does not guarantee that generated code is safe.

Important considerations:

- Review generated scripts before executing untrusted code.
- The socket bridge listens on `127.0.0.1` and does not implement authentication.
- Do not expose or port-forward the bridge port.
- Keep browser session information outside version control.
- Run the engine only with Gemini sessions and prompts you control.

---

## Current Limitations

- **Windows-specific configuration:** Paths and optional font locations are configured for Windows.
- **Web interface dependency:** Changes to Gemini's web interface may break browser automation or code extraction.
- **Manual interaction:** Initial login and model selection require user interaction.
- **Fixed scene prompt:** The current implementation is built around a predefined Korean convenience-store environment.
- **Manual saving:** Blender scenes must be saved manually.
- **No execution sandbox:** Static validation does not isolate generated code from the host system.

---

## Future Development

Potential improvements include:

- User-defined scene descriptions.
- Configurable paths and runtime settings.
- Cross-platform support.
- Optional official Gemini API integration.
- More robust code validation and automated testing.
- Automatic `.blend` checkpoint saving.
- Configurable generation and repair limits.
- Support for multiple scene templates.

---

## License

MIT License

---

<p align="center">
  <b>Unlimited Blender Engine</b>
  <br>
  <i>Turning natural-language ideas into evolving 3D environments.</i>
</p>
