// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The camera model both ways (`camera`), without Blender: a Daz camera taken to Blender's values and back is the same
//! camera (plan item 19.3), and a Blender camera of any sensor fit lands its points where a separate implementation of
//! Blender's view plane puts them (was tests/test_camera.py; plan item 29.3). tests/blender/test_camera_synth.py checks
//! the same against Blender's own projection. The records are made here as synth.camera and synth.look_at make them.

mod common;

use common::*;
use dbb_format::axes;
use dbb_format::camera::{self as C, Rows};
use dbb_format::num::{Float, Int, Num};
use dbb_format::value::{Dict, Value};

const SIZES: [[i64; 2]; 4] = [[800, 450], [450, 800], [600, 600], [1001, 733]];

fn choice<T: Copy>(rng: &mut Rng, xs: &[T]) -> T {
    xs[rng.int(0, xs.len() as i64 - 1) as usize]
}

/// synth.look_at: a camera's world matrix in Daz space, at `eye`, its -Z axis towards `target`, turned `roll` degrees
/// about its view axis
fn look_at(eye: [f64; 3], target: [f64; 3], roll: f64) -> [[f64; 4]; 4] {
    let unit = |v: [f64; 3]| {
        let n = v.iter().map(|c| c * c).sum::<f64>().sqrt();
        v.map(|c| c / n)
    };
    let z = unit(std::array::from_fn(|i| eye[i] - target[i]));
    let x = unit([z[2], 0.0, -z[0]]); // world +Y cross z
    let y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]];
    let (s, c) = roll.to_radians().sin_cos();
    let (x, y): ([f64; 3], [f64; 3]) = (std::array::from_fn(|i| c * x[i] + s * y[i]), std::array::from_fn(|i| -s * x[i] + c * y[i]));
    [[x[0], y[0], z[0], eye[0]], [x[1], y[1], z[1], eye[1]], [x[2], y[2], z[2], eye[2]], [0.0, 0.0, 0.0, 1.0]]
}

fn floats(xs: &[f64]) -> Value {
    Value::List(xs.iter().map(|&x| Value::Float(x)).collect())
}

struct Cam {
    matrix: [[f64; 4]; 4],
    focal: f64,
    frame: f64,
    shift: [f64; 2],
    size: [i64; 2],
    perspective: bool,
    dof: bool,
    focal_distance: f64,
    f_stop: f64,
    blades: i64,
    blade_rotation: f64,
}

impl Cam {
    fn at(matrix: [[f64; 4]; 4]) -> Cam {
        Cam {
            matrix,
            focal: 50.0,
            frame: 36.0,
            shift: [0.0, 0.0],
            size: [800, 450],
            perspective: true,
            dof: false,
            focal_distance: 150.0,
            f_stop: 2.8,
            blades: 0,
            blade_rotation: 0.0,
        }
    }

    /// synth.camera: a Camera record (spec/FORMAT.md "Camera")
    fn record(&self) -> Value {
        let mut d = Dict::new();
        for (k, v) in [
            ("id", Value::str("Shot")),
            ("name", Value::str("Shot")),
            ("label", Value::str("Shot")),
            ("parent", Value::Null),
            ("world_matrix", Value::List(self.matrix.iter().map(|r| floats(r)).collect())),
            ("perspective", Value::Bool(self.perspective)),
            ("focal_length", Value::Float(self.focal)),
            ("frame_width", Value::Float(self.frame)),
            ("lens_shift", floats(&self.shift)),
            ("depth_of_field", Value::Bool(self.dof)),
            ("focal_distance", Value::Float(self.focal_distance)),
            ("f_stop", Value::Float(self.f_stop)),
            ("aperture_blades", Value::Int(self.blades)),
            ("aperture_rotation", Value::Float(self.blade_rotation)),
            ("render_size", Value::List(self.size.iter().map(|&s| Value::Int(s)).collect())),
            ("active", Value::Bool(false)),
        ] {
            d.insert(k, v);
        }
        Value::Dict(d)
    }
}

fn random_record(rng: &mut Rng, perspective: bool) -> Value {
    let eye = [rng.uniform(-300.0, 300.0), rng.uniform(-50.0, 250.0), rng.uniform(-300.0, 300.0)];
    let target = [rng.uniform(-40.0, 40.0), rng.uniform(40.0, 160.0), rng.uniform(-40.0, 40.0)];
    let size = choice(rng, &SIZES);
    let dof = rng.random() < 0.5;
    let matrix = look_at(eye, target, rng.uniform(-30.0, 30.0));
    Cam {
        matrix,
        focal: choice(rng, &[18.0, 35.0, 50.0, 135.0]),
        frame: choice(rng, &[24.0, 36.0, 42.5]),
        shift: [rng.uniform(-8.0, 8.0), rng.uniform(-8.0, 8.0)],
        size,
        perspective,
        dof,
        focal_distance: rng.uniform(80.0, 600.0),
        f_stop: choice(rng, &[2.8, 16.0, 22.0]),
        blades: choice(rng, &[0, 5, 7]),
        blade_rotation: rng.uniform(-90.0, 90.0),
    }
    .record()
}

fn rows_of(v: &Value) -> Rows {
    std::array::from_fn(|i| std::array::from_fn(|j| get(v, &format!("{i}/{j}")).num().unwrap()))
}

fn top(m: &C::M4) -> Rows {
    [m[0], m[1], m[2]]
}

fn num(d: &Value, key: &str) -> f64 {
    get(d, key).num_or_bool().unwrap_or_else(|| panic!("{key}: not a number")).f()
}

/// Where Blender images `point` (metres): pixels from the left and top edges, by Blender's view plane
/// (BKE_camera_params_compute_viewplane) written out here on its own, not through camera.fitted.
fn blender_view(settings: &Value, matrix: &[[f64; 4]; 4], size: [i64; 2], point: [f64; 3]) -> [f64; 2] {
    let (w, h) = (size[0] as f64, size[1] as f64);
    let fit = get(settings, "sensor_fit").as_str().unwrap();
    let (fit, sensor) = match fit {
        "AUTO" => (if w >= h { "HORIZONTAL" } else { "VERTICAL" }, num(settings, "sensor_width")),
        "HORIZONTAL" => (fit, num(settings, "sensor_width")),
        _ => (fit, num(settings, "sensor_height")),
    };
    let viewfac = if fit == "HORIZONTAL" { w } else { h }; // pixels the sensor size and the shift are measured along
    let cols = unit_columns(matrix);
    let d: [f64; 3] = std::array::from_fn(|i| point[i] - matrix[i][3]);
    let [x, y, z]: [f64; 3] = std::array::from_fn(|j| (0..3).map(|i| cols[j][i] * d[i]).sum());
    let (mut u, mut v) = if get(settings, "type").as_str() == Some("PERSP") {
        let px = viewfac * num(settings, "lens") / sensor; // pixels per unit of x / -z
        (px * x / -z, px * y / -z)
    } else {
        let px = viewfac / num(settings, "ortho_scale");
        (px * x, px * y)
    };
    u -= num(settings, "shift_x") * viewfac;
    v -= num(settings, "shift_y") * viewfac;
    [w / 2.0 + u, h / 2.0 - v]
}

/// The camera's axes: the matrix's first three columns made unit length (camera space without the object's scale)
fn unit_columns(matrix: &[[f64; 4]; 4]) -> [[f64; 3]; 3] {
    std::array::from_fn(|j| {
        let col: [f64; 3] = std::array::from_fn(|i| matrix[i][j]);
        let n = col.iter().map(|c| c * c).sum::<f64>().sqrt();
        col.map(|c| c / n)
    })
}

/// (settings, world matrix in metres, size) of a Blender camera with any sensor fit, shift and type
fn random_blender(rng: &mut Rng) -> (Value, [[f64; 4]; 4], [i64; 2]) {
    let size = choice(rng, &SIZES);
    let rec = random_record(rng, true);
    let mut matrix: [[f64; 4]; 4] = C::blender_matrix(&rows_of(get(&rec, "world_matrix"))).map(|r| r.map(|x| x.f()));
    let ortho = rng.random() < 0.3;
    let mut s = Dict::new();
    s.insert("type", Value::str(if ortho { "ORTHO" } else { "PERSP" }));
    s.insert("lens", Value::Float(rng.uniform(12.0, 200.0)));
    s.insert("sensor_fit", Value::str(choice(rng, &["AUTO", "HORIZONTAL", "VERTICAL"])));
    s.insert("sensor_width", Value::Float(rng.uniform(20.0, 50.0)));
    s.insert("sensor_height", Value::Float(rng.uniform(15.0, 40.0)));
    s.insert("shift_x", Value::Float(rng.uniform(-0.4, 0.4)));
    s.insert("shift_y", Value::Float(rng.uniform(-0.4, 0.4)));
    s.insert("ortho_scale", Value::Float(rng.uniform(0.5, 4.0)));
    s.insert("dof.use_dof", Value::Bool(rng.random() < 0.5));
    s.insert("dof.focus_distance", Value::Float(rng.uniform(0.5, 8.0)));
    s.insert("dof.aperture_fstop", Value::Float(rng.uniform(1.4, 22.0)));
    s.insert("dof.aperture_blades", Value::Int(choice(rng, &[0, 3, 6])));
    s.insert("dof.aperture_rotation", Value::Float(rng.uniform(-1.0, 1.0)));
    let scale = rng.uniform(0.3, 3.0); // Blender renders a scaled camera as an unscaled one
    for row in matrix.iter_mut().take(3) {
        for x in row.iter_mut().take(3) {
            *x *= scale;
        }
    }
    (Value::Dict(s), matrix, size)
}

fn points_in_view(rng: &mut Rng, settings: &Value, matrix: &[[f64; 4]; 4], size: [i64; 2], n: usize) -> Vec<[f64; 3]> {
    let cols = unit_columns(matrix);
    (0..n)
        .map(|_| {
            let (u, v) = (rng.uniform(0.0, size[0] as f64), rng.uniform(0.0, size[1] as f64));
            let depth = rng.uniform(0.5, 20.0);
            // a point at that depth along the view through pixel (u, v): solve with the camera's own projection
            let base: [f64; 3] = std::array::from_fn(|i| matrix[i][3] - cols[2][i] * depth);
            let a = blender_view(settings, matrix, size, base);
            let b = blender_view(settings, matrix, size, std::array::from_fn(|i| base[i] + cols[0][i]));
            let c = blender_view(settings, matrix, size, std::array::from_fn(|i| base[i] + cols[1][i]));
            let (du, dv) = (b[0] - a[0], c[1] - a[1]);
            let (x, y) = ((u - a[0]) / du, (v - a[1]) / dv);
            std::array::from_fn(|i| base[i] + cols[0][i] * x + cols[1][i] * y)
        })
        .collect()
}

fn size_of(rec: &Value) -> [Num; 2] {
    [get(rec, "render_size/0").num().unwrap(), get(rec, "render_size/1").num().unwrap()]
}

#[test]
fn round_trip() {
    // a Daz camera to Blender and back: the same record (an orthographic one's ignored Lens Shift becomes 0)
    let mut rng = Rng::new(193);
    for n in 0..60 {
        let rec = random_record(&mut rng, n % 4 != 3);
        let settings = Value::Dict(C::blender_settings(&rec, None).unwrap());
        let matrix = C::blender_matrix(&rows_of(get(&rec, "world_matrix")));
        let (back, problems) = C::daz_camera(&settings, &top(&matrix), size_of(&rec)).unwrap();
        let back = Value::Dict(back);
        assert!(problems.is_empty(), "{n}: {problems:?}");
        for key in ["perspective", "depth_of_field", "aperture_blades", "render_size"] {
            assert!(get(&back, key).py_eq(get(&rec, key)), "{n} {key}: {:?} vs {:?}", get(&back, key), get(&rec, key));
        }
        for key in ["focal_length", "frame_width", "focal_distance", "f_stop", "aperture_rotation"] {
            let (a, b) = (num(&back, key), num(&rec, key));
            assert!((a - b).abs() <= 1e-9 * b.abs().max(1.0), "{n} {key}: {a} vs {b}");
        }
        let perspective = get(&rec, "perspective").truthy();
        for k in 0..2 {
            let want = if perspective { num(&rec, &format!("lens_shift/{k}")) } else { 0.0 };
            let have = num(&back, &format!("lens_shift/{k}"));
            assert!((have - want).abs() <= 1e-9, "{n} lens_shift: {have} vs {want}");
        }
        for r in 0..4 {
            for c in 0..4 {
                let path = format!("world_matrix/{r}/{c}");
                assert!((num(&back, &path) - num(&rec, &path)).abs() <= 1e-9, "{n} {path}");
            }
        }
    }
}

#[test]
fn projection() {
    // any Blender camera: Daz's model of its record images points where Blender's view plane does
    let mut rng = Rng::new(1193);
    let mut worst: f64 = 0.0;
    for n in 0..200 {
        let (settings, matrix, size) = random_blender(&mut rng);
        let rows = top(&matrix.map(|r| r.map(Float)));
        let (rec, problems) = C::daz_camera(&settings, &rows, i(size)).unwrap();
        assert!(problems.is_empty(), "{n}: {problems:?}");
        let mut rec = rec;
        for (k, v) in [("id", Value::str("Shot")), ("name", Value::str("Shot")), ("label", Value::str("Shot"))] {
            rec.insert(k, v);
        }
        rec.insert("parent", Value::Null);
        rec.insert("active", Value::Bool(false));
        let rec = Value::Dict(rec);
        for p in points_in_view(&mut rng, &settings, &matrix, size, 10) {
            let want = blender_view(&settings, &matrix, size, p);
            let got = C::project(&rec, axes::point_to_daz(f(p)), None, None).unwrap().expect("in front of the camera");
            worst = worst.max((got[0].f() - want[0]).abs()).max((got[1].f() - want[1]).abs());
        }
    }
    assert!(worst < 1e-6, "worst {worst}");
}

#[test]
fn skewed_and_shift_limit() {
    let rec = Cam::at(look_at([0.0, 50.0, 300.0], [0.0, 50.0, 0.0], 0.0)).record();
    let settings = C::blender_settings(&rec, None).unwrap();
    let straight = C::blender_matrix(&rows_of(get(&rec, "world_matrix")));
    let mut m = straight;
    m[0][1] = Float(m[0][1].f() + 0.3); // a parent scaled unevenly shears the camera's axes
    let size = i([800, 450]);
    let (_, problems) = C::daz_camera(&Value::Dict(settings.clone()), &top(&m), size).unwrap();
    assert_eq!(problems.len(), 1, "{problems:?}");
    assert!(problems[0].contains("skewed"), "{problems:?}");
    let mut settings = settings;
    settings.insert("lens", Value::Float(0.2)); // k = 0.01 - 36/2160 < 0
    settings.insert("shift_x", Value::Float(0.1));
    let (fields, problems) = C::daz_camera(&Value::Dict(settings.clone()), &top(&straight), size).unwrap();
    assert!(get(&Value::Dict(fields), "lens_shift").py_eq(&j("[0.0, 0.0]")));
    assert!(problems[0].contains("cannot shift"), "{problems:?}");
    settings.insert("type", Value::str("PANO"));
    assert!(matches!(C::daz_camera(&Value::Dict(settings), &top(&straight), size), Err(dbb_format::Error::Value(_))));
}

#[test]
fn shift_and_ortho_values() {
    // Lens Shift's unit (SHIFT_PER_FOCAL and SHIFT_PER_FRAME) and Daz's orthographic view height
    assert!((C::shift_offset(Int(50), Float(36.0)).f() - (50.0 / 20.0 - 36.0 / 2160.0)).abs() < 1e-12);
    assert!(C::ortho_height(Int(0), Int(5)).is_err());
    assert!((C::ortho_height(Float(50.0), Float(150.0)).unwrap().f() - 34.0 * 150.0 / 50.0).abs() < 1e-12);
}
