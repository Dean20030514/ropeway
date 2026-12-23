// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The generated samples of the integration tests, a group for each test file, made by dbb-synth (plan item 29.4):
//! packages as {"manifest", "objects"} roots, records, recordings.

use super::{get, list, set};
use dbb_format::value::Value;
use dbb_format::{Result, animation, arkit, mailbox, schema};
use dbb_synth::capture::{self, Curves};
use dbb_synth::cube::{self, Cube};
use dbb_synth::person;
use dbb_synth::scene::{self, Camera};
use dbb_synth::shape;
use dbb_synth::updates::{self, EXPRESSIONS, FACE};
use dbb_synth::{IntoValue, Package, Random, dict, list as values};

/// The samples of a group: a dict of values by name
pub fn samples(group: &str) -> Value {
    let made = match group {
        "animation" => animation(),
        "arrays" => arrays(),
        "dson" => dson(),
        "facecap" => facecap(),
        "hd" => hd(),
        "ifacialmocap" => ifacialmocap(),
        "package" => package(),
        "pointcache" => pointcache(),
        "pose" => pose(),
        "schema" => schema(),
        "schema_rules" => schema_rules(),
        "sliders" => sliders(),
        _ => panic!("no samples for {group:?}"),
    };
    made.unwrap_or_else(|e| panic!("the samples of {group:?}: {e}"))
}

fn root((manifest, objects): Package) -> Value {
    dict! { "manifest" => manifest, "objects" => objects }
}

const PLAIN: Cube = Cube {
    graft: false, shell: false, hair: false, hd_level: 0, sliders: false, animated: false, shirt: false,
    constant: false, limits: false,
};
const ANIMATED: Cube = Cube { sliders: true, animated: true, ..PLAIN };
/// The cube figure and its shirt with the sliders and the animation: what the pose updates start from
const DRESSED: Cube = Cube { shirt: true, ..ANIMATED };

fn cube_package(with: Cube) -> Result<Value> {
    Ok(root(cube::cube_figure_package(with)?))
}

/// The pose update of a package
fn pose_update((manifest, objects): Package) -> Result<Value> {
    Ok(root(updates::pose_update_package(&manifest, &objects)?))
}

/// The slider update of the cube family with the sliders of `groups`
fn slider_update(groups: &[&str]) -> Result<Value> {
    Ok(root(updates::slider_update_package(&updates::cube_slider_family(None)?, groups)?))
}

/// The generated daz_to_blender package (cube figure with sliders, an HD shape, animation and a vertex cache, hat prop,
/// cap graft, paint shell, hair, and a shirt fitted to a cube figure the package does not carry, cameras and lights;
/// the strand, HD and cache files are not written): tests/_support.py's sample_d2b()
fn sample_d2b() -> Result<Value> {
    let everything = Cube { graft: true, shell: true, hair: true, hd_level: 1, ..ANIMATED };
    let (mut manifest, mut objects) = cube::cube_figure_package(everything)?;
    updates::add_cube_cache(&manifest, &mut objects)?;
    set(&mut manifest, "content_dirs", ["C:/Daz Library", "/mnt/More Daz"].value()); // plan item 12.2 (rule 24)
    let (_, mut alone) = cube::cube_shirt_alone_package(None)?; // plan item 12.4 (rule 25)
    let every_fifth = get(&alone, "CubeShirt/fitted_to/samples").items().iter().step_by(5).cloned().collect();
    set(&mut alone, "CubeShirt/fitted_to/samples", Value::List(every_fifth));
    let shirt = get(&alone, "CubeShirt").clone();
    list(&mut manifest, "objects").push(dict! {
        "id" => "CubeShirt", "type" => "figure", "file" => "objects/CubeShirt.json", "label" => get(&shirt, "label"),
    });
    set(&mut objects, "CubeShirt", shirt);
    scene::add_cube_cameras(&mut manifest)?; // plan item 19.1 (rule 30)
    scene::add_cube_lights(&mut manifest)?; // plan item 19.2 (rule 31)
    Ok(root((manifest, objects)))
}

/// tests/animation.rs: the animated cube figure package with the cap graft, and what Daz shows at each of its frames
fn animation() -> Result<Value> {
    let (manifest, objects) = cube::cube_figure_package(Cube { graft: true, ..ANIMATED })?;
    let timeline = get(&manifest, "timeline");
    let frames = animation::frames(timeline)?;
    Ok(dict! {
        "timeline" => timeline,
        "objects" => objects,
        "frames" => frames.iter().map(|&f| updates::cube_frame(f as f64)).collect::<Result<Vec<_>>>()?,
        "anim_t" => frames.iter().map(|&f| updates::anim_t(f as f64)).collect::<Vec<_>>(),
        "constants" => dict! {
            "UPPER_X" => cube::UPPER_X, "ANIM_START" => updates::ANIM_START, "ANIM_CURRENT" => updates::ANIM_CURRENT,
        },
    })
}

/// tests/arrays.rs: the objects of packages with every kind of list
fn arrays() -> Result<Value> {
    let everything = Cube { graft: true, shell: true, hair: true, ..DRESSED };
    let objects = |root: Value| get(&root, "objects").clone();
    let posed = updates::cube_posed_package(12.0, true, 0.0f64.into())?;
    Ok(dict! {
        "stored" => dict! {
            "cube_figure_package(graft, shell, hair, sliders, animated, shirt)" => objects(cube_package(everything)?),
            "person_package(shirt)" => person::person_package(true, None)?.1,
            "cube_shirt_alone_package()" => cube::cube_shirt_alone_package(None)?.1,
            "pose_update_package(cube_posed_package(12))" => objects(pose_update(posed)?),
            "slider_update_package(cube_slider_family(), [FACE, EXPRESSIONS])" =>
                objects(slider_update(&[FACE, EXPRESSIONS])?),
        },
        "cube_figure_package()" => cube_package(PLAIN)?,
    })
}

/// tests/dson.rs; the test puts its content folder where @CONTENT@ stands
fn dson() -> Result<Value> {
    Ok(dict! {
        "cube_figure()" => cube::cube_figure(false, None)?,
        "blender_to_daz_manifest(content)" => scene::blender_to_daz_manifest("@CONTENT@", false, false, false),
    })
}

/// {name: values}, [[head angles]] of a recording
fn curves(c: &Curves) -> (Value, Value) {
    let mut out = dict! {};
    for (name, v) in &c.values {
        set(&mut out, name, v.clone().value());
    }
    (out, c.head.clone().value())
}

/// tests/facecap.rs: Live Link Face CSV and Face Cap TXT recordings of the generated curves, with what they hold
fn facecap() -> Result<Value> {
    let extra = Some(capture::CAPTURE_EXTRA);
    let recording = |c: &Curves, rate: i64, start: [i64; 4]| {
        let (text, secs) = capture::llf_csv(c, rate, start, extra)?;
        Ok(dict! { "text" => text, "secs" => secs })
    };
    let llf = |c: &Curves| Ok(capture::llf_csv(c, 60, capture::LLF_START, extra)?.0);
    let fc = |c: &Curves| capture::facecap_txt(c, 60i64.into(), extra);
    let c = capture::capture_curves(130, 0)?;
    let small = capture::capture_curves(3, 0)?;
    let headed = |head: [f64; 3]| Curves { values: small.values.clone(), head: vec![head; 3] };
    // one 20 degree angle at a time, every row the same
    let one_angle = [[20.0, 0.0, 0.0], [0.0, 20.0, 0.0], [0.0, 0.0, 20.0]].map(headed);
    let (values, head) = curves(&c);
    let (fc_text, fc_secs) = fc(&c)?;
    Ok(dict! {
        "values" => values,
        "head" => head,
        "llf" => recording(&c, 60, capture::LLF_START)?, // crosses midnight, quarter frames on odd rows
        "llf_30" => recording(&c, 30, [10, 0, 0, 3])?,
        "facecap" => dict! { "text" => fc_text, "secs" => fc_secs },
        "llf_one_angle" => one_angle.iter().map(llf).collect::<Result<Vec<_>>>()?,
        "facecap_one_angle" => one_angle.iter().map(|c| Ok(fc(c)?.0)).collect::<Result<Vec<_>>>()?,
        "llf_40" => llf(&capture::capture_curves(40, 0)?)?,
        "llf_yaw_roll" => llf(&headed([20.0, 0.0, 15.0]))?,
        "LLF_COLUMNS" => capture::LLF_COLUMNS,
        "facecap_names" => arkit::NAMES.iter().map(|n| capture::facecap_name(n)).collect::<Vec<_>>(),
        "CAPTURE_EXTRA" => capture::CAPTURE_EXTRA,
    })
}

/// tests/hd.rs
fn hd() -> Result<Value> {
    Ok(dict! {
        "cube_figure()" => cube::cube_figure(false, None)?,
        "cube_figure_package(hd_level=2)" => cube_package(Cube { hd_level: 2, ..PLAIN })?,
        // the package whose paint shell gets an HD record
        "cube_figure_package(shell=True)" => cube_package(Cube { shell: true, ..PLAIN })?,
        // the points cube::write_cube_hd() hands to hd::write
        "cube_hd_points(level)" => cube::cube_hd_points(2)?,
    })
}

/// tests/ifacialmocap.rs: frames of the generated curves as the app sends them, and the values sent
fn ifacialmocap() -> Result<Value> {
    let c = capture::capture_curves(20, 0)?;
    let mut frames = Vec::new();
    for version in [2, 1] {
        for k in [0, 7, 19] {
            let (text, sent) = capture::ifacialmocap_frame(&c, k, version, Some(capture::CAPTURE_EXTRA))?;
            let mut values = dict! {};
            for (name, v) in sent {
                set(&mut values, &name, v.value());
            }
            frames.push(dict! { "version" => version, "k" => k, "text" => text, "sent" => values });
        }
    }
    let (values, head) = curves(&c);
    Ok(dict! {
        "values" => values, "head" => head, "frames" => frames, "CAPTURE_EXTRA" => capture::CAPTURE_EXTRA,
    })
}

/// tests/package.rs
fn package() -> Result<Value> {
    let hair = cube::cube_hair_strands();
    let bent = dict! { "l_forearm" => [0, 0, 40] };
    let skeleton = |figure: Value| get(&figure, "skeleton").clone();
    let update = |groups: &[&str]| {
        let mut update = slider_update(groups)?;
        set(&mut update, "groups", groups.value());
        Ok(update)
    };
    Ok(dict! {
        "cube" => cube_package(PLAIN)?,
        "box_prop" => cube::box_prop(),
        "persons" => [
            root(person::person_package(false, None)?), root(person::person_package(true, None)?),
            root(person::person_shirt_alone_package()?),
        ],
        "person_figure_skeleton" => skeleton(person::person_figure(None)?),
        "person_shirt_skeleton" => skeleton(person::person_shirt(None)?),
        "pose_updates" => [
            pose_update(updates::cube_posed_package(12.0, true, 0.0f64.into())?)?,
            pose_update(cube::cube_figure_package(DRESSED)?)?,
            pose_update(person::person_package(true, Some(&bent))?)?,
        ],
        "slider_family" => updates::cube_slider_family(None)?,
        "slider_face" => FACE,
        "slider_updates" => [update(&[FACE])?, update(&[EXPRESSIONS])?, update(&[FACE, EXPRESSIONS])?],
        "hair" => cube_package(Cube { hair: true, ..PLAIN })?,
        // what cube::write_cube_hair() writes into the strand file
        "hair_strands" => dict! { "counts" => hair.counts, "materials" => hair.materials, "points" => hair.points },
    })
}

/// tests/pointcache.rs
fn pointcache() -> Result<Value> {
    let (manifest, mut objects) = cube::cube_figure_package(ANIMATED)?;
    updates::add_cube_cache(&manifest, &mut objects)?;
    // updates::cube_cache_points() without its last step: the Daz-space points it hands to pointcache::from_daz
    let mut flat = Vec::new();
    for f in animation::frames(get(&manifest, "timeline"))? {
        flat.extend(updates::cube_cache_object_points(f as f64, None)?.into_iter().flatten());
    }
    let last = updates::ANIM_START + updates::ANIM_FRAMES - 1;
    Ok(dict! {
        "ANIM_START" => updates::ANIM_START,
        "ANIM_FRAMES" => updates::ANIM_FRAMES,
        "add_cube_cache(cube_figure_package(sliders, animated))" => root((manifest, objects)),
        // the package whose hair gets a cache record
        "cube_figure_package(hair, sliders, animated)" => cube_package(Cube { hair: true, ..ANIMATED })?,
        "blender_to_daz_manifest()[assets]" =>
            get(&scene::blender_to_daz_manifest(scene::CONTENT_DIR, false, false, false), "assets"),
        "cube_cache_points(timeline) in Daz space" => flat,
        "cube_cache_object_points(ANIM_START + ANIM_FRAMES - 1)" =>
            updates::cube_cache_object_points(last as f64, None)?,
    })
}

/// tests/pose.rs
fn pose() -> Result<Value> {
    let zero = dict! { "CubeFigure:Smile" => 0.0, "CubeFigure:Happy" => 0.0 };
    Ok(dict! {
        "cube_figure()" => cube::cube_figure(false, None)?,
        "cube_figure(sliders=True)" => cube::cube_figure(true, None)?,
        "cube_slider_values()" => cube::cube_slider_values(None, cube::UPPER_X.into())?,
        "cube_slider_values(own 0)" => cube::cube_slider_values(Some(&zero), cube::UPPER_X.into())?,
    })
}

/// The manifest of a blender_to_daz package
fn b2d(displacement: bool, clothing: bool, shape: bool) -> Value {
    scene::blender_to_daz_manifest(scene::CONTENT_DIR, displacement, clothing, shape)
}

/// tests/schema.rs: the roots the validator tests walk and the records they copy fields from; one message of each
/// mailbox record, every optional part filled in
fn schema() -> Result<Value> {
    let sender = dict! { "app" => "Blender", "app_version" => "5.2.3", "plugin_version" => "0.1.0" };
    let now = mailbox::utc(Some(1796476530.592))?;
    let options = dict! { "apply_daz_pose" => true };
    let action = Value::str("import_package");
    let request = mailbox::new_request("C:/pkg/manifest.json", sender.clone(), options, action, "blender")?;
    let (format, version) = (schema::MAILBOX_FORMAT, schema::MAILBOX_VERSION);
    Ok(dict! {
        "d2b" => sample_d2b()?,
        // a pose update (plan item 14.2, rule 26), the animated cube figure and its shirt
        "pose_update" => pose_update(cube::cube_figure_package(DRESSED)?)?,
        // a slider update (plan item 14.3, rule 26), the Face sliders and the shirt's Grin
        "slider_update" => slider_update(&[FACE])?,
        // shape sliders (plan item 21.1), the shape figure and its sleeve
        "shape_sliders" => root(shape::shape_figure_package(None, None)?),
        "b2d_displacement" => dict! { "manifest" => b2d(true, false, false) },
        "b2d_clothing" => dict! { "manifest" => b2d(false, true, false) },
        "b2d" => b2d(false, false, false),
        "cube_figure" => cube::cube_figure(false, None)?,
        "box_prop" => cube::box_prop(),
        "MailboxPresence" => dict! {
            "format" => format, "format_version" => version, "program" => sender.clone(), "pid" => 1234,
            "started" => now.as_str(), "updated" => now.as_str(), "actions" => ["import_package"],
        },
        "MailboxRequest" => &request,
        "MailboxReply" => dict! {
            "format" => format, "format_version" => version, "id" => get(&request, "id"), "created" => now,
            "sender" => sender, "ok" => true, "message" => "Blender imported 2 objects", "warnings" => ["a warning"],
            "seconds" => 1.5,
        },
    })
}

/// [path in the cube figure, type] of the lists of a type checked as a whole
fn block_arrays(root: &Value) -> Vec<(Value, &'static str)> {
    let figure = get(root, "objects/CubeFigure");
    let mut out = vec![
        (values!["mesh", "vertices"], "vec3"), (values!["mesh", "faces"], "polygon"),
        (values!["mesh", "face_group_indices"], "integer"), (values!["mesh", "face_materials"], "integer"),
        (values!["mesh", "face_groups"], "string"), (values!["mesh", "uv_sets", 0, "coords"], "vec2"),
        (values!["mesh", "uv_sets", 0, "face_indices"], "array<integer>"),
    ];
    let Value::Dict(weights) = get(figure, "skin/weights") else { panic!("weights are a dict") };
    out.extend(weights.iter().map(|(bone, _)| (values!["skin", "weights", bone], "weight")));
    for (i, morph) in get(figure, "morphs").items().iter().enumerate() {
        if !get(morph, "deltas").is_empty() {
            out.push((values!["morphs", i, "deltas"], "delta"));
        }
    }
    out
}

/// 600 random changes to those lists: [path, item, index into the test's 16 bad values, how, index inside the item or
/// None]
fn block_cases(root: &Value) -> Vec<Value> {
    const BAD: u32 = 16;
    let arrays = block_arrays(root);
    let mut rng = Random::new(1501);
    let mut out = Vec::new();
    for _ in 0..600 {
        let (path, _) = rng.choice(&arrays);
        let steps: Vec<String> = path.items().iter().map(Value::py_str).collect();
        let changed = get(root, &format!("objects/CubeFigure/{}", steps.join("/"))).items().into_owned();
        let i = rng.randrange(changed.len() as u32) as usize;
        let (bad, how) = (rng.randrange(BAD), rng.randrange(4));
        let inside = match &changed[i] {
            Value::List(item) if how == 1 && !item.is_empty() => Some(rng.randrange(item.len() as u32) as usize),
            _ => None,
        };
        out.push(values![path, i, i64::from(bad), i64::from(how), inside]);
    }
    out
}

/// tests/schema_rules.rs
fn schema_rules() -> Result<Value> {
    let d2b = sample_d2b()?;
    let family = updates::cube_slider_family(None)?;
    let shirt = pose_update(cube::cube_figure_package(Cube { sliders: true, shirt: true, ..PLAIN })?)?;
    let clothing = |saved: bool| scene::clothing_asset(scene::CONTENT_DIR, scene::PACKAGE_DIR, saved);
    let shot = scene::looking([0.0, 0.0, 100.0], [0.0, 0.0, 0.0], 0.0)?;
    let arrays = block_arrays(&d2b).into_iter().map(|(path, kind)| values![path, kind]).collect::<Vec<_>>();
    Ok(dict! {
        "d2b" => &d2b,
        "update" => pose_update(cube::cube_figure_package(DRESSED)?)?,
        "slider_update" => slider_update(&[FACE])?,
        "cube_figure" => cube::cube_figure(false, None)?,
        "box_prop" => cube::box_prop(),
        "b2d" => b2d(false, false, false),
        "b2d_displacement" => b2d(true, false, false),
        "b2d_shape" => b2d(false, false, true),
        "b2d_clothing" => b2d(false, true, false),
        "clothing_asset" => clothing(true),
        "clothing_asset_saved" => clothing(true),
        "clothing_asset_unsaved" => clothing(false),
        "fitted_to_of_cube" => cube::fitted_to_of(get(&d2b, "objects/CubeFigure"), None)?,
        "slider_family_materials" => get(&family, "CubeFigure/materials"),
        "slider_family_corrective" => get(&family, "CubeFigure/morphs/1"),
        "pose_update_shirt" => get(&shirt, "objects/CubeShirt"),
        "camera_shot" => scene::camera("Shot", &shot, Camera::default()),
        "node_rotation_order" => cube::NODE_ROTATION_ORDER,
        "block_arrays" => arrays,
        "block_cases" => block_cases(&d2b),
    })
}

/// tests/sliders.rs
fn sliders() -> Result<Value> {
    let figure = cube::cube_figure(true, None)?;
    let mut constant = figure.clone();
    cube::add_constant_offset(&mut constant, cube::CONSTANT_Y.into())?;
    Ok(dict! {
        "cube_figure()" => cube::cube_figure(false, None)?,
        "cube_figure(sliders=True)" => figure,
        "add_constant_offset(cube_figure(sliders=True))" => constant,
        "cube_slider_values()" => cube::cube_slider_values(None, cube::UPPER_X.into())?,
        "constants" => dict! {
            "SMILE" => cube::SMILE, "HAPPY" => cube::HAPPY, "UPPER_X" => cube::UPPER_X,
            "TIP_SCALAR" => cube::TIP_SCALAR, "CONSTANT_Y" => cube::CONSTANT_Y,
        },
    })
}
