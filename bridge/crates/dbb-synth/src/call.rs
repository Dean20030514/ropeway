// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The generators by name, for the tests that are Python (`cargo xtask synth call`, bridge/tests/_synth.py): the names,
//! positional and keyword arguments and defaults of the Python module this crate was ported from. Arguments and results
//! are JSON values, a tuple a list. A function that changes its arguments gives them back; one with an `rng` argument
//! draws from the generator given beside the arguments (`null` in its place) and gives that back too.

use crate::capture::{self, Curves};
use crate::cube::{self, Cube};
use crate::motion::{self, Motion};
use crate::person;
use crate::records::*;
use crate::rng::Random;
use crate::scene::{self, Camera, Environment, Light};
use crate::shape::{self, Ring};
use crate::updates;
use crate::{dict, list};
use dbb_format::num::{Float, Num};
use dbb_format::pose::ByName;
use dbb_format::record::{matrix_value, number, numbers, vec3};
use dbb_format::rotation::Quat;
use dbb_format::value::{Dict, Value};
use dbb_format::{Error, Result};

/// The arguments of one call by parameter name
struct Args<'a> {
    function: &'a str,
    names: Vec<&'a str>,
    given: Vec<Option<&'a Value>>,
}

impl<'a> Args<'a> {
    /// `spec`: the parameters in order, those with a default ending in "="
    fn bind(function: &'a str, spec: &'a str, args: &'a [Value], kwargs: &'a Dict) -> Result<Args<'a>> {
        let names: Vec<&str> = spec.split_whitespace().map(|n| n.trim_end_matches('=')).collect();
        if args.len() > names.len() {
            return Err(Error::Type(format!(
                "{function}() takes at most {} positional arguments but {} were given", names.len(), args.len()
            )));
        }
        let mut given: Vec<Option<&Value>> = args.iter().map(Some).collect();
        given.resize(names.len(), None);
        for (key, v) in kwargs.iter() {
            let i = names.iter().position(|n| *n == key).ok_or_else(|| {
                Error::Type(format!("{function}() got an unexpected keyword argument '{key}'"))
            })?;
            if given[i].replace(v).is_some() {
                return Err(Error::Type(format!("{function}() got multiple values for argument '{key}'")));
            }
        }
        for (i, parameter) in spec.split_whitespace().enumerate() {
            if given[i].is_none() && !parameter.ends_with('=') {
                return Err(Error::Type(format!("{function}() missing 1 required argument: '{parameter}'")));
            }
        }
        Ok(Args { function, names, given })
    }

    /// The argument as given (None: not given)
    fn given(&self, name: &str) -> Option<&'a Value> {
        let i = self.names.iter().position(|n| *n == name).expect("a parameter of this function");
        self.given[i]
    }

    /// An argument without a default
    fn value(&self, name: &str) -> &'a Value {
        self.given(name).expect("bind() asks for it")
    }

    /// An argument whose default is None
    fn some(&self, name: &str) -> Option<&'a Value> {
        self.given(name).filter(|v| !v.is_null())
    }

    /// The argument read with `read`, `default` when not given
    fn read<T>(&self, name: &str, default: T, kind: &str, read: impl Fn(&'a Value) -> Option<T>) -> Result<T> {
        let Some(v) = self.given(name) else { return Ok(default) };
        read(v).ok_or_else(|| {
            Error::Type(format!("{}(): '{name}' is {kind} here, not {}", self.function, v.type_name()))
        })
    }

    /// The argument read with `read`, None when not given or None
    fn read_some<T>(&self, name: &str, kind: &str, read: impl Fn(&'a Value) -> Option<T>) -> Result<Option<T>> {
        self.read(name, None, kind, |v| if v.is_null() { Some(None) } else { read(v).map(Some) })
    }

    fn bool(&self, name: &str, default: bool) -> Result<bool> {
        self.read(name, default, "a bool", |v| if let Value::Bool(b) = v { Some(*b) } else { None })
    }

    fn num(&self, name: &str, default: f64) -> Result<Num> {
        self.read(name, Float(default), "a number", Value::num)
    }

    fn float(&self, name: &str, default: f64) -> Result<f64> {
        Ok(self.num(name, default)?.f())
    }

    fn int(&self, name: &str, default: i64) -> Result<i64> {
        self.read(name, default, "an int", Value::as_int)
    }

    fn str(&self, name: &str, default: &'a str) -> Result<&'a str> {
        self.read(name, default, "a str", Value::as_str)
    }

    fn string(&self, name: &str) -> Result<Option<String>> {
        self.read_some(name, "a str or None", |v| v.as_str().map(str::to_string))
    }

    /// N numbers as floats
    fn floats<const N: usize>(&self, name: &str, default: [f64; N]) -> Result<[f64; N]> {
        self.read(name, default, "a list of numbers", floats)
    }

    fn vec3(&self, name: &str) -> Result<[Num; 3]> {
        vec3(self.value(name))
    }

    fn list(&self, name: &str) -> Result<Option<&'a [Value]>> {
        self.some(name).map(list_of).transpose()
    }

    /// A list of strings
    fn strs(&self, name: &str) -> Result<Vec<&'a str>> {
        list_of(self.value(name))?.iter().map(str_of).collect()
    }

    /// `values` and `head` of a recording
    fn curves(&self) -> Result<Curves> {
        let mut out = Curves::default();
        for (name, v) in dict_of(self.value("values"))?.iter() {
            out.values.push((name.to_string(), numbers(v)?.into_iter().map(Num::f).collect()));
        }
        for h in self.list("head")?.unwrap_or_default() {
            out.head.push(vec3(h)?.map(Num::f));
        }
        Ok(out)
    }

    /// The `extra` column of a recording: none for None and ""
    fn extra(&self) -> Result<Option<&'a str>> {
        let extra = self.read("extra", Some(capture::CAPTURE_EXTRA), "a str or None", |v| match v {
            Value::Null => Some(None),
            v => v.as_str().map(Some),
        })?;
        Ok(extra.filter(|e| !e.is_empty()))
    }
}

/// A list of N numbers as floats
fn floats<const N: usize>(v: &Value) -> Option<[f64; N]> {
    let numbers: Vec<f64> = numbers(v).ok()?.into_iter().map(Num::f).collect();
    numbers.try_into().ok()
}

/// A package, or what a function changed: `(manifest, objects)`
fn pair((manifest, objects): Package) -> Value {
    list![manifest, objects]
}

fn matrices(world: &ByName<dbb_format::pose::M4>) -> Value {
    let mut out = Dict::new();
    for (name, m) in &world.items {
        out.insert(name.as_str(), matrix_value(m));
    }
    Value::Dict(out)
}

fn ring(v: &Value) -> Result<Ring> {
    let [half, y, bones, raise] = list_of(v)? else {
        return Err(Error::Value("a ring is (half width, height, bones, raise)".into()));
    };
    let weight = |(b, w): (&str, &Value)| Ok((b.to_string(), number(w)?));
    let bones = dict_of(bones)?.iter().map(weight).collect::<Result<_>>()?;
    Ok(Ring { half: number(half)?, y: number(y)?, bones, raise: number(raise)? })
}

fn moves(m: &[shape::Move]) -> Value {
    m.iter().map(|(bone, axis, c, e)| list![bone.as_str(), *axis, *c, *e]).collect::<Vec<_>>().value()
}

fn drawing<'a>(name: &str, rng: &'a mut Option<Random>) -> Result<&'a mut Random> {
    rng.as_mut().ok_or_else(|| Error::Type(format!("{name}() needs the state of a random.Random")))
}

/// Calls the function `name` as Python calls `synth.name(*args, **kwargs)`: its result, and `rng` as the call leaves it.
pub fn call(name: &str, args: &[Value], kwargs: &Dict, rng: Option<Random>) -> Result<(Value, Option<Random>)> {
    let mut rng = rng;
    let bind = |spec| Args::bind(name, spec, args, kwargs);
    let result = match name {
        // the cube figure and what goes on it
        "_identity" => bind("").map(|_| identity())?,
        "_box" => {
            let a = bind("size height y0=")?;
            let (vertices, faces) = cuboid(number(a.value("size"))?, number(a.value("height"))?, a.num("y0", 0.0)?);
            list![vertices, faces]
        }
        "_uv_set" => {
            let a = bind("name faces")?;
            uv_set(str_of(a.value("name"))?, a.value("faces"))?
        }
        "_ctl" => {
            let a = bind("cid label value lo hi clamped inputs= group= slider=")?;
            let inputs = a.given("inputs").map_or(Ok(vec![]), |v| list_of(v).map(<[Value]>::to_vec))?;
            let group = a.given("group").map_or_else(|| Value::str(TESTS), Value::clone);
            let slider = a.given("slider").map_or(Value::Bool(false), Value::clone);
            ctl(a.value("cid"), a.value("label"), a.value("value"), a.value("lo"), a.value("hi"), a.value("clamped"),
                inputs, group, slider)
        }
        "_add" => {
            let a = bind("cid scalar addend=")?;
            add(a.value("cid"), a.value("scalar"), a.given("addend").map_or(Value::Float(0.0), Value::clone))
        }
        "cube_controls" => {
            let a = bind("sliders= own=")?;
            cube::cube_controls(a.bool("sliders", false)?, a.some("own"))
        }
        "cube_slider_values" => {
            let a = bind("own= upper_x=")?;
            cube::cube_slider_values(a.some("own"), a.num("upper_x", cube::UPPER_X)?)?
        }
        "daz_preset_pose" => {
            let a = bind("fig own_pose slider_own= limits=")?;
            let limits = a.bool("limits", true)?;
            let (shown, values) =
                cube::daz_preset_pose(a.value("fig"), a.value("own_pose"), a.some("slider_own"), limits)?;
            list![shown, values]
        }
        "add_rotation_limits" => {
            let a = bind("fig limits=")?;
            let mut fig = a.value("fig").clone();
            cube::add_rotation_limits(&mut fig, a.some("limits"))?;
            fig
        }
        "add_constant_offset" => {
            let a = bind("fig degrees=")?;
            let mut fig = a.value("fig").clone();
            cube::add_constant_offset(&mut fig, a.num("degrees", cube::CONSTANT_Y)?)?;
            fig
        }
        "cube_figure" => {
            let a = bind("sliders= own=")?;
            cube::cube_figure(a.bool("sliders", false)?, a.some("own"))?
        }
        "box_prop" => bind("").map(|_| cube::box_prop())?,
        "cube_cap_graft" => cube::cube_cap_graft(bind("sliders=")?.bool("sliders", false)?)?,
        "_translate" => matrix_value(&translate(bind("d")?.vec3("d")?)),
        "cube_shirt" => {
            let a = bind("fig= grin=")?;
            cube::cube_shirt(a.some("fig"), a.bool("grin", false)?)?
        }
        "fitted_to_of" => {
            let a = bind("fig samples=")?;
            let index = |v: &Value| v.as_int().ok_or_else(|| Error::Type("samples are vertex indices".into()));
            let samples = a.list("samples")?.map(|s| s.iter().map(index).collect::<Result<Vec<_>>>()).transpose()?;
            cube::fitted_to_of(a.value("fig"), samples.as_deref())?
        }
        "cube_shirt_alone_package" => pair(cube::cube_shirt_alone_package(bind("fig=")?.some("fig"))?),
        "cube_shell" => bind("").map(|_| cube::cube_shell())?,
        "cube_hair_strands" => {
            bind("")?;
            let hair = cube::cube_hair_strands();
            list![hair.counts, hair.materials, hair.points]
        }
        "cube_hair" => bind("").map(|_| cube::cube_hair())?,
        "write_cube_hair" => {
            let a = bind("folder objects")?;
            cube::write_cube_hair(str_of(a.value("folder"))?, a.value("objects"))?.value()
        }
        "cube_rest_with_morphs" => cube::cube_rest_with_morphs(bind("fig=")?.some("fig"))?,
        "cube_hd_points" => cube::cube_hd_points(bind("level=")?.int("level", cube::HD_LEVEL)?)?.value(),
        "write_cube_hd" => {
            let a = bind("folder objects")?;
            cube::write_cube_hd(str_of(a.value("folder"))?, a.value("objects"))?.value()
        }
        "cube_figure_package" => {
            let a = bind("graft= shell= hair= hd_level= sliders= animated= shirt= constant= limits=")?;
            let on = |name: &str| a.bool(name, false);
            pair(cube::cube_figure_package(Cube {
                graft: on("graft")?,
                shell: on("shell")?,
                hair: on("hair")?,
                hd_level: a.int("hd_level", 0)?,
                sliders: on("sliders")?,
                animated: on("animated")?,
                shirt: on("shirt")?,
                constant: on("constant")?,
                limits: on("limits")?,
            })?)
        }

        // the stick person
        "_person_bones" => {
            bind("")?;
            let of = |b: person::PersonBone| list![b.name, b.parent, b.center, b.end, b.order];
            person::person_bones().into_iter().map(of).collect::<Vec<_>>().value()
        }
        "_bone" => {
            let a = bind("name parent center end order orientation=")?;
            let turn: Quat = a.floats("orientation", [1.0, 0.0, 0.0, 0.0])?.map(Float);
            let (parent, order) = (a.string("parent")?, str_of(a.value("order"))?);
            person::bone(str_of(a.value("name"))?, parent.as_deref(), a.vec3("center")?, a.vec3("end")?, order, turn)
        }
        "_posed" => {
            let a = bind("skeleton rotations=")?;
            person::posed(a.value("skeleton"), a.some("rotations"))?
        }
        "_mesh" => {
            let a = bind("vertices faces group")?;
            mesh(a.value("vertices").clone(), a.value("faces").clone(), str_of(a.value("group"))?, 1, 2)?
        }
        "person_figure" => person::person_figure(bind("rotations=")?.some("rotations"))?,
        "_stick_figure" => {
            let a = bind("skeleton rid label rotations=")?;
            let (id, label) = (str_of(a.value("rid"))?, str_of(a.value("label"))?);
            person::stick_figure(a.value("skeleton").clone(), id, label, a.some("rotations"))?
        }
        "person_shirt" => person::person_shirt(bind("rotations=")?.some("rotations"))?,
        "person_package" => {
            let a = bind("shirt= rotations=")?;
            pair(person::person_package(a.bool("shirt", false)?, a.some("rotations"))?)
        }
        "person_shirt_alone_package" => pair(bind("").and_then(|_| person::person_shirt_alone_package())?),
        "_g38_name" => person::g38_name(str_of(bind("name")?.value("name"))?)?.value(),
        "_descendants" => {
            let a = bind("bones root")?;
            let mut bones = Vec::new();
            for b in list_of(a.value("bones"))? {
                let b = list_of(b)?;
                let [name, parent, ..] = b else { return Err(Error::Value("a bone starts (name, parent)".into())) };
                bones.push((str_of(name)?, parent.as_str()));
            }
            person::descendants(&bones, str_of(a.value("root"))?).value()
        }
        "genesis_person" => {
            let a = bind("kind= a_pose=")?;
            person::genesis_person(a.str("kind", "genesis9")?, a.bool("a_pose", true)?)?
        }
        "genesis_person_package" => {
            let a = bind("kind= a_pose=")?;
            pair(person::genesis_person_package(a.str("kind", "genesis9")?, a.bool("a_pose", true)?)?)
        }

        // motion to retarget
        "mixamo_skeleton" => {
            let a = bind("prefix= size=")?;
            motion::mixamo_skeleton(a.str("prefix", motion::MIXAMO_PREFIX)?, a.num("size", motion::MOTION_SIZE)?)
        }
        "random_motion" => {
            let a = bind("skeleton rng frames= amplitude= walk=")?;
            let d = Motion::default();
            let how = Motion {
                frames: a.int("frames", d.frames)?,
                amplitude: a.float("amplitude", d.amplitude)?,
                walk: a.float("walk", d.walk)?,
            };
            motion::random_motion(a.value("skeleton"), drawing(name, &mut rng)?, how)?
        }
        "bvh_text" => {
            let a = bind("skeleton motion fps= order=")?;
            let (fps, order) = (a.num("fps", motion::MOTION_FPS)?, a.str("order", motion::BVH_ORDER)?);
            motion::bvh_text(a.value("skeleton"), a.value("motion"), fps, order)?.value()
        }
        "bvh_pose" => {
            let a = bind("skeleton frame order=")?;
            motion::bvh_pose(a.value("skeleton"), a.value("frame"), a.str("order", motion::BVH_ORDER)?)?
        }

        // animation, vertex caches, pose and slider updates
        "_anim_t" => updates::anim_t(number(bind("f")?.value("f"))?.f()).value(),
        "_turn_y" => {
            let a = bind("degrees move")?;
            matrix_value(&updates::turn_y(number(a.value("degrees"))?.f(), a.vec3("move")?)?)
        }
        "cube_frame" => updates::cube_frame(number(bind("f")?.value("f"))?.f())?,
        "add_cube_animation" => {
            let a = bind("manifest objects")?;
            let (mut manifest, mut objects) = (a.value("manifest").clone(), a.value("objects").clone());
            updates::add_cube_animation(&mut manifest, &mut objects)?;
            list![manifest, objects]
        }
        "cube_posed_package" => {
            let a = bind("f shirt= tip_twist=")?;
            let (f, shirt) = (number(a.value("f"))?.f(), a.bool("shirt", true)?);
            pair(updates::cube_posed_package(f, shirt, a.num("tip_twist", 0.0)?)?)
        }
        "pose_update_package" => {
            let a = bind("manifest objects")?;
            pair(updates::pose_update_package(a.value("manifest"), a.value("objects"))?)
        }
        "cube_slider_family" => updates::cube_slider_family(bind("own=")?.some("own"))?,
        "_bone_rotations" => updates::bone_rotations(bind("objects")?.value("objects"))?,
        "slider_split" => {
            let a = bind("objects groups")?;
            updates::slider_split(a.value("objects"), &a.strs("groups")?)?
        }
        "whole_package" => pair(updates::whole_package(bind("objects")?.value("objects"))?),
        "slider_update_package" => {
            let a = bind("objects groups")?;
            pair(updates::slider_update_package(a.value("objects"), &a.strs("groups")?)?)
        }
        "cube_cache_object_points" | "cube_cache_world_points" => {
            let a = bind("f fig=")?;
            let points = if name.contains("world") {
                updates::cube_cache_world_points
            } else {
                updates::cube_cache_object_points
            };
            points(number(a.value("f"))?.f(), a.some("fig"))?.value()
        }
        "add_cube_cache" => {
            let a = bind("manifest objects")?;
            let mut objects = a.value("objects").clone();
            updates::add_cube_cache(a.value("manifest"), &mut objects)?;
            list![a.value("manifest"), objects]
        }
        "cube_cache_points" => {
            let points = updates::cube_cache_points(bind("timeline")?.value("timeline"))?;
            points.into_iter().map(f64::from).collect::<Vec<_>>().value()
        }
        "write_cube_cache" => {
            let a = bind("folder manifest objects")?;
            updates::write_cube_cache(str_of(a.value("folder"))?, a.value("manifest"), a.value("objects"))?.value()
        }

        // figures with shape sliders
        "random_shape" => {
            bind("rng")?;
            shape::random_shape(drawing(name, &mut rng)?)
        }
        "random_shape_pose" => {
            let amplitude = bind("rng amplitude=")?.float("amplitude", 35.0)?;
            shape::random_shape_pose(drawing(name, &mut rng)?, amplitude)
        }
        "_shape_object_matrix" => matrix_value(&shape::shape_object_matrix(number(bind("scale")?.value("scale"))?)?),
        "shape_controls" => shape::shape_controls(bind("own=")?.some("own"))?.value(),
        "shape_values" => {
            let a = bind("own= user= controls=")?;
            shape::shape_values(a.some("own"), a.some("user"), a.list("controls")?)?
        }
        "shape_daz_pose" => {
            let a = bind("fig own= user=")?;
            let shown = shape::shape_daz_pose(a.value("fig"), a.some("own"), a.some("user"))?;
            list![shown.pose, shown.centers, matrix_value(&shown.object), shown.values]
        }
        "shape_daz_world" => {
            let a = bind("objects own= user=")?;
            let (world, values) = shape::shape_daz_world(a.value("objects"), a.some("own"), a.some("user"))?;
            list![matrices(&world), values]
        }
        "shape_daz_vertices" => {
            let a = bind("objects own= user=")?;
            let (vertices, world) = shape::shape_daz_vertices(a.value("objects"), a.some("own"), a.some("user"))?;
            list![vertices, matrices(&world)]
        }
        "_ring_mesh" => {
            let a = bind("rings scale=")?;
            let rings = list_of(a.value("rings"))?.iter().map(ring).collect::<Result<Vec<_>>>()?;
            let m = shape::ring_mesh(&rings, a.num("scale", 1.0)?);
            list![m.vertices, m.faces, m.weights]
        }
        "_shape_mesh" => {
            let a = bind("verts faces name")?;
            shape::shape_mesh(a.value("verts").clone(), a.value("faces").clone(), str_of(a.value("name"))?)?
        }
        "shape_figure" => {
            let a = bind("own= user=")?;
            shape::shape_figure(a.some("own"), a.some("user"))?
        }
        "shape_sleeve" => shape::shape_sleeve(bind("fig")?.value("fig"))?,
        "shape_mouth" => {
            let a = bind("fig own= user=")?;
            shape::shape_mouth(a.value("fig"), a.some("own"), a.some("user"))?
        }
        "shape_figure_package" => {
            let a = bind("own= user=")?;
            pair(shape::shape_figure_package(a.some("own"), a.some("user"))?)
        }
        "_person_bends" => bind("").map(|_| moves(&shape::person_bends()))?,
        "_person_shape_moves" => {
            bind("")?;
            let mut out = Dict::new();
            for (slider, m) in shape::person_shape_moves() {
                out.insert(slider, moves(&m));
            }
            Value::Dict(out)
        }
        "person_shape_figure" => shape::person_shape_figure(bind("own=")?.some("own"))?,
        "person_shape_package" => pair(shape::person_shape_package(bind("own=")?.some("own"))?),

        // cameras, lights, the environment, assets
        "look_at" => {
            let a = bind("eye target roll=")?;
            matrix_value(&scene::look_at(a.vec3("eye")?, a.vec3("target")?, a.num("roll", 0.0)?)?)
        }
        "camera" => {
            let a = bind("cid matrix focal= frame= shift= size= parent= parent_bone= perspective= dof= \
                          focal_distance= f_stop= blades= blade_rotation= active= animation=")?;
            let d = Camera::default();
            let size = |v: &Value| match list_of(v).ok()? {
                [w, h] => Some([w.as_int()?, h.as_int()?]),
                _ => None,
            };
            scene::camera(str_of(a.value("cid"))?, &m4(a.value("matrix"))?, Camera {
                focal: a.float("focal", d.focal)?,
                frame: a.float("frame", d.frame)?,
                shift: a.floats("shift", d.shift)?,
                size: a.read("size", d.size, "two ints", size)?,
                parent: a.string("parent")?,
                parent_bone: a.string("parent_bone")?,
                perspective: a.bool("perspective", d.perspective)?,
                dof: a.bool("dof", d.dof)?,
                focal_distance: a.float("focal_distance", d.focal_distance)?,
                f_stop: a.float("f_stop", d.f_stop)?,
                blades: a.int("blades", d.blades)?,
                blade_rotation: a.float("blade_rotation", d.blade_rotation)?,
                active: a.bool("active", d.active)?,
                animation: a.some("animation").cloned(),
            })
        }
        "cube_camera_frame" => {
            let (m, focal, distance) = scene::cube_camera_frame(number(bind("f")?.value("f"))?.f())?;
            list![matrix_value(&m), focal, distance]
        }
        "cube_follow_frame" => matrix_value(&scene::cube_follow_frame(number(bind("f")?.value("f"))?.f())?),
        "add_cube_cameras" | "add_cube_lights" => {
            let a = bind("manifest objects")?;
            let mut manifest = a.value("manifest").clone();
            let add = if name == "add_cube_cameras" { scene::add_cube_cameras } else { scene::add_cube_lights };
            add(&mut manifest)?;
            list![manifest, a.value("objects")]
        }
        "light" => {
            let a = bind("lid matrix kind= shape= photometric= flux= intensity= scale= color= temperature= width= \
                          height= two_sided= illumination= spread= exponent= ies= parent= parent_bone=")?;
            let d = Light::default();
            scene::light(str_of(a.value("lid"))?, &m4(a.value("matrix"))?, Light {
                kind: a.str("kind", &d.kind)?.to_string(),
                shape: a.str("shape", &d.shape)?.to_string(),
                photometric: a.bool("photometric", d.photometric)?,
                flux: a.float("flux", d.flux)?,
                intensity: a.float("intensity", d.intensity)?,
                scale: a.read_some("scale", "a number or None", |v| v.num().map(Num::f))?,
                color: a.floats("color", d.color)?,
                temperature: a.float("temperature", d.temperature)?,
                width: a.float("width", d.width)?,
                height: a.float("height", d.height)?,
                two_sided: a.bool("two_sided", d.two_sided)?,
                illumination: a.str("illumination", &d.illumination)?.to_string(),
                spread: a.float("spread", d.spread)?,
                exponent: a.float("exponent", d.exponent)?,
                ies: a.some("ies").cloned(),
                parent: a.string("parent")?,
                parent_bone: a.string("parent_bone")?,
            })
        }
        "environment" => {
            let a = bind("mode= intensity= tint= image= rotation= orientation= draw_dome=")?;
            let d = Environment::default();
            scene::environment(Environment {
                mode: a.str("mode", &d.mode)?.to_string(),
                intensity: a.float("intensity", d.intensity)?,
                tint: a.floats("tint", d.tint)?,
                image: if a.given("image").is_some() { a.string("image")? } else { d.image },
                rotation: a.float("rotation", d.rotation)?,
                orientation: a.floats("orientation", d.orientation)?,
                draw_dome: a.bool("draw_dome", d.draw_dome)?,
            })
        }
        "sun_sky" => {
            let a = bind("time= sun_node=")?;
            scene::sun_sky(a.float("time", 64800.0)?, a.string("sun_node")?.as_deref())
        }
        "tone_mapping" => {
            let a = bind("iso= shutter= f_stop= cm2= enabled=")?;
            let (iso, shutter, f_stop) = (a.float("iso", 100.0)?, a.float("shutter", 128.0)?, a.float("f_stop", 8.0)?);
            scene::tone_mapping(iso, shutter, f_stop, a.float("cm2", 1.0)?, a.bool("enabled", true)?)
        }
        "displacement_asset" => {
            let a = bind("content_dir= material=")?;
            scene::displacement_asset(a.str("content_dir", scene::CONTENT_DIR)?, a.str("material", "Skin")?)
        }
        "clothing_asset" => {
            let a = bind("content_dir= package_dir= saved=")?;
            let package_dir = a.str("package_dir", scene::PACKAGE_DIR)?;
            scene::clothing_asset(a.str("content_dir", scene::CONTENT_DIR)?, package_dir, a.bool("saved", true)?)
        }
        "blender_to_daz_manifest" => {
            let a = bind("content_dir= displacement= clothing= shape=")?;
            let on = |name: &str| a.bool(name, false);
            let content_dir = a.str("content_dir", scene::CONTENT_DIR)?;
            scene::blender_to_daz_manifest(content_dir, on("displacement")?, on("clothing")?, on("shape")?)
        }

        // face capture recordings
        "capture_curves" => {
            let a = bind("count seed=")?;
            let count = a.value("count").as_int().ok_or_else(|| Error::Type("count is an int".into()))?;
            let c = capture::capture_curves(count.max(0) as usize, a.int("seed", 0)?)?;
            let mut values = Dict::new();
            for (name, v) in c.values {
                values.insert(name, v.value());
            }
            list![values, c.head]
        }
        "llf_csv" => {
            let a = bind("values head rate= start= extra=")?;
            let ints = |v: &Value| -> Option<[i64; 4]> {
                list_of(v).ok()?.iter().map(Value::as_int).collect::<Option<Vec<_>>>()?.try_into().ok()
            };
            let start = a.read("start", capture::LLF_START, "four ints", ints)?;
            let (text, seconds) = capture::llf_csv(&a.curves()?, a.int("rate", 60)?, start, a.extra()?)?;
            list![text, seconds]
        }
        "facecap_name" => capture::facecap_name(str_of(bind("name")?.value("name"))?).value(),
        "facecap_txt" => {
            let a = bind("values head rate= extra=")?;
            let rate = a.read("rate", Num::Int(60), "a number", Value::num)?;
            let (text, seconds) = capture::facecap_txt(&a.curves()?, rate, a.extra()?)?;
            list![text, seconds]
        }
        "ifacialmocap_frame" => {
            let a = bind("values k head= version= extra=")?;
            let k = a.value("k").as_int().and_then(|k| usize::try_from(k).ok());
            let k = k.ok_or_else(|| Error::Type("k is the number of a frame".into()))?;
            let (text, sent) = capture::ifacialmocap_frame(&a.curves()?, k, a.int("version", 2)?, a.extra()?)?;
            let mut values = Dict::new();
            for (name, v) in sent {
                values.insert(name, Value::Float(v));
            }
            list![text, values]
        }
        _ => return Err(Error::Key(format!("no generator named {name}"))),
    };
    Ok((result, rng))
}

/// Every constant of the generators by its Python name
pub fn constants() -> Value {
    let table = |pairs: &[(&str, &str)]| {
        let mut out = Dict::new();
        for (k, v) in pairs {
            out.insert(*k, v.value());
        }
        out
    };
    let split = || {
        let mut out = Dict::new();
        for (k, halves) in person::G38_SPLIT {
            out.insert(k, halves.value());
        }
        out
    };
    let bones = || {
        shape::SHAPE_BONES.map(|b| list![
            b.name, b.parent, b.center, b.end, b.center_per, b.end_per, b.inherits_scale, b.turn.map(|a| ("X", a)),
            b.order,
        ])
    };
    let rings = || {
        let of = |r: Ring| {
            let mut bones = Dict::new();
            for (b, w) in r.bones {
                bones.insert(b, w.value());
            }
            list![r.half, r.y, bones, r.raise]
        };
        shape::shape_rings().into_iter().map(of).collect::<Vec<_>>()
    };
    let [(elbow, at_elbow), (knee, at_knee)] = shape::PERSON_BENDS;
    dict! {
        "PLUGIN_VERSION" => PLUGIN_VERSION,
        "CREATED" => CREATED,
        "BEND_KEYS" => cube::BEND_KEYS,
        "TIP_SCALAR" => cube::TIP_SCALAR,
        "TESTS" => TESTS,
        "SMILE" => cube::SMILE,
        "HAPPY" => cube::HAPPY,
        "SMILE_FROM_HAPPY" => cube::SMILE_FROM_HAPPY,
        "SQUINT_KEYS" => cube::SQUINT_KEYS,
        "UPPER_Z_PER_SMILE" => cube::UPPER_Z_PER_SMILE,
        "TIP_Y_PER_HAPPY" => cube::TIP_Y_PER_HAPPY,
        "UPPER_CENTER_PER_SMILE" => cube::UPPER_CENTER_PER_SMILE,
        "UPPER_X" => cube::UPPER_X,
        "CUBE_LIMITS" => cube::cube_limits(),
        "CONSTANT_Y" => cube::CONSTANT_Y,
        "NODE_ROTATION_ORDER" => cube::NODE_ROTATION_ORDER,
        "GRAFT_GAP_CM" => cube::GRAFT_GAP_CM,
        "CAP_FIX_KEYS" => cube::CAP_FIX_KEYS,
        "SHIRT_UPPER_Y" => cube::SHIRT_UPPER_Y,
        "FLAP_X" => cube::FLAP_X,
        "SHIRT_FIX_KEYS" => cube::SHIRT_FIX_KEYS,
        "FINGERS" => person::FINGERS,
        "CUFF_Z" => person::CUFF_Z,
        "SLEEVE_FIX_KEYS" => person::SLEEVE_FIX_KEYS,
        "A_POSE_ARM" => person::A_POSE_ARM,
        "A_POSE_LEG" => person::A_POSE_LEG,
        "G38_MIDDLE" => table(&person::G38_MIDDLE),
        "G38_SIDE" => table(&person::G38_SIDE),
        "G38_SPLIT" => split(),
        "MOTION_FPS" => motion::MOTION_FPS,
        "MOTION_FRAMES" => motion::MOTION_FRAMES,
        "MOTION_SIZE" => motion::MOTION_SIZE,
        "BVH_ORDER" => motion::BVH_ORDER,
        "_MIXAMO_MIDDLE" => motion::MIXAMO_MIDDLE,
        "_MIXAMO_SIDE" => motion::MIXAMO_SIDE,
        "_MIXAMO_FINGERS" => motion::MIXAMO_FINGERS,
        "SHELL_OFFSET_CM" => cube::SHELL_OFFSET_CM,
        "HAIR_POINTS" => cube::HAIR_POINTS,
        "HAIR_STEP_CM" => cube::HAIR_STEP_CM,
        "HD_LEVEL" => cube::HD_LEVEL,
        "HD_BUMP_CM" => cube::HD_BUMP_CM,
        "ANIM_FPS" => updates::ANIM_FPS,
        "ANIM_START" => updates::ANIM_START,
        "ANIM_FRAMES" => updates::ANIM_FRAMES,
        "ANIM_CURRENT" => updates::ANIM_CURRENT,
        "EXPRESSIONS" => updates::EXPRESSIONS,
        "FACE" => updates::FACE,
        "ZERO_OWN" => updates::zero_own(),
        "SHAPE_PEOPLE" => shape::SHAPE_PEOPLE,
        "SHAPE_PROPORTIONS" => shape::SHAPE_PROPORTIONS,
        "TALL" => shape::TALL,
        "HEAD_SIZE" => shape::HEAD_SIZE,
        "SIZE" => shape::SIZE,
        "SHAPE_OWN" => shape::shape_own(),
        "SHAPE_RINGS" => rings(),
        "SHAPE_BONES" => bones(),
        "HIP_Y_PER_TALL" => shape::HIP_Y_PER_TALL,
        "HEAD_SCALE_PER_SIZE" => shape::HEAD_SCALE_PER_SIZE,
        "JAW_SCALE_PER_SIZE" => shape::JAW_SCALE_PER_SIZE,
        "FIGURE_SCALE_PER_SIZE" => shape::FIGURE_SCALE_PER_SIZE,
        "BEND_FIX_PER_DEGREE" => shape::BEND_FIX_PER_DEGREE,
        "EYE_TURN" => shape::EYE_TURN,
        "LOOK_PER_DEGREE" => shape::LOOK_PER_DEGREE,
        "LOOK_DELTAS" => shape::LOOK_DELTAS,
        "SHAPE_USER" => shape::shape_user(),
        "MOUTH_TONGUE" => shape::MOUTH_TONGUE,
        "TONGUE_SCALE_PER_SIZE" => shape::TONGUE_SCALE_PER_SIZE,
        "PERSON_ARMS" => shape::PERSON_ARMS,
        "PERSON_HEIGHT" => shape::PERSON_HEIGHT,
        "PERSON_SIZE" => shape::PERSON_SIZE,
        "PERSON_SHAPE_OWN" => shape::person_shape_own(),
        "PERSON_ARMS_CM" => shape::PERSON_ARMS_CM,
        "PERSON_HEIGHT_CM" => shape::PERSON_HEIGHT_CM,
        "PERSON_ELBOW_CM" => shape::PERSON_ELBOW_CM,
        "PERSON_SCALE_PER_SIZE" => shape::PERSON_SCALE_PER_SIZE,
        "PERSON_TORSO" => shape::PERSON_TORSO,
        "PERSON_BENDS" => dict! { elbow => at_elbow, knee => at_knee },
        "CACHE_WOBBLE_CM" => updates::CACHE_WOBBLE_CM,
        "LLF_COLUMNS" => capture::LLF_COLUMNS,
        "CAPTURE_EXTRA" => capture::CAPTURE_EXTRA,
    }
}
