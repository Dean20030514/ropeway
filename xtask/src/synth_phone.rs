// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask synth phone`: plays an iPhone running iFacialMocap on this computer, for plan item 9.3c (no phone
//! needed).
//!
//! Waits up to `--wait` seconds on UDP `--host`:`--port` (default 127.0.0.1:49984: the real app listens on 49983, which
//! the receiver holds on the same computer; 0: a free port) for the app's start message (`ifacialmocap::START`; anything
//! else is refused), then sends generated frames (`capture::capture_curves`, whole values 0..100, version 2 frames) to
//! the sender's address, port `--pc-port`, at `--fps` for `--seconds`, on a fixed schedule. With `--pause-at` it goes
//! silent for `--pause-for` seconds (a dropped connection) and then carries on where the schedule says. Later start
//! messages are counted; they change nothing.
//!
//! Two lines of JSON on stdout: `{"port": n}` once it listens, and at the end `{"sent": [[seconds from the first frame,
//! frame], ...], "start_messages": n, "error": null or text}` (exit code 1 on an error). `--record` writes the frames
//! before the first line: `[[text, {ARKit name: value}], ...]`.

use crate::synth::frame_value;
use crate::util::take_value;
use dbb_format::value::Value;
use dbb_format::{Result, ifacialmocap, json};
use dbb_synth::capture::{CAPTURE_EXTRA, capture_curves, ifacialmocap_frame};
use dbb_synth::{dict, list};
use std::io::{self, ErrorKind, Write};
use std::net::{SocketAddr, UdpSocket};
use std::str::FromStr;
use std::thread;
use std::time::{Duration, Instant};

#[derive(Clone, Debug, PartialEq)]
pub struct Options {
    pub host: String,
    pub port: u16,
    pub pc_port: u16,
    pub seconds: f64,
    pub fps: u32,
    pub pause_at: Option<f64>,
    pub pause_for: f64,
    /// seconds to wait for the start message
    pub wait: f64,
    pub seed: i64,
    pub record: Option<String>,
}

impl Default for Options {
    fn default() -> Options {
        Options {
            host: "127.0.0.1".into(), port: 49984, pc_port: ifacialmocap::PORT as u16, seconds: 60.0, fps: 60,
            pause_at: None, pause_for: 0.0, wait: 60.0, seed: 0, record: None,
        }
    }
}

/// The value of an option as a T
fn value<T: FromStr>(args: &mut Vec<String>, name: &str, default: T) -> std::result::Result<T, String> {
    match take_value(args, name)? {
        None => Ok(default),
        Some(v) => v.parse().map_err(|_| format!("{name}: not a number it takes: {v}")),
    }
}

impl Options {
    /// The options of the command line; Err: what is wrong with them
    pub fn read(mut args: Vec<String>) -> std::result::Result<Options, String> {
        let (a, d) = (&mut args, Options::default());
        let pause_at = value(a, "--pause-at", f64::NAN)?;
        let out = Options {
            host: take_value(a, "--host")?.unwrap_or(d.host),
            port: value(a, "--port", d.port)?,
            pc_port: value(a, "--pc-port", d.pc_port)?,
            seconds: value(a, "--seconds", d.seconds)?,
            fps: value(a, "--fps", d.fps)?,
            pause_at: (!pause_at.is_nan()).then_some(pause_at),
            pause_for: value(a, "--pause-for", d.pause_for)?,
            wait: value(a, "--wait", d.wait)?,
            seed: value(a, "--seed", d.seed)?,
            record: take_value(a, "--record")?,
        };
        if let Some(extra) = args.first() {
            return Err(format!("not an option: {extra}"));
        }
        let length = |v: f64| v.is_finite() && (0.0..=86400.0).contains(&v);
        if out.fps == 0 || out.wait <= 0.0 || !(length(out.seconds) && length(out.pause_for) && length(out.wait)) {
            return Err("--fps and --wait are above 0, --seconds, --pause-for and --wait at most a day".into());
        }
        Ok(out)
    }
}

/// The phone's side: [`Phone::run`] waits for the start message and sends the frames.
pub struct Phone {
    socket: UdpSocket,
    options: Options,
    /// (what is sent, the values in it)
    pub frames: Vec<(String, Vec<(String, f64)>)>,
}

/// What a phone did
#[derive(Debug, Default)]
pub struct Report {
    /// (seconds from the first frame, its number)
    pub sent: Vec<(f64, usize)>,
    pub start_messages: u32,
    pub error: Option<String>,
}

impl Phone {
    /// A phone that listens, its frames made
    pub fn new(options: Options) -> io::Result<Phone> {
        let socket = UdpSocket::bind((options.host.as_str(), options.port))?;
        let count = ((options.seconds * f64::from(options.fps)).round_ties_even() as usize).max(1);
        let make = || -> Result<_> {
            let curves = capture_curves(count, options.seed)?;
            (0..count).map(|k| ifacialmocap_frame(&curves, k, 2, Some(CAPTURE_EXTRA))).collect()
        };
        let frames = make().map_err(|e| io::Error::other(e.to_string()))?;
        Ok(Phone { socket, options, frames })
    }

    pub fn port(&self) -> io::Result<u16> {
        Ok(self.socket.local_addr()?.port())
    }

    /// When frame `k` is due, in seconds from the first
    fn due(&self, k: usize) -> f64 {
        let t = k as f64 / f64::from(self.options.fps);
        if self.options.pause_at.is_some_and(|at| t >= at) { t + self.options.pause_for } else { t }
    }

    /// How many start messages have arrived since the last look
    fn starts(&self) -> io::Result<u32> {
        let (mut n, mut buf) = (0, [0; 4096]);
        loop {
            match self.socket.recv_from(&mut buf) {
                Ok((size, _)) => n += u32::from(&buf[..size] == ifacialmocap::START.as_bytes()),
                // reset: Windows says so when the computer has no receiver on the port
                Err(e) if matches!(e.kind(), ErrorKind::WouldBlock | ErrorKind::ConnectionReset) => return Ok(n),
                Err(e) => return Err(e),
            }
        }
    }

    /// Who sent the start message
    fn wait(&self) -> std::result::Result<SocketAddr, String> {
        let mut buf = [0; 4096];
        self.socket.set_read_timeout(Some(Duration::from_secs_f64(self.options.wait))).map_err(|e| e.to_string())?;
        let (size, from) = self.socket.recv_from(&mut buf).map_err(|e| match e.kind() {
            ErrorKind::WouldBlock | ErrorKind::TimedOut => "timed out waiting for the start message".to_string(),
            _ => e.to_string(),
        })?;
        let message = String::from_utf8_lossy(&buf[..size]);
        if message != ifacialmocap::START {
            let start: String = message.chars().take(80).collect();
            return Err(format!("not iFacialMocap's start message: {start:?}"));
        }
        Ok(from)
    }

    fn send(&self, to: SocketAddr, report: &mut Report) -> io::Result<()> {
        self.socket.set_nonblocking(true)?;
        let start = Instant::now();
        for (k, (data, _)) in self.frames.iter().enumerate() {
            let due = Duration::from_secs_f64(self.due(k));
            while let Some(left) = due.checked_sub(start.elapsed()).filter(|left| !left.is_zero()) {
                report.start_messages += self.starts()?;
                thread::sleep(left.min(Duration::from_millis(2)));
            }
            self.socket.send_to(data.as_bytes(), to)?;
            report.sent.push((start.elapsed().as_secs_f64(), k));
        }
        report.start_messages += self.starts()?;
        Ok(())
    }

    /// Waits for the start message, then sends every frame when it is due
    pub fn run(&self) -> Report {
        let mut report = Report::default();
        match self.wait() {
            Err(e) => report.error = Some(e),
            Ok(from) => {
                report.start_messages = 1;
                let to = SocketAddr::new(from.ip(), self.options.pc_port);
                report.error = self.send(to, &mut report).err().map(|e| e.to_string());
            }
        }
        report
    }
}

fn say(line: &Value) -> bool {
    let mut out = io::stdout().lock();
    json::dumps(line, false).is_ok_and(|text| writeln!(out, "{text}").and_then(|()| out.flush()).is_ok())
}

pub fn main(options: Options) -> u8 {
    let (host, port, record) = (options.host.clone(), options.port, options.record.clone());
    let phone = Phone::new(options);
    let ready = phone.and_then(|phone| {
        if let Some(file) = &record {
            let frames = Value::List(phone.frames.iter().map(|(text, sent)| frame_value(text, sent)).collect());
            let text = json::dumps(&frames, false).map_err(|e| io::Error::other(e.to_string()))?;
            std::fs::write(file, text).map_err(|e| io::Error::other(format!("{file}: {e}")))?;
        }
        let port = phone.port()?;
        Ok((phone, port))
    });
    let (phone, port) = match ready {
        Ok(ready) => ready,
        Err(e) => {
            eprintln!("{host}:{port}: {e}");
            return 1;
        }
    };
    if !say(&dict! { "port" => usize::from(port) }) {
        return 1; // nobody reads what it says
    }
    let report = phone.run();
    let failed = report.error.is_some();
    let sent = report.sent.iter().map(|&(t, k)| list![t, k]).collect::<Vec<_>>();
    let said = say(&dict! {
        "sent" => sent, "start_messages" => i64::from(report.start_messages), "error" => report.error,
    });
    u8::from(failed || !said)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Runs a phone against a computer that says `start`: what the phone is, what it did, what the computer got
    fn receive(start: &str, options: Options) -> (Phone, Report, Vec<String>) {
        let pc = UdpSocket::bind("127.0.0.1:0").unwrap();
        pc.set_read_timeout(Some(Duration::from_millis(500))).unwrap();
        let pc_port = pc.local_addr().unwrap().port();
        let phone = Phone::new(Options { port: 0, pc_port, wait: 2.0, ..options }).unwrap();
        let mut got = Vec::new();
        let report = thread::scope(|s| {
            let running = s.spawn(|| phone.run());
            pc.send_to(start.as_bytes(), ("127.0.0.1", phone.port().unwrap())).unwrap();
            let mut buf = [0; 65535];
            while got.len() < phone.frames.len() {
                let Ok((size, _)) = pc.recv_from(&mut buf) else { break };
                got.push(String::from_utf8(buf[..size].to_vec()).unwrap());
            }
            running.join().unwrap()
        });
        (phone, report, got)
    }

    #[test]
    fn sends_the_frames() {
        let options = Options { seconds: 0.2, fps: 60, pause_at: Some(0.1), pause_for: 0.1, ..Options::default() };
        let (phone, report, got) = receive(ifacialmocap::START, options);
        assert_eq!(report.error, None);
        assert_eq!(got, phone.frames.iter().map(|(data, _)| data.clone()).collect::<Vec<_>>());
        assert_eq!(got.len(), 12);
        assert_eq!(report.sent.iter().map(|&(_, k)| k).collect::<Vec<_>>(), (0..12).collect::<Vec<_>>());
        assert!(report.sent[6].0 - report.sent[5].0 > 0.1); // the pause
        assert_eq!(report.start_messages, 1);
    }

    #[test]
    fn refuses_other_start_messages() {
        let (_, report, got) = receive("hello", Options { seconds: 0.1, ..Options::default() });
        assert!(got.is_empty());
        assert!(report.error.unwrap().contains("not iFacialMocap's start message"));
    }

    #[test]
    fn counts_later_start_messages() {
        let pc = UdpSocket::bind("127.0.0.1:0").unwrap();
        let pc_port = pc.local_addr().unwrap().port();
        let options = Options { port: 0, pc_port, wait: 2.0, seconds: 0.3, ..Options::default() };
        let phone = Phone::new(options).unwrap();
        let to = ("127.0.0.1", phone.port().unwrap());
        // all three wait in the socket when the phone starts: the first starts it, the third is counted
        for message in [ifacialmocap::START, "hello", ifacialmocap::START] {
            pc.send_to(message.as_bytes(), to).unwrap();
        }
        let report = phone.run();
        assert_eq!((report.start_messages, report.error, report.sent.len()), (2, None, 18));
    }

    #[test]
    fn a_phone_nobody_starts_gives_up() {
        let phone = Phone::new(Options { port: 0, wait: 0.05, seconds: 0.1, ..Options::default() }).unwrap();
        let report = phone.run();
        assert!(report.error.unwrap().contains("timed out"));
        assert!(report.sent.is_empty());
    }

    #[test]
    fn options() {
        let read = |words: &[&str]| Options::read(words.iter().map(|w| w.to_string()).collect());
        assert_eq!(read(&[]), Ok(Options::default()));
        let got = read(&["--pause-at", "40", "--pause-for", "3", "--port", "0", "--record", "f.json"]).unwrap();
        assert_eq!((got.pause_at, got.pause_for, got.port, got.record.as_deref()), (Some(40.0), 3.0, 0, Some("f.json")));
        for bad in [&["--fps", "0"][..], &["--fps", "1.5"], &["--wait", "0"], &["--seconds", "nan"], &["x"], &["--port"]] {
            assert!(read(bad).is_err(), "{bad:?}");
        }
    }
}
