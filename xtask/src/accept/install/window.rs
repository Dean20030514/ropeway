// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! The part `window` of `accept install`: ropeway.exe started by Explorer, as a double click does (its own console
//! window, no arguments), its menu read off that window's screen and answered with keys. The exe is alone in a folder,
//! so "1" (install) ends before any change with the message to unzip the package: nothing of the user's is touched.

use super::{EXE, Run, shown};
use crate::live::{tail, wait_until};
use serde_json::{Value, json};
use std::fs;
use std::path::Path;
use std::process::Command;
use std::time::Duration;
use windows_sys::Win32::Foundation::{CloseHandle, GENERIC_READ, GENERIC_WRITE, HANDLE, INVALID_HANDLE_VALUE, WAIT_OBJECT_0};
use windows_sys::Win32::Storage::FileSystem::{CreateFileW, FILE_SHARE_READ, FILE_SHARE_WRITE, OPEN_EXISTING};
use windows_sys::Win32::System::Console::{AttachConsole, CONSOLE_SCREEN_BUFFER_INFO, COORD, FreeConsole,
    GetConsoleScreenBufferInfo, INPUT_RECORD, INPUT_RECORD_0, KEY_EVENT, KEY_EVENT_RECORD, KEY_EVENT_RECORD_0,
    ReadConsoleOutputCharacterW, WriteConsoleInputW};
use windows_sys::Win32::System::Threading::{GetExitCodeProcess, OpenProcess, PROCESS_NAME_WIN32,
    PROCESS_QUERY_LIMITED_INFORMATION, PROCESS_SYNCHRONIZE, PROCESS_TERMINATE, QueryFullProcessImageNameW,
    TerminateProcess, WaitForSingleObject};

pub fn run(run: &mut Run) {
    let lone = run.base.join("双击 只有 exe");
    fs::create_dir_all(&lone).expect("a folder");
    fs::copy(run.package.join(EXE), lone.join(EXE)).expect("ropeway.exe");
    // attaching to the other window gives up this one: a process of its own does it
    let me = std::env::current_exe().expect("this program's path");
    let o = Command::new(me).args(["accept", "install-window"]).arg(lone.join(EXE)).args(["9", "1", ""]).output();
    let o = o.expect("starting this program");
    let said = String::from_utf8_lossy(&o.stdout).into_owned();
    let seen: Value = serde_json::from_str(said.trim()).unwrap_or_else(|_| json!({"error": tail(&said, 1500)}));
    // a screen without its spaces: a line longer than the window wraps
    let on = |i: usize, text: &str| {
        let plain = |t: &str| t.chars().filter(|c| !c.is_whitespace()).collect::<String>();
        plain(seen["screens"][i].as_str().unwrap_or_default()).contains(&plain(text))
    };
    let version = run.version.clone();
    run.check("double click: ropeway.exe opens a window of its own with the menu",
        on(0, &format!("Ropeway {version}")) && on(0, "1  安装") && on(0, "4  卸载"), seen.clone());
    run.check("double click: an answer that is not in the menu is asked again", on(1, "没有这一项：9"), seen.clone());
    run.check("double click: the result stays on the screen until Enter, then the window closes",
        on(2, "先把整个 zip 解压出来") && on(2, "按回车键关闭这个窗口") && seen["exit"] == 1, seen);
}

/// `accept install-window <ropeway.exe> <answer>...` (started by [`run`]): opens the exe with Explorer, and for each
/// answer waits for the screen to settle, notes it and types the answer and Enter. Prints {"screens", "exit"} or
/// {"error"}.
pub fn main(args: Vec<String>) -> u8 {
    let [exe, answers @ ..] = args.as_slice() else { return 2 };
    let result = attend(Path::new(exe), answers).unwrap_or_else(|e| json!({"error": e}));
    println!("{result}");
    u8::from(result["error"].is_string())
}

/// The process this part started, ended when it is still there at the end.
struct Opened(HANDLE);

impl Drop for Opened {
    fn drop(&mut self) {
        // SAFETY: a process handle we own.
        unsafe {
            if WaitForSingleObject(self.0, 0) != WAIT_OBJECT_0 {
                TerminateProcess(self.0, 99);
            }
            CloseHandle(self.0);
        }
    }
}

/// A handle to process `pid` when it runs `exe`.
fn opened(pid: u32, exe: &Path) -> Option<Opened> {
    let access = PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_SYNCHRONIZE | PROCESS_TERMINATE;
    let (mut buf, mut n) = ([0u16; 1024], 1024u32);
    // SAFETY: the buffer's length matches; the handle is closed here or by Opened, which owns only our own process.
    unsafe {
        let handle = OpenProcess(access, 0, pid);
        if handle.is_null() {
            return None;
        }
        let named = QueryFullProcessImageNameW(handle, PROCESS_NAME_WIN32, buf.as_mut_ptr(), &mut n) != 0;
        if named && String::from_utf16_lossy(&buf[..n as usize]).eq_ignore_ascii_case(&shown(exe)) {
            return Some(Opened(handle));
        }
        CloseHandle(handle);
    }
    None
}

fn attend(exe: &Path, answers: &[String]) -> Result<Value, String> {
    let _ = Command::new("explorer.exe").arg(exe).status(); // its exit code says nothing
    let start = || win::process_ids(EXE).into_iter().find_map(|pid| Some((pid, opened(pid, exe)?)));
    let (pid, process) = wait_until(start, 20.0, 0.1).ok_or("Explorer did not start it")?;
    // SAFETY: no pointers.
    let attached = wait_until(|| unsafe {
        FreeConsole();
        (AttachConsole(pid) != 0).then_some(())
    }, 10.0, 0.2);
    attached.ok_or("it has no console window")?;
    let (screen, keys) = (console("CONOUT$")?, console("CONIN$")?);
    let mut screens = Vec::new();
    for answer in answers {
        screens.push(settled(screen)?);
        for c in answer.encode_utf16().chain([u16::from(b'\r')]) {
            press(keys, c)?;
        }
    }
    // SAFETY: a process handle we own, an out value that outlives the call.
    let (ended, mut exit) = (unsafe { WaitForSingleObject(process.0, 15_000) } == WAIT_OBJECT_0, 0u32);
    unsafe { GetExitCodeProcess(process.0, &mut exit) };
    Ok(json!({"screens": screens, "exit": if ended { json!(exit) } else { Value::Null }}))
}

/// The attached console's screen or keyboard.
fn console(name: &str) -> Result<HANDLE, String> {
    let wide: Vec<u16> = name.encode_utf16().chain([0]).collect();
    // SAFETY: a NUL-terminated name.
    let handle = unsafe {
        CreateFileW(wide.as_ptr(), GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, std::ptr::null(),
            OPEN_EXISTING, 0, std::ptr::null_mut())
    };
    if handle == INVALID_HANDLE_VALUE { Err(format!("cannot open {name}")) } else { Ok(handle) }
}

/// The screen's text once it has not changed for a second.
fn settled(screen: HANDLE) -> Result<String, String> {
    let mut last = String::new();
    let same = wait_until(|| {
        let now = text_on(screen).unwrap_or_default();
        let same = !now.trim().is_empty() && now == last;
        last = now;
        same.then_some(())
    }, 30.0, 1.0);
    same.map(|()| last.clone()).ok_or(format!("the screen did not settle: {last}"))
}

fn text_on(screen: HANDLE) -> Option<String> {
    let mut lines = Vec::new();
    // SAFETY: CONSOLE_SCREEN_BUFFER_INFO is plain data; the buffer holds a line.
    unsafe {
        let mut info: CONSOLE_SCREEN_BUFFER_INFO = std::mem::zeroed();
        if GetConsoleScreenBufferInfo(screen, &mut info) == 0 {
            return None;
        }
        let mut line = vec![0u16; info.dwSize.X.max(0) as usize];
        for y in 0..=info.dwCursorPosition.Y {
            let mut n = 0u32;
            ReadConsoleOutputCharacterW(screen, line.as_mut_ptr(), line.len() as u32, COORD { X: 0, Y: y }, &mut n);
            lines.push(String::from_utf16_lossy(&line[..n as usize]).trim_end().to_string());
        }
    }
    Some(lines.join("\n"))
}

/// One key with the character `c`, down and up.
fn press(keys: HANDLE, c: u16) -> Result<(), String> {
    let event = |down: i32| INPUT_RECORD {
        EventType: KEY_EVENT as u16,
        Event: INPUT_RECORD_0 {
            KeyEvent: KEY_EVENT_RECORD { bKeyDown: down, wRepeatCount: 1, wVirtualKeyCode: if c == 13 { 13 } else { 0 },
                wVirtualScanCode: 0, uChar: KEY_EVENT_RECORD_0 { UnicodeChar: c }, dwControlKeyState: 0 },
        },
    };
    let (records, mut n) = ([event(1), event(0)], 0u32);
    // SAFETY: the count matches the records.
    let ok = unsafe { WriteConsoleInputW(keys, records.as_ptr(), 2, &mut n) } != 0;
    std::thread::sleep(Duration::from_millis(20));
    if ok { Ok(()) } else { Err("cannot type into its window".into()) }
}
