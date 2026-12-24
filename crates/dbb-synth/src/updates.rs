// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The cube figure's animation (plan item 10.1) and vertex cache (10.3), and packages as pose updates (14.2) and slider
//! updates (14.3).

use crate::cube::{
    Cube, HAPPY, SMILE, UPPER_X, bone_pose, cube_figure, cube_figure_package, cube_rest_with_morphs, cube_shirt,
    cube_slider_values, file_of, fitted_to_of,
};
use crate::records::*;
use crate::{dict, list};
use dbb_format::animation::{self, Ordered, tuple_key};
use dbb_format::num::{self, Float, Num};
use dbb_format::pose::{self, M4};
use dbb_format::record::{field, float, item, matrix_value, number, vec3};
use dbb_format::value::{Dict, Value};
use dbb_format::{Error, Result, pointcache};
use std::collections::{HashMap, HashSet};

// the cube figure's animation (spec/FORMAT.md "Animation"): ANIM_FRAMES frames at ANIM_FPS, the rest of the package read
// at ANIM_CURRENT
pub const ANIM_FPS: f64 = 30.0;
pub const ANIM_START: i64 = 0;
pub const ANIM_FRAMES: i64 = 13;
pub const ANIM_CURRENT: i64 = 6;

/// -1 at the first frame, 0 at ANIM_CURRENT (the package's pose), 1 at the last.
pub fn anim_t(f: f64) -> f64 {
    (f - ANIM_CURRENT as f64) / (ANIM_CURRENT - ANIM_START) as f64
}

/// A matrix that turns `degrees` about Y and moves
pub fn turn_y(degrees: f64, [x, y, z]: [Num; 3]) -> Result<M4> {
    let a = num::radians(degrees);
    let (c, s) = (num::cos(a)?, num::sin(a)?);
    let (zero, one) = (Float(0.0), Float(1.0));
    Ok([[Float(c), zero, Float(s), x], [zero, one, zero, y], [Float(-s), zero, Float(c), z], [zero, zero, zero, one]])
}

/// What Daz shows of the animated cube figure (with sliders) at frame f, a dict: "world" the figure's world matrix
/// (moves along X and turns about Y), "pose" BonePose records without world_matrix (lower turns about Y, moves along X
/// and grows by general_scale; upper bends on all three axes; tip stretches along Y; the sliders add their parts),
/// "own" the sliders' own values (Smile reaches its clamp), "stretch" the Stretch morph, "values" the control values,
/// "centers" the joint centres the sliders move, "hat" the hat's world matrix (bobs above the figure).
pub fn cube_frame(f: f64) -> Result<Value> {
    let t = anim_t(f);
    let own = dict! { "CubeFigure:Smile" => SMILE + 0.5 * t, "CubeFigure:Happy" => HAPPY + 0.25 * t };
    let upper_x = UPPER_X + 30.0 * t;
    let values = cube_slider_values(Some(&own), Float(upper_x))?;
    let figure = cube_figure(true, None)?;
    let ones = [1.0, 1.0, 1.0];
    let bone_poses = [
        bone_pose("lower", [0.0, 15.0 * t, 0.0], [3.0 * t, 0.0, 0.0], ones, 1.0 + 0.1 * t),
        bone_pose("upper", list![upper_x, 10.0 * t, 5.0 * t + num_at(&values, "upper:ZRotate")?], [0.0, 0.0, 0.0],
                  ones, 1.0),
        bone_pose("tip", list![field(&values, "tip:XRotate")?, 0.0, 0.0],
                  list![0.0, field(&values, "tip:YTranslate")?, 0.0], [1.0, 1.0 + 0.25 * t, 1.0], 1.0),
    ];
    let world = turn_y(20.0 * t, [Float(10.0 * t), Float(0.0), Float(0.0)])?;
    let centers =
        current_centers(field(&figure, "skeleton")?, field(&figure, "driven_pivots")?, &values, "center")?;
    let hat = pose::mat_mul(&world, &translate([Float(0.0), Float(2.0 * t * t), Float(0.0)]));
    Ok(dict! {
        "world" => matrix_value(&world), "pose" => bone_poses, "own" => own, "stretch" => 0.5 + 0.5 * t,
        "values" => values, "centers" => centers, "hat" => matrix_value(&hat),
    })
}

/// property key -> value of a pose, for `animation.to_channels`
fn properties(shown: &Value) -> Result<Ordered<Vec<Value>, Value>> {
    let mut out = Ordered::default();
    for (key, v) in animation::pose_properties(list_of(shown)?)?.items {
        out.insert(tuple_key(&key)?, key, Value::Float(v));
    }
    Ok(out)
}

/// `d[(kind, name)] = value`
fn put(d: &mut Ordered<Vec<Value>, Value>, kind: &str, name: &str, value: &Value) -> Result<()> {
    let key = vec![Value::str(kind), Value::str(name)];
    d.insert(tuple_key(&key)?, key, value.clone());
    Ok(())
}

/// Adds the animation of [`cube_frame`] to a package of `cube_figure_package` with sliders: the manifest's timeline, the
/// figure's channels and world matrices, the hat's world matrices; the paint shell and the hair, if there, move with the
/// figure (the cap graft follows the figure and has none).
pub fn add_cube_animation(manifest: &mut Value, objects: &mut Value) -> Result<()> {
    let fig = field(objects, "CubeFigure")?;
    let mut fixed = properties(field(fig, "pose")?)?;
    let mut sliders = false;
    for c in at_list(fig, "controls")? {
        if field(c, "slider")?.truthy() {
            sliders = true;
            put(&mut fixed, "control", at_str(c, "id")?, field(c, "value")?)?;
        }
    }
    if !sliders {
        return Err(Error::Value("the cube figure's animation needs its sliders".into()));
    }
    for m in at_list(fig, "morphs")? {
        if at_str(m, "kind")? == "shape" {
            put(&mut fixed, "morph", at_str(m, "name")?, field(m, "value")?)?;
        }
    }
    let timeline = dict! {
        "fps" => ANIM_FPS, "start_frame" => ANIM_START, "frame_count" => ANIM_FRAMES, "current_frame" => ANIM_CURRENT,
    };
    set(manifest, "timeline", timeline)?;
    let (mut world, mut hat, mut per_frame) = (Vec::new(), Vec::new(), Vec::new());
    for f in ANIM_START..ANIM_START + ANIM_FRAMES {
        let fr = cube_frame(f as f64)?;
        let mut d = properties(field(&fr, "pose")?)?;
        for (id, v) in dict_of(field(&fr, "own")?)?.iter() {
            put(&mut d, "control", id, v)?;
        }
        put(&mut d, "morph", "Stretch", field(&fr, "stretch")?)?;
        per_frame.push(d);
        world.push(field(&fr, "world")?.clone());
        hat.push(field(&fr, "hat")?.clone());
    }
    let channels = animation::to_channels(&fixed, &per_frame)?;
    let still = |world: Vec<Value>| dict! { "world_matrices" => world, "channels" => list![] };
    set(at_mut(objects, "CubeFigure")?, "animation", dict! { "world_matrices" => world.clone(), "channels" => channels })?;
    set(at_mut(objects, "Hat")?, "animation", still(hat))?;
    for id in ["CubePaint", "CubeHair"] {
        if dict_of(objects)?.contains(id) {
            set(at_mut(objects, id)?, "animation", still(world.clone()))?;
        }
    }
    Ok(())
}

// ------------------------------------------------------------------ vertex caches

// a "simulated" cube figure (plan item 10.3, spec/FORMAT.md "Vertex caches"): every vertex wobbles around its rest
// position, a shape no bone or morph gives
pub const CACHE_WOBBLE_CM: f64 = 0.6;

/// The cube figure's vertices at frame f in its object space (Daz cm): rest shape plus a wobble per vertex.
pub fn cube_cache_object_points(f: f64, fig: Option<&Value>) -> Result<Vec<[Num; 3]>> {
    let t = f - ANIM_START as f64;
    let mut out = Vec::new();
    for (i, p) in list_of(&cube_rest_with_morphs(fig)?)?.iter().enumerate() {
        let ([x, y, z], i) = (vec3(p)?, i as f64);
        out.push([
            x + CACHE_WOBBLE_CM * num::sin(0.7 * t + i)?,
            y + CACHE_WOBBLE_CM * num::cos(0.5 * t + 2.0 * i)?,
            z + CACHE_WOBBLE_CM * num::sin(0.3 * t + 3.0 * i)?,
        ]);
    }
    Ok(out)
}

/// What Daz shows of the simulated cube figure at frame f: its object-space points moved by its world matrix.
pub fn cube_cache_world_points(f: f64, fig: Option<&Value>) -> Result<Vec<[Num; 3]>> {
    let world = m4(field(&cube_frame(f)?, "world")?)?;
    Ok(cube_cache_object_points(f, fig)?.into_iter().map(|p| pose::transform_point(&world, p)).collect())
}

/// Adds a vertex cache to the cube figure of an animated package ([`add_cube_animation`]); write its file with
/// [`write_cube_cache`].
pub fn add_cube_cache(manifest: &Value, objects: &mut Value) -> Result<()> {
    let fig = at_mut(objects, "CubeFigure")?;
    let rec = dict! {
        "file" => pointcache::file_name(&field(fig, "id")?.py_str()), "vertex_count" => at(fig, "mesh/vertex_count")?,
        "frame_count" => at(manifest, "timeline/frame_count")?,
    };
    set(fig, "cache", rec)
}

/// Flat Blender-frame points of the cube figure's cache over `timeline` (what the PC2 file holds).
pub fn cube_cache_points(timeline: &Value) -> Result<Vec<f32>> {
    let mut flat = Vec::new();
    for f in animation::frames(timeline)? {
        flat.extend(cube_cache_object_points(f as f64, None)?.into_iter().flatten().map(Num::f));
    }
    pointcache::from_daz(&flat)
}

/// Writes the PC2 file of `objects["CubeFigure"]` into a package folder; its path.
pub fn write_cube_cache(folder: &str, manifest: &Value, objects: &Value) -> Result<String> {
    let timeline = field(manifest, "timeline")?;
    let rec = at(objects, "CubeFigure/cache")?;
    let path = file_of(folder, rec)?;
    let count = |key: &str| {
        field(rec, key)?.as_int().ok_or_else(|| Error::Type(format!("the cache's {key} is an int")))
    };
    let start = float(field(timeline, "start_frame")?)?;
    pointcache::write(&path, &cube_cache_points(timeline)?, count("vertex_count")?, count("frame_count")?, start)?;
    Ok(path)
}

// ------------------------------------------------------------------ pose updates (spec/FORMAT.md "Pose updates")

/// `cube_figure_package` (sliders, and the shirt with `shirt`) with the cube figure as `cube_frame(f)` shows it: its
/// pose, world matrix and sliders' own values (the Stretch morph as exported), the shirt following it. `tip_twist`: the
/// user's own part (degrees) of tip's X rotation, which tip:XRotate drives (Daz adds what the control gives to it).
pub fn cube_posed_package(f: f64, shirt: bool, tip_twist: Num) -> Result<Package> {
    let (manifest, mut objects) = cube_figure_package(Cube { sliders: true, shirt, ..Cube::default() })?;
    let mut fr = cube_frame(f)?;
    add_to(find_mut(list_mut(&mut fr, "pose")?, "bone", "tip")?, "rotation", 0, tip_twist)?;
    let fig = at_mut(&mut objects, "CubeFigure")?;
    set(find_mut(list_mut(fig, "controls")?, "id", "tip:XRotate")?, "value", tip_twist.f())?;
    let world = m4(field(&fr, "world")?)?;
    let bones = world_matrices(field(fig, "skeleton")?, field(&fr, "pose")?, Some(&world), Some(field(&fr, "centers")?))?;
    set_world(at_mut(&mut fr, "pose")?, &bones)?;
    set(fig, "pose", field(&fr, "pose")?)?;
    set(fig, "world_matrix", field(&fr, "world")?)?;
    for c in list_mut(fig, "controls")? {
        if field(c, "slider")?.truthy() {
            let own = field(field(&fr, "own")?, at_str(c, "id")?)?;
            set(c, "value", own)?;
        }
    }
    if shirt {
        let shirt = cube_shirt(Some(fig), false)?;
        set(&mut objects, "CubeShirt", shirt)?;
    }
    Ok((manifest, objects))
}

/// The figure record `o` as an update of itself: no geometry, materials, morphs but `morphs` or skin weights, a figure
/// without a conform_target naming `itself` in update_of
fn update_of(o: &Value, kind: &str, itself: &Value, drop: &[&str], morphs: Value) -> Result<Value> {
    let mut u = o.clone();
    for k in drop {
        pop(&mut u, k);
    }
    let target = if field(o, "conform_target")?.is_null() { Some(fitted_to_of(itself, None)?) } else { None };
    let skin = dict! { "method" => at(o, "skin/method")?, "weights" => dict! {} };
    for (key, value) in [
        ("update", kind.value()), ("update_of", target.value()), ("parent", Value::Null), ("graft", Value::Null),
        ("mesh", empty_mesh()), ("materials", list![]), ("morphs", morphs), ("skin", skin),
    ] {
        set(&mut u, key, value)?;
    }
    Ok(u)
}

/// (manifest, objects): the figures of a daz_to_blender package as pose updates of themselves: no geometry, materials,
/// morphs or skin weights, a figure without a conform_target naming itself in update_of ([`fitted_to_of`]); props,
/// geografts, shells, strands and figures fitted to something left out lose their place, and the animation keeps no
/// morph channels.
pub fn pose_update_package(manifest: &Value, objects: &Value) -> Result<Package> {
    let has = |o: &Value, key: &str| o.get(key).is_some_and(Value::truthy);
    let mut keep: Vec<(&str, &Value)> = Vec::new();
    for (id, o) in dict_of(objects)?.iter() {
        if at_str(o, "type")? == "figure" && !has(o, "graft") && !has(o, "fitted_to") && !has(o, "strands") {
            keep.push((id, o));
        }
    }
    let mut out = Vec::new();
    for (_, o) in &keep {
        let target = field(o, "conform_target")?;
        if !target.is_null() && !keep.iter().any(|(id, _)| target.as_str() == Some(id)) {
            continue;
        }
        let mut u = update_of(o, "pose", o, &["hd", "cache", "fitted_to", "shell", "strands"], list![])?;
        set(at_mut(&mut u, "source")?, "vertex_count", 0)?;
        if has(&u, "animation") {
            list_mut(&mut u, "animation/channels")?.retain(|c| c.get("morph").is_none());
        }
        out.push(u);
    }
    let animated = out.iter().any(|u| has(u, "animation"));
    let (mut m, objects) = package_of(out)?;
    if let Some(timeline) = manifest.get_some("timeline").filter(|_| animated) {
        set(&mut m, "timeline", timeline)?;
    }
    Ok((m, objects))
}

// ------------------------------------------------------------------ slider updates (spec/FORMAT.md "Slider updates")

// the groups of the cube figure's sliders Happy, Smile
pub const EXPRESSIONS: &str = "/Pose Controls/Tests/Expressions";
pub const FACE: &str = "/Pose Controls/Tests/Face";

pub fn zero_own() -> Value {
    dict! { "CubeFigure:Happy" => 0.0, "CubeFigure:Smile" => 0.0 }
}

/// {id: record} of the cube figure with every slider (own values `own`, all 0 when None) and the shirt fitted to it,
/// which follows its Grin: what a whole export with both slider groups carries.
pub fn cube_slider_family(own: Option<&Value>) -> Result<Value> {
    let fig = cube_figure(true, Some(&own.map_or_else(zero_own, Value::clone)))?;
    let shirt = cube_shirt(Some(&fig), true)?;
    by_id(vec![fig, shirt])
}

/// bone -> rotation channels of the figures that follow no other
pub fn bone_rotations(objects: &Value) -> Result<Value> {
    let mut out = Dict::new();
    for (_, o) in dict_of(objects)?.iter() {
        if field(o, "conform_target")?.is_null() {
            for p in at_list(o, "pose")? {
                out.insert(at_str(p, "bone")?, field(p, "rotation")?.clone());
            }
        }
    }
    Ok(Value::Dict(out))
}

/// What a figure's controls read once some sliders are left out
struct Reads<'a> {
    controls: &'a [Value],
    /// control id -> (reads a bone, is or reads a slider)
    memo: HashMap<String, (bool, bool)>,
}

impl Reads<'_> {
    fn flags(&mut self, id: &str) -> Result<(bool, bool)> {
        if let Some(&found) = self.memo.get(id) {
            return Ok(found);
        }
        self.memo.insert(id.to_string(), (false, false)); // cycle guard
        let c = find(self.controls, "id", id)?;
        let (mut bone, mut slider) = (false, field(c, "slider")?.truthy());
        for source in sources(c)? {
            match source {
                Some(sub) => {
                    let (b, s) = self.flags(sub)?;
                    (bone, slider) = (bone || b, slider || s);
                }
                None => bone = true,
            }
        }
        self.memo.insert(id.to_string(), (bone, slider));
        Ok((bone, slider))
    }
}

/// The controls a control's inputs read (None: a bone)
fn sources(control: &Value) -> Result<Vec<Option<&str>>> {
    at_list(control, "inputs")?
        .iter()
        .map(|inp| field(inp, "source")?.get("control").map(str_of).transpose())
        .collect()
}

const DRIVEN: [&str; 3] = ["driven_channels", "offset_channels", "driven_pivots"];

/// `objects` (figure records with every slider, as [`cube_slider_family`] gives them) as Daz exports them when only the
/// sliders in `groups` (Control.group values) are chosen (dbb_export.js exportControls): the other sliders, and the
/// controls that then read neither a bone nor a slider, become constants at their values; the morphs, channels and
/// centres those drive are left out (they must be at 0: Daz would build them into the rest shape and the pose, which
/// this does not redo; ValueError otherwise), and so are a fitted figure's morphs that follow a morph left out; a morph
/// is an expression when its control reads a slider, else a corrective; only the controls what is left reads stay.
pub fn slider_split(objects: &Value, groups: &[&str]) -> Result<Value> {
    let mut out = objects.clone();
    let rot = bone_rotations(&out)?;
    // the roots' morph kinds (a follower's follows), the morph names left out
    let (mut kinds, mut dropped) = (HashMap::<String, &str>::new(), HashSet::<String>::new());
    let is_root = |o: &Value| field(o, "conform_target").map(Value::is_null);
    let mut ids = Vec::new();
    for roots in [true, false] {
        for (id, o) in dict_of(&out)?.iter() {
            if is_root(o)? == roots {
                ids.push(id.to_string());
            }
        }
    }
    for id in ids {
        let o = at_mut(&mut out, &id)?;
        let root = is_root(o)?;
        let read = |s: &Value| -> Result<Num> {
            if at_str(s, "channel")? != "rotation" {
                return Ok(Float(0.0));
            }
            number(&item(field(&rot, at_str(s, "bone")?)?, axis_of(s)? as i64)?)
        };
        let values = evaluate(at_list(o, "controls")?, &read, None)?;
        for c in list_mut(o, "controls")? {
            if field(c, "slider")?.truthy() && !groups.contains(&at_str(c, "group")?) {
                set(c, "slider", false)?;
            }
        }
        let before = at_list(o, "controls")?.to_vec();
        let mut reads = Reads { controls: &before, memo: HashMap::new() };
        let mut constant = HashSet::new();
        for c in list_mut(o, "controls")? {
            let id = at_str(c, "id")?.to_string();
            if reads.flags(&id)? == (false, false) {
                set(c, "value", num_at(&values, &id)?.f())?;
                set(c, "clamped", false)?;
                set(c, "inputs", list![])?;
                constant.insert(id);
            }
        }
        let built_in = |id: &str, want: Num| -> Result<Option<String>> {
            let v = num_at(&values, id)?;
            Ok(((v - want).abs() > 1e-9).then(|| v.py_str()))
        };
        for key in DRIVEN {
            for d in at_list(o, key)? {
                let id = at_str(d, "control")?;
                if constant.contains(id) {
                    let want = if key == "driven_pivots" {
                        num_in(find(at_list(o, "skeleton")?, "name", at_str(d, "bone")?)?, "center", axis_of(d)?)?
                    } else {
                        Float(0.0)
                    };
                    if let Some(v) = built_in(id, want)? {
                        return Err(Error::Value(format!("{id} is {v}: Daz would build it into the pose")));
                    }
                }
            }
            list_mut(o, key)?.retain(|d| !d.get("control").and_then(Value::as_str).is_some_and(|id| constant.contains(id)));
        }
        let mut morphs = Vec::new();
        for mut m in at_list(o, "morphs")?.to_vec() {
            let name = at_str(&m, "name")?.to_string();
            let shape = at_str(&m, "kind")? == "shape";
            match field(&m, "control")?.clone() {
                Value::Null => {
                    if !shape && dropped.contains(&name) {
                        continue;
                    }
                    if let Some(kind) = kinds.get(&name).filter(|_| !shape) {
                        set(&mut m, "kind", *kind)?;
                    }
                }
                id => {
                    let id = str_of(&id)?;
                    if constant.contains(id) {
                        if let Some(v) = built_in(id, Float(0.0))? {
                            return Err(Error::Value(format!(
                                "{name} is at {v}: Daz would build it into the rest shape"
                            )));
                        }
                        dropped.insert(name);
                        continue;
                    }
                    let kind = if reads.flags(id)?.1 { "expression" } else { "corrective" };
                    set(&mut m, "kind", kind)?;
                    if root {
                        kinds.insert(name, kind);
                    }
                }
            }
            morphs.push(m);
        }
        // the controls the morphs, channels and centres left, and a root's sliders, read
        let mut todo: Vec<String> = Vec::new();
        for m in &morphs {
            todo.extend(field(m, "control")?.as_str().filter(|id| !id.is_empty()).map(str::to_string));
        }
        for key in DRIVEN {
            for d in at_list(o, key)? {
                todo.push(at_str(d, "control")?.to_string());
            }
        }
        set(o, "morphs", morphs)?;
        let controls = at_list(o, "controls")?;
        if root {
            for c in controls {
                if field(c, "slider")?.truthy() {
                    todo.push(at_str(c, "id")?.to_string());
                }
            }
        }
        let mut kept = HashSet::new();
        while let Some(id) = todo.pop() {
            if kept.insert(id.clone()) {
                todo.extend(sources(find(controls, "id", &id)?)?.into_iter().flatten().map(str::to_string));
            }
        }
        list_mut(o, "controls")?.retain(|c| c.get("id").and_then(Value::as_str).is_some_and(|id| kept.contains(id)));
    }
    Ok(out)
}

/// (manifest, objects) of a daz_to_blender package with the records `objects`.
pub fn whole_package(objects: &Value) -> Result<Package> {
    package_of(dict_of(objects)?.iter().map(|(_, o)| o.clone()).collect())
}

/// (manifest, objects): the slider update Daz sends to add the sliders of `groups` to figures imported without them
/// (spec/FORMAT.md "Slider updates"): [`slider_split`]'s records with their expression morphs only (a fitted figure's
/// following ones included), no vertices, materials or skin weights, `source.vertex_count` the mesh's; the figure names
/// itself in update_of (its rest shape with every slider at 0, each vertex a sample).
pub fn slider_update_package(objects: &Value, groups: &[&str]) -> Result<Package> {
    let split = slider_split(objects, groups)?;
    let mut out = Vec::new();
    for (_, o) in dict_of(&split)?.iter() {
        let mut morphs = at_list(o, "morphs")?.to_vec();
        morphs.retain(|m| m.get("kind").and_then(Value::as_str) == Some("expression"));
        let itself = field(objects, at_str(o, "id")?)?;
        let drop = ["hd", "cache", "fitted_to", "shell", "strands", "animation"];
        out.push(update_of(o, "sliders", itself, &drop, Value::List(morphs))?);
    }
    package_of(out)
}
