"""Plan items 5 and 8.2 acceptance, Blender side: import the packages of a tests/daz/render_compare.dsa run, render
them in Cycles and EEVEE through Daz's cameras under the same uniform dome, and compare with the Iray images.

A case runs the checks its truth lists (`checks`; plan item 5's cases: eyes and lashes). Hair (plan item 8.2): over
the pixels where the hair objects (the case's `hair` pattern) are in front, in every shot but the body shot, the mean
linear luminance is between MIN_RATIO and MAX_HAIR_RATIO of Iray's, in Cycles and in EEVEE; the import raised Cycles'
transparent bounces to at least 32 when it brought cutout surfaces, and switched EEVEE's ray tracing on when it brought
strands. Negative controls for hair, over all cases: cutout opacity dropped, Cycles at Blender's default of 8
transparent bounces, and strands shaded as before 2026-12-05 (a Principled Hair BSDF fed Daz's colour in Cycles, EEVEE
without ray tracing); each hair check must fail under one of them for some case.

Run: python -I tools/blender_run.py --version all tests/blender/render_compare.py -- --run work/daz-runs/<time>-Render
Checks, per character:
  - the import finds every texture (layered images included) and classifies every material;
  - recognition does not depend on names: every material renamed (each takes another material's name) gives the same
    recipe;
  - the visible dome in the body shot agrees between Iray and Blender (exposure calibration; ratio within 0.9-1.1);
  - eyes and eyelashes are not dark: in the "eyes" shot the mean linear luminance over the pixels where the eye
    surfaces (and, separately, the eyelashes) are in front is at least MIN_RATIO of Iray's, in Cycles and in EEVEE,
    each renderer's pixels divided by its own dome brightness from the body shot; the eyes must also stay below
    MAX_EYE_RATIO (EEVEE turns a refractive cornea into a glowing one, not a dark one). No upper limit for the
    eyelashes: EEVEE has no ray-traced occlusion, so lashes and other occluded surfaces come out up to ~2.2x brighter
    than in Iray with correct materials;
  - negative control, over all cases of the run: with thin-walled refraction built as plain Principled transmission
    and the cutout opacity dropped, each of those four checks (eyes/lashes x Cycles/EEVEE) fails for at least one
    character. Run every case: a single --case run may not show every control.
Per-material luminance ratios for every shot are recorded as information (no limit). Writes into each case folder:
blender-<version>-<engine>-<shot>.png, compare-<version>-<shot>.png (Iray | Cycles | EEVEE) and
render-compare-<version>.json.
"""

import json
import os
import re
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from dbb_format import axes, package  # noqa: E402
from dbb_format import material as M  # noqa: E402

MIN_RATIO = 0.6
MAX_EYE_RATIO = 3.0
MAX_HAIR_RATIO = 3.0
MIN_TRANSPARENT_BOUNCES = 32
BLENDER_DEFAULT_TRANSPARENT_BOUNCES = 8
ENGINES = ("CYCLES", "BLENDER_EEVEE")
SHOTS = ("body", "face", "eyes", "back")
# test-side region selection (the importer itself never looks at names): Genesis 9 and Genesis 3 surface names
EYE = re.compile(r"(?i)^(eye ?moisture( left| right)?|eye (left|right)|cornea|irises|pupils|sclera|tear)$")
LASH = re.compile(r"(?i)lash")


def base_name(name):
    return re.sub(r"\.\d{3}$", "", name)


def fresh_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install()


def use_gpu():
    """Cycles on the GPU when there is one (OptiX, then CUDA), else the CPU."""
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        return "CPU"
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            return kind
    return "CPU"


def setup_scene(environment, size, device, keep_bounces=False):
    """keep_bounces: leave Cycles' transparent bounces as the import set them (plan item 5's runs used 64)."""
    scene = bpy.context.scene
    world = bpy.data.worlds.new("dbbDome")
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background") or world.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    bg.inputs["Strength"].default_value = environment
    scene.world = world
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.cycles.device = "CPU" if device == "CPU" else "GPU"
    scene.cycles.use_denoising = False
    if not keep_bounces:
        scene.cycles.transparent_max_bounces = 64
    scene.eevee.taa_render_samples = 64
    return bg


def make_camera(name, cam_truth):
    scene = bpy.context.scene
    data = bpy.data.cameras.new(name)
    data.lens = cam_truth["focal_length_mm"]
    data.sensor_width = cam_truth["frame_width_mm"]
    data.sensor_fit = "HORIZONTAL"
    data.clip_start = 0.01
    cam = bpy.data.objects.new(name, data)
    scene.collection.objects.link(cam)
    m = cam_truth["matrix"]
    c = ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))  # Daz world -> Blender world; camera axes stay
    rot = [[sum(c[i][k] * m[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    loc = axes.point_to_blender((m[0][3], m[1][3], m[2][3]))
    from mathutils import Matrix
    cam.matrix_world = Matrix([rot[0] + [loc[0]], rot[1] + [loc[1]], rot[2] + [loc[2]], [0, 0, 0, 1]])
    return cam


def render(engine, path, samples=None, fmt="PNG"):
    scene = bpy.context.scene
    scene.render.engine = engine
    if engine == "CYCLES":
        scene.cycles.samples = samples or 256
    scene.render.image_settings.file_format = fmt
    if fmt == "OPEN_EXR":
        scene.render.image_settings.color_depth = "32"
    else:
        scene.render.image_settings.color_mode = "RGB"
        scene.render.image_settings.color_depth = "8"
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def load_pixels(path, decode):
    """Linear RGB as a (h, w, 3) array; decode: 'srgb' (Blender PNG), 'gamma22' (Iray PNG), 'linear' (EXR)."""
    img = bpy.data.images.load(path, check_existing=False)
    if decode != "linear":
        img.colorspace_settings.name = "Non-Color"  # raw stored values, decoded here
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    px = px.reshape(h, w, 4)[:, :, :3]
    if decode == "srgb":
        px = np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4)
    elif decode == "gamma22":
        px = px ** 2.2
    return px


def luminance(px):
    return px[..., 0] * 0.2126 + px[..., 1] * 0.7152 + px[..., 2] * 0.0722


def save_row(paths, out):
    """Join PNGs of equal size horizontally (stored values, no colour conversion)."""
    imgs = []
    for p in paths:
        img = bpy.data.images.load(p, check_existing=False)
        img.colorspace_settings.name = "Non-Color"
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        imgs.append(px.reshape(h, w, 4))
    row = np.concatenate(imgs, axis=1)
    row[..., 3] = 1.0  # Iray writes the dome with alpha 0
    img = bpy.data.images.new("row", row.shape[1], row.shape[0], alpha=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(row.ravel())
    img.filepath_raw = out
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


# ---- region masks: every material emits its own id, seen through nothing (first surface hit)

def mask_render(objects, path, bg_node):
    scene = bpy.context.scene
    ids, saved, mask_mats, owners = {}, [], {}, {}

    def mask_of(mat, obj):
        if mat.name not in ids:
            ids[mat.name] = len(ids) + 1
            owners[mat.name] = obj.get("dbb_name") or obj.name
            mm = bpy.data.materials.new("dbbMask")
            if mm.node_tree is None:
                mm.use_nodes = True
            nt = mm.node_tree
            for n in list(nt.nodes):
                nt.nodes.remove(n)
            em = nt.nodes.new("ShaderNodeEmission")
            em.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
            em.inputs["Strength"].default_value = float(ids[mat.name])
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            nt.links.new(em.outputs[0], out.inputs["Surface"])
            mask_mats[mat.name] = mm
        return mask_mats[mat.name]

    for obj in objects:
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None:
                continue
            saved.append((slot, mat))
            slot.material = mask_of(mat, obj)
    # materials that geometry nodes set (a shell's "Daz Shell" modifier) are not in the slots
    sockets = []
    for obj in objects:
        for mod in obj.modifiers:
            if mod.type != "NODES" or mod.node_group is None:
                continue
            for n in mod.node_group.nodes:
                if n.bl_idname == "GeometryNodeSetMaterial" and n.inputs["Material"].default_value is not None:
                    mat = n.inputs["Material"].default_value
                    sockets.append((n.inputs["Material"], mat))
                    n.inputs["Material"].default_value = mask_of(mat, obj)
    strength = bg_node.inputs["Strength"].default_value
    bg_node.inputs["Strength"].default_value = 0.0
    filt = scene.cycles.pixel_filter_type
    scene.cycles.pixel_filter_type = "BOX"
    try:
        render("CYCLES", path, samples=1, fmt="OPEN_EXR")
    finally:
        bg_node.inputs["Strength"].default_value = strength
        scene.cycles.pixel_filter_type = filt
        for slot, mat in saved:
            slot.material = mat
        for socket, mat in sockets:
            socket.default_value = mat
        for mm in mask_mats.values():
            bpy.data.materials.remove(mm)
    ids_img = np.rint(load_pixels(path, "linear")[..., 0]).astype(np.int32)
    return ids_img, {v: k for k, v in ids.items()}, {ids[k]: v for k, v in owners.items()}


def region_ratio(blender, iray, sel, dome_blender, dome_iray):
    """Mean luminance over sel, Blender over Iray, each divided by its own dome brightness (from the body shot: the
    close-ups show no background)."""
    if not sel.any():
        return None
    b = luminance(blender)[sel].mean() / max(1e-6, dome_blender)
    i = luminance(iray)[sel].mean() / max(1e-6, dome_iray)
    return round(float(b / max(1e-6, i)), 3)


# ---- negative control: what a naive conversion does

def old_strand_shading(mat):
    """Strands as the importer drew them before 2026-12-05 (plan item 8.2): for Cycles a Principled Hair BSDF (colour
    parametrisation) fed the hair colour (dual lobe hair's hair lobe, else the base colour), the surface nodes for EEVEE
    only."""
    nt = mat.node_tree
    out = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
    out.target = "EEVEE"
    lobe = next((n for n in nt.nodes if n.label == "Hair lobe"), None)
    if lobe is not None:
        colour = lobe.inputs["Color"].default_value
    else:
        colour = next(n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled").inputs["Base Color"].default_value
    hair = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    hair.parametrization = "COLOR"
    hair.inputs["Color"].default_value = tuple(colour)
    cycles = nt.nodes.new("ShaderNodeOutputMaterial")
    cycles.target = "CYCLES"
    nt.links.new(hair.outputs[0], cycles.inputs["Surface"])


def naive_materials(objects):
    """Thin-walled refraction as plain Principled transmission, cutout opacity ignored, strands shaded the old way
    (old_strand_shading; the caller also switches EEVEE's ray tracing off)."""
    changed = []
    for obj in objects:
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None or mat.get("dbb_naive"):
                continue
            kind = mat.get("dbb_kind", "")
            nt = mat.node_tree
            if kind.endswith("/strands"):
                old_strand_shading(mat)
                mat["dbb_naive"] = True
                changed.append(mat.name)
                continue
            if kind.endswith("/thin_glass"):
                for n in list(nt.nodes):
                    nt.nodes.remove(n)
                b = nt.nodes.new("ShaderNodeBsdfPrincipled")
                b.inputs["Base Color"].default_value = (1.0, 1.0, 1.0, 1.0)
                b.inputs["Roughness"].default_value = 0.0
                b.inputs["IOR"].default_value = 1.33
                b.inputs["Transmission Weight"].default_value = 1.0
                out = nt.nodes.new("ShaderNodeOutputMaterial")
                nt.links.new(b.outputs[0], out.inputs["Surface"])
                mat.use_raytrace_refraction = True
            for n in nt.nodes:
                if n.bl_idname == "ShaderNodeBsdfPrincipled" and n.inputs["Alpha"].is_linked:
                    for link in list(n.inputs["Alpha"].links):
                        nt.links.remove(link)
                    n.inputs["Alpha"].default_value = 1.0
            mat["dbb_naive"] = True
            changed.append(mat.name)
    return changed


def name_independence(folder):
    """Each material renamed to another material's name: the recipes must not change."""
    pkg = package.read_package(folder)
    recs = [m for o in pkg.object_list() for m in o["materials"]]
    names = [m["name"] for m in recs]
    rotated = names[1:] + names[:1]

    def strip(r):
        return {k: v for k, v in r.items() if k != "warnings"}

    resolve = lambda p: package.resolve_image(folder, p)  # noqa: E731
    diffs = []
    for m, new in zip(recs, rotated):
        r1 = M.recipe(m, resolve)
        r2 = M.recipe(dict(m, name=new), resolve)
        if strip(r1) != strip(r2):
            diffs.append(m["name"])
    return {"materials": len(recs), "changed": diffs}


def run_case(run, name, case_truth, truth, version):
    folder = os.path.join(run, case_truth["package"])
    out_dir = os.path.join(run, name)
    importer = fresh_scene()
    report = importer.import_package(folder, bpy.context, subdivision=False)
    objects = [bpy.data.objects[v["object"]] for v in report["objects"].values()]
    missing = [w for w in report["warnings"] if "texture not found" in w]
    kinds = {}
    for m in report["materials"]:
        kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    info = {"kinds": kinds, "materials": report["materials"], "warnings": report["warnings"],
            "name_independence": name_independence(folder)}
    checks = {
        "textures_found": not missing,
        "every_material_classified": len(report["materials"]) == sum(len(o["materials"]) for o in
                                                                     package.read_package(folder).object_list()),
        "recognition_name_independent": not info["name_independence"]["changed"],
    }
    wanted = case_truth.get("checks", ["eyes", "lashes"])
    hair_pattern = re.compile(case_truth["hair"]) if case_truth.get("hair") else None
    if "hair" in wanted:
        # the import, not the test, sets Cycles' transparent bounces (when it brings cutout surfaces) and EEVEE's ray
        # tracing (when it brings strands)
        info["scene_settings"] = report.get("scene", {})
        if any(m["transparent"] for m in report["materials"]):
            checks["transparent_bounces"] = bpy.context.scene.cycles.transparent_max_bounces >= MIN_TRANSPARENT_BOUNCES
        if any(o.type == "CURVES" for o in objects):
            checks["eevee_raytracing"] = bool(bpy.context.scene.eevee.use_raytracing)
    device = use_gpu()  # after read_factory_settings, which resets the preferences
    info["cycles_device"] = device
    bg_node = setup_scene(truth["environment"], truth["size"], device, keep_bounces="hair" in wanted)
    tag = version.split(" ")[0].replace(".", "")

    def shot_render(shot, cam_name, suffix="", engines=ENGINES):
        """Mask, Iray pixels and one render per engine for a shot; returns (ids, names, owners, iray, {engine: px})."""
        bpy.context.scene.camera = make_camera(cam_name, case_truth["shots"][shot])
        ids, names, owners = mask_render(objects, os.path.join(out_dir, f"mask-{tag}-{shot}.exr"), bg_node)
        iray_path = os.path.join(out_dir, f"iray-{shot}.png")
        row, pixels = [iray_path], {}
        for engine in engines:
            path = os.path.join(out_dir, f"blender-{tag}-{engine.lower()}-{shot}{suffix}.png")
            render(engine, path)
            row.append(path)
            pixels[engine] = load_pixels(path, "srgb")
        save_row(row, os.path.join(out_dir, f"compare-{tag}-{shot}{suffix}.png"))
        return ids, names, owners, load_pixels(iray_path, "gamma22"), pixels

    def regions(ids, names, owners):
        eyes = np.isin(ids, [i for i, n in names.items() if EYE.match(base_name(n))])
        lash = np.isin(ids, [i for i, n in names.items() if LASH.search(base_name(n))])
        hair = np.isin(ids, [i for i, o in owners.items() if hair_pattern and hair_pattern.search(o)])
        return {"eyes": eyes, "lashes": lash, "hair": hair}

    shots = [s for s in SHOTS if s in case_truth["shots"]]
    hair_shots = [s for s in shots if s != "body"]
    ratios, missing_shots = {}, []
    dome = None  # {"iray": .., engine: ..}: dome brightness in the body shot, the scale for every shot
    for shot in shots:
        if not os.path.isfile(os.path.join(out_dir, f"iray-{shot}.png")):
            missing_shots.append(shot)
            continue
        ids, names, owners, iray, pixels = shot_render(shot, "dbb_" + shot)
        bg = ids == 0
        if dome is None:
            if bg.sum() < 1000:
                raise RuntimeError(f"{name}/{shot}: too little background to calibrate ({int(bg.sum())} pixels)")
            dome = {"iray": float(luminance(iray)[bg].mean())}
            dome.update({e: float(luminance(px)[bg].mean()) for e, px in pixels.items()})
        reg = regions(ids, names, owners)
        per = {f"{k}_pixels": int(v.sum()) for k, v in reg.items()}
        per["background_pixels"] = int(bg.sum())
        for engine, px in pixels.items():
            e = {k: region_ratio(px, iray, v, dome[engine], dome["iray"]) for k, v in reg.items()}
            e["materials"] = {}
            for i, n in names.items():
                sel = ids == i
                if sel.sum() >= 200:
                    e["materials"][base_name(n)] = region_ratio(px, iray, sel, dome[engine], dome["iray"])
            per[engine] = e
        ratios[shot] = per
    info["shots"] = ratios
    info["dome"] = {k: round(v, 4) for k, v in (dome or {}).items()}
    if missing_shots:
        info["missing_shots"] = missing_shots

    # calibration: the dome itself, Blender against Iray (same radiance in both scenes)
    checks["dome_calibration"] = dome is not None and all(0.9 <= dome[e] / dome["iray"] <= 1.1 for e in ENGINES)
    eyes_shot = ratios.get("eyes")
    for engine in ENGINES:
        for region in ("eyes", "lashes"):
            if region in wanted:
                checks[region_check(region, engine)] = region_ok(region, eyes_shot[engine][region] if eyes_shot else None)
        if "hair" in wanted:
            checks[region_check("hair", engine)] = bool(hair_shots) and all(
                shot in ratios and region_ok("hair", ratios[shot][engine]["hair"]) for shot in hair_shots)

    # negative controls; main() requires each check to fail under a control for some case
    failed = {}
    if dome and (("eyes" in wanted and eyes_shot) or "hair" in wanted):
        control_shots = (["eyes"] if "eyes" in wanted and eyes_shot else []) + \
            [s for s in hair_shots if s in ratios and "hair" in wanted]
        if "hair" in wanted:
            # Blender's default transparent bounces, Cycles only (EEVEE has no such limit)
            cycles = bpy.context.scene.cycles
            kept = cycles.transparent_max_bounces
            cycles.transparent_max_bounces = BLENDER_DEFAULT_TRANSPARENT_BOUNCES
            bounces = {}
            for shot in control_shots:
                ids, names, owners, iray, pixels = shot_render(shot, f"dbb_{shot}_bounces", "-bounces8",
                                                               engines=("CYCLES",))
                bounces[shot] = region_ratio(pixels["CYCLES"], iray, regions(ids, names, owners)["hair"],
                                             dome["CYCLES"], dome["iray"])
            cycles.transparent_max_bounces = kept
            info["bounces8_hair"] = bounces
            failed[region_check("hair", "CYCLES")] = any(v is not None and not region_ok("hair", v)
                                                         for v in bounces.values())
        info["naive_changed"] = naive_materials(objects)
        eevee = bpy.context.scene.eevee
        kept_rt = eevee.use_raytracing
        if any(o.type == "CURVES" for o in objects):
            eevee.use_raytracing = False  # strands the old way: EEVEE without ray tracing
        naive = {}
        for shot in control_shots:
            ids, names, owners, iray, pixels = shot_render(shot, f"dbb_{shot}_naive", "-naive")
            reg = regions(ids, names, owners)
            naive[shot] = {e: {k: region_ratio(px, iray, v, dome[e], dome["iray"]) for k, v in reg.items()}
                           for e, px in pixels.items()}
        eevee.use_raytracing = kept_rt
        info["naive"] = naive
        for e in ENGINES:
            for r in ("eyes", "lashes", "hair"):
                if r not in wanted:
                    continue
                vals = [naive[s][e][r] for s in (["eyes"] if r != "hair" else hair_shots) if s in naive]
                hit = any(v is not None and not region_ok(r, v) for v in vals)
                failed[region_check(r, e)] = failed.get(region_check(r, e), False) or hit
        info["controls_failed"] = failed
    return checks, info, failed


def region_check(region, engine):
    short = "cycles" if engine == "CYCLES" else "eevee"
    return {"eyes": f"eyes_not_dark_or_glowing_{short}", "lashes": f"lashes_not_dark_{short}",
            "hair": f"hair_brightness_{short}"}[region]


def region_ok(region, v):
    if v is None:
        return False
    if region == "eyes":
        return MIN_RATIO <= v <= MAX_EYE_RATIO
    if region == "hair":
        return MIN_RATIO <= v <= MAX_HAIR_RATIO
    return v >= MIN_RATIO


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    with open(os.path.join(run, "truth.json"), encoding="ascii") as f:
        truth = json.load(f)
    version = bpy.app.version_string
    only = args.get("case")
    checks, info, controls = {}, {"blender": version}, {}
    for name, case_truth in truth["cases"].items():
        if only and name != only:
            continue
        c, i, failed = run_case(run, name, case_truth, truth, version)
        info[name] = i
        for k, v in c.items():
            checks[f"{name}: {k}"] = v
        for k, v in failed.items():
            controls.setdefault(k, [])
            if v:
                controls[k].append(name)
        _ext.write_result(os.path.join(run, name, f"render-compare-{version.split(' ')[0]}.json"),
                          {"checks": c, "info": i})
    # every eye/lash/hair check the run made must be shown to go red under a control, for at least one character
    made = {k.split(": ", 1)[1] for k in checks if ": " in k}
    for engine in ENGINES:
        for region in ("eyes", "lashes", "hair"):
            k = region_check(region, engine)
            if k in made:
                checks[f"negative_control: {k}"] = bool(controls.get(k))
    info["negative_control_failed_for"] = controls
    result = {"ok": bool(checks) and all(checks.values()), "checks": checks, "info": info}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
