// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What a package has beside its objects: cameras (plan item 19.1), lights and the environment (19.2), and the assets of
//! a blender_to_daz package.

use crate::cube::HD_LEVEL;
use crate::records::*;
use crate::updates::anim_t;
use crate::{dict, list};
use dbb_format::animation;
use dbb_format::num::{self, Float, Num};
use dbb_format::pose::M4;
use dbb_format::record::matrix_value;
use dbb_format::value::Value;
use dbb_format::{Result, package};

// ------------------------------------------------------------------ cameras (spec/FORMAT.md "Cameras")

/// A camera's world matrix in Daz space: at `eye`, its -Z axis towards `target`, its +Y as near world +Y as it can be,
/// then turned `roll` degrees about its view axis (counter-clockwise seen from behind the camera).
pub fn look_at(eye: [Num; 3], target: [Num; 3], roll: Num) -> Result<M4> {
    let unit = |v: [Num; 3]| -> Result<[f64; 3]> {
        let n = Float(num::sqrt(num::sum(v.map(|c| c * c)).f())?);
        Ok([v[0].div(n)?.f(), v[1].div(n)?.f(), v[2].div(n)?.f()])
    };
    let z = unit(std::array::from_fn(|i| eye[i] - target[i]))?;
    let x = unit([z[2], 0.0, -z[0]].map(Float))?; // world +Y cross z
    let y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]];
    let a = num::radians(roll.f());
    let (c, s) = (num::cos(a)?, num::sin(a)?);
    let row = |i: usize| [c * x[i] + s * y[i], -s * x[i] + c * y[i], z[i], eye[i].f()].map(Float);
    Ok([row(0), row(1), row(2), [0.0, 0.0, 0.0, 1.0].map(Float)])
}

/// `look_at` of floats
pub fn looking(eye: [f64; 3], target: [f64; 3], roll: f64) -> Result<M4> {
    look_at(eye.map(Float), target.map(Float), Float(roll))
}

/// A matrix record with every number a float
fn floats(m: &M4) -> Value {
    m.map(|r| r.map(Num::f)).value()
}

/// What a Camera record has besides its id and matrix
#[derive(Clone, Debug)]
pub struct Camera {
    pub focal: f64,
    pub frame: f64,
    pub shift: [f64; 2],
    pub size: [i64; 2],
    pub parent: Option<String>,
    pub parent_bone: Option<String>,
    pub perspective: bool,
    pub dof: bool,
    pub focal_distance: f64,
    pub f_stop: f64,
    pub blades: i64,
    pub blade_rotation: f64,
    pub active: bool,
    pub animation: Option<Value>,
}

impl Default for Camera {
    fn default() -> Camera {
        Camera {
            focal: 50.0, frame: 36.0, shift: [0.0, 0.0], size: [800, 450], parent: None, parent_bone: None,
            perspective: true, dof: false, focal_distance: 150.0, f_stop: 2.8, blades: 0, blade_rotation: 0.0,
            active: false, animation: None,
        }
    }
}

/// A Camera record (spec/FORMAT.md "Camera").
pub fn camera(id: &str, matrix: &M4, c: Camera) -> Value {
    let mut rec = dict! {
        "id" => id, "name" => id, "label" => id.replace('_', " "), "parent" => c.parent,
        "world_matrix" => floats(matrix), "perspective" => c.perspective, "focal_length" => c.focal,
        "frame_width" => c.frame, "lens_shift" => c.shift, "depth_of_field" => c.dof,
        "focal_distance" => c.focal_distance, "f_stop" => c.f_stop, "aperture_blades" => c.blades,
        "aperture_rotation" => c.blade_rotation, "render_size" => c.size, "active" => c.active,
    };
    append(&mut rec, "parent_bone", c.parent_bone.map(String::value));
    append(&mut rec, "animation", c.animation);
    rec
}

/// `if value is not None: record[key] = value`
fn append(record: &mut Value, key: &str, value: Option<Value>) {
    if let (Some(v), Some(d)) = (value, record.as_dict_mut()) {
        d.insert(key, v);
    }
}

/// The animated camera of [`add_cube_cameras`] at frame f: (world matrix, focal length, focal distance); it circles the
/// cube figure and zooms in.
pub fn cube_camera_frame(f: f64) -> Result<(M4, f64, f64)> {
    let t = anim_t(f);
    let a = num::radians(40.0 * t);
    let eye = [150.0 * num::sin(a)?, 40.0 + 10.0 * t, 150.0 * num::cos(a)?];
    Ok((looking(eye, [0.0, 10.0, 0.0], 5.0 * t)?, 50.0 + 25.0 * t, 150.0 - 20.0 * t))
}

/// The world matrix of [`add_cube_cameras`]' "Follow" at frame f of an animated package (it rises and slides).
pub fn cube_follow_frame(f: f64) -> Result<M4> {
    let t = anim_t(f);
    looking([-30.0 + 8.0 * t, 60.0 + 3.0 * t, 90.0], [0.0, 20.0, 0.0], 10.0)
}

/// Adds three cameras to a cube figure package: "Shot" (the active one, depth of field on, a six-blade aperture),
/// "Follow" (portrait, lens shift, parented to the figure's bone `upper`; with a timeline it moves:
/// [`cube_follow_frame`]) and, when the package has a timeline, "Orbit" (animated: [`cube_camera_frame`]; its f-stop
/// does not change).
pub fn add_cube_cameras(manifest: &mut Value) -> Result<()> {
    let timeline = match manifest.get_some("timeline") {
        None => None,
        Some(t) => Some((num_at(t, "current_frame")?.f(), animation::frames(t)?)),
    };
    let now = timeline.as_ref().map_or(0.0, |(now, _)| *now);
    let mut follow_animation = None;
    if let Some((_, frames)) = &timeline {
        let world = frames.iter().map(|&f| Ok(matrix_value(&cube_follow_frame(f as f64)?))).collect::<Result<Vec<_>>>()?;
        follow_animation = Some(dict! {
            "world_matrices" => world, "focal_length" => [35.0], "focal_distance" => [150.0], "f_stop" => [2.8],
        });
    }
    let figure = Some("CubeFigure".to_string());
    let mut cameras = vec![
        camera("Shot", &looking([40.0, 30.0, 120.0], [0.0, 10.0, 0.0], 0.0)?, Camera {
            dof: true, focal_distance: 120.0, f_stop: 4.0, blades: 6, blade_rotation: 15.0, active: true,
            ..Camera::default()
        }),
        camera("Follow", &cube_follow_frame(now)?, Camera {
            focal: 35.0, frame: 24.0, shift: [2.0, -1.5], size: [450, 800], parent: figure.clone(),
            parent_bone: Some("upper".to_string()), animation: follow_animation, ..Camera::default()
        }),
    ];
    if let Some((now, frames)) = timeline {
        let (mut world, mut focal, mut distance) = (Vec::new(), Vec::new(), Vec::new());
        for f in frames {
            let (m, l, d) = cube_camera_frame(f as f64)?;
            world.push(matrix_value(&m));
            focal.push(l);
            distance.push(d);
        }
        let (m, l, d) = cube_camera_frame(now)?;
        cameras.push(camera("Orbit", &m, Camera {
            focal: l, focal_distance: d, parent: figure, animation: Some(dict! {
                "world_matrices" => world, "focal_length" => focal, "focal_distance" => distance, "f_stop" => [2.8],
            }), ..Camera::default()
        }));
    }
    set(manifest, "cameras", cameras)
}

// ------------------------------------------------------------------ lights (spec/FORMAT.md "Lights and environment")

/// What a Light record has besides its id and matrix; scale: Intensity Scale, by default Daz's for the kind
#[derive(Clone, Debug)]
pub struct Light {
    pub kind: String,
    pub shape: String,
    pub photometric: bool,
    pub flux: f64,
    pub intensity: f64,
    pub scale: Option<f64>,
    pub color: [f64; 3],
    pub temperature: f64,
    pub width: f64,
    pub height: f64,
    pub two_sided: bool,
    pub illumination: String,
    pub spread: f64,
    pub exponent: f64,
    pub ies: Option<Value>,
    pub parent: Option<String>,
    pub parent_bone: Option<String>,
}

impl Default for Light {
    fn default() -> Light {
        Light {
            kind: "point".into(), shape: "point".into(), photometric: true, flux: 1500.0, intensity: 1.0, scale: None,
            color: [1.0; 3], temperature: 6500.0, width: 10.0, height: 10.0, two_sided: false,
            illumination: "on".into(), spread: 60.0, exponent: 4.0, ies: None, parent: None, parent_bone: None,
        }
    }
}

/// A Light record (spec/FORMAT.md "Light").
pub fn light(id: &str, matrix: &M4, l: Light) -> Value {
    let scale = l.scale.unwrap_or(if l.kind == "point" { 1000.0 } else { 1.0 });
    let spot = l.kind == "spot";
    let mut rec = dict! {
        "id" => id, "name" => id, "label" => id.replace('_', " "), "parent" => l.parent,
        "world_matrix" => floats(matrix), "kind" => l.kind, "illumination" => l.illumination, "color" => l.color,
        "intensity" => l.intensity, "intensity_scale" => scale, "photometric" => l.photometric, "flux" => l.flux,
        "temperature" => l.temperature, "shape" => l.shape, "width" => l.width, "height" => l.height,
        "two_sided" => l.two_sided, "render_emitter" => true, "portal" => false,
    };
    append(&mut rec, "spread_angle", spot.then_some(Value::Float(l.spread)));
    append(&mut rec, "beam_exponent", spot.then_some(Value::Float(l.exponent)));
    append(&mut rec, "ies", l.ies);
    append(&mut rec, "parent_bone", l.parent_bone.map(String::value));
    rec
}

/// What an Environment record has
#[derive(Clone, Debug)]
pub struct Environment {
    pub mode: String,
    pub intensity: f64,
    pub tint: [f64; 3],
    pub image: Option<String>,
    pub rotation: f64,
    pub orientation: [f64; 3],
    pub draw_dome: bool,
}

impl Default for Environment {
    fn default() -> Environment {
        Environment {
            mode: "dome_and_scene".into(), intensity: 1.0, tint: [1.0; 3],
            image: Some("C:/Temp/DbbContent/sky.hdr".into()), rotation: 0.0, orientation: [0.0; 3], draw_dome: true,
        }
    }
}

/// An Environment record (spec/FORMAT.md "Environment").
pub fn environment(e: Environment) -> Value {
    dict! {
        "mode" => e.mode, "intensity" => e.intensity, "tint" => e.tint, "map" => e.image, "rotation" => e.rotation,
        "orientation" => e.orientation, "draw_dome" => e.draw_dome, "sun_sky" => sun_sky(64800.0, None),
    }
}

/// A SunSky record (spec/FORMAT.md "SunSky"): Daz's defaults (Salt Lake City, 2015-03-10, 18:00 local).
pub fn sun_sky(time: f64, sun_node: Option<&str>) -> Value {
    dict! {
        "latitude" => 40.764259338378906, "longitude" => -111.89722442626953, "day" => 2457092, "time" => time,
        "utc_offset" => -6.0, "sun_node" => sun_node, "multiplier" => 0.10132, "haze" => 0.0,
        "sun_disk_intensity" => 1.0,
    }
}

/// A ToneMapping record (spec/FORMAT.md "ToneMapping"); a new Daz scene renders with iso 100, shutter 128, f_stop 8 and
/// cm2 1.
pub fn tone_mapping(iso: f64, shutter: f64, f_stop: f64, cm2: f64, enabled: bool) -> Value {
    dict! {
        "enabled" => enabled, "film_iso" => iso, "shutter_speed" => shutter, "f_stop" => f_stop, "cm2_factor" => cm2,
        "burn_highlights" => 1.0, "crush_blacks" => 0.0, "saturation" => 1.0, "vignetting" => 0.0, "gamma" => 2.2,
    }
}

/// Adds four lights, Daz's environment and tone mapping to a cube figure package: "Key" (a spot on the figure's bone
/// `upper`), "Panel" (a two-sided rectangle), "Bulb" (a sphere, not photometric, tinted) and "Sun" (distant, 3000 K).
pub fn add_cube_lights(manifest: &mut Value) -> Result<()> {
    let at = |eye: [f64; 3], y: f64| looking(eye, [0.0, y, 0.0], 0.0);
    let lights = [
        light("Key", &at([60.0, 120.0, 80.0], 10.0)?, Light {
            kind: "spot".into(), spread: 50.0, exponent: 8.0, parent: Some("CubeFigure".into()),
            parent_bone: Some("upper".into()), ..Light::default()
        }),
        light("Panel", &at([-80.0, 60.0, 40.0], 20.0)?, Light {
            shape: "rectangle".into(), width: 60.0, height: 30.0, two_sided: true, flux: 4000.0, ..Light::default()
        }),
        light("Bulb", &at([0.0, 150.0, -60.0], 0.0)?, Light {
            shape: "sphere".into(), width: 12.0, height: 12.0, photometric: false, intensity: 0.8,
            color: [1.0, 0.8, 0.6], ..Light::default()
        }),
        light("Sun", &at([100.0, 300.0, 200.0], 0.0)?, Light {
            kind: "distant".into(), flux: 20000.0, temperature: 3000.0, ..Light::default()
        }),
    ];
    set(manifest, "lights", lights)?;
    set(manifest, "environment", environment(Environment::default()))?;
    set(manifest, "tone_mapping", tone_mapping(100.0, 128.0, 8.0, 1.0, true))
}

// ------------------------------------------------------------------ assets of a blender_to_daz package

/// the folder the assets of a generated blender_to_daz package are in
pub const CONTENT_DIR: &str = "C:/Temp/DbbContent";
pub const PACKAGE_DIR: &str = "C:/Temp/DbbPackage";
const CUBE_GEOMETRY: &str = "/data/DazBlenderBridge/Tests/CubeFigure.dsf#CubeFigure-1";

/// An AssetEntry of a displacement map of the cube figure (spec/FORMAT.md "Displacement maps").
pub fn displacement_asset(content_dir: &str, material: &str) -> Value {
    let name = format!("Cube_Figure_{material}_20261205-120000");
    dict! {
        "type" => "displacement",
        "path" => format!("{content_dir}/Runtime/Textures/DazBlenderBridge/Cube Figure/{name}.png"),
        "content_dir" => content_dir, "name" => name, "target_geometry_url" => CUBE_GEOMETRY,
        "target_label" => "Cube Figure", "value" => Value::Null, "material" => material, "displacement_min" => -0.25,
        "displacement_max" => 0.25, "detail_level" => HD_LEVEL,
    }
}

/// An AssetEntry of clothing for the cube figure (spec/FORMAT.md "Clothing").
pub fn clothing_asset(content_dir: &str, package_dir: &str, saved: bool) -> Value {
    let saved = saved.then(|| format!("{content_dir}/People/Cube Figure/Clothing/DazBlenderBridge/Skirt.duf"));
    dict! {
        "type" => "clothing", "path" => format!("{package_dir}/clothing/Skirt-20261205-120000.duf"),
        "content_dir" => content_dir, "name" => "Skirt", "target_geometry_url" => CUBE_GEOMETRY,
        "target_label" => "Cube Figure", "value" => Value::Null, "projection" => "dress_loose", "saved_path" => saved,
        "smoothing" => dict! {
            "type" => "base_shape_matching", "iterations" => 2, "collide" => true, "collision_iterations" => 3,
        },
        "face_groups" => "figure", "content_type" => "Follower/Wardrobe/Skirt",
    }
}

/// A blender_to_daz manifest listing one morph and one pose preset (with `displacement`, a displacement map first; with
/// `clothing`, a clothing asset first; with `shape`, a shape preset first, plan item 21.2c).
pub fn blender_to_daz_manifest(content_dir: &str, displacement: bool, clothing: bool, shape: bool) -> Value {
    let asset = |kind: &str, path: &str, name: &str, geometry: Option<&str>, value: Option<f64>| {
        dict! {
            "type" => kind, "path" => format!("{content_dir}/{path}"), "content_dir" => content_dir, "name" => name,
            "target_geometry_url" => geometry, "target_label" => "Cube Figure", "value" => value,
        }
    };
    let mut assets = Vec::new();
    if clothing {
        assets.push(clothing_asset(content_dir, PACKAGE_DIR, true));
    }
    if displacement {
        assets.push(displacement_asset(content_dir, "Skin"));
    }
    if shape {
        let path = "People/Cube Figure/Shapes/DazBlenderBridge/Cube Figure shape.duf";
        assets.push(asset("shape", path, "Cube_Figure_shape", None, None));
    }
    let morph = "data/DazBlenderBridge/Tests/Morphs/DazBlenderBridge/Bulge.dsf";
    assets.push(asset("morph", morph, "Bulge", Some(CUBE_GEOMETRY), Some(1.0)));
    assets.push(asset("pose", "People/DazBlenderBridge/Bend.duf", "Bend", None, None));
    package::new_manifest(
        "blender_to_daz".value(),
        "Blender".value(),
        "5.3.0".value(),
        PLUGIN_VERSION.value(),
        vec![],
        assets,
        Some(CREATED.value()),
    )
}

/// The manifest of a package with two cameras that look at (0, 100, 0) and no objects.
pub fn two_cameras_package() -> Result<Value> {
    let (mut manifest, _) = crate::cube::cube_figure_package(crate::cube::Cube::default())?;
    let target = [0.0, 100.0, 0.0];
    let cameras = [
        camera("Cam_A", &looking([0.0, 160.0, 400.0], target, 0.0)?, Camera { size: [640, 360], ..Camera::default() }),
        camera("Cam_B", &looking([300.0, 150.0, 300.0], target, 0.0)?, Camera {
            size: [500, 500], active: true, ..Camera::default()
        }),
    ];
    set(&mut manifest, "objects", list![])?;
    set(&mut manifest, "cameras", cameras)?;
    Ok(manifest)
}
