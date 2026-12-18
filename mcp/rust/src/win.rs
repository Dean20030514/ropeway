// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The few Windows calls the installer needs (plan item 30.2): the registry (read only), UAC, running processes (their
//! names, and for Claude desktop their paths and start times), the console, 8.3 paths, local time, events of a log
//! (Code Integrity's, plan item 29b); and reparse tags for content search.

use std::ffi::OsStr;
use std::os::windows::ffi::{OsStrExt, OsStringExt};
use std::path::Path;
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use windows_sys::Win32::Foundation::{
    CloseHandle, ERROR_CANCELLED, ERROR_MORE_DATA, FILETIME, GetLastError, INVALID_HANDLE_VALUE,
};
use windows_sys::Win32::Storage::FileSystem::{
    FILE_ATTRIBUTE_REPARSE_POINT, FileTimeToLocalFileTime, FindClose, FindExInfoBasic, FindExSearchNameMatch,
    FindFirstFileExW, GetShortPathNameW, WIN32_FIND_DATAW,
};
use windows_sys::Win32::System::Console::{GetConsoleMode, GetStdHandle, STD_INPUT_HANDLE};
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
use windows_sys::Win32::System::Threading::{
    GetExitCodeProcess, GetProcessTimes, INFINITE, OpenProcess, PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION,
    QueryFullProcessImageNameW, WaitForSingleObject,
};
use windows_sys::Win32::UI::Shell::{SEE_MASK_NOCLOSEPROCESS, SHELLEXECUTEINFOW, ShellExecuteExW};

fn wide(text: &OsStr) -> Vec<u16> {
    text.encode_wide().chain(Some(0)).collect()
}

fn from_wide(buf: &[u16]) -> String {
    let end = buf.iter().position(|&c| c == 0).unwrap_or(buf.len());
    std::ffi::OsString::from_wide(&buf[..end]).to_string_lossy().into_owned()
}

/// A registry value as the installer reads it: text, a number, or anything else.
#[derive(Debug, Clone, PartialEq)]
pub enum RegValue {
    Text(String),
    Number(u32),
    Other,
}

/// (name, value) of each value of `key` under HKCU (`machine` false) or HKLM, read only; empty when it cannot be read.
pub fn registry_values(machine: bool, key: &str) -> Vec<(String, RegValue)> {
    let hive = if machine { HKEY_LOCAL_MACHINE } else { HKEY_CURRENT_USER };
    let mut handle: HKEY = std::ptr::null_mut();
    let name = wide(OsStr::new(key));
    // SAFETY: valid NUL-terminated name and out pointer; the key is closed below.
    if unsafe { RegOpenKeyExW(hive, name.as_ptr(), 0, KEY_READ, &mut handle) } != 0 {
        return Vec::new();
    }
    let mut out = Vec::new();
    let (mut name_buf, mut data) = (vec![0u16; 16384], vec![0u8; 4096]);
    let mut index = 0;
    loop {
        let (mut name_len, mut data_len, mut kind) = (name_buf.len() as u32, data.len() as u32, 0u32);
        // SAFETY: buffers and their lengths match; `handle` is open.
        let status = unsafe {
            RegEnumValueW(
                handle,
                index,
                name_buf.as_mut_ptr(),
                &mut name_len,
                std::ptr::null(),
                &mut kind,
                data.as_mut_ptr(),
                &mut data_len,
            )
        };
        if status == ERROR_MORE_DATA {
            data.resize(data.len() * 4, 0);
            continue;
        }
        if status != 0 {
            break;
        }
        let value_name = String::from_utf16_lossy(&name_buf[..name_len as usize]);
        let bytes = &data[..data_len as usize];
        let value = match kind {
            REG_SZ | REG_EXPAND_SZ => {
                let units: Vec<u16> = bytes.as_chunks::<2>().0.iter().map(|c| u16::from_le_bytes(*c)).collect();
                RegValue::Text(from_wide(&units))
            }
            REG_DWORD if bytes.len() == 4 => {
                RegValue::Number(u32::from_le_bytes([bytes[0], bytes[1], bytes[2], bytes[3]]))
            }
            _ => RegValue::Other,
        };
        out.push((value_name, value));
        index += 1;
    }
    // SAFETY: opened above.
    unsafe { RegCloseKey(handle) };
    out
}

/// Run cmd.exe with `parameters` as administrator, hidden (the user answers the UAC prompt). Ok(Some(exit code)),
/// Ok(None) when the user said no, Err(Windows error code) when Windows could not ask.
pub fn elevate(cmd: &Path, parameters: &str) -> Result<Option<u32>, u32> {
    let (verb, file, params) = (wide(OsStr::new("runas")), wide(cmd.as_os_str()), wide(OsStr::new(parameters)));
    // SAFETY: SHELLEXECUTEINFOW is plain data; zeroed is its documented empty state.
    let mut info: SHELLEXECUTEINFOW = unsafe { std::mem::zeroed() };
    info.cbSize = std::mem::size_of::<SHELLEXECUTEINFOW>() as u32;
    info.fMask = SEE_MASK_NOCLOSEPROCESS;
    info.lpVerb = verb.as_ptr();
    info.lpFile = file.as_ptr();
    info.lpParameters = params.as_ptr();
    info.nShow = 0;
    // SAFETY: the strings outlive the call.
    if unsafe { ShellExecuteExW(&mut info) } == 0 || info.hProcess.is_null() {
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

/// Windows' text for an error code, as Python's OSError.strerror gives it.
pub fn error_text(code: u32) -> String {
    std::io::Error::from_raw_os_error(code as i32).to_string()
}

/// Lower-case image names of the running processes.
pub fn process_names() -> std::collections::BTreeSet<String> {
    let mut names = std::collections::BTreeSet::new();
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

/// (full path, start time) of each running process whose image is `name` (case ignored), of those this user may query.
pub fn processes_named(name: &str) -> Vec<(String, Option<SystemTime>)> {
    let mut out = Vec::new();
    // SAFETY: the snapshot and each process handle are closed below; buffers and their lengths match.
    unsafe {
        let snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        if snapshot == INVALID_HANDLE_VALUE {
            return out;
        }
        let mut entry: PROCESSENTRY32W = std::mem::zeroed();
        entry.dwSize = std::mem::size_of::<PROCESSENTRY32W>() as u32;
        let mut more = Process32FirstW(snapshot, &mut entry) != 0;
        while more {
            if from_wide(&entry.szExeFile).eq_ignore_ascii_case(name) {
                let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, entry.th32ProcessID);
                if !process.is_null() {
                    let mut buf = vec![0u16; 32768];
                    let mut size = buf.len() as u32;
                    let path =
                        if QueryFullProcessImageNameW(process, PROCESS_NAME_WIN32, buf.as_mut_ptr(), &mut size) != 0 {
                            from_wide(&buf[..size as usize])
                        } else {
                            String::new()
                        };
                    let mut times: [FILETIME; 4] = std::mem::zeroed();
                    let [created, exited, kernel, user] = &mut times;
                    let started = (GetProcessTimes(process, created, exited, kernel, user) != 0)
                        .then(|| system_time(times[0].dwHighDateTime, times[0].dwLowDateTime));
                    CloseHandle(process);
                    out.push((path, started));
                }
            }
            more = Process32NextW(snapshot, &mut entry) != 0;
        }
        CloseHandle(snapshot);
    }
    out
}

const TICKS_TO_1970: u64 = 116_444_736_000_000_000; // FILETIME's 100 ns intervals from 1601 to 1970

/// A FILETIME (100 ns intervals since 1601-01-01 UTC) as a SystemTime; earlier than 1970 reads as 1970.
pub fn system_time(high: u32, low: u32) -> SystemTime {
    let since = ((u64::from(high) << 32) | u64::from(low)).saturating_sub(TICKS_TO_1970);
    UNIX_EPOCH + Duration::from_secs(since / 10_000_000) + Duration::from_nanos(since % 10_000_000 * 100)
}

/// `t` shifted into local time (still counted from 1970), to show it as the clock on the wall read; `t` itself when
/// Windows cannot convert it.
pub fn to_local(t: SystemTime) -> SystemTime {
    let ticks = (t.duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos() / 100) as u64 + TICKS_TO_1970;
    let utc = FILETIME { dwLowDateTime: ticks as u32, dwHighDateTime: (ticks >> 32) as u32 };
    let mut local = FILETIME { dwLowDateTime: 0, dwHighDateTime: 0 };
    // SAFETY: two valid FILETIMEs.
    if unsafe { FileTimeToLocalFileTime(&utc, &mut local) } == 0 {
        return t;
    }
    system_time(local.dwHighDateTime, local.dwLowDateTime)
}

/// Up to `max` events with id `id` from the event log channel `channel`, newest first, each as its XML. Err: Windows'
/// error code when the log cannot be read.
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
    // SAFETY: the first call only asks for the size (ERROR_INSUFFICIENT_BUFFER); the second gets a buffer that large.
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

/// Whether stdin is a console a person can answer on (not a pipe or NUL, which a tty test also calls a tty).
pub fn stdin_is_console() -> bool {
    let mut mode = 0u32;
    // SAFETY: GetStdHandle returns a borrowed handle; GetConsoleMode only reads it.
    unsafe {
        let handle = GetStdHandle(STD_INPUT_HANDLE);
        !handle.is_null() && handle != INVALID_HANDLE_VALUE && GetConsoleMode(handle, &mut mode) != 0
    }
}

/// The 8.3 form of an existing path, or the path itself when Windows has none.
pub fn short_path(path: &str) -> String {
    let long = wide(OsStr::new(path));
    let mut buf = vec![0u16; 1024];
    // SAFETY: buffer length matches.
    let n = unsafe { GetShortPathNameW(long.as_ptr(), buf.as_mut_ptr(), buf.len() as u32) } as usize;
    if n > 0 && n < buf.len() { from_wide(&buf[..n]) } else { path.to_string() }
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

/// A symbolic link's reparse tag (SystemServices, a windows-sys feature not otherwise needed).
pub const IO_REPARSE_TAG_SYMLINK: u32 = 0xA000_000C;

/// The reparse tag of `path` when it is a reparse point (a symbolic link, a junction, ...), else None.
pub fn reparse_tag(path: &Path) -> Option<u32> {
    let name = wide(path.as_os_str());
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
    fn this_process_is_found_with_its_path_and_start() {
        let me = std::env::current_exe().unwrap();
        let name = me.file_name().unwrap().to_string_lossy().into_owned();
        let found = processes_named(&name.to_uppercase()); // the name's case is ignored
        let mine = found.iter().find(|(path, _)| Path::new(path) == me).expect("this test's own process");
        let started = mine.1.expect("its start time");
        let now = SystemTime::now();
        assert!(started <= now && now.duration_since(started).unwrap() < Duration::from_secs(3600), "{started:?}");
    }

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

    #[test]
    fn local_time_is_a_whole_number_of_quarter_hours_away() {
        let t = UNIX_EPOCH + Duration::from_secs(1_797_033_600);
        let local = to_local(t);
        let shift =
            local.duration_since(t).map(|d| d.as_secs() as i64).unwrap_or_else(|e| -(e.duration().as_secs() as i64));
        assert!(shift.abs() <= 14 * 3600 && shift % 900 == 0, "{shift}");
    }
}
