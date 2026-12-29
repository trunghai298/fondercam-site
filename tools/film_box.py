"""The homepage's wooden film box, rendered: every film's canister on its shelf.

    /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup \\
        ~/personal/filmcam/tools/canister3d/blender/Fonder35-master.blend --python tools/film_box.py

The canister is the app's studio master (the .blend above) and the labels are the ones beside it. For a
new film add its id to ROWS. Writes img/home/board/{board-640,board-1024,board-slot}.webp and prints
data-slot for home/template.html.
FILM_BOX_WIDTH and FILM_BOX_SAMPLES make a quick try, kept in FILM_BOX_OUT with the site untouched.
"""
import math
import os
import random
import subprocess
import tempfile
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

SITE = Path(__file__).resolve().parent.parent
BOARD, LABELS = SITE / "img/home/board", Path(bpy.data.filepath).parent.parent / "labels"
WIDTH, SAMPLES = int(os.environ.get("FILM_BOX_WIDTH", 1280)), int(os.environ.get("FILM_BOX_SAMPLES", 160))
TRY = os.environ.get("FILM_BOX_OUT")

ROWS = [
    "street-standard guava-neg nightshade terracotta-chrome kiosk-neg tungsten-cine chrome-slide",
    "ink-neg rose-neg fern-mono verdant meadow grit-mono pollen-neg",
    "butter-neg bloom-neg rust overcast diary-neg magic-hour sepia-mono",
    "toffee-neg daylight-cine ember silver-cool acid-cross faded-print pastel-day",
    "matte-mono frost-chrome dusk selenium-mono scarlet-mono olive-neg neon-night",
    "memoir-chrome harbour-cool amber-neg afterglow-neg lantern-neg lost-summer-neg dream-haze",
    "cream-neg day-trip-neg petal-pop-neg",
]
PULLED = "lost-summer-neg"                       # the canister the page pulls out of the box
PATCH = (800, 1484, 224, 268)                    # .board-slot in home.css: that slot, empty

# The picture is laid out in its own pixels, PX of them to one unit (a canister is 2 units tall).
W, H, PX = 1280, 2186, 114.0
INNER, OUTER = (138, 1142, 108, 2014), (78, 1202, 45, 2130)      # the frame: left, right, top, bottom
COLUMN, SHELF = 139, 0.16
FRONT, AXIS, BACK, DISTANCE = -0.22, 0.70, 1.42, 90.0            # how deep things are, and the camera
random.seed(35)

scene = bpy.context.scene


def x_of(px):
    return (px - W / 2) / PX


def z_of(py):
    return (H / 2 - py) / PX


# ---------- materials ----------

def material(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    return mat, mat.node_tree, mat.node_tree.nodes["Principled BSDF"]


def wood(name, dark, mid, light, rough, wear):
    """Stained wood with its grain along each piece's own x, rubbed bare at the edges by `wear`."""
    mat, tree, bsdf = material(name)
    link = tree.links.new

    def node(kind, **inputs):
        n = tree.nodes.new(kind)
        for key, value in inputs.items():
            n.inputs[key.replace("_", " ")].default_value = value
        return n

    # Every piece reads another part of the pattern.
    place, info, shift = node("ShaderNodeTexCoord"), node("ShaderNodeObjectInfo"), node("ShaderNodeVectorMath")
    shift.operation = "MULTIPLY_ADD"
    shift.inputs[1].default_value = (71, 37, 53)
    link(info.outputs["Random"], shift.inputs[0])
    link(place.outputs["Object"], shift.inputs[2])

    def along(scale):
        m = node("ShaderNodeMapping", Scale=scale)
        link(shift.outputs[0], m.inputs["Vector"])
        return m.outputs["Vector"]

    band = node("ShaderNodeTexNoise", Scale=1.6, Detail=9.0, Roughness=0.62, Distortion=0.5)
    link(along((0.26, 4.6, 4.6)), band.inputs["Vector"])
    ring = node("ShaderNodeTexWave", Scale=1.3, Distortion=7.0, Detail=4.0, Detail_Scale=1.6)
    ring.bands_direction = "DIAGONAL"
    link(along((0.16, 2.2, 2.2)), ring.inputs["Vector"])
    pore = node("ShaderNodeTexNoise", Scale=9.0, Detail=5.0, Roughness=0.7)
    link(along((0.09, 8.0, 8.0)), pore.inputs["Vector"])

    grain = node("ShaderNodeMix")
    grain.inputs["Factor"].default_value = 0.20
    link(band.outputs["Fac"], grain.inputs["A"])
    link(ring.outputs["Fac"], grain.inputs["B"])
    stain = node("ShaderNodeValToRGB")
    low, high = stain.color_ramp.elements
    low.position, low.color = 0.30, (*dark, 1)
    high.position, high.color = 0.74, (*light, 1)
    stain.color_ramp.elements.new(0.52).color = (*mid, 1)
    link(grain.outputs[0], stain.inputs["Fac"])
    streak = node("ShaderNodeMapRange", From_Min=0.42, From_Max=0.60, To_Min=0.42, To_Max=1.0)
    link(pore.outputs["Fac"], streak.inputs["Value"])
    tone = node("ShaderNodeMix")
    tone.data_type, tone.blend_type = "RGBA", "MULTIPLY"
    tone.inputs["Factor"].default_value = 1.0
    link(stain.outputs["Color"], tone.inputs["A"])
    link(streak.outputs["Result"], tone.inputs["B"])

    # An edge is where a rounded normal leaves the true one.
    rounded, true, facing = node("ShaderNodeBevel", Radius=0.045), node("ShaderNodeNewGeometry"), node("ShaderNodeVectorMath")
    rounded.samples, facing.operation = 6, "DOT_PRODUCT"
    link(rounded.outputs["Normal"], facing.inputs[0])
    link(true.outputs["Normal"], facing.inputs[1])
    edge, rub, broken = node("ShaderNodeMath"), node("ShaderNodeTexNoise", Scale=5.5, Detail=8.0, Roughness=0.75), node("ShaderNodeMath")
    edge.operation, broken.operation = "SUBTRACT", "MULTIPLY"
    edge.inputs[0].default_value = 1.0
    link(facing.outputs["Value"], edge.inputs[1])
    link(shift.outputs[0], rub.inputs["Vector"])
    link(edge.outputs[0], broken.inputs[0])
    link(rub.outputs["Fac"], broken.inputs[1])
    bare = node("ShaderNodeMapRange", From_Min=0.022, From_Max=0.060, To_Max=wear)
    link(broken.outputs[0], bare.inputs["Value"])
    worn = node("ShaderNodeMix")
    worn.data_type = "RGBA"
    worn.inputs["B"].default_value = (0.40, 0.235, 0.12, 1)
    link(bare.outputs["Result"], worn.inputs["Factor"])
    link(tone.outputs["Result"], worn.inputs["A"])
    link(worn.outputs["Result"], bsdf.inputs["Base Color"])

    gloss = node("ShaderNodeMapRange", To_Min=rough - 0.08, To_Max=rough + 0.16)
    link(band.outputs["Fac"], gloss.inputs["Value"])
    link(gloss.outputs["Result"], bsdf.inputs["Roughness"])
    bump = node("ShaderNodeBump", Strength=0.35, Distance=0.02)
    link(pore.outputs["Fac"], bump.inputs["Height"])
    link(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Specular IOR Level"].default_value = 0.35
    return mat


def plaster():
    mat, tree, bsdf = material("Wall")
    place, noise = tree.nodes.new("ShaderNodeTexCoord"), tree.nodes.new("ShaderNodeTexNoise")
    for key, value in (("Scale", 2.4), ("Detail", 12), ("Roughness", 0.68)):
        noise.inputs[key].default_value = value
    tint, bump = tree.nodes.new("ShaderNodeValToRGB"), tree.nodes.new("ShaderNodeBump")
    tint.color_ramp.elements[0].color = (0.0050, 0.00485, 0.00475, 1)
    tint.color_ramp.elements[1].color = (0.0120, 0.0116, 0.01125, 1)
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.55, 0.09
    tree.links.new(place.outputs["Object"], noise.inputs["Vector"])
    tree.links.new(noise.outputs["Fac"], tint.inputs["Fac"])
    tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(tint.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Roughness"].default_value = 0.92
    return mat


# ---------- the box ----------

SIX_SIDES = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def solid(name, corners, faces, mat, bevel=0.0):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(corners, [], faces)
    shape = bmesh.new()
    shape.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    shape.to_mesh(mesh)
    shape.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    if bevel:
        round_off = obj.modifiers.new("Bevel", "BEVEL")
        round_off.width, round_off.segments = bevel, 3
    return obj


def plank(name, xs, ys, zs, mat, bevel=0.0):
    middle = [sum(ends) / 2 for ends in (xs, ys, zs)]
    corners = [(x - middle[0], y - middle[1], z - middle[2]) for x in xs for y in ys for z in zs]
    obj = solid(name, corners, SIX_SIDES, mat, bevel)
    obj.location = middle
    return obj


def rail(name, outer, inner, thick, mat, turn, at):
    """One mitred side of the frame, made lying along x: where its outer and inner edges start and end."""
    corners = [(x, y, z) for y in (FRONT, BACK + 0.06) for ends, z in ((outer, thick), (inner, 0)) for x in ends]
    obj = solid(name, corners, SIX_SIDES, mat, 0.03)
    obj.rotation_euler, obj.location = (0, turn, 0), at


def build_box():
    frame = wood("Frame", (0.026, 0.0085, 0.0034), (0.098, 0.034, 0.0125), (0.215, 0.086, 0.034), rough=0.44, wear=0.75)
    shelf = wood("Shelf", (0.075, 0.026, 0.0095), (0.200, 0.078, 0.030), (0.330, 0.150, 0.064), rough=0.5, wear=0.5)
    inside = wood("Back", (0.0035, 0.0022, 0.0016), (0.0085, 0.0050, 0.0035), (0.016, 0.0095, 0.0065), rough=0.72, wear=0.0)
    left, right, top, floor = x_of(INNER[0]), x_of(INNER[1]), z_of(INNER[2]), z_of(INNER[3])
    out_left, out_right, out_top, out_floor = x_of(OUTER[0]), x_of(OUTER[1]), z_of(OUTER[2]), z_of(OUTER[3])
    foot, quarter = floor - SHELF - 0.05, math.pi / 2
    rail("Top", (out_left, out_right), (left, right), out_top - top, frame, 0, (0, 0, top))
    rail("Bottom", (-out_right, -out_left), (-right, -left), foot - out_floor, frame, math.pi, (0, 0, foot))
    rail("Left", (out_floor, out_top), (foot, top), left - out_left, frame, -quarter, (left, 0, 0))
    rail("Right", (-out_top, -out_floor), (-top, -foot), out_right - right, frame, quarter, (right, 0, 0))
    plank("Back", (left - 0.1, right + 0.1), (BACK, BACK + 0.05), (foot - 0.1, top + 0.1), inside)
    pitch = (INNER[3] - INNER[2] + SHELF * PX) / len(ROWS)
    floors = [z_of(INNER[3] - (len(ROWS) - 1 - i) * pitch) for i in range(len(ROWS))]
    for i, z in enumerate(floors):
        plank(f"Shelf{i}", (left, right), (0.0, BACK), (z - SHELF, z), shelf, 0.018)
    return floors


def fill(floors):
    body, label = bpy.data.objects["Fonder35_Mobile"], bpy.data.materials["Label"]
    for i, row in enumerate(ROWS):
        for j, film in enumerate(row.split()):
            turn, slip = random.uniform(-5, 5), random.uniform(-0.02, 0.02)      # put down by hand
            if film == PULLED:
                turn = slip = 0                                                  # the page's own faces straight out
            art = bpy.data.images.load(str(LABELS / f"{film}.jpg"))
            art.scale(1536, 750)                                                 # plenty here, and light to hold
            mat = label.copy()
            mat.node_tree.nodes["LabelImage"].image = art
            can = body.copy()
            can.name, can.hide_render = film, False                              # the master keeps its own hidden
            scene.collection.objects.link(can)
            can.material_slots[0].link = "OBJECT"
            can.material_slots[0].material = mat
            can.location = (x_of(W / 2 + (j - 3) * COLUMN) + slip, AXIS, floors[i] + 1.0)
            can.rotation_euler = (0, 0, math.radians(turn))
    for original in ("Fonder35", "Fonder35_Mobile"):
        bpy.data.objects[original].hide_render = True


# ---------- light and camera ----------

def area(name, at, size, watts, colour, target):
    light = bpy.data.lights.new(name, "AREA")
    light.shape, light.energy, light.color = "RECTANGLE", watts, colour
    light.size, light.size_y = size
    obj = bpy.data.objects.new(name, light)
    scene.collection.objects.link(obj)
    obj.location = at
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def light_it(wall):
    area("Key", (-11, -17, 9), (8, 8), 6400, (1.0, 0.885, 0.75), (0, 0.4, 0.5))
    area("Fill", (12, -20, -3), (12, 14), 1350, (0.86, 0.91, 1.0), (0, 0.4, -1.5))
    world = bpy.data.worlds.new("Room")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.62, 0.66, 0.74, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.035
    scene.world = world

    # Late sun through a window, across the top left corner. The dark wall gets a stronger one of its
    # own, through a window that keeps it to the picture's very corner: the page is dark all round it.
    # A window is a hole in a sheet only its own sun sees; its corners are where they fall on the box's front.
    way, far = Vector((0.50, 0.74, -0.45)).normalized(), 40.0
    back = way * (far / way.y)
    walls, things = bpy.data.collections.new("Wall"), bpy.data.collections.new("Box")
    for obj in scene.objects:
        if obj.type == "MESH":
            (walls if obj == wall else things).objects.link(obj)
    for name, power, colour, only, window in (
        ("SunOnWall", 75.0, (1.0, 0.70, 0.42), walls, [(-17.5, 13.0), (-3.7, 13.0), (-8.9, 2.6), (-22.7, 2.6)]),
        ("SunOnBox", 11.0, (1.0, 0.79, 0.54), things, [(-14.0, 13.0), (-0.2, 13.0), (-8.0, 2.6), (-21.8, 2.6)]),
    ):
        sun = bpy.data.lights.new(name, "SUN")
        sun.energy, sun.angle, sun.color = power, math.radians(0.55), colour
        obj = bpy.data.objects.new(name, sun)
        scene.collection.objects.link(obj)
        obj.rotation_euler = way.to_track_quat("-Z", "Y").to_euler()
        hole = [(x - back.x, z - back.z) for x, z in window]
        corners = [(x, -far, z) for x, z in [(-90, 90), (90, 90), (90, -90), (-90, -90)] + hole]
        sheet = solid(f"{name}Window", corners, [(k, (k + 1) % 4, 4 + (k + 1) % 4, 4 + k) for k in range(4)], bpy.data.materials.new("Sheet"))
        sheet.visible_camera = sheet.visible_diffuse = sheet.visible_glossy = sheet.visible_transmission = False
        blockers = bpy.data.collections.new(f"{name}Blockers")
        for blocker in (*walls.objects, *things.objects, sheet):
            blockers.objects.link(blocker)
        obj.light_linking.receiver_collection, obj.light_linking.blocker_collection = only, blockers


def camera():
    lens = bpy.data.cameras.new("Camera")
    lens.sensor_fit, lens.clip_end = "VERTICAL", 400
    lens.angle_y = 2 * math.atan((H / PX / 2) / (DISTANCE + AXIS))
    obj = bpy.data.objects.new("Camera", lens)
    scene.collection.objects.link(obj)
    obj.location, obj.rotation_euler = (0, -DISTANCE, 0), (math.pi / 2, 0, 0)
    scene.camera = obj
    return obj


def slot(cam):
    """The pulled canister's square of art in picture pixels: it fills rows 36-922 of the art's 960."""
    scene.render.resolution_x, scene.render.resolution_y = W, H
    bpy.context.view_layer.update()
    can = bpy.data.objects[PULLED]
    rows = [(1 - world_to_camera_view(scene, cam, can.matrix_world @ v.co).y) * H for v in can.data.vertices]
    size = (max(rows) - min(rows)) * 960 / 886
    middle = world_to_camera_view(scene, cam, can.matrix_world.translation).x * W
    return f"{middle - size / 2:.1f},{min(rows) - size * 36 / 960:.1f},{size:.1f}"


def render(path):
    cycles, prefs = scene.cycles, bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"
    prefs.get_devices()
    for device in prefs.devices:
        device.use = True
    scene.render.engine, cycles.device, cycles.samples = "CYCLES", "GPU", SAMPLES
    cycles.use_adaptive_sampling, cycles.adaptive_threshold, cycles.use_denoising = True, 0.015, True
    cycles.max_bounces, cycles.sample_clamp_indirect = 6, 4
    out = scene.render
    out.resolution_x, out.resolution_y, out.resolution_percentage = WIDTH, round(WIDTH * H / W), 100
    out.film_transparent = False
    out.image_settings.file_format, out.image_settings.color_mode = "PNG", "RGB"
    scene.view_settings.view_transform, scene.view_settings.look = "Standard", "None"
    scene.view_settings.exposure = 0.0
    out.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return str(path)


def main():
    for obj in list(bpy.data.objects):
        if obj.name not in ("Fonder35", "Fonder35_Mobile"):
            bpy.data.objects.remove(obj, do_unlink=True)
    floors = build_box()
    fill(floors)
    wall = plank("Wall", (-30, 30), (BACK + 0.08, BACK + 0.2), (-30, 30), plaster())
    light_it(wall)
    print(f'data-slot="{slot(camera())}"', flush=True)
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(TRY or scratch)
        full = render(folder / "board.png")
        bpy.data.objects[PULLED].hide_render = True
        empty = render(folder / "empty.png")
        if TRY:
            return
        webp = ["cwebp", "-quiet", "-m", "6", "-sharp_yuv"]
        for width in (640, 1024):
            subprocess.run([*webp, "-q", "74", "-resize", str(width), "0", full, "-o", str(BOARD / f"board-{width}.webp")], check=True)
        subprocess.run([*webp, "-q", "84", "-crop", *map(str, PATCH), empty, "-o", str(BOARD / "board-slot.webp")], check=True)


main()
