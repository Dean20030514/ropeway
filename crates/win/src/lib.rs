// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The repository's Windows calls: `ropeway.exe`'s (the server's content search, the installer) and xtask's.
//! The registry (values read, HKCU keys also listed and deleted), running processes (names; ids with their parents;
//! paths and start times; CPU time), waiting for a process, a process and everything it starts killed together (a
//! job object), closing a program's main window, running a program as administrator (the user answers the UAC
//! prompt), the events of a log, the console, 8.3 paths, reparse tags, the local time.
//!
//! Elsewhere the functions are stand-ins that find nothing (no values, keys, processes or events; UAC, logs and job
//! objects answer an error) and the local time is UTC, so the platform-independent code still builds and tests on
//! Linux (CI).

use std::collections::BTreeMap;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

#[cfg(windows)]
pub use imp::*;
#[cfg(not(windows))]
pub use stand_in::*;

/// A registry value as the installers read it: text (REG_SZ, REG_EXPAND_SZ as stored), a number (REG_DWORD), or
/// anything else.
#[derive(Debug, Clone, PartialEq)]
pub enum RegValue {
    Text(String),
    Number(u32),
    Other,
}

/// The text values of HKCU\<key>, read only; empty when it cannot be read.
pub fn registry_text(key: &str) -> BTreeMap<String, String> {
    registry_values(false, key)
        .into_iter()
        .filter_map(|(name, value)| match value {
            RegValue::Text(text) => Some((name, text)),
            _ => None,
        })
        .collect()
}

/// A symbolic link's reparse tag (SystemServices, a windows-sys feature not otherwise needed).
pub const IO_REPARSE_TAG_SYMLINK: u32 = 0xA000_000C;

const TICKS_TO_1970: u64 = 116_444_736_000_000_000; // FILETIME's 100 ns intervals from 1601 to 1970

/// A FILETIME (100 ns intervals since 1601-01-01 UTC) as a SystemTime; earlier than 1970 reads as 1970.
fn system_time(high: u32, low: u32) -> SystemTime {
    let since = ((u64::from(high) << 32) | u64::from(low)).saturating_sub(TICKS_TO_1970);
    UNIX_EPOCH + Duration::from_secs(since / 10_000_000) + Duration::from_nanos(since % 10_000_000 * 100)
}

/// Windows' text for an error code, as Python's OSError.strerror gives it (on Windows).
pub fn error_text(code: u32) -> String {
    std::io::Error::from_raw_os_error(code as i32).to_string()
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

/// (year, month, day) of a day counted from 1970-01-01 (Howard Hinnant's civil_from_days): the stand-in's UTC,
/// daz-run's file times.
pub fn civil(days: i64) -> (i64, u32, u32) {
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = (doy - (153 * mp + 2) / 5 + 1) as u32;
    let month = if mp < 10 { mp + 3 } else { mp - 9 } as u32;
    (yoe + era * 400 + i64::from(month <= 2), month, day)
}

#[cfg(windows)]
mod imp {
    use super::{RegValue, system_time};
    use std::collections::BTreeSet;
    use std::ffi::OsStr;
    use std::os::windows::ffi::{OsStrExt, OsStringExt};
    use std::os::windows::io::AsRawHandle;
    use std::path::Path;
    use std::process::Child;
    use std::time::{SystemTime, UNIX_EPOCH};
    use windows_sys::Win32::Foundation::{
        CloseHandle, ERROR_CANCELLED, ERROR_MORE_DATA, FILETIME, GetLastError, HANDLE, HWND, INVALID_HANDLE_VALUE,
        LPARAM, WAIT_TIMEOUT,
    };
    use windows_sys::Win32::Storage::FileSystem::{
        FILE_ATTRIBUTE_REPARSE_POINT, FileTimeToLocalFileTime, FindClose, FindExInfoBasic, FindExSearchNameMatch,
        FindFirstFileExW, GetShortPathNameW, WIN32_FIND_DATAW,
    };
    use windows_sys::Win32::System::Console::{GetConsoleMode, GetConsoleProcessList, GetStdHandle, STD_INPUT_HANDLE};
    use windows_sys::Win32::System::Diagnostics::ToolHelp::{
        CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW, TH32CS_SNAPPROCESS,
    };
    use windows_sys::Win32::System::EventLog::{
        EVT_HANDLE, EvtClose, EvtNext, EvtQuery, EvtQueryChannelPath, EvtQueryReverseDirection, EvtRender,
        EvtRenderEventXml,
    };
    use windows_sys::Win32::System::JobObjects::{AssignProcessToJobObject, CreateJobObjectW, TerminateJobObject};
    use windows_sys::Win32::System::Registry::{
        HKEY, HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, KEY_READ, REG_DWORD, REG_EXPAND_SZ, REG_SZ, RegCloseKey,
        RegDeleteTreeW, RegEnumKeyExW, RegEnumValueW, RegOpenKeyExW,
    };
    use windows_sys::Win32::System::SystemInformation::GetLocalTime;
    use windows_sys::Win32::System::Threading::{
        GetExitCodeProcess, GetProcessTimes, GetSystemTimes, INFINITE, OpenProcess, PROCESS_NAME_WIN32,
        PROCESS_QUERY_LIMITED_INFORMATION, QueryFullProcessImageNameW, WaitForSingleObject,
    };
    use windows_sys::Win32::UI::Shell::{SEE_MASK_NOCLOSEPROCESS, SHELLEXECUTEINFOW, ShellExecuteExW};
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        EnumWindows, GW_OWNER, GetWindow, GetWindowThreadProcessId, IsWindowVisible, PostMessageW, WM_CLOSE,
    };

    const SYNCHRONIZE: u32 = 0x0010_0000;

    fn wide(text: impl AsRef<OsStr>) -> Vec<u16> {
        text.as_ref().encode_wide().chain(Some(0)).collect()
    }

    fn from_wide(buf: &[u16]) -> String {
        let end = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
        std::ffi::OsString::from_wide(&buf[..end]).to_string_lossy().into_owned()
    }

    // ---- the registry

    fn open(hive: HKEY, key: &str) -> Option<HKEY> {
        let mut handle: HKEY = std::ptr::null_mut();
        let name = wide(key);
        // SAFETY: valid NUL-terminated name and out pointer; the caller closes the key.
        (unsafe { RegOpenKeyExW(hive, name.as_ptr(), 0, KEY_READ, &mut handle) } == 0).then_some(handle)
    }

    /// (name, type, data) of each value of `key` in `hive`, read only; None when the key cannot be opened.
    fn raw_values(hive: HKEY, key: &str) -> Option<Vec<(String, u32, Vec<u8>)>> {
        let handle = open(hive, key)?;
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
            let name = String::from_utf16_lossy(&name_buf[..name_len as usize]);
            out.push((name, kind, data[..data_len as usize].to_vec()));
            index += 1;
        }
        // SAFETY: opened above.
        unsafe { RegCloseKey(handle) };
        Some(out)
    }

    /// A value's data of type `kind` as the installers read it.
    pub(crate) fn value_of(kind: u32, bytes: &[u8]) -> RegValue {
        match kind {
            REG_SZ | REG_EXPAND_SZ => {
                let units: Vec<u16> = bytes.as_chunks::<2>().0.iter().map(|c| u16::from_le_bytes(*c)).collect();
                RegValue::Text(from_wide(&units))
            }
            REG_DWORD if bytes.len() == 4 => {
                RegValue::Number(u32::from_le_bytes([bytes[0], bytes[1], bytes[2], bytes[3]]))
            }
            _ => RegValue::Other,
        }
    }

    /// A value's data of type `kind` as daz-run compares it: text as it is, a number, anything else as its type and
    /// bytes in hex.
    pub(crate) fn json_of(kind: u32, bytes: &[u8]) -> serde_json::Value {
        match value_of(kind, bytes) {
            RegValue::Text(text) => serde_json::Value::from(text),
            RegValue::Number(n) => serde_json::Value::from(n),
            RegValue::Other => serde_json::Value::from(format!(
                "type {kind}: {}",
                bytes.iter().map(|b| format!("{b:02x}")).collect::<String>()
            )),
        }
    }

    /// (name, value) of each value of `key` under HKCU (`machine` false) or HKLM, read only; empty when it cannot be
    /// read.
    pub fn registry_values(machine: bool, key: &str) -> Vec<(String, RegValue)> {
        let hive = if machine { HKEY_LOCAL_MACHINE } else { HKEY_CURRENT_USER };
        let values = raw_values(hive, key).unwrap_or_default();
        values.into_iter().map(|(name, kind, bytes)| (name, value_of(kind, &bytes))).collect()
    }

    /// Each value of HKCU\<key> as (name, value): text values as they are, numbers in decimal, anything else as its
    /// type and bytes in hex (`"type 3: 0a1b"`). None when the key does not exist.
    pub fn registry_json(key: &str) -> Option<Vec<(String, serde_json::Value)>> {
        let values = raw_values(HKEY_CURRENT_USER, key)?;
        Some(values.into_iter().map(|(name, kind, bytes)| (name, json_of(kind, &bytes))).collect())
    }

    /// Whether HKCU\<key> exists.
    pub fn key_exists(key: &str) -> bool {
        // SAFETY: opened just now.
        open(HKEY_CURRENT_USER, key).map(|h| unsafe { RegCloseKey(h) }).is_some()
    }

    /// Names of the subkeys of HKCU\<key> (empty when it cannot be read).
    pub fn subkeys(key: &str) -> Vec<String> {
        subkeys_in(false, key)
    }

    /// Names of the subkeys of `key` under HKCU (`machine` false) or HKLM (empty when it cannot be read).
    pub fn subkeys_in(machine: bool, key: &str) -> Vec<String> {
        let hive = if machine { HKEY_LOCAL_MACHINE } else { HKEY_CURRENT_USER };
        let Some(handle) = open(hive, key) else { return Vec::new() };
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

    /// Deletes HKCU\<key> with everything under it; Err(Windows error code).
    pub fn delete_key(key: &str) -> Result<(), u32> {
        let name = wide(key);
        // SAFETY: valid NUL-terminated name.
        match unsafe { RegDeleteTreeW(HKEY_CURRENT_USER, name.as_ptr()) } {
            0 => Ok(()),
            e => Err(e),
        }
    }

    // ---- processes

    /// Calls `each` with every entry of a snapshot of the running processes (none when it cannot be taken).
    fn each_process(mut each: impl FnMut(&PROCESSENTRY32W)) {
        // SAFETY: the snapshot handle is closed below; the entry's size is set before use.
        unsafe {
            let snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
            if snapshot == INVALID_HANDLE_VALUE {
                return;
            }
            let mut entry: PROCESSENTRY32W = std::mem::zeroed();
            entry.dwSize = std::mem::size_of::<PROCESSENTRY32W>() as u32;
            let mut more = Process32FirstW(snapshot, &mut entry) != 0;
            while more {
                each(&entry);
                more = Process32NextW(snapshot, &mut entry) != 0;
            }
            CloseHandle(snapshot);
        }
    }

    /// Lower-case image names of the running processes.
    pub fn process_names() -> BTreeSet<String> {
        let mut names = BTreeSet::new();
        each_process(|e| {
            names.insert(from_wide(&e.szExeFile).to_lowercase());
        });
        names
    }

    /// (id, parent id) of the running processes whose image is `name` (case ignored).
    pub fn processes(name: &str) -> Vec<(u32, u32)> {
        let mut ids = Vec::new();
        each_process(|e| {
            if from_wide(&e.szExeFile).eq_ignore_ascii_case(name) {
                ids.push((e.th32ProcessID, e.th32ParentProcessID));
            }
        });
        ids
    }

    /// Ids of the running processes whose image is `name` (case ignored).
    pub fn process_ids(name: &str) -> Vec<u32> {
        processes(name).into_iter().map(|(pid, _)| pid).collect()
    }

    /// (full path, start time) of each running process whose image is `name` (case ignored), of those this user may
    /// query.
    pub fn processes_named(name: &str) -> Vec<(String, Option<SystemTime>)> {
        let mut out = Vec::new();
        for pid in process_ids(name) {
            // SAFETY: the process handle is closed below; buffers and their lengths match.
            unsafe {
                let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
                if process.is_null() {
                    continue;
                }
                let mut buf = vec![0u16; 32768];
                let mut size = buf.len() as u32;
                let named = QueryFullProcessImageNameW(process, PROCESS_NAME_WIN32, buf.as_mut_ptr(), &mut size) != 0;
                let path = if named {
                    from_wide(&buf[..size as usize])
                } else {
                    String::new()
                };
                let started = times(process).map(|[c, ..]| system_time(c.dwHighDateTime, c.dwLowDateTime));
                CloseHandle(process);
                out.push((path, started));
            }
        }
        out
    }

    /// (created, exited, kernel, user) of an open process.
    ///
    /// # Safety
    /// `process` is a process handle with PROCESS_QUERY_LIMITED_INFORMATION.
    unsafe fn times(process: HANDLE) -> Option<[FILETIME; 4]> {
        // SAFETY: FILETIME is plain data; the four outlive the call.
        unsafe {
            let mut t: [FILETIME; 4] = std::mem::zeroed();
            let [created, exited, kernel, user] = &mut t;
            (GetProcessTimes(process, created, exited, kernel, user) != 0).then_some(t)
        }
    }

    fn filetime_seconds(t: &FILETIME) -> f64 {
        ((u64::from(t.dwHighDateTime) << 32) | u64::from(t.dwLowDateTime)) as f64 / 1e7
    }

    /// The CPU seconds (kernel and user, all its threads) process `pid` has used; None when it cannot be read.
    pub fn cpu_seconds(pid: u32) -> Option<f64> {
        // SAFETY: the handle is closed below.
        unsafe {
            let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
            if process.is_null() {
                return None;
            }
            let t = times(process);
            CloseHandle(process);
            t.map(|[_, _, kernel, user]| filetime_seconds(&kernel) + filetime_seconds(&user))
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

    /// A process and every process it starts from now on, killed together: a Windows job object. daz-run puts its
    /// check in one, the live checks their Blenders, so one killed at its time limit leaves nothing it
    /// started behind. Closing the job (dropping this) kills nothing: a process that ends by itself ends as it would
    /// without one.
    pub struct ProcessTree(HANDLE);

    // SAFETY: a job object's handle may be used from any thread; ProcessTree only passes it to TerminateJobObject and
    // CloseHandle, which Windows makes safe to call from any thread.
    unsafe impl Send for ProcessTree {}
    unsafe impl Sync for ProcessTree {}

    impl ProcessTree {
        /// A new job object holding `child`, and from now on every process `child` starts; Err(Windows error code).
        /// A process `child` started before this call stays outside (a check has not started one by then).
        pub fn of(child: &Child) -> Result<ProcessTree, u32> {
            // SAFETY: plain calls on handles this function owns (the job, closed when the ProcessTree drops) or
            // borrows (the child's process handle, open while `child` lives).
            unsafe {
                let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
                if job.is_null() {
                    return Err(GetLastError());
                }
                let tree = ProcessTree(job);
                if AssignProcessToJobObject(job, child.as_raw_handle() as HANDLE) == 0 {
                    return Err(GetLastError());
                }
                Ok(tree)
            }
        }

        /// Ends every process still in the job.
        pub fn kill(&self) {
            // SAFETY: the job handle is open while `self` lives.
            unsafe { TerminateJobObject(self.0, 1) };
        }
    }

    impl Drop for ProcessTree {
        fn drop(&mut self) {
            // SAFETY: opened in `of`, closed only here.
            unsafe { CloseHandle(self.0) };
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

    /// Runs `program` with the command line `parameters` as administrator, hidden, and waits for it (the user answers
    /// the UAC prompt). Ok(Some(exit code)), Ok(None) when the user said no, Err(Windows error code) when Windows
    /// could not ask.
    pub fn elevate(program: &Path, parameters: &str) -> Result<Option<u32>, u32> {
        let (verb, file, params) = (wide("runas"), wide(program), wide(parameters));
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

    // ---- event logs

    /// Up to `max` events with id `id` from the event log channel `channel`, newest first, each as its XML. Err:
    /// Windows' error code when the log cannot be read.
    pub fn events(channel: &str, id: u32, max: usize) -> Result<Vec<String>, u32> {
        let path = wide(channel);
        let query = wide(format!("*[System[(EventID={id})]]"));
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
        // SAFETY: the first call only asks for the size (ERROR_INSUFFICIENT_BUFFER); the second gets a buffer that
        // large.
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

    // ---- the console, files, time

    /// Whether stdin is a console a person can answer on (not a pipe or NUL, which a tty test also calls a tty).
    pub fn stdin_is_console() -> bool {
        let mut mode = 0u32;
        // SAFETY: GetStdHandle returns a borrowed handle; GetConsoleMode only reads it.
        unsafe {
            let handle = GetStdHandle(STD_INPUT_HANDLE);
            !handle.is_null() && handle != INVALID_HANDLE_VALUE && GetConsoleMode(handle, &mut mode) != 0
        }
    }

    /// Whether this process is the only one attached to its console window: Windows made the window for it, as when it
    /// is started by Explorer (a double click; measured 2026-12-23), and closes it when it ends. Started from a shell,
    /// the shell is attached too.
    pub fn alone_in_console() -> bool {
        let mut ids = [0u32; 2];
        // SAFETY: buffer length matches.
        unsafe { GetConsoleProcessList(ids.as_mut_ptr(), ids.len() as u32) == 1 }
    }

    /// The 8.3 form of an existing path, or the path itself when Windows has none.
    pub fn short_path(path: &str) -> String {
        let long = wide(path);
        let mut buf = vec![0u16; 1024];
        // SAFETY: buffer length matches.
        let n = unsafe { GetShortPathNameW(long.as_ptr(), buf.as_mut_ptr(), buf.len() as u32) } as usize;
        if n > 0 && n < buf.len() { from_wide(&buf[..n]) } else { path.to_string() }
    }

    /// The reparse tag of `path` when it is a reparse point (a symbolic link, a junction, ...), else None.
    pub fn reparse_tag(path: &Path) -> Option<u32> {
        let name = wide(path);
        // SAFETY: WIN32_FIND_DATAW is plain data; the find handle is closed below.
        unsafe {
            let mut data: WIN32_FIND_DATAW = std::mem::zeroed();
            let handle = FindFirstFileExW(
                name.as_ptr(),
                FindExInfoBasic,
                &mut data as *mut _ as *mut core::ffi::c_void,
                FindExSearchNameMatch,
                std::ptr::null(),
                0,
            );
            if handle == INVALID_HANDLE_VALUE {
                return None;
            }
            FindClose(handle);
            (data.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT != 0).then_some(data.dwReserved0)
        }
    }

    /// `t` shifted into local time (still counted from 1970), to show it as the clock on the wall read; `t` itself
    /// when Windows cannot convert it.
    pub fn to_local(t: SystemTime) -> SystemTime {
        let ticks = (t.duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos() / 100) as u64 + super::TICKS_TO_1970;
        let utc = FILETIME { dwLowDateTime: ticks as u32, dwHighDateTime: (ticks >> 32) as u32 };
        let mut local = FILETIME { dwLowDateTime: 0, dwHighDateTime: 0 };
        // SAFETY: two valid FILETIMEs.
        if unsafe { FileTimeToLocalFileTime(&utc, &mut local) } == 0 {
            return t;
        }
        system_time(local.dwHighDateTime, local.dwLowDateTime)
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
    use super::RegValue;
    use std::collections::BTreeSet;
    use std::path::Path;
    use std::time::SystemTime;

    pub fn registry_values(_machine: bool, _key: &str) -> Vec<(String, RegValue)> {
        Vec::new()
    }

    pub fn registry_json(_key: &str) -> Option<Vec<(String, serde_json::Value)>> {
        None
    }

    pub fn key_exists(_key: &str) -> bool {
        false
    }

    pub fn subkeys(_key: &str) -> Vec<String> {
        Vec::new()
    }

    pub fn subkeys_in(_machine: bool, _key: &str) -> Vec<String> {
        Vec::new()
    }

    pub fn delete_key(_key: &str) -> Result<(), u32> {
        Ok(())
    }

    pub fn process_names() -> BTreeSet<String> {
        BTreeSet::new()
    }

    pub fn processes(_name: &str) -> Vec<(u32, u32)> {
        Vec::new()
    }

    pub fn process_ids(_name: &str) -> Vec<u32> {
        Vec::new()
    }

    pub fn processes_named(_name: &str) -> Vec<(String, Option<SystemTime>)> {
        Vec::new()
    }

    pub fn cpu_seconds(_pid: u32) -> Option<f64> {
        None
    }

    pub fn system_cpu_seconds() -> Option<(f64, f64)> {
        None
    }

    /// No job objects: `of` answers ERROR_NOT_SUPPORTED.
    pub struct ProcessTree;

    impl ProcessTree {
        pub fn of(_child: &std::process::Child) -> Result<ProcessTree, u32> {
            Err(50)
        }

        pub fn kill(&self) {}
    }

    pub fn wait_pid(_pid: u32, _ms: u32) -> bool {
        true
    }

    pub fn close_main_window(_pid: u32) -> bool {
        false
    }

    /// ERROR_NOT_SUPPORTED: there is no UAC to ask.
    pub fn elevate(_program: &Path, _parameters: &str) -> Result<Option<u32>, u32> {
        Err(50)
    }

    /// ERROR_NOT_SUPPORTED: there is no such log.
    pub fn events(_channel: &str, _id: u32, _max: usize) -> Result<Vec<String>, u32> {
        Err(50)
    }

    pub fn stdin_is_console() -> bool {
        false
    }

    pub fn alone_in_console() -> bool {
        false
    }

    pub fn short_path(path: &str) -> String {
        path.to_string()
    }

    pub fn reparse_tag(_path: &Path) -> Option<u32> {
        None
    }

    pub fn to_local(t: SystemTime) -> SystemTime {
        t
    }

    /// UTC (the programs that need the local time run on Windows; this only keeps them building elsewhere).
    pub fn local_time() -> (u16, u16, u16, u16, u16, u16) {
        let secs = SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_secs() as i64;
        let (y, mo, d) = super::civil(secs.div_euclid(86_400));
        let s = secs.rem_euclid(86_400);
        (y as u16, mo as u16, d as u16, (s / 3600) as u16, (s / 60 % 60) as u16, (s % 60) as u16)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn filetimes_read_as_system_times() {
        let ticks = |t: u64| ((t >> 32) as u32, t as u32);
        let (high, low) = ticks(116_444_736_000_000_000);
        assert_eq!(system_time(high, low), UNIX_EPOCH);
        let (high, low) = ticks(116_444_736_000_000_000 + 1_797_033_600 * 10_000_000 + 5); // 2026-12-12, 500 ns
        assert_eq!(system_time(high, low), UNIX_EPOCH + Duration::from_secs(1_797_033_600) + Duration::from_nanos(500));
        assert_eq!(system_time(0, 1), UNIX_EPOCH); // before 1970
    }

    #[test]
    fn days_from_1970_are_dates() {
        assert_eq!(civil(0), (1970, 1, 1));
        assert_eq!(civil(-1), (1969, 12, 31));
        assert_eq!(civil(11_016), (2000, 2, 29));
        assert_eq!(civil(20_799), (2026, 12, 12)); // 1_797_033_600 s
    }

    #[test]
    fn the_stamps_have_their_formats() {
        let shape = |s: String| s.chars().map(|c| if c.is_ascii_digit() { 'd' } else { c }).collect::<String>();
        assert_eq!(shape(local_stamp()), "dddd-dd-ddTdd:dd:dd");
        assert_eq!(shape(local_compact()), "dddddddd-dddddd");
    }

    #[test]
    fn local_time_is_a_whole_number_of_quarter_hours_away() {
        let t = UNIX_EPOCH + Duration::from_secs(1_797_033_600);
        let local = to_local(t);
        let shift =
            local.duration_since(t).map(|d| d.as_secs() as i64).unwrap_or_else(|e| -(e.duration().as_secs() as i64));
        assert!(shift.abs() <= 14 * 3600 && shift % 900 == 0, "{shift}");
    }

    #[cfg(windows)]
    #[test]
    fn values_read_as_the_installers_and_daz_run_read_them() {
        use serde_json::json;
        let text = [0x41, 0, 0x62, 0, 0, 0]; // "Ab" and its NUL
        assert_eq!(imp::value_of(1, &text), RegValue::Text("Ab".into())); // REG_SZ
        assert_eq!(imp::value_of(2, b"%\0T\0%\0"), RegValue::Text("%T%".into())); // REG_EXPAND_SZ, as stored
        assert_eq!(imp::value_of(4, &[0x2a, 1, 0, 0]), RegValue::Number(298)); // REG_DWORD, little-endian
        assert_eq!(imp::value_of(4, &[0x2a, 1, 0]), RegValue::Other); // a DWORD of three bytes
        assert_eq!(imp::value_of(3, &[0xab, 1]), RegValue::Other); // REG_BINARY
        assert_eq!(imp::json_of(1, &text), json!("Ab"));
        assert_eq!(imp::json_of(4, &[0x2a, 1, 0, 0]), json!(298));
        assert_eq!(imp::json_of(4, &[0x2a, 1, 0]), json!("type 4: 2a0100"));
        assert_eq!(imp::json_of(3, &[0xab, 1]), json!("type 3: ab01"));
        assert_eq!(imp::json_of(11, &[]), json!("type 11: ")); // REG_QWORD with no data
    }

    #[cfg(windows)]
    #[test]
    fn the_registry_is_read_in_both_shapes() {
        let missing = r"Software\DazBlender-win-test\No such key";
        assert!(key_exists("Software") && !key_exists(missing));
        assert!(subkeys("Software").iter().any(|k| k.eq_ignore_ascii_case("Microsoft")));
        assert!(subkeys(missing).is_empty() && registry_values(false, missing).is_empty());
        assert_eq!(registry_json(missing), None);
        let product = registry_values(true, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion");
        let windows = |v: &RegValue| matches!(v, RegValue::Text(t) if t.starts_with("Windows"));
        assert!(product.iter().any(|(n, v)| n == "ProductName" && windows(v)));
        // the same key read both ways gives the same values
        let values = registry_values(false, "Environment");
        let json = registry_json("Environment").expect("HKCU\\Environment");
        assert_eq!(values.len(), json.len());
        for ((name, value), (json_name, json_value)) in values.iter().zip(&json) {
            assert_eq!(name, json_name);
            match value {
                RegValue::Text(t) => assert_eq!(json_value.as_str(), Some(t.as_str())),
                RegValue::Number(n) => assert_eq!(json_value.as_u64(), Some(u64::from(*n))),
                RegValue::Other => assert!(json_value.as_str().is_some_and(|s| s.starts_with("type ")), "{json_value}"),
            }
        }
        let text = registry_text("Environment");
        assert_eq!(text.len(), values.iter().filter(|(_, v)| matches!(v, RegValue::Text(_))).count());
    }

    #[cfg(windows)]
    #[test]
    fn this_process_is_found_with_its_path_and_start() {
        let me = std::env::current_exe().unwrap();
        let name = me.file_name().unwrap().to_string_lossy().into_owned();
        let found = processes_named(&name.to_uppercase()); // the name's case is ignored
        let mine = found.iter().find(|(path, _)| std::path::Path::new(path) == me).expect("this test's own process");
        let started = mine.1.expect("its start time");
        let now = SystemTime::now();
        assert!(started <= now && now.duration_since(started).unwrap() < Duration::from_secs(3600), "{started:?}");
        let pid = std::process::id();
        assert!(processes(&name).iter().any(|&(p, parent)| p == pid && parent != 0 && parent != pid));
        assert!(process_ids(&name).contains(&pid) && process_names().contains(&name.to_lowercase()));
        assert!(cpu_seconds(pid).is_some_and(|s| s >= 0.0) && !wait_pid(pid, 0));
        assert!(system_cpu_seconds().is_some_and(|(idle, total)| idle <= total));
    }

    #[cfg(windows)]
    #[test]
    fn events_are_read_newest_first_as_xml() {
        // 6013 (the system's uptime) is in every Windows' System log, once a day
        let found = events("System", 6013, 3).expect("the System log");
        assert!(!found.is_empty() && found.len() <= 3, "{}", found.len());
        let time = |x: &String| x.split("SystemTime='").nth(1).map(|t| t[..27].to_string()).unwrap_or_default();
        for xml in &found {
            assert!(xml.starts_with("<Event ") && xml.contains("6013</EventID>") && xml.ends_with("</Event>"), "{xml}");
        }
        let times: Vec<String> = found.iter().map(time).collect();
        assert!(times.windows(2).all(|w| w[0] >= w[1]), "{times:?}");
        assert!(events("No-Such-Log/Operational", 1, 1).is_err());
    }

    /// Negative control first: killing only the process leaves what it started running; killing the tree ends it.
    #[cfg(windows)]
    #[test]
    fn the_tree_takes_the_grandchildren_with_it() {
        use std::io::{BufRead, BufReader};
        use std::process::{Command, Stdio};
        let script = "$p = Start-Process -PassThru -WindowStyle Hidden -FilePath powershell.exe -ArgumentList \
                      '-NoProfile','-Command','Start-Sleep 60'; [Console]::Out.WriteLine($p.Id); Start-Sleep 60";
        let mut child = Command::new("powershell.exe")
            .args(["-NoProfile", "-NonInteractive", "-Command", script])
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let tree = ProcessTree::of(&child).unwrap();
        let mut line = String::new();
        BufReader::new(child.stdout.take().unwrap()).read_line(&mut line).unwrap();
        let grandchild: u32 = line.trim().parse().unwrap_or_else(|_| panic!("no pid: {line:?}"));
        child.kill().unwrap();
        child.wait().unwrap();
        assert!(!wait_pid(grandchild, 500), "the grandchild ends with the process alone");
        tree.kill();
        assert!(wait_pid(grandchild, 10_000), "the grandchild outlived the tree");
    }
}
