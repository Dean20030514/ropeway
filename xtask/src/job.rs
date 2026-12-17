// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! A process and every process it starts, killed together: a Windows job object. `daz-run` puts its --then check in
//! one (plan item 36), so a check killed at its time limit leaves no MCP server, fake app or Blender of its own behind.
//! Closing the job kills nothing: a check that ends by itself ends as it would without one.

use std::os::windows::io::AsRawHandle;
use std::process::Child;
use windows_sys::Win32::Foundation::{CloseHandle, GetLastError, HANDLE};
use windows_sys::Win32::System::JobObjects::{AssignProcessToJobObject, CreateJobObjectW, TerminateJobObject};

pub struct Tree(HANDLE);

// SAFETY: a job object's handle may be used from any thread; Tree only passes it to TerminateJobObject and
// CloseHandle, which Windows makes safe to call from any thread.
unsafe impl Send for Tree {}
unsafe impl Sync for Tree {}

impl Tree {
    /// A new job object holding `child`, and from now on every process `child` starts; Err(Windows error code).
    /// A process `child` started before this call stays outside (a Python script has not started one by then).
    pub fn of(child: &Child) -> Result<Tree, u32> {
        // SAFETY: plain calls on handles this function owns (the job, closed when the Tree drops) or borrows (the
        // child's process handle, open while `child` lives).
        unsafe {
            let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
            if job.is_null() {
                return Err(GetLastError());
            }
            let tree = Tree(job);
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

impl Drop for Tree {
    fn drop(&mut self) {
        // SAFETY: opened in `of`, closed only here.
        unsafe { CloseHandle(self.0) };
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::win;
    use std::io::{BufRead, BufReader};
    use std::process::{Command, Stdio};

    /// Negative control first: killing only the check leaves what it started running; killing the tree ends it.
    #[test]
    fn the_tree_takes_the_grandchildren_with_it() {
        let script = "$p = Start-Process -PassThru -WindowStyle Hidden -FilePath powershell.exe -ArgumentList \
                      '-NoProfile','-Command','Start-Sleep 60'; [Console]::Out.WriteLine($p.Id); Start-Sleep 60";
        let mut child = Command::new("powershell.exe")
            .args(["-NoProfile", "-NonInteractive", "-Command", script])
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let tree = Tree::of(&child).unwrap();
        let mut line = String::new();
        BufReader::new(child.stdout.take().unwrap()).read_line(&mut line).unwrap();
        let grandchild: u32 = line.trim().parse().unwrap_or_else(|_| panic!("no pid: {line:?}"));
        child.kill().unwrap();
        child.wait().unwrap();
        assert!(!win::wait_pid(grandchild, 500), "the grandchild ends with the check alone");
        tree.kill();
        assert!(win::wait_pid(grandchild, 10_000), "the grandchild outlived the tree");
    }
}
