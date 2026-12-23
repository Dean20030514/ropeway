// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Generated test data: figures, packages, motion and recordings with no Daz content in them. dbb-format's tests, the
//! Blender tests (through `cargo xtask synth` and bridge/tests/_synth.py) and DazBlenderMCP's checks use the same ones.
//!
//! Every function gives the records of format/SPEC.md as [`Value`](dbb_format::value::Value)s. By name, with JSON
//! arguments: [`call()`].

pub mod call;
pub mod capture;
pub mod cube;
pub mod motion;
pub mod person;
pub mod records;
pub mod rng;
pub mod scene;
pub mod shape;
pub mod updates;

pub use call::{call, constants};
pub use records::{IntoValue, Package};
pub use rng::Random;
