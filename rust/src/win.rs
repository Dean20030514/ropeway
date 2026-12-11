// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The few Windows calls the installer needs (plan item 30.2): the registry (read only), UAC, running processes, the
//! console, 8.3 paths, local time; and reparse tags for content search.

use std::ffi::OsStr;
use std::os::windows::ffi::{OsStrExt, OsStringExt};
use std::path::Path;
use windows_sys::Win32::Foundation::{
    CloseHandle, ERROR_CANCELLED, ERROR_MORE_DATA, GetLastError, INVALID_HANDLE_VALUE,
};
use windows_sys::Win32::Storage::FileSystem::{
    FILE_ATTRIBUTE_REPARSE_POINT, FindClose, FindExInfoBasic, FindExSearchNameMatch, FindFirstFileExW,
    GetShortPathNameW, WIN32_FIND_DATAW,
};
use windows_sys::Win32::System::Console::{GetConsoleMode, GetStdHandle, STD_INPUT_HANDLE};
use windows_sys::Win32::System::Diagnostics::ToolHelp::{
    CreateToolhelp32Snapshot, PROCESSENTRY32W, Process32FirstW, Process32NextW, TH32CS_SNAPPROCESS,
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
