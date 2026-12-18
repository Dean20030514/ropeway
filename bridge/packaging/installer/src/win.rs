// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The Windows calls the installer needs: the registry (read only: Daz Studio's settings, Smart App Control's state),
//! the names of the running processes, running a program as administrator (the user answers the UAC prompt), the local
//! time, the events of a log (Code Integrity's, for `diagnose`, plan item 30). Adapted from DazBlenderMCP's
//! `rust/src/win.rs` (same author, GPL-3.0-or-later): `registry_values`, `process_names`, `elevate`, `local_time`,
//! `events`. Elsewhere the functions are stand-ins that find nothing, so the platform-independent parts build and test
//! on Linux (CI).

/// A registry value as the installer reads it: text (REG_SZ, REG_EXPAND_SZ as stored), a number (REG_DWORD), or
/// anything else.
#[derive(Debug, Clone, PartialEq)]
pub enum RegValue {
    Text(String),
    Number(u32),
    Other,
}

/// The text values of HKCU\<key>, read only; empty when it cannot be read.
pub fn registry_text(key: &str) -> std::collections::BTreeMap<String, String> {
    registry_values(false, key)
        .into_iter()
        .filter_map(|(name, value)| match value {
            RegValue::Text(text) => Some((name, text)),
            _ => None,
        })
        .collect()
}

#[cfg(windows)]
pub use imp::*;
#[cfg(not(windows))]
pub use stand_in::*;

#[cfg(windows)]
mod imp {
    use super::RegValue;
    use std::collections::BTreeSet;
    use std::ffi::OsStr;
    use std::os::windows::ffi::{OsStrExt, OsStringExt};
    use std::path::Path;
    use windows_sys::Win32::Foundation::{CloseHandle, ERROR_CANCELLED, ERROR_MORE_DATA, GetLastError, INVALID_HANDLE_VALUE};
    use windows_sys::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW, TH32CS_SNAPPROCESS,
    };
    use windows_sys::Win32::System::EventLog::{
        EVT_HANDLE, EvtClose, EvtNext, EvtQuery, EvtQueryChannelPath, EvtQueryReverseDirection, EvtRender,
        EvtRenderEventXml,
    };
    use windows_sys::Win32::System::Registry::{
        HKEY, HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, KEY_READ, REG_DWORD, REG_EXPAND_SZ, REG_SZ, RegCloseKey,
        RegEnumValueW, RegOpenKeyExW,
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

    /// (name, value) of each value of `key` under HKCU (`machine` false) or HKLM, read only; empty when it cannot be
    /// read.
    pub fn registry_values(machine: bool, key: &str) -> Vec<(String, RegValue)> {
        let hive = if machine { HKEY_LOCAL_MACHINE } else { HKEY_CURRENT_USER };
        let mut out = Vec::new();
        let mut handle: HKEY = std::ptr::null_mut();
        let name = wide(OsStr::new(key));
        // SAFETY: valid NUL-terminated name and out pointer; the key is closed below.
        if unsafe { RegOpenKeyExW(hive, name.as_ptr(), 0, KEY_READ, &mut handle) } != 0 {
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
            let bytes = &data[..data_len as usize];
            let value = match kind {
                REG_SZ | REG_EXPAND_SZ => {
                    let units: Vec<u16> = bytes.as_chunks::<2>().0.iter().map(|c| u16::from_le_bytes(*c)).collect();
                    RegValue::Text(from_wide(&units))
                }
                REG_DWORD if bytes.len() == 4 => RegValue::Number(u32::from_le_bytes([bytes[0], bytes[1], bytes[2], bytes[3]])),
                _ => RegValue::Other,
            };
            out.push((String::from_utf16_lossy(&name_buf[..name_len as usize]), value));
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

    /// Up to `max` events with id `id` from the event log channel `channel`, newest first, each as its XML. Err:
    /// Windows' error code when the log cannot be read.
    pub fn events(channel: &str, id: u32, max: usize) -> Result<Vec<String>, u32> {
        let path = wide(OsStr::new(channel));
        let query = wide(OsStr::new(&format!("*[System[(EventID={id})]]")));
        // SAFETY: NUL-terminated strings; every handle EvtQuery and EvtNext give is closed below.
        unsafe {
            let results = EvtQuery(0, path.as_ptr(), query.as_ptr(), EvtQueryChannelPath | EvtQueryReverseDirection);
            if results == 0 {
                return Err(GetLastError());
            }
            let mut out = Vec::new();
            let mut batch: [EVT_HANDLE; 16] = [0; 16];
            let mut returned = 0u32;
            while out.len() < max
                && EvtNext(results, batch.len() as u32, batch.as_mut_ptr(), INFINITE, 0, &mut returned) != 0
            {
                for &event in &batch[..returned as usize] {
                    if out.len() < max
                        && let Some(xml) = render_xml(event)
                    {
                        out.push(xml);
                    }
                    EvtClose(event);
                }
            }
            EvtClose(results);
            Ok(out)
        }
    }

    /// An event's XML (EvtRenderEventXml), or None.
    ///
    /// # Safety
    /// `event` is an open event handle.
    unsafe fn render_xml(event: EVT_HANDLE) -> Option<String> {
        let (mut used, mut count) = (0u32, 0u32);
        // SAFETY: the first call only asks for the size; the second gets a buffer that large.
        unsafe {
            EvtRender(0, event, EvtRenderEventXml, 0, std::ptr::null_mut(), &mut used, &mut count);
            let mut buf = vec![0u16; (used as usize).div_ceil(2)];
            let size = (buf.len() * 2) as u32;
            if EvtRender(0, event, EvtRenderEventXml, size, buf.as_mut_ptr().cast(), &mut used, &mut count) == 0 {
                return None;
            }
            Some(from_wide(&buf))
        }
    }
}

#[cfg(not(windows))]
mod stand_in {
    use super::RegValue;
    use std::collections::BTreeSet;
    use std::path::Path;

    pub fn registry_values(_machine: bool, _key: &str) -> Vec<(String, RegValue)> {
        Vec::new()
    }

    /// ERROR_NOT_SUPPORTED: there is no such log.
    pub fn events(_channel: &str, _id: u32, _max: usize) -> Result<Vec<String>, u32> {
        Err(50)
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
