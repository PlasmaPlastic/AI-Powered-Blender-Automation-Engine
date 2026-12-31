import asyncio
import ast
import json
import re
import socket
import struct
import subprocess
import threading
import time
import textwrap
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright



BLENDER_EXE = r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe"
PROJECT_DIR = Path(r"C:\<your-folder>")   # <-- set this yourself
WORK_DIR = PROJECT_DIR / "Magi_Blender_Auto"
BRIDGE_DIR = WORK_DIR / "bridge"
SCRIPT_DIR = WORK_DIR / "scripts"
ERROR_DIR = WORK_DIR / "errors"
LOG_DIR = WORK_DIR / "logs"
GEMINI_PROFILE = WORK_DIR / "gemini_profile"
BRIDGE_SCRIPT = BRIDGE_DIR / "blender_bridge.py"

HOST = "127.0.0.1"
PORT = 47821
GEMINI_TIMEOUT = 300
BLENDER_START_TIMEOUT = 60
REPAIR_DELAY = 1.0

for d in [WORK_DIR, BRIDGE_DIR, SCRIPT_DIR, ERROR_DIR, LOG_DIR, GEMINI_PROFILE]:
    d.mkdir(parents=True, exist_ok=True)

STOP_EVENT = threading.Event()


def now_string():
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def log(msg):
    line = f"[{now_string()}] {msg}"
    print(line, flush=True)
    try:
        with open(LOG_DIR / "engine.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def save_text(path, content):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", errors="replace") as f:
        f.write(content)


# ============================================================
# STOP LISTENER
# ============================================================
def stop_listener():
    print("\n============================================================")
    print("MAGI STOP COMMAND: Type E + ENTER to stop")
    print("============================================================\n")
    while not STOP_EVENT.is_set():
        try:
            cmd = input("[MAGI] Command > ").strip().upper()
            if cmd == "E":
                log("E received. Stop requested.")
                STOP_EVENT.set()
                return
        except EOFError:
            return
        except Exception:
            time.sleep(0.5)


def start_stop_listener():
    t = threading.Thread(target=stop_listener, daemon=True)
    t.start()
    return t


def check_stop():
    if STOP_EVENT.is_set():
        raise KeyboardInterrupt("MAGI stopped by user.")


# ============================================================
# VIEWPORT CODE (렌더 대신 뷰포트만 맞춤)
# ============================================================
VIEWPORT_FRAME_CODE = r'''
import bpy, math
from mathutils import Euler

for window in bpy.context.window_manager.windows:
    for area in window.screen.areas:
        if area.type != "VIEW_3D":
            continue
        space = area.spaces.active
        space.shading.type = "MATERIAL"
        space.clip_start = 0.05
        space.clip_end = 100.0
        r3d = space.region_3d
        r3d.view_location = (0.0, 0.0, 0.8)
        r3d.view_distance = 6.8
        r3d.view_rotation = Euler(
            (math.radians(55), 0.0, math.radians(45)), "XYZ"
        ).to_quaternion()
        r3d.view_perspective = "PERSP"

bpy.context.view_layer.update()
'''

VIEWPORT_SHADE_CODE = r'''
import bpy

for window in bpy.context.window_manager.windows:
    for area in window.screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.shading.type = "MATERIAL"

bpy.context.view_layer.update()
'''


# ============================================================
# MASTER PROMPT (첫 빌드용)
# ============================================================
MASTER_PROMPT = r"""
You are the primary autonomous Blender 4.5 diorama designer.
Build the scene from this text description only, without any reference image.

OBJECTIVE:
Create a highly detailed cute miniature Korean corner store diorama on an
infinite pastel pink void. NOT realistic architecture. Kawaii clay / resin
collectible miniature, ultra soft, cozy, Studio Ghibli-like, tilt-shift mood.

STYLE:
miniature diorama, isometric, claymation, kawaii architecture, soft pastel,
rounded edges, chibi proportions, cozy, dreamlike, high detail.

COORDINATE SYSTEM - VERY IMPORTANT:
- Building center is world origin (0, 0, 0).
- FRONT of the store faces -Y.
- RIGHT side of the store faces +X.
- Camera is at (+X, -Y, +Z), looking at the front and right side.
- Do NOT put the door, awning, sign, pots, or bench on the +Y back side.

SCENE OVERVIEW:
- Tiny 1-story Korean super store at the center.
- Background and floor are the SAME solid pastel pink #FFAEBE. No horizon line.
- Floor is a huge plane 30 x 30 m at Z=0, named PINK_FLOOR.
- Building walls are 2.2 m wide (X) x 1.9 m deep (Y) x 1.5 m tall.
- Composition has lots of empty pink space around the diorama island.

REALTIME HELPERS ALREADY INJECTED AT RUNTIME:
- rt_link(obj, collection_name=None): use this instead of
  collection.objects.link(obj) for manually created objects.
- rt_redraw(): forces the viewport to redraw.
- rt_boolean(target, cutter, 'DIFFERENCE'): visible boolean carving.
- Call rt_redraw() after each major section: floor/building, roof, sign/awning,
  trees, props, bench/character, lights/camera.
- Do NOT redefine rt_link, rt_redraw, or rt_boolean.

MANDATORY TECHNICAL RULES:
- Start with: import bpy, math, random, mathutils
- random.seed(7)
- Clear the scene first:
  bpy.ops.object.select_all(action='SELECT')
  bpy.ops.object.delete()
  Then purge orphan meshes, curves, materials, lights, and cameras if safe.
- Build everything procedurally. No external assets except the optional
  Windows Korean font described below. No image textures. No downloads.
- Self-contained single script. Must work in Blender 4.5.
- Use real APIs only. Never use to_track_vec().
  For aiming cameras/lights use:
  direction = mathutils.Vector(target) - obj.location
  obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
- NEVER render. Never call bpy.ops.render.render().
  Never use write_still. Never save a file. Never quit Blender.
  Do not call sys.exit(), os._exit(), quit(), or exit().
- The user only views the result in the Blender viewport.

MATERIAL HELPER:
Write a helper that converts hex sRGB to linear color, creates/reuses a
material, enables nodes, and safely sets Principled BSDF sockets with .get().
Blender 4.5 socket names include:
"Base Color", "Roughness", "Metallic", "Alpha", "Transmission Weight",
"Subsurface Weight", "Subsurface Radius", "Emission Color", "Emission Strength".
Example pattern:
    bsdf = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    base = bsdf.inputs.get("Base Color")
    if base: base.default_value = (r, g, b, 1.0)
Most clay materials: Roughness 0.75-0.95, Subsurface Weight 0.10-0.22.

GEOMETRY HELPERS:
Write small helpers for named box, cylinder, cone, sphere, ico sphere,
flattened sphere, and torus creation. Helpers must:
- set obj.name
- assign material
- add a small Bevel modifier to boxes where appropriate
- shade smooth spheres/cylinders/cones
- return the object
For boxes made with primitive_cube_add(size=1), set obj.dimensions, then apply
scale safely with the object active and selected.

BUILDING:
1. Sidewalk slab:
   - Name SIDEWALK, box 2.6 x 2.3 x 0.08, center (0, -0.15, 0.04)
   - Color #EDE3D9, bevel 0.025.
2. Main house:
   - Name STORE_BODY, box 2.2 x 1.9 x 1.5, center (0, 0, 0.83)
     so its bottom sits on the sidewalk top at Z=0.08.
   - Color warm white #FFFEF9, Roughness 0.85, Subsurface Weight 0.15.
   - Bevel width 0.035, segments 3. Do NOT use Subdivision Surface on the
     main cube because it shrinks the building.
   - Optional subtle plaster bump: Noise Texture scale 8 into Bump node,
     Strength 0.08, Distance 0.01, connected to Principled Normal.
3. Front display window on -Y wall:
   - Center (-0.45, -0.97, 0.86), size 0.95 wide x 0.75 tall.
   - Wooden frame #8A5A3B, thickness 0.05, made from 4 thin boxes.
   - Glass box slightly behind frame, dark teal #23404A, Roughness 0.12,
     Metallic 0.05, Transmission Weight 0.45, Alpha 0.92.
   - Add 2 vertical mullions and 1 horizontal mullion.
   - Add a thin white diagonal highlight plane on the glass, Alpha 0.35.
   - Name the glass DISPLAY_WINDOW.
4. Front door on -Y wall, right part:
   - Center X=0.58, width 0.62, height 1.08, bottom at Z=0.08.
   - Wooden frame, glass upper panel, solid lower panel #7FB069 or wood.
   - Small round metal handle sphere at (0.82, -1.03, 0.62).
   - Name the main door object DOOR.
5. Right side window on +X wall:
   - Center (1.12, 0.18, 0.95), size 0.42 x 0.42 in Y/Z, thin in X.
   - Wooden frame, dark glass, cross mullions.
   - Name SIDE_WINDOW.
6. Small wall details:
   - Cream trim strip along the bottom of front and right walls.
   - Tiny round wall lamp beside the door, warm emissive #FFD98A.

ROOF:
- Gable roof, ridge running along X axis.
- Front roof slab: name ROOF_FRONT, box 2.8 x 1.38 x 0.07,
  center (0, -0.52, 1.76), rotation_euler X = +18 degrees.
- Back roof slab: name ROOF_BACK, box 2.8 x 1.38 x 0.07,
  center (0, 0.52, 1.76), rotation_euler X = -18 degrees.
- Roof color faded turquoise #5DBCB0, Roughness 0.55, Metallic 0.05.
- Corrugation bump: Wave Texture, wave_type='BANDS', bands_direction='X',
  Scale 22, into Bump node Strength 0.25, Distance 0.02, into Normal.
- Ridge cap: cylinder radius 0.055, length 2.86, axis along X,
  center (0, 0, 1.98), slightly darker turquoise.
- Gable triangles at X=-1.08 and X=+1.08:
  triangular prism thickness 0.06, base Y=-0.95..0.95 at Z=1.55,
  apex Y=0 at Z=1.94, warm white wall material.
  Create these as manual meshes and link them with rt_link().
- Rust patches: 5 flattened irregular boxes/ellipsoids lying just above the
  front and right-visible roof surface, color #8B5E3C and #A9714B,
  rotation matching the front roof slope, largest patch around
  (0.68, -0.55, 1.83), size about 0.75 x 0.5 x 0.018.
- Two tiny black plant pots on the roof near the ridge:
  cylinders diameter 0.13, height 0.11, at (-0.72, -0.18, 1.98)
  and (0.82, 0.16, 1.98), each with a small green succulent ico sphere.

AWNING:
- Above the front door and part of the display window.
- 7 stripe boxes side by side along X, total width about 1.3,
  center around X=0.42, Y=-1.20, Z=1.24.
- Each stripe: width 0.185, depth 0.52, thickness 0.04,
  rotation_euler X = +18 degrees so the front edge is lower.
- Alternate green #3CB371 and white #FFFFFF.
- Scalloped front edge: row of small flattened spheres along the lower
  front edge, alternating the same green and white.
- Two tiny dark metal support brackets from wall to awning front corners.
- Name one central stripe AWNING.

SIGNAGE:
- Sign board: name SIGN_BOARD, box 1.55 x 0.09 x 0.32,
  center (-0.05, -1.04, 1.40), green #2ECC71, bevel 0.02.
- White bottom stripe: thin box on the front lower edge.
- Small red square logo #E74C3C on the left front of the sign.
- 3D Korean text "행복슈퍼":
  Use bpy.ops.object.text_add.
  Location about (0.16, -1.10, 1.40), rotation_euler=(math.radians(90),0,0),
  align_x='CENTER', align_y='CENTER', size 0.19,
  extrude 0.025, bevel_depth 0.005.
  Material white #FFFFFF. If separate materials are difficult, all white is OK.
  Try to load a Korean font if it exists:
      import os
      font_path = r"C:\Windows\Fonts\malgun.ttf"
      if os.path.exists(font_path):
          text_obj.data.font = bpy.data.fonts.load(font_path)
  Wrap font loading in try/except.

TREES:
Tree A, green leafy, front-left:
- Position (-1.95, -0.70, 0).
- Trunk: tapered cone/cylinder height 1.8, bottom radius 0.075,
  top radius 0.045, brown #6D4C41, slight tilt.
- Foliage: 26 ico spheres, subdivision 1, radius 0.18-0.29,
  colors #7AC74F and #A8DF8E, clustered in an ellipsoid centered
  (-1.95, -0.70, 1.95), spread about X 0.75, Y 0.65, Z 0.65.
- Name trunk TREE_LEFT.

Tree B, cherry blossom, right-back:
- Position (1.60, 0.85, 0).
- Trunk height 2.2, same brown, slight tilt.
- Foliage: 32 ico spheres radius 0.16-0.27,
  colors #FFFEFE, #FFD1DC, #FFB7C5,
  clustered around (1.60, 0.85, 2.35), spread about 0.9.
- Name trunk TREE_CHERRY.
- Scatter 14 tiny petal planes 0.045 m around the cherry tree and on the
  ground, pink #FFC2D1, random rotation, Alpha 0.92.

UTILITY POLE:
- Position (-1.78, 0.55, 0), height 2.65, radius 0.04, wood #5D4037.
- Crossarm box near top, two white ceramic insulator cylinders.
- Small gray electrical box on the pole at Z=1.5.
- Black wires as bevelled curves, bevel_depth 0.008:
  one from pole top toward the store roof, one from pole top toward Tree A,
  one going out of frame to the left/back.
  Create curve data manually and link wire objects with rt_link().
- Name pole UTILITY_POLE.

GROUND DETAILS AND PROPS:
- Floor plane 30 x 30 at Z=0, pink #FFAEBE, Roughness 0.95.
- World background color also #FFAEBE, strength 0.9.
- 8 moss patches: flattened ico spheres, scale Z about 0.28,
  diameter 0.16-0.38, green #8BC34A, around the building, for example
  (-2.45,-1.25), (-1.55,-1.75), (2.25,-1.35), (0.45,-2.0),
  (-2.3,0.9), (2.35,0.55), (1.15,1.65), (-0.9,1.7).
- Front plant pots: 7 black pots diameter 0.13, height 0.16,
  Y=-1.22, X positions [-0.98,-0.72,-0.46,-0.20,0.06,1.02,1.26].
  Do not block the door path around X=0.35..0.82.
  Each pot gets a different tiny plant: cactus spheres, leafy ico spheres,
  aloe cones, or small pink flowers.
- Flattened cardboard box at (-1.28,-1.18,0.12), gray beige #CBBFA8,
  slight rotation.
- Tiny white newspaper plane at (-0.15,-1.48,0.085), slight rotation.
- Tiny puddle: flattened ellipse/cylinder at (0.48,-1.52,0.012),
  glossy pale blue #BFE7F2, Roughness 0.05, Alpha 0.75.

BENCH AND CHARACTER:
- Bench front-right: seat center (1.52,-0.92,0.38),
  seat box 0.68 x 0.30 x 0.06, light wood #D2B48C.
- Two legs, backrest slats behind the seat at Y about -0.75,
  backrest height up to Z=0.72.
- Name seat BENCH.
- Chibi clay person sitting on the bench facing -Y:
  Head sphere radius 0.115 at (1.52,-0.92,0.82), skin #FFDBAC.
  Hair: flattened dark sphere #2C2C2C on top/back of head,
  plus a small bun sphere behind at Y=-0.80, Z=0.94.
  Torso: capsule-like scaled sphere/cylinder at (1.52,-0.90,0.60),
  pink shirt #FF8A9D.
  Thighs: two short horizontal cylinders pointing toward -Y,
  beige pants #F5E6C8.
  Lower legs: two vertical cylinders dangling down from the seat edge.
  Shoes: two small white/pink spheres.
  No detailed face; optionally two tiny dark eye spheres on the -Y face.
- Name head CHARACTER_HEAD.

LIGHTING:
- Key Area Light: size 5, power 900, color #FFF6E5,
  location (3.5,-3.5,4.2), aimed at (0,0,0.8).
- Fill Area Light: size 3, power 380, color #FFD6E8,
  location (-3.2,-2.6,3.0), aimed at (0,0,0.8).
- Rim Area Light: size 2, power 260, color #FFFFFF,
  location (0,3.0,3.6), aimed at (0,0,0.9).
- Create light objects manually and link with rt_link().

CAMERA:
- Camera location (4.0,-4.0,3.2), target (0,0,0.8).
- Lens 70 mm. Set scene.camera to this camera.
- Camera is only for framing reference; do NOT render.

FINAL CHECKS INSIDE THE SCRIPT:
- Call bpy.context.view_layer.update() at the end.
- Call rt_redraw() at the end.
- Print "[MAGI] STORE BUILD COMPLETE" at the end.

OUTPUT RULE:
Return exactly ONE complete Blender Python script inside exactly ONE Python
fenced code block. No explanations, no extra text, only executable Python.
"""



def build_improvement_prompt(previous_code, iteration, snapshot):
    return f"""
You are MAGI realtime incremental builder. ITERATION {iteration}

IMPORTANT: This is NOT a full rebuild. The Korean corner store diorama
already exists in Blender. The front of the store faces -Y.
The right side faces +X. Camera/viewport sees front (-Y) and right (+X).

Add only ONE small group of 2-5 visible details. Do NOT recreate the store.
Do NOT clear the scene. Do NOT delete existing objects.
Do NOT render. Do NOT save a file.

Current scene snapshot:
{json.dumps(snapshot, ensure_ascii=False, indent=2)}

Realtime helpers are already injected:
- rt_link(obj, collection_name=None) for manually created objects
- rt_redraw() to force viewport redraw
- rt_boolean(target, cutter, 'DIFFERENCE') for visible carving

Pick ONE task that is not already present in the snapshot names:
- milk crates with tiny bottles beside the front door, around X=1.05, Y=-1.25
- A-frame menu board front-left, around X=-1.35, Y=-1.45, with colored rectangles
- hanging flower baskets under the awning front edge
- gutter along the front roof edge plus a downspout at the right corner
- outdoor AC unit on the right wall (+X) with fan grill and pipe
- string lights under the awning: curve plus small warm emissive spheres
- poster frames with pastel rectangles on the front wall beside the window
- trash bin and recycling crate beside the right wall
- roof ridge tiles: row of small half-cylinder-like cylinders along the ridge
- stepping stones from the door toward -Y plus small drain grate boxes
- wooden delivery cart or stacked cardboard boxes beside the right wall
- small price-tag cards and product boxes in front of the display window

Rules:
- Start with: import bpy, math, random
- random.seed({iteration * 101})
- Keep code under 90 lines.
- Prefix every new object name with IMP_{iteration}_
- Before creating an object, check bpy.data.objects.get(name).
  If it already exists, skip it or use a different suffix.
- Use safe Principled BSDF socket access with .get().
  Blender 4.5 names: "Base Color", "Roughness", "Metallic", "Alpha",
  "Transmission Weight", "Subsurface Weight", "Emission Color",
  "Emission Strength".
- Convert hex colors approximately to linear values.
- For manually created objects, link with rt_link(obj).
- Call rt_redraw() after each object or small group so the user sees it appear.
- Use rt_boolean only if the target object clearly exists in the snapshot
  and the cutter overlaps it. Otherwise do not use boolean.
- End with bpy.context.view_layer.update() and rt_redraw().
- Print "[MAGI] IMPROVEMENT {iteration} COMPLETE" at the end.

Return exactly ONE Python fenced code block. No explanations.

PREVIOUS CODE (reference only, do not rebuild it):
{previous_code[:4000]}
"""


def build_repair_prompt(failed_code, error_message, repair_attempt, iteration):
    clear_rule = (
        "This is iteration 1, so clearing and rebuilding the full store is allowed."
        if iteration == 1
        else "This is an incremental iteration. Do NOT clear the scene and do NOT delete existing store objects."
    )
    return f"""
You are repairing Blender 4.5 Python code.

Iteration: {iteration}
Repair attempt: {repair_attempt}

RUNTIME OR VALIDATION ERROR:
{error_message}

FAILED CODE:
{failed_code[:7000]}

Fix it using real Blender 4.5 APIs only.
{clear_rule}
The store front faces -Y and the right side faces +X.
Realtime helpers rt_link, rt_redraw, and rt_boolean are injected at runtime.
If the error says one of them is not defined, keep using it; do not redefine it
unless the failed code itself must define a local fallback.
For aiming use to_track_quat('-Z', 'Y'), never to_track_vec.
For Principled BSDF sockets use safe .get() access.
Blender 4.5 socket names include "Base Color", "Roughness", "Metallic",
"Alpha", "Transmission Weight", "Subsurface Weight", "Emission Color",
and "Emission Strength".
NEVER render. Never call bpy.ops.render.render(). Never save a file.
Never quit Blender. Never call sys.exit() or os._exit().

Return the complete corrected script inside exactly ONE Python fenced code
block. No explanations.
"""


# ============================================================
# BLENDER BRIDGE
# ============================================================
def create_bridge_script():
    bridge_code = r'''
import bpy
import socket
import struct
import threading
import queue
import json
import traceback
import time

HOST = "127.0.0.1"
PORT = 47821
TASK_QUEUE = queue.Queue()

def recv_exact(conn, n):
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("disconnected")
        buf += chunk
    return buf

def send_packet(conn, data):
    raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
    conn.sendall(struct.pack("!I", len(raw)) + raw)

def receive_packet(conn):
    header = recv_exact(conn, 4)
    length = struct.unpack("!I", header)[0]
    if length > 20000000:
        raise ValueError("packet too large: " + str(length))
    payload = recv_exact(conn, length)
    return json.loads(payload.decode("utf-8"))

REALTIME_HELPERS = """
import bpy, time, math, mathutils

def rt_redraw():
    try:
        bpy.context.view_layer.update()
    except Exception:
        pass
    try:
        bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)
    except Exception:
        try:
            for window in bpy.context.window_manager.windows:
                for area in window.screen.areas:
                    try:
                        area.tag_redraw()
                    except Exception:
                        pass
        except Exception:
            pass

def rt_link(obj, collection_name=None):
    try:
        col = None
        if collection_name:
            col = bpy.data.collections.get(collection_name)
        if col is None:
            col = bpy.context.scene.collection
        if col.objects.get(obj.name) is None:
            col.objects.link(obj)
    except Exception:
        try:
            if bpy.context.scene.collection.objects.get(obj.name) is None:
                bpy.context.scene.collection.objects.link(obj)
        except Exception:
            pass
    rt_redraw()
    time.sleep(0.05)
    return obj

def rt_boolean(target, cutter, operation='DIFFERENCE'):
    if not target or not cutter:
        return target
    try:
        if bpy.context.object and bpy.context.object.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        pass
    try:
        mod = target.modifiers.new(name="RT_Bool", type='BOOLEAN')
        mod.operation = operation
        mod.object = cutter
        try:
            mod.solver = 'EXACT'
        except Exception:
            pass
        cutter.display_type = 'WIRE'
        cutter.hide_render = True
        bpy.ops.object.select_all(action='DESELECT')
        target.select_set(True)
        bpy.context.view_layer.objects.active = target
        rt_redraw()
        time.sleep(0.18)
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception as e:
        print("[MAGI] boolean failed: " + str(e))
    try:
        bpy.data.objects.remove(cutter, do_unlink=True)
    except Exception:
        pass
    rt_redraw()
    return target
"""

def snapshot():
    objs = []
    for o in bpy.context.scene.objects:
        try:
            objs.append({
                "name": o.name,
                "type": o.type,
                "loc": [round(float(v), 2) for v in o.location],
            })
        except Exception:
            pass
    return {
        "count": len(objs),
        "names": [o["name"] for o in objs],
        "objects": objs[-60:],
    }

def process_tasks():
    while True:
        try:
            task = TASK_QUEUE.get_nowait()
        except queue.Empty:
            break
        conn = task["conn"]
        req = task["request"]
        try:
            cmd = req.get("command")
            if cmd == "PING":
                send_packet(conn, {
                    "ok": True,
                    "message": "BLENDER_READY",
                    "version": bpy.app.version_string,
                    "snapshot": snapshot(),
                })
            elif cmd == "EXECUTE":
                code = req.get("code", "")
                full = REALTIME_HELPERS + "\n" + code
                ns = {"bpy": bpy, "time": time, "__name__": "__main__"}
                try:
                    compiled = compile(full, "<MAGI>", "exec")
                    exec(compiled, ns, ns)
                    bpy.context.view_layer.update()
                    send_packet(conn, {"ok": True, "snapshot": snapshot()})
                except Exception as exc:
                    send_packet(conn, {
                        "ok": False,
                        "error": str(exc),
                        "traceback": traceback.format_exc(),
                        "snapshot": snapshot(),
                    })
            else:
                send_packet(conn, {"ok": False, "error": "Unknown command"})
        except Exception as exc:
            try:
                send_packet(conn, {
                    "ok": False,
                    "error": str(exc),
                    "traceback": traceback.format_exc(),
                })
            except Exception:
                pass
        finally:
            try:
                conn.close()
            except Exception:
                pass
    return 0.05

def client_thread(conn):
    try:
        req = receive_packet(conn)
        TASK_QUEUE.put({"conn": conn, "request": req})
    except Exception as e:
        print("[MAGI] recv error " + str(e), flush=True)
        try:
            conn.close()
        except Exception:
            pass

def server_thread():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((HOST, PORT))
    s.listen(16)
    print("[MAGI] LIVE BLENDER BRIDGE READY " + HOST + ":" + str(PORT), flush=True)
    while True:
        try:
            c, _addr = s.accept()
            threading.Thread(target=client_thread, args=(c,), daemon=True).start()
        except Exception:
            time.sleep(0.1)

try:
    bpy.app.timers.register(process_tasks, first_interval=0.05, persistent=True)
except Exception:
    pass

threading.Thread(target=server_thread, daemon=True).start()
print("[MAGI] LIVE BLENDER BRIDGE READY", flush=True)
'''
    save_text(BRIDGE_SCRIPT, bridge_code)


# ============================================================
# BLENDER CONTROL
# ============================================================
def launch_blender():
    p = Path(BLENDER_EXE)
    if not p.exists():
        raise FileNotFoundError(f"Blender not found: {BLENDER_EXE}")
    log("Starting Blender 4.5...")
    return subprocess.Popen(
        [BLENDER_EXE, "--python", str(BRIDGE_SCRIPT)],
        cwd=str(WORK_DIR),
    )


def recv_exact_sock(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Blender disconnected")
        buf += chunk
    return buf


def blender_command(cmd_dict, timeout=300):
    raw = json.dumps(cmd_dict, ensure_ascii=False).encode("utf-8")
    payload = struct.pack("!I", len(raw)) + raw
    with socket.create_connection((HOST, PORT), timeout=10) as sock:
        sock.settimeout(timeout)
        sock.sendall(payload)
        header = recv_exact_sock(sock, 4)
        length = struct.unpack("!I", header)[0]
        data = recv_exact_sock(sock, length)
    return json.loads(data.decode("utf-8", errors="replace"))


def blender_ping():
    try:
        r = blender_command({"command": "PING"}, timeout=5)
        return r.get("ok") is True
    except Exception:
        return False


def wait_for_blender():
    log("Waiting for Blender live bridge...")
    start = time.time()
    while time.time() - start < BLENDER_START_TIMEOUT:
        check_stop()
        if blender_ping():
            log("Blender live bridge connected.")
            return
        time.sleep(1)
    raise TimeoutError("Blender bridge did not start.")


def execute_in_blender(code):
    check_stop()
    r = blender_command({"command": "EXECUTE", "code": code}, timeout=300)
    if not r.get("ok"):
        raise RuntimeError(
            r.get("error", "Unknown Blender error")
            + "\n"
            + r.get("traceback", "")
        )
    return r

# ============================================================
# RESUME EXISTING SCENE
# ============================================================
RESUME_CHECK_CODE = r"""
import bpy, re

names = [o.name for o in bpy.context.scene.objects]

for o in list(bpy.context.scene.objects):
    if o.name.startswith("MAGI_RESUME_MARKER"):
        bpy.data.objects.remove(o, do_unlink=True)

if "STORE_BODY" in names and len(names) > 20:
    max_imp = 1
    for name in names:
        m = re.match(r"IMP_(\d+)_", name)
        if m:
            max_imp = max(max_imp, int(m.group(1)))
    marker = bpy.data.objects.new(
        "MAGI_RESUME_MARKER_" + str(max_imp + 1), None
    )
    bpy.context.scene.collection.objects.link(marker)
    marker.hide_viewport = True
    marker.hide_render = True
"""

RESUME_CLEANUP_CODE = r"""
import bpy

for o in list(bpy.context.scene.objects):
    if o.name.startswith("MAGI_RESUME_MARKER"):
        bpy.data.objects.remove(o, do_unlink=True)
"""


def detect_existing_store():
    """Return (exists, next_iteration, snapshot)."""
    try:
        result = execute_in_blender(RESUME_CHECK_CODE)
    except Exception as e:
        log(f"Existing scene check failed: {e}")
        return False, 2, {}

    snap = result.get("snapshot", {}) or {}
    names = set()
    if isinstance(snap.get("names"), list):
        names.update(n for n in snap["names"] if isinstance(n, str))
    for key in ("objects", "objs"):
        for o in snap.get(key, []) or []:
            if isinstance(o, dict):
                name = o.get("name") or o.get("n")
                if isinstance(name, str):
                    names.add(name)

    markers = [
        n for n in names if n.startswith("MAGI_RESUME_MARKER_")
    ]
    if not markers:
        return False, 2, snap

    next_iteration = 2
    try:
        next_iteration = int(markers[0].rsplit("_", 1)[-1])
    except Exception:
        pass

    try:
        execute_in_blender(RESUME_CLEANUP_CODE)
    except Exception:
        pass

    try:
        snap = blender_command(
            {"command": "PING"}, timeout=10
        ).get("snapshot", snap)
    except Exception:
        pass

    return True, next_iteration, snap


# ============================================================
# VALIDATION / CODE EXTRACTION
# ============================================================
def validate_python(code, allow_scene_clear=True):
    if not code:
        return False, "Empty code"
    code = code.strip()
    if "import bpy" not in code:
        return False, "Missing import bpy"

    forbidden = [
        "sys.exit(",
        "os._exit(",
        "bpy.ops.wm.quit_blender(",
        "bpy.ops.render.render",
        "bpy.ops.render.opengl",
        "write_still",
        "to_track_vec(",
    ]
    for pat in forbidden:
        if pat in code:
            return False, f"Forbidden pattern: {pat}"

    if not allow_scene_clear:
        if "select_all" in code and "bpy.ops.object.delete" in code:
            return False, "Incremental code must not clear the scene"

    try:
        ast.parse(code)
    except SyntaxError as e:
        return False, f"SyntaxError: {e}"

    return True, "OK"


def clean_code(code):
    if not code:
        return None
    code = code.replace("\ufeff", "").strip()
    if code.startswith("```"):
        lines = code.splitlines()
        if len(lines) >= 2:
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        code = "\n".join(lines)
    return textwrap.dedent(code).strip()


def code_from_pre_text(text):
    if not text:
        return None
    text = re.sub(r"^```(?:python|py)?\s*", "", text.strip(), flags=re.I)
    text = re.sub(r"\s*```\s*$", "", text)
    cand = clean_code(text)
    if not cand or "import bpy" not in cand:
        return None
    try:
        ast.parse(cand)
    except SyntaxError:
        return None
    return cand


async def extract_code_from_dom(page, prev_count):
    try:
        pres = page.locator("pre")
        cnt = await pres.count()
        if cnt == 0:
            return None
        # Only look at code blocks created after this prompt was sent.
        for idx in range(cnt - 1, prev_count - 1, -1):
            try:
                el = pres.nth(idx)
                if not await el.is_visible():
                    continue
                txt = await el.inner_text()
                cand = code_from_pre_text(txt)
                if cand:
                    return cand
            except Exception:
                pass
    except Exception:
        pass
    return None


# ============================================================
# GEMINI
# ============================================================
async def find_composer(page):
    for sel in ["textarea", "div[contenteditable='true']", "[role='textbox']"]:
        try:
            loc = page.locator(sel)
            cnt = await loc.count()
            for i in range(cnt):
                el = loc.nth(i)
                if await el.is_visible():
                    return el
        except Exception:
            pass
    return None



SIGNIN_DISMISS_LABELS = [
    "not now",
    "no thanks",
    "dismiss",
    "나중에",
    "지금은 안 함",
    "지금 안 함",
    "건너뛰기",
]


async def dismiss_signin_prompts(page):
    """Click an exact Not now / dismiss button if one is visible."""
    script = """
    (labels) => {
        const wanted = new Set(labels);
        const elements = document.querySelectorAll(
            'button, [role="button"], a'
        );
        for (const el of elements) {
            const raw = (
                el.innerText ||
                el.textContent ||
                el.getAttribute('aria-label') ||
                ''
            );
            const text = raw.trim().replace(/\s+/g, ' ').toLowerCase();
            if (!wanted.has(text)) continue;
            const rect = el.getBoundingClientRect();
            const style = window.getComputedStyle(el);
            if (
                rect.width <= 0 ||
                rect.height <= 0 ||
                style.display === 'none' ||
                style.visibility === 'hidden'
            ) continue;
            el.click();
            return text;
        }
        return null;
    }
    """
    for frame in list(page.frames):
        try:
            clicked = await frame.evaluate(script, SIGNIN_DISMISS_LABELS)
        except Exception:
            continue
        if clicked:
            return clicked
    return None


async def signin_prompt_watcher(context):
    """Keep dismissing Gemini/Google sign-in prompts automatically."""
    last_log = 0.0
    while not STOP_EVENT.is_set():
        try:
            for page in list(context.pages):
                clicked = await dismiss_signin_prompts(page)
                if clicked:
                    if time.time() - last_log > 5:
                        log(
                            "Gemini sign-in prompt auto-dismissed: "
                            + str(clicked)
                        )
                        last_log = time.time()
                    break
        except asyncio.CancelledError:
            raise
        except Exception:
            pass
        await asyncio.sleep(1)


async def get_gemini_page(context):
    for p in context.pages:
        try:
            if "gemini.google.com" in p.url:
                return p
        except Exception:
            pass
    page = await context.new_page()
    await page.goto(
        "https://gemini.google.com/app",
        wait_until="domcontentloaded",
        timeout=60000,
    )
    await asyncio.sleep(5)
    return page


async def wait_for_manual_general(page):
    comp = await find_composer(page)
    if comp is None:
        raise RuntimeError("Gemini composer not found")
    print("\n============================================================")
    print("GEMINI READY")
    print("1. Go to Gemini browser")
    print("2. Select General manually")
    print("3. Return here and press ENTER")
    print("MAGI will NOT click General automatically")
    print("============================================================\n")
    await asyncio.to_thread(
        input, "[MAGI] Press ENTER after selecting General: "
    )
    log("Manual General confirmation received.")


async def ensure_gemini_ready(page):
    comp = await find_composer(page)
    if comp is None:
        log("Gemini composer not found, waiting up to 300s for login")
        start = time.time()
        while time.time() - start < 300:
            check_stop()
            comp = await find_composer(page)
            if comp:
                break
            await asyncio.sleep(2)
    if comp is None:
        raise TimeoutError("Gemini not ready")
    await wait_for_manual_general(page)


async def send_gemini_message(page, message):
    check_stop()
    comp = await find_composer(page)
    if comp is None:
        raise RuntimeError("Gemini composer not found")
    await comp.click()
    try:
        await page.keyboard.press("Control+A")
        await page.keyboard.press("Backspace")
    except Exception:
        pass
    await page.keyboard.insert_text(message)
    await asyncio.sleep(0.5)
    await page.keyboard.press("Enter")
    log("Prompt sent to Gemini.")
    await asyncio.sleep(2)


async def wait_for_new_code(page, prev_count):
    start = time.time()
    last = None
    stable = 0
    while time.time() - start < GEMINI_TIMEOUT:
        check_stop()
        cand = await extract_code_from_dom(page, prev_count)
        if cand:
            if cand == last:
                stable += 1
            else:
                last = cand
                stable = 0
            if stable >= 3:
                return cand
        await asyncio.sleep(2)
    raise TimeoutError("Gemini did not return Blender Python code.")


async def request_code(page, prompt):
    check_stop()
    try:
        prev = await page.locator("pre").count()
    except Exception:
        prev = 0
    await send_gemini_message(page, prompt)
    return await wait_for_new_code(page, prev)


async def request_valid_code(page, prompt, allow_scene_clear, iteration):
    repair_attempt = 0
    current_prompt = prompt
    while not STOP_EVENT.is_set():
        check_stop()
        try:
            cand = await request_code(page, current_prompt)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            log(f"Gemini request failed: {e}")
            await asyncio.sleep(REPAIR_DELAY)
            continue

        ok, reason = validate_python(
            cand, allow_scene_clear=allow_scene_clear
        )
        if ok:
            return cand

        repair_attempt += 1
        log(f"Static validation failed: {reason}")
        current_prompt = build_repair_prompt(
            cand, reason, repair_attempt, iteration
        )

    raise KeyboardInterrupt("MAGI stopped by user.")


def save_script(iteration, code, suffix=""):
    fname = f"iteration_{str(iteration).zfill(6)}{suffix}.py"
    path = SCRIPT_DIR / fname
    save_text(path, code)
    return path


def save_error(iteration, repair_attempt, error, code):
    fname = (
        f"iteration_{str(iteration).zfill(6)}"
        f"_repair_{str(repair_attempt).zfill(6)}.txt"
    )
    path = ERROR_DIR / fname
    content = (
        f"ITERATION {iteration}\n"
        f"REPAIR {repair_attempt}\n"
        f"ERROR\n{error}\n\n"
        f"FAILED CODE\n{code}"
    )
    save_text(path, content)


# ============================================================
# MAIN
# ============================================================
async def main():
    check_stop()
    if not Path(BLENDER_EXE).exists():
        raise FileNotFoundError(f"Blender not found: {BLENDER_EXE}")

    create_bridge_script()

    log("")
    log("============================================================")
    log("MAGI UNLIMITED BLENDER ENGINE - FINAL")
    log("============================================================")
    log("RENDER: OFF | CAPTURE: OFF | VIEWPORT ONLY | STOP: E")
    log("GENERAL: MANUAL | FIRST BUILD: STORE | THEN: INCREMENTAL")
    log("")

    blender_process = None
    if blender_ping():
        log("Existing Blender bridge found. Reusing open Blender.")
    else:
        blender_process = launch_blender()
        wait_for_blender()

    async with async_playwright() as playwright:
        context = await playwright.chromium.launch_persistent_context(
            user_data_dir=str(GEMINI_PROFILE),
            headless=False,
            viewport={"width": 1400, "height": 1000},
        )
        signin_watcher = None
        try:
            page = await get_gemini_page(context)
            signin_watcher = asyncio.create_task(
                signin_prompt_watcher(context)
            )
            await ensure_gemini_ready(page)

            current_code = None
            iteration = 1
            resume_prompt = None
            resume_iteration = 2

            existing_store, resume_iteration, resume_snapshot = (
                detect_existing_store()
            )
            if existing_store:
                print("")
                print("============================================================")
                print("EXISTING STORE SCENE DETECTED IN BLENDER")
                print("ENTER = continue adding to the existing scene")
                print("R + ENTER = delete it and rebuild from scratch")
                print("============================================================")
                choice = await asyncio.to_thread(
                    input,
                    "[MAGI] ENTER=continue existing, R=rebuild: ",
                )
                if choice.strip().upper() != "R":
                    log(
                        "Continuing existing scene from iteration "
                        + str(resume_iteration)
                    )
                    resume_prompt = build_improvement_prompt(
                        "# Resumed existing store scene.\nimport bpy\n",
                        resume_iteration,
                        resume_snapshot,
                    )
                    iteration = resume_iteration
                else:
                    log("Rebuilding from scratch by user choice.")

            # Start E-stop listener only after the resume choice input,
            # so two input() calls never compete for the keyboard.
            start_stop_listener()

            if resume_prompt is not None:
                current_code = await request_valid_code(
                    page,
                    resume_prompt,
                    allow_scene_clear=False,
                    iteration=resume_iteration,
                )

            if current_code is None:
                log("Requesting initial Blender design...")
                current_code = await request_valid_code(
                    page,
                    MASTER_PROMPT,
                    allow_scene_clear=True,
                    iteration=1,
                )
                log("Initial code accepted.")
                iteration = 1
            while not STOP_EVENT.is_set():
                check_stop()
                log("")
                log("============================================================")
                log(f"ITERATION {iteration}")
                log("============================================================")

                sp = save_script(iteration, current_code)
                log(f"Script saved: {sp}")

                repair_attempt = 0
                while not STOP_EVENT.is_set():
                    check_stop()
                    try:
                        log("Executing Blender code...")
                        execute_in_blender(current_code)
                        log("Blender execution SUCCESS.")
                        break
                    except KeyboardInterrupt:
                        raise
                    except Exception as exc:
                        repair_attempt += 1
                        err = str(exc)
                        log(
                            f"BLENDER ERROR Repair {repair_attempt}: "
                            f"{err[:500]}"
                        )
                        save_error(
                            iteration, repair_attempt, err, current_code
                        )
                        check_stop()
                        repair_prompt = build_repair_prompt(
                            current_code, err, repair_attempt, iteration
                        )
                        current_code = await request_valid_code(
                            page,
                            repair_prompt,
                            allow_scene_clear=(iteration == 1),
                            iteration=iteration,
                        )
                        rp_path = save_script(
                            iteration,
                            current_code,
                            f"_repair_{str(repair_attempt).zfill(6)}",
                        )
                        log(f"Repaired script saved: {rp_path}")

                if STOP_EVENT.is_set():
                    break

                # 렌더/캡쳐 없이 뷰포트만 보기 좋게 맞춤
                try:
                    if iteration == 1:
                        execute_in_blender(VIEWPORT_FRAME_CODE)
                    else:
                        execute_in_blender(VIEWPORT_SHADE_CODE)
                except Exception as e:
                    log(f"Viewport setup failed: {e}")

                check_stop()

                try:
                    snap = blender_command(
                        {"command": "PING"}, timeout=10
                    )["snapshot"]
                except Exception:
                    snap = {"count": 0, "objects": []}

                log("Requesting incremental store detail...")
                imp_prompt = build_improvement_prompt(
                    current_code, iteration + 1, snap
                )

                while not STOP_EVENT.is_set():
                    check_stop()
                    improved = await request_valid_code(
                        page,
                        imp_prompt,
                        allow_scene_clear=False,
                        iteration=iteration + 1,
                    )
                    if improved.strip() == current_code.strip():
                        log("Identical code returned. Requesting a real detail...")
                        imp_prompt = (
                            "The previous code was identical. Add a genuinely "
                            "new visible Korean corner store detail using "
                            "rt_link and rt_redraw. Do not rebuild the scene. "
                            "Do not render.\n\n"
                            f"Snapshot:\n{json.dumps(snap, ensure_ascii=False)}"
                        )
                        continue
                    current_code = improved
                    log("Improved code accepted (incremental).")
                    break

                iteration += 1

            log("")
            log("============================================================")
            log("MAGI STOPPED")
            log(f"Completed iterations: {iteration - 1}")
            log("Blender remains open.")
            log("============================================================")

        finally:
            if signin_watcher is not None:
                signin_watcher.cancel()
                try:
                    await signin_watcher
                except asyncio.CancelledError:
                    pass
                except Exception:
                    pass
            try:
                await context.close()
            except Exception:
                pass

    if blender_process is not None and blender_process.poll() is None:
        log("Blender remains running.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        STOP_EVENT.set()
        print("\n[MAGI] Stopped by user.")
    except Exception as exc:
        STOP_EVENT.set()
        print("\n============================================================")
        print("MAGI ERROR")
        print(exc)
        print(f"Logs: {LOG_DIR}")
