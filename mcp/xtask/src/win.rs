// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The Windows calls `daz-run` and the live checks need: running processes (with their parents), waiting for one, closing a program's main window, HKCU keys
//! (list, read, delete), the local time. Adapted from Ferry's xtask module (same author, GPL-3.0-or-later), whose
//! `registry_values` and process snapshot came from this repository's `rust/src/win.rs`; without its stand-ins for
//! other systems (this repository is Windows only).

pub use imp::*;

mod imp {
    use std::ffi::OsStr;
    use std::os::windows::ffi::{OsStrExt, OsStringExt};
    use windows_sys::Win32::Foundation::{
        CloseHandle, ERROR_MORE_DATA, FILETIME, HWND, INVALID_HANDLE_VALUE, LPARAM, WAIT_TIMEOUT,
    };
    use windows_sys::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW, TH32CS_SNAPPROCESS,
    };
    use windows_sys::Win32::System::Registry::{
        HKEY, HKEY_CURRENT_USER, KEY_READ, REG_DWORD, REG_EXPAND_SZ, REG_SZ, RegCloseKey, RegDeleteTreeW, RegEnumKeyExW,
        RegEnumValueW, RegOpenKeyExW,
    };
    use windows_sys::Win32::System::SystemInformation::GetLocalTime;
    use windows_sys::Win32::System::Threading::{
        GetProcessTimes, GetSystemTimes, OpenProcess, PROCESS_QUERY_LIMITED_INFORMATION, WaitForSingleObject,
    };
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        EnumWindows, GW_OWNER, GetWindow, GetWindowThreadProcessId, IsWindowVisible, PostMessageW, WM_CLOSE,
    };

    const SYNCHRONIZE: u32 = 0x0010_0000;

    fn wide(text: &str) -> Vec<u16> {
        OsStr::new(text).encode_wide().chain(Some(0)).collect()
    }

    fn from_wide(buf: &[u16]) -> String {
        let end = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
        std::ffi::OsString::from_wide(&buf[..end]).to_string_lossy().into_owned()
    }

    /// Ids of the running processes whose image is `name` (case ignored).
    pub fn process_ids(name: &str) -> Vec<u32> {
        processes(name).into_iter().map(|(pid, _)| pid).collect()
    }

    /// (id, parent id) of the running processes whose image is `name` (case ignored).
    pub fn processes(name: &str) -> Vec<(u32, u32)> {
        let mut ids = Vec::new();
        // SAFETY: the snapshot handle is closed below; the entry's size is set before use.
        unsafe {
            let snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
            if snapshot == INVALID_HANDLE_VALUE {
                return ids;
            }
            let mut entry: PROCESSENTRY32W = std::mem::zeroed();
            entry.dwSize = std::mem::size_of::<PROCESSENTRY32W>() as u32;
            let mut more = Process32FirstW(snapshot, &mut entry) != 0;
            while more {
                if from_wide(&entry.szExeFile).eq_ignore_ascii_case(name) {
                    ids.push((entry.th32ProcessID, entry.th32ParentProcessID));
                }
                more = Process32NextW(snapshot, &mut entry) != 0;
            }
            CloseHandle(snapshot);
        }
        ids
    }

    fn filetime_seconds(t: &FILETIME) -> f64 {
        ((u64::from(t.dwHighDateTime) << 32) | u64::from(t.dwLowDateTime)) as f64 / 1e7
    }

    /// The CPU seconds (kernel and user, all its threads) process `pid` has used; None when it cannot be read.
    pub fn cpu_seconds(pid: u32) -> Option<f64> {
        let zero = FILETIME { dwLowDateTime: 0, dwHighDateTime: 0 };
        let (mut created, mut exited, mut kernel, mut user) = (zero, zero, zero, zero);
        // SAFETY: the handle is closed below; the four FILETIMEs outlive the call.
        unsafe {
            let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
            if process.is_null() {
                return None;
            }
            let ok = GetProcessTimes(process, &mut created, &mut exited, &mut kernel, &mut user) != 0;
            CloseHandle(process);
            ok.then(|| filetime_seconds(&kernel) + filetime_seconds(&user))
        }
    }

    /// (idle, total) CPU seconds of the whole machine, summed over its logical processors, since it started.
    pub fn system_cpu_seconds() -> Option<(f64, f64)> {
        let zero = FILETIME { dwLowDateTime: 0, dwHighDateTime: 0 };
        let (mut idle, mut kernel, mut user) = (zero, zero, zero);
        // SAFETY: the three FILETIMEs outlive the call. The kernel time includes the idle time.
        let ok = unsafe { GetSystemTimes(&mut idle, &mut kernel, &mut user) } != 0;
        ok.then(|| (filetime_seconds(&idle), filetime_seconds(&kernel) + filetime_seconds(&user)))
    }

    /// Waits up to `ms` for process `pid` to end; true when it ended (or is already gone).
    pub fn wait_pid(pid: u32, ms: u32) -> bool {
        // SAFETY: the handle is closed below.
        unsafe {
            let process = OpenProcess(SYNCHRONIZE, 0, pid);
            if process.is_null() {
                return true;
            }
            let waited = WaitForSingleObject(process, ms);
            CloseHandle(process);
            waited != WAIT_TIMEOUT
        }
    }

    struct Search {
        pid: u32,
        found: HWND,
    }

    unsafe extern "system" fn visit(window: HWND, data: LPARAM) -> i32 {
        // SAFETY: `data` is the &mut Search passed to EnumWindows, alive for the whole call.
        let search = unsafe { &mut *(data as *mut Search) };
        let mut owner_pid = 0u32;
        // SAFETY: plain queries on a window handle EnumWindows gave.
        unsafe {
            GetWindowThreadProcessId(window, &mut owner_pid);
            if owner_pid == search.pid && GetWindow(window, GW_OWNER).is_null() && IsWindowVisible(window) != 0 {
                search.found = window;
                return 0;
            }
        }
        1
    }

    /// Asks process `pid`'s main window (visible, not owned: .NET's Process.MainWindowHandle) to close, as
    /// Process.CloseMainWindow does; false when it has none.
    pub fn close_main_window(pid: u32) -> bool {
        let mut search = Search { pid, found: std::ptr::null_mut() };
        // SAFETY: `search` outlives EnumWindows; `visit` only reads and writes it.
        unsafe {
            EnumWindows(Some(visit), &mut search as *mut Search as LPARAM);
            !search.found.is_null() && PostMessageW(search.found, WM_CLOSE, 0, 0) != 0
        }
    }

    fn open(key: &str) -> Option<HKEY> {
        let mut handle: HKEY = std::ptr::null_mut();
        let name = wide(key);
        // SAFETY: valid NUL-terminated name and out pointer; the caller closes the key.
        (unsafe { RegOpenKeyExW(HKEY_CURRENT_USER, name.as_ptr(), 0, KEY_READ, &mut handle) } == 0).then_some(handle)
    }

    /// Whether HKCU\<key> exists.
    pub fn key_exists(key: &str) -> bool {
        // SAFETY: opened just now.
        open(key).map(|h| unsafe { RegCloseKey(h) }).is_some()
    }

    /// Names of the subkeys of HKCU\<key> (empty when it cannot be read).
    pub fn subkeys(key: &str) -> Vec<String> {
        let Some(handle) = open(key) else { return Vec::new() };
        let mut names = Vec::new();
        let mut buf = vec![0u16; 256];
        for index in 0.. {
            let mut len = buf.len() as u32;
            // SAFETY: buffer and length match; `handle` is open.
            let status = unsafe {
                RegEnumKeyExW(handle, index, buf.as_mut_ptr(), &mut len, std::ptr::null(), std::ptr::null_mut(),
                    std::ptr::null_mut(), std::ptr::null_mut())
            };
            if status != 0 {
                break;
            }
            names.push(String::from_utf16_lossy(&buf[..len as usize]));
        }
        // SAFETY: opened above.
        unsafe { RegCloseKey(handle) };
        names
    }

    /// Each value of HKCU\<key> as (name, value as text): text values as they are, numbers in decimal, anything else
    /// as its type and bytes in hex. None when the key does not exist.
    pub fn registry_values(key: &str) -> Option<Vec<(String, serde_json::Value)>> {
        let handle = open(key)?;
        let mut out = Vec::new();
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
                    serde_json::Value::from(from_wide(&units))
                }
                REG_DWORD if bytes.len() == 4 => serde_json::Value::from(u32::from_le_bytes([bytes[0], bytes[1], bytes[2], bytes[3]])),
                _ => serde_json::Value::from(format!(
                    "type {kind}: {}",
                    bytes.iter().map(|b| format!("{b:02x}")).collect::<String>()
                )),
            };
            out.push((String::from_utf16_lossy(&name_buf[..name_len as usize]), value));
            index += 1;
        }
        // SAFETY: opened above.
        unsafe { RegCloseKey(handle) };
        Some(out)
    }

    /// Deletes HKCU\<key> with everything under it; Err(Windows error code).
    pub fn delete_key(key: &str) -> Result<(), u32> {
        let name = wide(key);
        // SAFETY: valid NUL-terminated name.
        match unsafe { RegDeleteTreeW(HKEY_CURRENT_USER, name.as_ptr()) } {
            0 => Ok(()),
            e => Err(e),
        }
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

/// The local time as `yyyy-MM-ddTHH:mm:ss` (.NET's sortable format).
pub fn local_stamp() -> String {
    let (y, mo, d, h, mi, s) = local_time();
    format!("{y:04}-{mo:02}-{d:02}T{h:02}:{mi:02}:{s:02}")
}

/// The local time as `yyyyMMdd-HHmmss` (a run folder's name).
pub fn local_compact() -> String {
    let (y, mo, d, h, mi, s) = local_time();
    format!("{y:04}{mo:02}{d:02}-{h:02}{mi:02}{s:02}")
}
