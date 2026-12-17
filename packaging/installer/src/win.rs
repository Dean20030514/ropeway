// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The Windows calls the installer needs: Daz Studio's settings in the registry (read only), the names of the running
//! processes, running a program as administrator (the user answers the UAC prompt), the local time. Adapted from
//! DazBlenderMCP's `rust/src/win.rs` (same author, GPL-3.0-or-later): `registry_values`, `process_names`, `elevate`,
//! `local_time`. Elsewhere the functions are stand-ins that find nothing, so the platform-independent parts build and
//! test on Linux (CI).

#[cfg(windows)]
pub use imp::*;
#[cfg(not(windows))]
pub use stand_in::*;

#[cfg(windows)]
mod imp {
    use std::collections::{BTreeMap, BTreeSet};
    use std::ffi::OsStr;
    use std::os::windows::ffi::{OsStrExt, OsStringExt};
    use std::path::Path;
    use windows_sys::Win32::Foundation::{CloseHandle, ERROR_CANCELLED, ERROR_MORE_DATA, GetLastError, INVALID_HANDLE_VALUE};
    use windows_sys::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW, TH32CS_SNAPPROCESS,
    };
    use windows_sys::Win32::System::Registry::{
        HKEY, HKEY_CURRENT_USER, KEY_READ, REG_EXPAND_SZ, REG_SZ, RegCloseKey, RegEnumValueW, RegOpenKeyExW,
    };
    use windows_sys::Win32::System::SystemInformation::GetLocalTime;
    use windows_sys::Win32::System::Threading::{GetExitCodeProcess, INFINITE, WaitForSingleObject};
    use windows_sys::Win32::UI::Shell::{SEE_MASK_NOCLOSEPROCESS, SHELLEXECUTEINFOW, ShellExecuteExW};

    fn wide(text: &OsStr) -> Vec<u16> {
        text.encode_wide().chain(Some(0)).collect()
    }

    fn from_wide(buf: &[u16]) -> String {
        let end = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
        std::ffi::OsString::from_wide(&buf[..end]).to_string_lossy().into_owned()
    }

    /// The text values (REG_SZ, REG_EXPAND_SZ as stored) of HKCU\<key>, read only; empty when it cannot be read.
    pub fn registry_text(key: &str) -> BTreeMap<String, String> {
        let mut out = BTreeMap::new();
        let mut handle: HKEY = std::ptr::null_mut();
        let name = wide(OsStr::new(key));
        // SAFETY: valid NUL-terminated name and out pointer; the key is closed below.
        if unsafe { RegOpenKeyExW(HKEY_CURRENT_USER, name.as_ptr(), 0, KEY_READ, &mut handle) } != 0 {
            return out;
        }
        let (mut name_buf, mut data) = (vec![0u16; 16384], vec![0u8; 4096]);
        let mut index = 0;
        loop {
            let (mut name_len, mut data_len, mut kind) = (name_buf.len() as u32, data.len() as u32, 0u32);
            // SAFETY: buffers and their lengths match; `handle` is open.
            let status = unsafe {
                RegEnumValueW(handle, index, name_buf.as_mut_ptr(), &mut name_len, std::ptr::null(), &mut kind,
                    data.as_mut_ptr(), &mut data_len)
            };
            if status == ERROR_MORE_DATA {
                data.resize(data.len() * 4, 0);
                continue;
            }
            if status != 0 {
                break;
            }
            if kind == REG_SZ || kind == REG_EXPAND_SZ {
                let bytes = &data[..data_len as usize];
                let units: Vec<u16> = bytes.as_chunks::<2>().0.iter().map(|c| u16::from_le_bytes(*c)).collect();
                out.insert(String::from_utf16_lossy(&name_buf[..name_len as usize]), from_wide(&units));
            }
            index += 1;
        }
        // SAFETY: opened above.
        unsafe { RegCloseKey(handle) };
        out
    }

    /// Lower-case image names of the running processes.
    pub fn process_names() -> BTreeSet<String> {
        let mut names = BTreeSet::new();
        // SAFETY: the snapshot handle is closed below; the entry's size is set before use.
        unsafe {
            let snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
            if snapshot == INVALID_HANDLE_VALUE {
                return names;
            }
            let mut entry: PROCESSENTRY32W = std::mem::zeroed();
            entry.dwSize = std::mem::size_of::<PROCESSENTRY32W>() as u32;
            let mut more = Process32FirstW(snapshot, &mut entry) != 0;
            while more {
                names.insert(from_wide(&entry.szExeFile).to_lowercase());
                more = Process32NextW(snapshot, &mut entry) != 0;
            }
            CloseHandle(snapshot);
        }
        names
    }

    /// Runs `program` with the command line `parameters` as administrator, hidden, and waits for it (the user answers
    /// the UAC prompt). Ok(Some(exit code)), Ok(None) when the user said no, Err(Windows error code) when Windows
    /// could not ask.
    pub fn elevate(program: &Path, parameters: &str) -> Result<Option<u32>, u32> {
        let (verb, file, params) = (wide(OsStr::new("runas")), wide(program.as_os_str()), wide(OsStr::new(parameters)));
        // SAFETY: SHELLEXECUTEINFOW is plain data; zeroed is its documented empty state.
        let mut info: SHELLEXECUTEINFOW = unsafe { std::mem::zeroed() };
        info.cbSize = std::mem::size_of::<SHELLEXECUTEINFOW>() as u32;
        info.fMask = SEE_MASK_NOCLOSEPROCESS;
        info.lpVerb = verb.as_ptr();
        info.lpFile = file.as_ptr();
        info.lpParameters = params.as_ptr();
        info.nShow = 0; // SW_HIDE
        // SAFETY: the strings outlive the call.
        if unsafe { ShellExecuteExW(&mut info) } == 0 || info.hProcess.is_null() {
            // SAFETY: no other call in between.
            let error = unsafe { GetLastError() };
            return if error == ERROR_CANCELLED { Ok(None) } else { Err(error) };
        }
        let mut code = 0u32;
        // SAFETY: hProcess is a process handle we own.
        unsafe {
            WaitForSingleObject(info.hProcess, INFINITE);
            GetExitCodeProcess(info.hProcess, &mut code);
            CloseHandle(info.hProcess);
        }
        Ok(Some(code))
    }

    /// The local time: (year, month, day, hour, minute, second).
    pub fn local_time() -> (u16, u16, u16, u16, u16, u16) {
        // SAFETY: plain out parameter.
        let t = unsafe {
            let mut t = std::mem::zeroed();
            GetLocalTime(&mut t);
            t
        };
        (t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond)
    }
}

#[cfg(not(windows))]
mod stand_in {
    use std::collections::{BTreeMap, BTreeSet};
    use std::path::Path;

    pub fn registry_text(_key: &str) -> BTreeMap<String, String> {
        BTreeMap::new()
    }

    pub fn process_names() -> BTreeSet<String> {
        BTreeSet::new()
    }

    /// ERROR_NOT_SUPPORTED: there is no UAC to ask.
    pub fn elevate(_program: &Path, _parameters: &str) -> Result<Option<u32>, u32> {
        Err(50)
    }

    /// UTC (the installer is a Windows program; this only keeps the tests building elsewhere).
    pub fn local_time() -> (u16, u16, u16, u16, u16, u16) {
        let secs = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_secs() as i64;
        // days since 1970-01-01 to a civil date (Howard Hinnant's algorithm)
        let z = secs.div_euclid(86_400) + 719_468;
        let era = z.div_euclid(146_097);
        let doe = z - era * 146_097;
        let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
        let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
        let mp = (5 * doy + 2) / 153;
        let d = doy - (153 * mp + 2) / 5 + 1;
        let m = if mp < 10 { mp + 3 } else { mp - 9 };
        let y = yoe + era * 400 + i64::from(m <= 2);
        let s = secs.rem_euclid(86_400);
        (y as u16, m as u16, d as u16, (s / 3600) as u16, (s / 60 % 60) as u16, (s % 60) as u16)
    }
}

/// The local time as install.py wrote it into the record: `%Y-%m-%d %H:%M:%S`.
pub fn local_stamp() -> String {
    let (y, mo, d, h, mi, s) = local_time();
    format!("{y:04}-{mo:02}-{d:02} {h:02}:{mi:02}:{s:02}")
}
