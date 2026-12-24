// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The Python module `dbb_format`: the Python face of `crates/dbb-format` (plan item 29). Each submodule keeps the
//! name, the functions, the constants and the exceptions of the Python module it replaced, and stands in
//! `sys.modules` as `dbb_format.<name>`. Arguments are read as the Python code read them (unpacking, indexing,
//! `float()`), numbers keep Python's int/float distinction ([`Num`]); what comes back is plain Python data.

use dbb_format::num::Num;
use dbb_format::{Error, IoError};
use pyo3::exceptions::{
    PyAttributeError, PyException, PyIndexError, PyKeyError, PyOSError, PyOverflowError, PyTypeError, PyValueError, PyZeroDivisionError,
};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyFloat, PyInt, PyList, PyTuple};

mod animation;
mod arkit;
mod arrays;
mod axes;
mod camera;
mod dson;
mod facecap;
mod formula;
mod hd;
mod ifacialmocap;
mod lights;
mod mailbox;
mod material;
mod package;
mod png;
mod pointcache;
mod pose;
mod retarget;
mod rotation;
mod schema;
mod shells;
mod sliders;
mod strands;
mod subd;
mod value;

pyo3::create_exception!(dbb_format.formula, FormulaError, PyValueError);
pyo3::create_exception!(dbb_format.subd, SubdError, PyException);
pyo3::create_exception!(dbb_format.png, PNGError, PyException);
pyo3::create_exception!(dbb_format.strands, StrandsError, PyException);
pyo3::create_exception!(dbb_format.hd, HDError, PyException);
pyo3::create_exception!(dbb_format.pointcache, CacheError, PyException);
pyo3::create_exception!(dbb_format.dson, DsonError, PyValueError);
pyo3::create_exception!(
    dbb_format.dson,
    MorphMismatch,
    DsonError,
    "The edited mesh cannot become a morph of the original (vertex count differs)."
);
pyo3::create_exception!(dbb_format.mailbox, MailboxError, PyException, "A message that cannot be written or read.");

/// The Python exception for an error of the crate
pub(crate) fn err(py: Python<'_>, e: Error) -> PyErr {
    match e {
        Error::Value(m) => PyValueError::new_err(m),
        Error::Type(m) => PyTypeError::new_err(m),
        Error::Attribute(m) => PyAttributeError::new_err(m),
        Error::Key(k) => PyKeyError::new_err(k),
        Error::Index(m) => PyIndexError::new_err(m),
        Error::ZeroDivision(m) => PyZeroDivisionError::new_err(m),
        Error::Overflow(m) => PyOverflowError::new_err(m),
        Error::Formula(m) => FormulaError::new_err(m),
        Error::Subd(m) => SubdError::new_err(m),
        Error::Png(m) => PNGError::new_err(m),
        Error::Strands(m) => StrandsError::new_err(m),
        Error::Hd(m) => HDError::new_err(m),
        Error::Cache(m) => CacheError::new_err(m),
        Error::Dson(m) => DsonError::new_err(m),
        Error::MorphMismatch(m) => MorphMismatch::new_err(m),
        Error::Package { message, errors } => package::package_error(py, message, errors),
        Error::Struct(m) => module_error(py, "struct", "error", m),
        Error::Zlib(m) => module_error(py, "zlib", "error", m),
        Error::Csv(m) => module_error(py, "_csv", "Error", m),
        Error::Io { error, path } => os_error(py, &error, &path),
    }
}

/// `struct.error(m)`, `zlib.error(m)`, `_csv.Error(m)` (`csv.Error`)
fn module_error(py: Python<'_>, module: &str, class: &str, m: String) -> PyErr {
    let made = || -> PyResult<PyErr> {
        let cls = py.import(module)?.getattr(class)?;
        Ok(PyErr::from_value(cls.call1((m.clone(),))?))
    };
    made().unwrap_or_else(|e| e)
}

/// The OSError subclass Python's own `open()` raises: errno and `os.strerror` (on Windows errno from the system
/// error code, as Python maps it), the path as its filename
fn os_error(py: Python<'_>, e: &IoError, path: &str) -> PyErr {
    let made = || -> PyResult<PyErr> {
        let oserror = py.import("builtins")?.getattr("OSError")?;
        let Some(code) = e.code else {
            return Ok(PyOSError::new_err(e.message.clone()));
        };
        let errno: i32 = if cfg!(windows) {
            oserror.call1((0, "", path, code))?.getattr("errno")?.extract()?
        } else {
            code
        };
        let strerror = py.import("os")?.call_method1("strerror", (errno,))?;
        Ok(PyErr::from_value(oserror.call1((errno, strerror, path))?))
    };
    made().unwrap_or_else(|e| e)
}

/// An argument whose Python default is not `None`: missing is `Given(None)`, a `None` given is kept
/// (`Given(Some(None))`), as the Python functions told them apart (signature default `Given(None)`).
pub(crate) struct Given<'py>(pub(crate) Option<Bound<'py, PyAny>>);

impl<'a, 'py> FromPyObject<'a, 'py> for Given<'py> {
    type Error = PyErr;

    fn extract(obj: Borrowed<'a, 'py, PyAny>) -> PyResult<Self> {
        Ok(Given(Some(obj.to_owned())))
    }
}

/// A Python error a callback raised while the crate ran, kept to raise once it returns
#[derive(Default)]
pub(crate) struct Raised(std::cell::RefCell<Option<PyErr>>);

impl Raised {
    /// Keep ; the crate gets an error it passes back up
    pub(crate) fn keep(&self, e: PyErr) -> Error {
        *self.0.borrow_mut() = Some(e);
        Error::Value("callback failed".into())
    }

    /// The error to raise for what the crate returned: the callback's own when one raised
    pub(crate) fn err(&self, py: Python<'_>, e: Error) -> PyErr {
        self.0.borrow_mut().take().unwrap_or_else(|| err(py, e))
    }
}

/// A crate result as a Python one
pub(crate) fn ok<T>(py: Python<'_>, r: dbb_format::Result<T>) -> PyResult<T> {
    r.map_err(|e| err(py, e))
}

pub(crate) fn type_name(o: &Bound<'_, PyAny>) -> String {
    o.get_type().name().map(|n| n.to_string()).unwrap_or_else(|_| "object".into())
}

/// A number as Python arithmetic sees it: int (bool and `__index__` included) or float (`__float__` included)
pub(crate) fn num(o: &Bound<'_, PyAny>) -> PyResult<Num> {
    if let Ok(f) = o.cast::<PyFloat>() {
        return Ok(Num::Float(f.value()));
    }
    if let Ok(i) = o.cast::<PyInt>() {
        return Ok(match i.extract::<i64>() {
            Ok(v) => Num::Int(v),
            Err(_) => Num::Float(i.extract::<f64>()?),
        });
    }
    if o.hasattr("__index__")? {
        let i = o.py().import("operator")?.call_method1("index", (o,))?;
        return num(&i);
    }
    if o.hasattr("__float__")? {
        return Ok(Num::Float(o.call_method0("__float__")?.extract()?));
    }
    Err(PyTypeError::new_err(format!("unsupported operand type for arithmetic: '{}'", type_name(o))))
}

/// `float(o)`
pub(crate) fn float(o: &Bound<'_, PyAny>) -> PyResult<f64> {
    if let Ok(f) = o.cast::<PyFloat>() {
        return Ok(f.value());
    }
    o.py().import("builtins")?.getattr("float")?.call1((o,))?.extract()
}

/// A number back in Python
pub(crate) fn py_num<'py>(py: Python<'py>, n: Num) -> Bound<'py, PyAny> {
    match n {
        Num::Int(i) => i.into_pyobject(py).expect("int").into_any(),
        Num::Float(f) => PyFloat::new(py, f).into_any(),
    }
}

pub(crate) fn num_tuple<'py>(py: Python<'py>, ns: &[Num]) -> PyResult<Bound<'py, PyTuple>> {
    PyTuple::new(py, ns.iter().map(|&n| py_num(py, n)))
}

pub(crate) fn num_list<'py>(py: Python<'py>, ns: &[Num]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, ns.iter().map(|&n| py_num(py, n)))
}

pub(crate) fn float_tuple<'py>(py: Python<'py>, xs: &[f64]) -> PyResult<Bound<'py, PyTuple>> {
    PyTuple::new(py, xs)
}

/// The items of an iterable
pub(crate) fn items<'py>(o: &Bound<'py, PyAny>) -> PyResult<Vec<Bound<'py, PyAny>>> {
    o.try_iter()?.collect()
}

/// `a, b, c = o`
pub(crate) fn unpack<'py, const N: usize>(o: &Bound<'py, PyAny>) -> PyResult<[Bound<'py, PyAny>; N]> {
    let py = o.py();
    let it = o.try_iter().map_err(|e| {
        if e.is_instance_of::<PyTypeError>(py) {
            PyTypeError::new_err(format!("cannot unpack non-iterable {} object", type_name(o)))
        } else {
            e
        }
    })?;
    let mut v = Vec::with_capacity(N);
    for x in it {
        let x = x?;
        if v.len() == N {
            return Err(PyValueError::new_err(format!("too many values to unpack (expected {N})")));
        }
        v.push(x);
    }
    if v.len() < N {
        return Err(PyValueError::new_err(format!("not enough values to unpack (expected {N}, got {})", v.len())));
    }
    Ok(v.try_into().unwrap_or_else(|_| unreachable!()))
}

/// `a, b, c = o` of numbers
pub(crate) fn nums<const N: usize>(o: &Bound<'_, PyAny>) -> PyResult<[Num; N]> {
    let items = unpack::<N>(o)?;
    let mut out = [Num::Int(0); N];
    for (slot, x) in out.iter_mut().zip(&items) {
        *slot = num(x)?;
    }
    Ok(out)
}

/// `o[i]`
pub(crate) fn at<'py>(o: &Bound<'py, PyAny>, i: usize) -> PyResult<Bound<'py, PyAny>> {
    o.get_item(i)
}

/// `[[m[i][j] for j in range(C)] for i in range(R)]` of numbers
pub(crate) fn rows<const R: usize, const C: usize>(m: &Bound<'_, PyAny>) -> PyResult<[[Num; C]; R]> {
    let mut out = [[Num::Int(0); C]; R];
    for (i, row) in out.iter_mut().enumerate() {
        let r = at(m, i)?;
        for (j, slot) in row.iter_mut().enumerate() {
            *slot = num(&at(&r, j)?)?;
        }
    }
    Ok(out)
}

/// A matrix as a list of lists
pub(crate) fn matrix_list<'py, const C: usize>(py: Python<'py>, m: &[[Num; C]]) -> PyResult<Bound<'py, PyList>> {
    PyList::new(py, m.iter().map(|r| num_list(py, r)).collect::<PyResult<Vec<_>>>()?)
}

/// A matrix of floats as a tuple of tuples
pub(crate) fn float_rows<'py, const C: usize>(py: Python<'py>, m: &[[f64; C]]) -> PyResult<Bound<'py, PyTuple>> {
    PyTuple::new(py, m.iter().map(|r| float_tuple(py, r)).collect::<PyResult<Vec<_>>>()?)
}

/// A plain value an `array.array` holds
pub(crate) trait Plain: Copy {
    const SIZE: usize;
    fn from_ne(b: &[u8]) -> Self;
    fn put(self, out: &mut Vec<u8>);
}

macro_rules! plain {
    ($($t:ty),*) => {$(
        impl Plain for $t {
            const SIZE: usize = std::mem::size_of::<$t>();
            fn from_ne(b: &[u8]) -> Self {
                <$t>::from_ne_bytes(b.try_into().expect("item size"))
            }
            fn put(self, out: &mut Vec<u8>) {
                out.extend_from_slice(&self.to_ne_bytes());
            }
        }
    )*};
}
plain!(u8, i8, u16, i32, u32, i64, f32, f64);

/// `array.array(code, o)`'s values: Python's own conversion and its errors (OverflowError, TypeError)
pub(crate) fn typed_values<T: Plain>(o: &Bound<'_, PyAny>, code: &str) -> PyResult<Vec<T>> {
    let py = o.py();
    let arr = py.import("array")?.getattr("array")?.call1((code, o))?;
    let b = arr.call_method0("tobytes")?;
    let b = b.cast::<PyBytes>()?;
    Ok(b.as_bytes().chunks_exact(T::SIZE).map(T::from_ne).collect())
}

/// `array.array(code, values)`
pub(crate) fn typed_array<'py, T: Plain>(py: Python<'py>, code: &str, v: &[T]) -> PyResult<Bound<'py, PyAny>> {
    let mut buf = Vec::with_capacity(v.len() * T::SIZE);
    for &x in v {
        x.put(&mut buf);
    }
    py.import("array")?.getattr("array")?.call1((code, PyBytes::new(py, &buf)))
}

/// The bytes of a bytes-like object (`bytes(o)`)
pub(crate) fn bytes_of(o: &Bound<'_, PyAny>) -> PyResult<Vec<u8>> {
    if let Ok(b) = o.cast::<PyBytes>() {
        return Ok(b.as_bytes().to_vec());
    }
    let b = o.py().import("builtins")?.getattr("bytes")?.call1((o,))?;
    Ok(b.cast::<PyBytes>()?.as_bytes().to_vec())
}

/// Which build this module is: set by `cargo xtask` when it builds the module for the extension, which writes the same
/// text into `dbb_format.build` next to it (blender/ropeway/__init__.py asks for a restart of Blender when they differ:
/// an extension updated while Blender runs, whose process keeps the old module loaded).
const BUILD: &str = match option_env!("ROPEWAY_MODULE_BUILD") {
    Some(build) => build,
    None => "dev",
};

/// Exchange package format shared by the "Daz to Blender" and "Blender to Daz" plugins (spec/FORMAT.md).
// not named dbb_format: #[pymodule] makes a `mod` of the function's name, which would hide the crate dbb_format
#[pymodule]
#[pyo3(name = "dbb_format")]
fn dbb_format_py(m: &Bound<'_, PyModule>) -> PyResult<()> {
    let py = m.py();
    // by batch of plan item 29: 29.1, 29.2, 29.3
    let subs = [
        axes::module(py)?,
        formula::module(py)?,
        lights::module(py)?,
        png::module(py)?,
        retarget::module(py)?,
        rotation::module(py)?,
        shells::module(py)?,
        strands::module(py)?,
        subd::module(py)?,
        schema::module(py)?,
        arrays::module(py)?,
        hd::module(py)?,
        pointcache::module(py)?,
        package::module(py)?,
        camera::module(py)?,
        dson::module(py)?,
        pose::module(py)?,
        sliders::module(py)?,
        arkit::module(py)?,
        facecap::module(py)?,
        ifacialmocap::module(py)?,
        animation::module(py)?,
        material::module(py)?,
        mailbox::module(py)?,
    ];
    // A compiled module is no package: `import dbb_format.axes` finds a submodule only through sys.modules, under the
    // name this module was imported by (dbb_format in the tests, bl_ext.user_default.ropeway.dbb_format in Blender).
    let full = m.name()?.to_string();
    let loaded = py.import("sys")?.getattr("modules")?;
    let mut names = Vec::new();
    for sub in &subs {
        let name = sub.name()?.to_string();
        m.add_submodule(sub)?;
        let path = format!("{full}.{name}");
        sub.setattr("__name__", &path)?; // after add_submodule, which takes the attribute's name from it
        loaded.set_item(&path, sub)?;
        names.push(name);
    }
    for (from, public) in PUBLIC {
        for name in public {
            m.add(*name, m.getattr(from)?.getattr(*name)?)?;
        }
    }
    m.add("MODULES", PyTuple::new(py, names)?)?;
    m.add("BUILD", BUILD)?;
    // `add` lists every name in __all__
    m.setattr("__all__", PyList::new(py, PUBLIC.map(|(_, public)| public).concat())?)
}

/// What `dbb_format` itself has, from its submodules
const PUBLIC: [(&str, &[&str]); 2] = [
    ("schema", &["FORMAT", "FORMAT_VERSION", "is_compatible", "validate_manifest", "validate_object", "validate_package_data"]),
    ("package", &["Package", "PackageError", "new_manifest", "read_package", "write_package"]),
];
