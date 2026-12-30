// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! A program's end of the mailbox (spec/MAILBOX.md): keeps its presence fresh, claims the requests in its inboxes and
//! answers them. A host uses it in one of two ways:
//!
//! - `start` and `tick` (the Blender extension, through `dbb_format.mailbox`; the tests' fake programs): the host's
//!   main loop calls `tick`, which refreshes the presence and runs what came in through functions of the host: `busy`,
//!   which says whether the program can run anything now (M13), and `run`, which runs a tool; `tick_all` also brings
//!   in packages, through `import`. None is called with a lock held. While one runs, a thread of ours rewrites the
//!   presence, marked busy with the reason (`tool`, `loading`), whenever `heartbeat_s` passed since the last write
//!   (B2): a tool that holds the host's main thread longer than a presence lives (a render) does not look like a
//!   program that ended.
//! - `keep`, `set_busy`, `next` and `finish` (Daz Studio's plugin, through `crates/mailbox-c`): one thread of ours
//!   writes the presence from start to stop, so the host's main thread never waits for the disk; it only says why it
//!   is busy, takes the next request, runs it as it likes and hands back the outcome.
//!
//! The threads only write the presence file; they never call into the host. What the host should put into its log
//! (`take_note`) waits until its own thread asks for it.
//!
//! For the live checks only, `ROPEWAY_PRESENCE_LOG=<file>` makes a listener append one JSON line to that file for every
//! presence it writes (who wrote it, when, how long it took, the error if it failed), every tool run's start and end,
//! and every heartbeat that woke late or waited for the lock (mcp plan item 50). Unset, nothing is logged.

pub use crate::mailbox::Outcome;
use crate::mailbox::{self, MailboxError};
use crate::records::{self, IMPORT_PACKAGE, RUN_TOOL};
use crate::text;
use serde_json::{Value, json};
use std::collections::VecDeque;
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex, MutexGuard};
use std::thread::JoinHandle;
use std::time::{Duration, Instant};

/// What the host says about the program (M13).
#[derive(Debug, Clone, PartialEq)]
pub enum Busy {
    /// it can run tools
    Free,
    /// it cannot, and does not say why
    Plain,
    /// it cannot: `kind` and its details, cut to their limits when written (`mailbox::busy_reason`)
    Reason(Value),
}

impl Busy {
    fn parts(self) -> (bool, Option<Value>) {
        match self {
            Busy::Free => (false, None),
            Busy::Plain => (true, None),
            Busy::Reason(value) => (true, mailbox::busy_reason(Some(&value))),
        }
    }
}

/// The host stopped the tick (a Python exception that is not an Exception, such as KeyboardInterrupt): no reply is
/// written, the claimed request is released, and `tick` returns `Stop::Aborted`.
#[derive(Debug)]
pub struct Aborted;

#[derive(Debug)]
pub enum Stop {
    Mailbox(MailboxError),
    Aborted,
}

impl From<MailboxError> for Stop {
    fn from(e: MailboxError) -> Self {
        Stop::Mailbox(e)
    }
}

impl std::fmt::Display for Stop {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Stop::Mailbox(e) => e.fmt(f),
            Stop::Aborted => f.write_str("the host stopped the tick"),
        }
    }
}

/// What a tool gets: the request's id, tool and arguments, its results folder and its stop marker.
pub struct Call<'a> {
    pub root: &'a Path,
    pub id: &'a str,
    pub tool: &'a str,
    pub arguments: &'a Value,
    app: &'a str,
    pid: i64,
}

impl Call<'_> {
    /// `<root>/results/<id>`, made if missing: where the tool writes the files its image blocks name (M12).
    pub fn results_dir(&self) -> io::Result<PathBuf> {
        let folder = mailbox::results_dir(self.root, self.id);
        fs::create_dir_all(&folder)?;
        Ok(folder)
    }

    /// `<inbox>/<id>.stop`: there when the sender asks the tool to stop (M17).
    pub fn stop_file(&self) -> PathBuf {
        mailbox::stop_path(self.root, self.app, self.pid, self.id)
    }
}

/// What a listener takes (M4, M6).
#[derive(Debug, Clone, Default)]
pub struct Serves {
    /// the tools it runs: `run_tool` requests from an inbox of its own; None: none
    pub tools: Option<Vec<String>>,
    /// `import_package` requests from the inbox all instances of the program share
    pub packages: bool,
}

/// What a host's import says about a package: the outcome and the command's warnings (M18).
pub type Imported = (Outcome, Vec<String>);

/// A request this listener claimed and checked, for the host to run and `finish`.
#[derive(Debug)]
pub struct Taken {
    pub id: String,
    /// `<inbox>/<id>.json`: stays in place until `finish`
    pub path: PathBuf,
    /// RUN_TOOL or IMPORT_PACKAGE
    pub action: &'static str,
    /// the Request, valid for its action
    pub request: Value,
    claimed: Instant,
}

/// What became of one request in the inbox.
enum Step {
    /// another receiver or a withdrawing sender was first
    NotOurs,
    /// refused or dropped, and removed
    Answered(Result<(), MailboxError>),
    Run(Box<Taken>),
}

/// A line for the host's log.
#[derive(Debug, Clone, PartialEq)]
pub struct Note {
    pub warning: bool,
    pub text: String,
}

/// The Error codes a tool may give (M15); the others are the mailbox's own.
const TOOL_ERRORS: [&str; 4] = ["invalid_arguments", "disabled", "busy", "failed"];
const MAX_NOTES: usize = 20; // a host that never asks for them collects no more than this
const KEEP_S: f64 = mailbox::REFRESH_S - 0.1; // the keeping thread rewrites the presence this often (M6)
const KEEP_RETRY_S: f64 = 0.1; // and tries a failed write again after this
const SETTLE_S: f64 = 1.0; // a reply waits at most this long for the presence to say what it should

struct State {
    started: Option<String>,
    written: f64,
    busy: bool,
    reason: Option<Value>, // M13: the presence's busy_reason while busy
    // the keeping thread's: which state of `busy` and `reason` is asked for, and which one the file on disk has
    asked: u64,
    shown: u64,
    stopped: bool, // by `stop`: no thread writes the presence any more
    last_error: String,
    notes: VecDeque<Note>,
}

struct Inner {
    root: PathBuf,
    app: String,
    pid: i64,
    program: Value,
    serves: Serves,
    tools: Vec<String>, // serves.tools, sorted, or none
    // the presence is written by the host's thread and by the heartbeat thread, or by the keeping thread alone
    state: Mutex<State>,
    wake: Condvar,  // for the keeping thread: `asked` or `stopped` changed
    shown: Condvar, // for `settle`: `shown` or `stopped` changed
    log: Mutex<Option<fs::File>>, // ROPEWAY_PRESENCE_LOG
    #[cfg(test)]
    trace: Mutex<Vec<String>>,
}

/// The environment variable naming the live checks' presence log (mcp plan item 50).
pub const PRESENCE_LOG: &str = "ROPEWAY_PRESENCE_LOG";

/// Who is writing: one of our threads or the host's.
fn writer() -> &'static str {
    if std::thread::current().name() == Some(HEARTBEAT_THREAD) { "beat" } else { "host" }
}

const HEARTBEAT_THREAD: &str = "mailbox-heartbeat";

fn seconds_since(t0: Instant) -> f64 {
    (t0.elapsed().as_secs_f64() * 1000.0).round() / 1000.0
}

impl Inner {
    fn lock(&self) -> MutexGuard<'_, State> {
        self.state.lock().unwrap_or_else(|e| e.into_inner())
    }

    /// One line of the presence log, when there is one; a failed write is dropped.
    fn log(&self, mut line: Value) {
        let mut file = self.log.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(file) = file.as_mut() {
            line["t"] = json!(mailbox::now());
            let _ = writeln!(file, "{line}");
        }
    }

    fn actions(&self) -> Vec<&'static str> {
        let mut actions = Vec::new();
        if self.serves.tools.is_some() {
            actions.push(RUN_TOOL);
        }
        if self.serves.packages {
            actions.push(IMPORT_PACKAGE);
        }
        actions
    }

    fn presence_path(&self) -> PathBuf {
        mailbox::presence_path(&self.root, &self.app, self.pid)
    }

    /// Where its tool calls come in.
    fn inbox(&self) -> PathBuf {
        mailbox::inbox_path(&self.root, &self.app, self.pid)
    }

    fn make_inbox(&self) -> Result<(), MailboxError> {
        if self.serves.tools.is_none() {
            return Ok(());
        }
        let inbox = self.inbox();
        fs::create_dir_all(&inbox).map_err(|e| MailboxError(format!("cannot make {}: {e}", inbox.display())))
    }

    fn presence(&self, state: &State, now: f64) -> Value {
        json!({
            "format": records::FORMAT, "format_version": records::VERSION, "program": self.program, "pid": self.pid,
            "started": state.started, "updated": mailbox::utc(now), "actions": self.actions(), "busy": state.busy,
            "busy_reason": if state.busy { state.reason.clone() } else { None }, "tools": self.tools,
        })
    }

    fn put_presence(&self, presence: &Value) -> Result<(), MailboxError> {
        self.note(format!("write Presence busy={}", presence["busy"]));
        let t0 = Instant::now();
        let written = mailbox::write_message(&self.presence_path(), "Presence", presence);
        let error = written.as_ref().err().map(ToString::to_string);
        self.log(json!({"event": "presence", "by": writer(), "busy": presence["busy"], "took": seconds_since(t0), "error": error}));
        written
    }

    fn write_presence(&self, state: &mut State, now: f64) -> Result<(), MailboxError> {
        self.put_presence(&self.presence(state, now))?;
        state.written = now;
        Ok(())
    }

    fn tell(&self, warning: bool, text: String) {
        let mut state = self.lock();
        if state.notes.len() < MAX_NOTES {
            state.notes.push_back(Note { warning, text });
        }
    }

    /// The keeping thread: writes the presence at once, when what it says changed and every KEEP_S, until `stopped`.
    fn keep(&self) {
        mailbox::sweep(&self.root); // M14
        let mut refreshed: Option<Instant> = None;
        let mut state = self.lock();
        while !state.stopped {
            let age = refreshed.map_or(f64::INFINITY, |t| t.elapsed().as_secs_f64());
            if state.shown == state.asked && age < KEEP_S {
                let rest = Duration::from_secs_f64(KEEP_S - age);
                state = self.wake.wait_timeout(state, rest).unwrap_or_else(|e| e.into_inner()).0;
                continue;
            }
            let (asked, presence) = (state.asked, self.presence(&state, mailbox::now()));
            drop(state); // the host's main thread never waits for the disk
            let written = self.make_inbox().and_then(|()| self.put_presence(&presence));
            state = self.lock();
            match written {
                Ok(()) => {
                    refreshed = Some(Instant::now());
                    state.shown = asked;
                    state.last_error.clear();
                    self.shown.notify_all();
                }
                Err(MailboxError(error)) => {
                    if error != state.last_error {
                        drop(state);
                        self.tell(true, error.clone());
                        state = self.lock();
                        state.last_error = error; // said once, not every KEEP_RETRY_S
                    }
                    let rest = Duration::from_secs_f64(KEEP_RETRY_S);
                    let waited = self.wake.wait_timeout_while(state, rest, |s| !s.stopped);
                    state = waited.unwrap_or_else(|e| e.into_inner()).0;
                }
            }
        }
    }

    #[cfg(test)]
    fn note(&self, event: String) {
        self.trace.lock().unwrap().push(event);
    }

    #[cfg(not(test))]
    fn note(&self, _event: String) {}
}

/// The heartbeat for one run of a tool or one package (B2); stopped when dropped.
struct Heartbeat {
    done: Arc<(Mutex<bool>, Condvar)>,
    thread: Option<JoinHandle<()>>,
}

impl Heartbeat {
    fn start(inner: &Arc<Inner>, reason: Value, every: Option<f64>) -> Heartbeat {
        let done = Arc::new((Mutex::new(false), Condvar::new()));
        let Some(every) = every.filter(|s| *s > 0.0) else {
            return Heartbeat { done, thread: None };
        };
        let (inner, flag) = (Arc::clone(inner), Arc::clone(&done));
        let beat = move || {
            let (lock, wake) = &*flag;
            let wait = Duration::from_secs_f64(every.min(1.0));
            let mut slept = Instant::now();
            loop {
                let stopped = lock.lock().unwrap_or_else(|e| e.into_inner());
                let stopped = wake.wait_timeout_while(stopped, wait, |s| !*s).unwrap_or_else(|e| e.into_inner()).0;
                if *stopped {
                    return;
                }
                drop(stopped);
                let (woke, late) = (Instant::now(), slept.elapsed().as_secs_f64() - wait.as_secs_f64());
                slept = woke;
                let mut state = inner.lock();
                let waited = seconds_since(woke);
                if late > 1.0 || waited > 1.0 {
                    inner.log(json!({"event": "slow beat", "late": (late * 1000.0).round() / 1000.0, "lock": waited}));
                }
                let now = mailbox::now();
                if !state.stopped && now - state.written >= every {
                    if inner.serves.tools.is_some() {
                        state.busy = true; // no other request can start now (M13)
                        state.reason = mailbox::busy_reason(Some(&reason));
                    }
                    let _ = inner.write_presence(&mut state, now); // try again at the next beat
                }
            }
        };
        let thread = std::thread::Builder::new().name(HEARTBEAT_THREAD.into()).spawn(beat).ok();
        Heartbeat { done, thread }
    }
}

impl Drop for Heartbeat {
    fn drop(&mut self) {
        let (lock, wake) = &*self.done;
        *lock.lock().unwrap_or_else(|e| e.into_inner()) = true;
        wake.notify_all();
        if let Some(thread) = self.thread.take() {
            let _ = thread.join();
        }
    }
}

/// M13: busy with one of the program's own tools.
fn tool_reason(tool: &str) -> Value {
    json!({"kind": "tool", "tool": tool})
}

/// A program's end of the mailbox. Every method takes `&self`: a host may tick from one thread and stop from another.
pub struct Listener {
    inner: Arc<Inner>,
    max_per_tick: AtomicUsize,
    heartbeat_s: Mutex<Option<f64>>,
    keeper: Mutex<Option<JoinHandle<()>>>,
}

impl Listener {
    /// A listener for the program `app` (daz or blender) with process id `pid` that runs `tools`; its presence names
    /// `program` (Program record). It writes nothing until `start` or `keep`.
    pub fn new(root: &Path, app: &str, program: Value, tools: &[String], pid: i64) -> Result<Listener, String> {
        Listener::serving(root, app, program, Serves { tools: Some(tools.to_vec()), ..Serves::default() }, pid)
    }

    /// `new` for a listener that takes what `serves` says.
    pub fn serving(root: &Path, app: &str, program: Value, serves: Serves, pid: i64) -> Result<Listener, String> {
        if !mailbox::APPS.iter().any(|(a, _)| *a == app) {
            return Err(format!("app must be one of daz, blender, not {}", text::quote(app)));
        }
        let mut tools = serves.tools.clone().unwrap_or_default();
        tools.sort();
        tools.dedup();
        let state = State {
            started: None,
            written: 0.0,
            busy: false,
            reason: None,
            asked: 0,
            shown: 0,
            stopped: false,
            last_error: String::new(),
            notes: VecDeque::new(),
        };
        let inner = Inner {
            root: root.to_path_buf(),
            app: app.to_string(),
            pid,
            program,
            serves,
            tools,
            state: Mutex::new(state),
            wake: Condvar::new(),
            shown: Condvar::new(),
            log: Mutex::new(None),
            #[cfg(test)]
            trace: Mutex::new(Vec::new()),
        };
        let listener = Listener {
            inner: Arc::new(inner),
            max_per_tick: AtomicUsize::new(1),
            heartbeat_s: Mutex::new(Some(mailbox::REFRESH_S)),
            keeper: Mutex::new(None),
        };
        if let Some(path) = std::env::var_os(PRESENCE_LOG).filter(|p| !p.is_empty()) {
            let _ = listener.set_presence_log(Some(Path::new(&path))); // a diagnostic: a log that cannot open is none
        }
        Ok(listener)
    }

    /// Appends the presence log to `path` from now on (None: no log); `Listener::new` opens `$ROPEWAY_PRESENCE_LOG`.
    pub fn set_presence_log(&self, path: Option<&Path>) -> io::Result<()> {
        let file = path.map(|p| fs::OpenOptions::new().create(true).append(true).open(p)).transpose()?;
        *self.inner.log.lock().unwrap_or_else(|e| e.into_inner()) = file;
        Ok(())
    }

    pub fn root(&self) -> &Path {
        &self.inner.root
    }

    pub fn app(&self) -> &str {
        &self.inner.app
    }

    pub fn pid(&self) -> i64 {
        self.inner.pid
    }

    pub fn program(&self) -> &Value {
        &self.inner.program
    }

    pub fn tools(&self) -> &[String] {
        &self.inner.tools
    }

    /// Where its tool calls come in (M4).
    pub fn inbox(&self) -> PathBuf {
        self.inner.inbox()
    }

    /// How many requests one tick answers at most (default 1).
    pub fn max_per_tick(&self) -> usize {
        self.max_per_tick.load(Ordering::Relaxed)
    }

    pub fn set_max_per_tick(&self, n: usize) {
        self.max_per_tick.store(n, Ordering::Relaxed);
    }

    /// Seconds between the heartbeat's presences while a tool runs (default REFRESH_S); None: no heartbeat.
    pub fn heartbeat_s(&self) -> Option<f64> {
        *self.heartbeat_s.lock().unwrap_or_else(|e| e.into_inner())
    }

    pub fn set_heartbeat_s(&self, seconds: Option<f64>) {
        *self.heartbeat_s.lock().unwrap_or_else(|e| e.into_inner()) = seconds;
    }

    /// The presence it writes at time `now`.
    pub fn presence(&self, now: f64) -> Value {
        let state = self.inner.lock();
        self.inner.presence(&state, now)
    }

    /// Put a warning into the host's log, through `take_note`.
    pub fn warn(&self, text: String) {
        self.inner.tell(true, text);
    }

    /// The oldest line for the host's log that it has not taken yet.
    pub fn take_note(&self) -> Option<Note> {
        self.inner.lock().notes.pop_front()
    }

    // ------------------------------------------------------------ start and tick

    /// Write the presence, after making the inbox (M4, M6) and sweeping (M14).
    pub fn start(&self, now: f64) -> Result<(), MailboxError> {
        mailbox::sweep(&self.inner.root);
        let mut state = self.inner.lock();
        state.started = Some(mailbox::utc(now));
        state.stopped = false;
        self.inner.make_inbox()?;
        self.inner.write_presence(&mut state, now)
    }

    /// Stop the keeping thread, when there is one, then remove the presence and the program's own inbox, when empty.
    pub fn stop(&self) {
        self.inner.lock().stopped = true;
        self.inner.wake.notify_all();
        self.inner.shown.notify_all();
        let keeper = self.keeper.lock().unwrap_or_else(|e| e.into_inner()).take();
        if let Some(keeper) = keeper {
            let _ = keeper.join();
        }
        mailbox::remove(&self.inner.presence_path());
        if self.inner.serves.tools.is_some() {
            let _ = fs::remove_dir(self.inbox());
        }
    }

    /// The unclaimed requests it could take, tool calls first, each kind oldest first (M7, M18).
    pub fn pending(&self) -> Vec<PathBuf> {
        let mut found = Vec::new();
        if self.inner.serves.tools.is_some() {
            found.extend(mailbox::unclaimed(&self.inbox(), None));
        }
        if self.inner.serves.packages {
            let shared = mailbox::package_inbox(&self.inner.root, &self.inner.app);
            found.extend(mailbox::unclaimed(&shared, Some(mailbox::MAX_AGE_S)));
        }
        found
    }

    /// Rewrite the presence when the program's busy state or reason changed, or it is due (M6, M13). Returns whether
    /// the program is busy; a listener without tools does not say so in its presence, and one that was stopped (by the
    /// tool it ran, too) writes none.
    pub fn refresh(&self, now: f64, busy: Busy) -> Result<bool, MailboxError> {
        let (is_busy, reason) = busy.parts();
        let shown = is_busy && self.inner.serves.tools.is_some();
        let reason = if shown { reason } else { None };
        let mut state = self.inner.lock();
        if !state.stopped && (shown != state.busy || reason != state.reason || now - state.written >= mailbox::REFRESH_S) {
            state.busy = shown;
            state.reason = reason;
            self.inner.write_presence(&mut state, now)?;
        }
        Ok(is_busy)
    }

    /// Refresh the presence when due and answer up to `max_per_tick` tool calls. Returns how many. For a listener that
    /// takes no packages.
    pub fn tick(
        &self,
        now: f64,
        busy: &mut dyn FnMut() -> Result<Busy, Aborted>,
        run: &mut dyn FnMut(&Call<'_>) -> Result<Outcome, Aborted>,
    ) -> Result<usize, Stop> {
        self.tick_all(now, busy, run, &mut |_| Ok((Outcome::line(false, "this program takes no packages"), Vec::new())))
    }

    /// `tick` for a listener that takes packages too: tool calls first (M7), and `import` brings in the package a
    /// request names (M18).
    pub fn tick_all(
        &self,
        now: f64,
        busy: &mut dyn FnMut() -> Result<Busy, Aborted>,
        run: &mut dyn FnMut(&Call<'_>) -> Result<Outcome, Aborted>,
        import: &mut dyn FnMut(&Value) -> Result<Imported, Aborted>,
    ) -> Result<usize, Stop> {
        let state = busy().map_err(|_| Stop::Aborted)?;
        if self.refresh(now, state)? {
            return Ok(0);
        }
        let mut handled = 0;
        for path in self.pending() {
            if handled >= self.max_per_tick() {
                break;
            }
            match self.take(&path) {
                Step::NotOurs => continue,
                Step::Answered(result) => result?,
                Step::Run(taken) => {
                    let result = self.run(&taken, busy, run, import);
                    self.release(&path);
                    result?;
                }
            }
            handled += 1;
        }
        Ok(handled)
    }

    /// Run a claimed request through the host and reply (the caller removes the request and its marker afterwards).
    fn run(
        &self,
        taken: &Taken,
        busy: &mut dyn FnMut() -> Result<Busy, Aborted>,
        run: &mut dyn FnMut(&Call<'_>) -> Result<Outcome, Aborted>,
        import: &mut dyn FnMut(&Value) -> Result<Imported, Aborted>,
    ) -> Result<(), Stop> {
        let package = taken.action == IMPORT_PACKAGE;
        let tool = if package { IMPORT_PACKAGE } else { taken.request["tool"].as_str().unwrap_or_default() };
        self.inner.log(json!({"event": "tool start", "tool": tool}));
        let done = {
            let reason = if package { json!({"kind": "loading"}) } else { tool_reason(tool) };
            let _heartbeat = Heartbeat::start(&self.inner, reason, self.heartbeat_s());
            if package {
                import(&taken.request)
            } else {
                run(&Call {
                    root: &self.inner.root,
                    id: &taken.id,
                    tool,
                    arguments: &taken.request["arguments"],
                    app: &self.inner.app,
                    pid: self.inner.pid,
                })
                .map(|outcome| (outcome, Vec::new()))
            }
        };
        self.inner.log(json!({"event": "tool end", "tool": tool, "took": seconds_since(taken.claimed)}));
        let (outcome, warnings) = done.map_err(|_| Stop::Aborted)?;
        // M13: a tool that left the program busy shows in the presence first; the reply matters more than the
        // presence, whose writing the next tick tries again
        let state = busy().map_err(|_| Stop::Aborted)?;
        let _ = self.refresh(mailbox::now(), state);
        Ok(self.reply(&taken.id, taken.action, taken.claimed, &outcome, &warnings)?)
    }

    // ------------------------------------------------------------ keep, set_busy, next and finish

    /// From now on a thread of ours writes the presence, until `stop`: at once, whenever `set_busy` changed what it
    /// says, and often enough to stay fresh (M6). A failed write is tried again and told once (`take_note`).
    pub fn keep(&self) -> Result<(), MailboxError> {
        let mut keeper = self.keeper.lock().unwrap_or_else(|e| e.into_inner());
        if keeper.is_some() {
            return Ok(());
        }
        {
            let mut state = self.inner.lock();
            state.started = Some(mailbox::utc(mailbox::now()));
            state.stopped = false;
            state.asked += 1; // nothing on disk says it yet
        }
        let inner = Arc::clone(&self.inner);
        let thread = std::thread::Builder::new().name(HEARTBEAT_THREAD.into()).spawn(move || inner.keep());
        *keeper = Some(thread.map_err(|e| MailboxError(format!("cannot start the mailbox thread: {e}")))?);
        Ok(())
    }

    /// Whether the presence was written since `keep`: before that no sender knows this program.
    pub fn is_written(&self) -> bool {
        self.inner.lock().shown > 0
    }

    /// Say whether, and why, the program is busy (M13); the keeping thread writes it when it changed. Does nothing for
    /// a listener without tools.
    pub fn set_busy(&self, busy: Busy) {
        if self.inner.serves.tools.is_none() {
            return;
        }
        let (is_busy, reason) = busy.parts();
        let mut state = self.inner.lock();
        if is_busy != state.busy || reason != state.reason {
            state.busy = is_busy;
            state.reason = reason;
            state.asked += 1;
            self.inner.wake.notify_all();
        }
    }

    /// `set_busy`, then wait (at most a second) until the presence on disk says so: a reply written after this cannot
    /// reach a client before the presence does, so its next call is not refused because of the last one (M13).
    pub fn settle(&self, busy: Busy) {
        self.set_busy(busy);
        let state = self.inner.lock();
        let rest = Duration::from_secs_f64(SETTLE_S);
        drop(self.inner.shown.wait_timeout_while(state, rest, |s| !s.stopped && s.shown != s.asked));
    }

    /// Claim the next request the host is to run: tool calls first, oldest first (M7). Requests that cannot run
    /// (unreadable, for a tool it does not have) are answered here, expired ones dropped (M10). A tool call shows as
    /// busy at once: the tool may keep the host's main thread for long.
    pub fn next(&self) -> Option<Taken> {
        for path in self.pending() {
            match self.take(&path) {
                Step::NotOurs => {}
                Step::Answered(Ok(())) => {}
                Step::Answered(Err(MailboxError(error))) => self.inner.tell(true, error),
                Step::Run(taken) => {
                    if taken.action == RUN_TOOL {
                        self.set_busy(Busy::Reason(tool_reason(taken.request["tool"].as_str().unwrap_or_default())));
                    }
                    return Some(*taken);
                }
            }
        }
        None
    }

    /// Answer a request from `next`, then remove it, its marker and its results folder when that is empty. `outcome`
    /// None: the host already answered it (DAZ Script writes the replies to packages it loaded).
    pub fn finish(&self, taken: &Taken, outcome: Option<&Outcome>, warnings: &[String]) -> Result<(), MailboxError> {
        let result = match outcome {
            Some(outcome) => self.reply(&taken.id, taken.action, taken.claimed, outcome, warnings),
            None => Ok(()),
        };
        let _ = fs::remove_dir(mailbox::results_dir(&self.inner.root, &taken.id));
        self.release(&taken.path);
        result
    }

    /// What a tool script wrote as its result, `{"ok": true, "content": [...]}` or `{"ok": false, "error": {...}}`, as
    /// an outcome (M12, M15): the known fields of its content blocks, whose image files must exist.
    pub fn outcome_of(&self, taken: &Taken, result: &Value) -> Outcome {
        if result["ok"] == true {
            return match checked_content(&result["content"], &mailbox::results_dir(&self.inner.root, &taken.id)) {
                Ok(content) => Outcome::Content(content),
                Err(why) => Outcome::Error("internal".into(), format!("the tool returned an invalid result: {why}")),
            };
        }
        let of = |field: &str| result["error"][field].as_str().unwrap_or_default();
        let code = if TOOL_ERRORS.contains(&of("code")) { of("code") } else { "failed" };
        let message = if of("message").is_empty() { "the tool failed without a message" } else { of("message") };
        Outcome::Error(code.into(), message.into())
    }

    // ------------------------------------------------------------ both ways

    /// Claim the request at `path` and check it; what cannot run is answered or dropped, and removed, here.
    fn take(&self, path: &Path) -> Step {
        if !mailbox::claim(path) {
            return Step::NotOurs;
        }
        let claimed = Instant::now();
        let id = mailbox::request_id_of(path);
        let shared = mailbox::package_inbox(&self.inner.root, &self.inner.app);
        let action = if path.parent() == Some(shared.as_path()) { IMPORT_PACKAGE } else { RUN_TOOL };
        let answered = match self.check(path, &id, action) {
            Ok(Some(request)) => return Step::Run(Box::new(Taken { id, path: path.to_path_buf(), action, request, claimed })),
            Ok(None) => Ok(()),
            Err((code, message)) => self.reply(&id, action, claimed, &Outcome::Error(code.into(), message), &[]),
        };
        self.release(path);
        Step::Answered(answered)
    }

    /// The claimed request at `path`, None when its deadline passed (M10), or the Error it gets (M11, M15).
    fn check(&self, path: &Path, id: &str, action: &str) -> Result<Option<Value>, (&'static str, String)> {
        let request = mailbox::read_message(path, "Request").map_err(|e| ("internal", format!("unreadable request: {e}")))?;
        if request["id"] != id {
            return Err(("internal", "the request id does not match its file name".into()));
        }
        if request["action"] != action {
            return Err(("internal", format!("a request for {} in the inbox for {action}", request["action"])));
        }
        if action == IMPORT_PACKAGE {
            return Ok(Some(request));
        }
        let tool = request["tool"].as_str().unwrap_or_default();
        if request["deadline"].as_str().and_then(mailbox::parse_utc).is_some_and(|d| d < mailbox::now()) {
            // M10: the sender stopped waiting; drop it without a reply
            self.inner.tell(false, format!("request {id} ({tool}) dropped: its deadline passed"));
            return Ok(None);
        }
        if !self.inner.tools.iter().any(|t| t == tool) {
            return Err(("unknown_tool", format!("unknown tool {}", text::cut(&text::quote(tool), 80))));
        }
        Ok(Some(request))
    }

    fn release(&self, path: &Path) {
        self.inner.note(format!("remove {}", file_name(path)));
        self.inner.note(format!("remove {}", file_name(&mailbox::marker_path(path))));
        mailbox::release(path);
    }

    fn reply(
        &self,
        id: &str,
        action: &str,
        claimed: Instant,
        outcome: &Outcome,
        warnings: &[String],
    ) -> Result<(), MailboxError> {
        let seconds = claimed.elapsed().as_secs_f64();
        let reply = mailbox::reply(id, action, &self.inner.program, self.inner.pid, outcome, warnings, seconds);
        self.inner.note("write Reply".into());
        match mailbox::write_reply(&self.inner.root, &reply) {
            Err(e) if matches!(outcome, Outcome::Content(_)) => {
                let error = Outcome::Error("internal".into(), unwritten(&reply, &e));
                self.reply(id, action, claimed, &error, warnings)
            }
            other => other.map_err(|e| MailboxError(format!("no reply to request {id}: {e}"))),
        }
    }

    #[cfg(test)]
    fn take_trace(&self) -> Vec<String> {
        std::mem::take(&mut *self.inner.trace.lock().unwrap())
    }
}

impl Drop for Listener {
    fn drop(&mut self) {
        // a host that forgot `stop`: end the keeping thread (without one, nothing to do: as before `keep` existed)
        if self.keeper.get_mut().unwrap_or_else(|e| e.into_inner()).is_some() {
            self.stop();
        }
    }
}

/// The content blocks a tool script returned, checked against M12, with their known fields only.
fn checked_content(content: &Value, results: &Path) -> Result<Value, String> {
    let blocks = content.as_array().ok_or("content is not an array")?;
    let mut out = Vec::new();
    for (i, block) in blocks.iter().enumerate() {
        let field = |name: &str| block[name].as_str();
        out.push(match (field("type"), field("text"), field("file"), field("mime_type")) {
            (Some("text"), Some(text), _, _) => json!({"type": "text", "text": text}),
            (Some("image"), _, Some(file), Some(mime @ ("image/png" | "image/jpeg")))
                if records::is_file_name(file) && results.join(file).is_file() =>
            {
                json!({"type": "image", "file": file, "mime_type": mime})
            }
            _ => return Err(format!("content block {i} is not a text block or an image file in the results folder")),
        });
    }
    Ok(Value::Array(out))
}

/// What the sender hears instead of a result in `reply`, which could not be written because of `error` (M11).
fn unwritten(reply: &Value, error: &MailboxError) -> String {
    if records::validate(reply, "Reply", true).is_empty() {
        format!("the tool ran, but its result could not be written: {error}")
    } else {
        format!("the tool returned an invalid result: {error}")
    }
}

fn file_name(path: &Path) -> String {
    path.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::mailbox::{Clock, Fate, read_message, write_message};
    use std::cell::Cell;
    use std::collections::{BTreeMap, BTreeSet};
    use std::sync::Barrier;
    use std::thread::{scope, sleep};
    use std::time::SystemTime;

    const PID: i64 = 4242;
    /// The fake tools `fake` runs.
    const TOOLS: [&str; 4] = ["bad_result", "fail", "get_app_info", "snapshot"];
    /// A result file's bytes (the mailbox does not look inside).
    const PNG: &[u8] = b"\x89PNG\r\n\x1a\nnot a real picture";

    /// A temporary mailbox, removed when dropped.
    struct Root(PathBuf);

    impl Root {
        fn new() -> Root {
            let path = std::env::temp_dir().join(format!("dbmcp-test-{}", mailbox::random_hex(6)));
            fs::create_dir_all(&path).unwrap();
            Root(path)
        }
    }

    impl std::ops::Deref for Root {
        type Target = Path;
        fn deref(&self) -> &Path {
            &self.0
        }
    }

    impl Drop for Root {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    fn program() -> Value {
        json!({"app": "DAZ Studio", "app_version": "6.26.0.0", "plugin_version": "0.2.0"})
    }

    fn listener_with(root: &Path, tools: &[&str]) -> Listener {
        let tools: Vec<String> = tools.iter().map(|t| t.to_string()).collect();
        Listener::new(root, "daz", program(), &tools, PID).unwrap()
    }

    fn listener(root: &Path) -> Listener {
        listener_with(root, &TOOLS)
    }

    fn send_with(root: &Path, tool: &str, arguments: Value, timeout_s: f64) -> String {
        let server = json!({"app": "Ropeway", "app_version": "0.1.0", "plugin_version": "0.1.0"});
        let request = mailbox::send(root, "daz", PID, tool, &arguments, &server, timeout_s).unwrap();
        request["id"].as_str().unwrap().to_string()
    }

    fn send(root: &Path) -> String {
        send_with(root, "get_app_info", json!({}), 30.0)
    }

    fn take(root: &Path, id: &str) -> Value {
        mailbox::take_reply(root, id).unwrap().unwrap_or_else(|| panic!("no reply to {id}"))
    }

    fn text_block(text: &str) -> Value {
        json!({"type": "text", "text": text})
    }

    fn free() -> Result<Busy, Aborted> {
        Ok(Busy::Free)
    }

    /// The fake program's tools.
    fn fake(call: &Call<'_>) -> Result<Outcome, Aborted> {
        Ok(match call.tool {
            "get_app_info" => Outcome::Content(json!([text_block(&json!({"app": "DAZ Studio"}).to_string())])),
            "snapshot" => {
                fs::write(call.results_dir().unwrap().join("shot.png"), PNG).unwrap();
                Outcome::Content(json!([text_block("viewport"), {"type": "image", "file": "shot.png", "mime_type": "image/png"}]))
            }
            "fail" => Outcome::Error("failed".into(), "the fake tool failed".into()),
            "bad_result" => Outcome::Content(json!([{"type": "image", "file": "../outside.png", "mime_type": "image/png"}])),
            other => panic!("no fake tool {other}"),
        })
    }

    fn tick_at(listener: &Listener, now: f64) -> usize {
        listener.tick(now, &mut free, &mut fake).unwrap()
    }

    fn tick(listener: &Listener) -> usize {
        tick_at(listener, mailbox::now())
    }

    fn names(folder: &Path) -> Vec<String> {
        let mut names: Vec<String> =
            fs::read_dir(folder).unwrap().map(|e| e.unwrap().file_name().into_string().unwrap()).collect();
        names.sort();
        names
    }

    fn sample_reply(id: &str) -> Value {
        json!({"format": records::FORMAT, "format_version": records::VERSION, "id": id, "created": mailbox::utc(mailbox::now()),
            "action": "run_tool", "program": program(), "pid": PID, "ok": true, "content": [], "error": null, "seconds": 0.0})
    }

    fn presence_of(root: &Path) -> Value {
        read_message(&mailbox::presence_path(root, "daz", PID), "Presence").unwrap()
    }

    /// Open `path` with no sharing, as a scanner or another reader may hold it on Windows (elsewhere nothing does).
    #[cfg(windows)]
    fn hold(path: &Path) -> fs::File {
        use std::os::windows::fs::OpenOptionsExt;
        fs::OpenOptions::new().read(true).share_mode(0).open(path).unwrap()
    }

    #[test]
    fn write_renames() {
        // rule M2
        let root = Root::new();
        let path = root.join("replies").join("x.json");
        write_message(&path, "Reply", &sample_reply("x")).unwrap();
        write_message(&path, "Reply", &sample_reply("x")).unwrap();
        assert_eq!(names(path.parent().unwrap()), ["x.json"]);
        assert!(write_message(&path, "Reply", &with(sample_reply("x"), "ok", json!("yes"))).is_err());
        assert_eq!(names(path.parent().unwrap()), ["x.json"]);
    }

    #[cfg(windows)]
    #[test]
    fn write_retries_while_the_file_is_held() {
        // rule M2
        let root = Root::new();
        let path = root.join("replies").join("x.json");
        let message = sample_reply("x");
        write_message(&path, "Reply", &message).unwrap();
        // a reader holds the file for a moment: the rename over it is retried
        let held = hold(&path);
        scope(|s| {
            s.spawn(move || {
                sleep(Duration::from_millis(60));
                drop(held);
            });
            write_message(&path, "Reply", &message).unwrap();
        });
        assert_eq!(names(path.parent().unwrap()), ["x.json"]);
        // negative control: without retries the same sharing violation is an error
        let tmp = root.join("replies").join("x.json.tmp");
        fs::write(&tmp, message.to_string()).unwrap();
        let held = hold(&path);
        assert!(mailbox::retry_with(&[], || fs::rename(&tmp, &path)).is_err());
        drop(held);
    }

    fn with(mut message: Value, field: &str, value: Value) -> Value {
        message[field] = value;
        message
    }

    #[test]
    fn reader_rejects_bom_and_bad_json() {
        // rule M3
        let root = Root::new();
        let path = root.join("x.json");
        fs::write(&path, [b"\xef\xbb\xbf".as_slice(), sample_reply("x").to_string().as_bytes()].concat()).unwrap();
        assert!(read_message(&path, "Reply").is_err());
        fs::write(&path, b"{not json").unwrap();
        assert!(read_message(&path, "Reply").is_err());
        fs::write(&path, sample_reply("x").to_string()).unwrap();
        assert!(read_message(&path, "Reply").is_ok());
    }

    #[test]
    fn layout() {
        // rule M4
        let root = Root::new();
        let listener = listener(&root);
        listener.start(mailbox::now()).unwrap();
        let id = send(&root);
        assert!(root.join("presence").join("daz-4242.json").is_file());
        assert!(root.join("inbox").join("daz-4242").join(format!("{id}.json")).is_file());
        tick(&listener);
        assert!(root.join("replies").join(format!("{id}.json")).is_file());
        assert_eq!(names(&root.join("inbox").join("daz-4242")), Vec::<String>::new());
    }

    #[test]
    fn presence() {
        // rule M6
        let root = Root::new();
        let now = mailbox::now();
        let listener = listener(&root);
        listener.start(now).unwrap();
        let pids = |at: f64, clean: bool| -> Vec<i64> {
            mailbox::listeners_at(&root, "daz", RUN_TOOL, at, clean).iter().map(|p| p["pid"].as_i64().unwrap()).collect()
        };
        assert_eq!(pids(now, true), [PID]);
        assert!(mailbox::listeners_at(&root, "blender", RUN_TOOL, now, true).is_empty());
        assert_eq!(pids(now + mailbox::STALE_S - 1.0, false), [PID]);
        // stale: ignored and removed
        assert!(pids(now + mailbox::STALE_S + 1.0, true).is_empty());
        assert!(!mailbox::presence_path(&root, "daz", PID).exists());
        // the listener rewrites it when due, and when busy changes
        tick_at(&listener, now + mailbox::REFRESH_S);
        assert!(mailbox::presence_path(&root, "daz", PID).exists());
        listener.tick(now + mailbox::REFRESH_S + 0.1, &mut || Ok(Busy::Plain), &mut fake).unwrap();
        assert_eq!(mailbox::listeners_at(&root, "daz", RUN_TOOL, now + 6.0, true)[0]["busy"], true);
        // a file name that does not match its pid is ignored
        write_message(&mailbox::presence_path(&root, "daz", 99), "Presence", &presence_of(&root)).unwrap();
        assert_eq!(pids(now + 6.0, false), [PID]);
        // stopping removes the presence and the empty inbox
        listener.stop();
        assert!(!mailbox::presence_path(&root, "daz", PID).exists());
        assert!(!mailbox::inbox_path(&root, "daz", PID).exists());
    }

    /// A broken claim for the negative controls: writes the marker without create_new, so every receiver gets it.
    fn nonexclusive_claim(path: &Path) -> bool {
        fs::write(mailbox::marker_path(path), b"").is_ok()
    }

    /// Two receivers list the same inbox, then both try to claim every request. Problems found.
    fn race_problems(root: &Path, claim: fn(&Path) -> bool) -> Vec<String> {
        let paths: Vec<PathBuf> = (0..5).map(|_| mailbox::request_path(root, "daz", PID, &send(root))).collect();
        let mut problems = Vec::new();
        for path in &paths {
            let wins = [claim(path), claim(path)].iter().filter(|w| **w).count();
            if wins != 1 {
                problems.push(format!("{} claimed {wins} times", file_name(path)));
            }
        }
        problems
    }

    #[test]
    fn claim_race() {
        // rule M7: two receivers on one inbox, exactly one claim per request
        assert_eq!(race_problems(&Root::new(), mailbox::claim), Vec::<String>::new());
        // negative control: a marker written without create_new lets both receivers take every request
        assert_eq!(race_problems(&Root::new(), nonexclusive_claim).len(), 5);
    }

    /// A receiver claims and a sender withdraws the same requests at the same time, on two threads (M7, M9).
    /// Problems: requests both sides won, or neither.
    fn claim_withdraw_problems(root: &Path, claim: fn(&Path) -> bool, withdraw: fn(&Path, &str, i64, &str) -> bool, n: usize) -> Vec<String> {
        let ids: Vec<String> = (0..n).map(|_| send(root)).collect();
        let barrier = Barrier::new(2);
        let (ran, withdrawn) = scope(|s| {
            let receiver = s.spawn(|| {
                barrier.wait();
                let mut ran = BTreeSet::new();
                for id in &ids {
                    let path = mailbox::request_path(root, "daz", PID, id);
                    if claim(&path) {
                        ran.insert(id.clone());
                        mailbox::release(&path);
                    }
                }
                ran
            });
            let sender = s.spawn(|| {
                barrier.wait();
                ids.iter().filter(|id| withdraw(root, "daz", PID, id)).cloned().collect::<BTreeSet<_>>()
            });
            (receiver.join().unwrap(), sender.join().unwrap())
        });
        let mut problems: Vec<String> = ran.intersection(&withdrawn).map(|id| format!("{id}: ran and withdrawn")).collect();
        problems.extend(ids.iter().filter(|id| !ran.contains(*id) && !withdrawn.contains(*id)).map(|id| format!("{id}: neither")));
        problems
    }

    #[test]
    fn claim_and_withdraw_race() {
        // rules M7 and M9: a claim racing a withdrawal has exactly one winner
        assert_eq!(claim_withdraw_problems(&Root::new(), mailbox::claim, mailbox::withdraw, 200), Vec::<String>::new());
        // negative control: a claim that does not exclude lets requests run that the sender reports as withdrawn
        let problems = claim_withdraw_problems(&Root::new(), nonexclusive_claim, |_, _, _, _| true, 20);
        assert_eq!(problems.len(), 20);
    }

    #[test]
    fn claim_race_threads() {
        // rule M7, concurrently: 40 requests, two listeners ticking at once, every tool runs exactly once
        let root = Root::new();
        let (a, b) = (listener(&root), listener(&root));
        for l in [&a, &b] {
            l.set_max_per_tick(100);
            l.start(mailbox::now()).unwrap();
        }
        let mut ids: Vec<String> = (0..40).map(|_| send(&root)).collect();
        let calls = Mutex::new(Vec::new());
        scope(|s| {
            for l in [&a, &b] {
                let calls = &calls;
                s.spawn(move || {
                    for _ in 0..5 {
                        l.tick(mailbox::now(), &mut free, &mut |call| {
                            calls.lock().unwrap().push(call.id.to_string());
                            Ok(Outcome::Content(json!([text_block("ok")])))
                        })
                        .unwrap();
                    }
                });
            }
        });
        let mut calls = calls.into_inner().unwrap();
        calls.sort();
        ids.sort();
        assert_eq!(calls, ids);
    }

    #[test]
    fn claim_is_exclusive() {
        // rule M7
        let root = Root::new();
        let id = send(&root);
        let path = mailbox::request_path(&root, "daz", PID, &id);
        assert!(mailbox::claim(&path));
        assert!(!mailbox::claim(&path));
        assert!(!mailbox::withdraw(&root, "daz", PID, &id));
        assert_eq!(listener(&root).pending(), Vec::<PathBuf>::new());
        mailbox::release(&path);
        assert_eq!(names(&mailbox::inbox_path(&root, "daz", PID)), Vec::<String>::new());
        // withdrawn first: a receiver that listed it earlier gets nothing
        let again = send(&root);
        assert!(mailbox::withdraw(&root, "daz", PID, &again));
        assert!(!mailbox::claim(&mailbox::request_path(&root, "daz", PID, &again)));
        assert_eq!(names(&mailbox::inbox_path(&root, "daz", PID)), Vec::<String>::new());
    }

    #[test]
    fn send_goes_to_one_inbox() {
        // rule M8
        let root = Root::new();
        let id = send_with(&root, "get_app_info", json!({}), 12.0);
        assert_eq!(names(&mailbox::inbox_path(&root, "daz", PID)), [format!("{id}.json")]);
        let request = read_message(&mailbox::request_path(&root, "daz", PID, &id), "Request").unwrap();
        let time = |field: &str| mailbox::parse_utc(request[field].as_str().unwrap()).unwrap();
        assert!((time("deadline") - time("created") - 12.0).abs() < 0.01);
        assert_eq!(records::validate(&request, "Request", true), Vec::<String>::new());
    }

    /// Send to a listener that never claims; after the claim wait the request must be withdrawn (M9).
    fn unclaimed_problems(root: &Path, withdraw: &mailbox::Withdraw) -> Vec<String> {
        listener(root).start(mailbox::now()).unwrap();
        let id = send(root);
        let start = Instant::now();
        let clock = Clock { elapsed: &|| start.elapsed().as_secs_f64(), now: &mailbox::now, sleep: &|s| sleep(Duration::from_secs_f64(s)) };
        let fate = mailbox::wait_with(root, "daz", PID, &id, 0.6, 0.2, &|| false, 0.02, withdraw, &clock).unwrap();
        let mut problems = Vec::new();
        if !matches!(fate, Fate::Unclaimed) {
            problems.push("not reported as unclaimed".to_string());
        }
        if mailbox::request_path(root, "daz", PID, &id).exists() {
            problems.push("request still in the inbox".to_string());
        }
        problems
    }

    #[test]
    fn unclaimed_request_is_withdrawn() {
        // rule M9
        assert_eq!(unclaimed_problems(&Root::new(), &mailbox::withdraw), Vec::<String>::new());
        // negative control: a sender that does not withdraw leaves the request behind and reports a timeout
        let problems = unclaimed_problems(&Root::new(), &|_, _, _, _| false);
        assert!(problems.contains(&"request still in the inbox".to_string()), "{problems:?}");
    }

    #[test]
    fn cancel_and_gone_withdraw() {
        // rule M9
        let root = Root::new();
        let listener = listener(&root);
        listener.start(mailbox::now()).unwrap();
        let id = send(&root);
        let fate = mailbox::wait(&root, "daz", PID, &id, 5.0, 10.0, &|| true, 0.01).unwrap();
        assert!(matches!(fate, Fate::Cancelled { claimed: false }));
        assert!(!mailbox::request_path(&root, "daz", PID, &id).exists());
        let id = send(&root);
        listener.stop();
        let t0 = Instant::now();
        let fate = mailbox::wait(&root, "daz", PID, &id, 5.0, 10.0, &|| false, 0.01).unwrap();
        assert!(matches!(fate, Fate::Gone { claimed: false }));
        assert!(t0.elapsed().as_secs_f64() < mailbox::GONE_CHECK_S + 1.0);
        assert!(!mailbox::request_path(&root, "daz", PID, &id).exists());
        // a reply that already came wins over a claim that is gone
        let id = send(&root);
        mailbox::claim(&mailbox::request_path(&root, "daz", PID, &id));
        write_message(&mailbox::reply_path(&root, &id), "Reply", &sample_reply(&id)).unwrap();
        let fate = mailbox::wait(&root, "daz", PID, &id, 5.0, 10.0, &|| false, 0.01).unwrap();
        assert!(matches!(fate, Fate::Replied(_)));
    }

    /// Wait 600 s at most for a claimed request, a second a look, on a clock that `later(second)` turns to the next
    /// second. Returns the fate and the second it was known.
    fn claimed_fate(root: &Path, id: &str, t0: f64, later: &dyn Fn(f64) -> f64) -> (Fate, f64) {
        assert!(mailbox::claim(&mailbox::request_path(root, "daz", PID, id)));
        let at = Cell::new(0.0);
        let clock = Clock { elapsed: &|| at.get(), now: &|| t0 + at.get(), sleep: &|_| at.set(later(at.get())) };
        let fate = mailbox::wait_with(root, "daz", PID, id, 600.0, 10.0, &|| false, 1.0, &mailbox::withdraw, &clock);
        (fate.unwrap(), at.get())
    }

    #[test]
    fn a_claimed_request_outlives_a_sleep() {
        // rule M9: after the computer slept for an hour the program's presence is as old as that, though it runs on;
        // it writes it again 3 s later and replies after 7: neither the old presence nor the hour ends the wait
        let slept = |s: f64| if s == 3.0 { 3603.0 } else { s + 1.0 };
        let root = Root::new();
        let t0 = mailbox::now().floor(); // as the presence has it, to the millisecond
        let running = listener(&root);
        running.start(t0).unwrap();
        let id = send(&root);
        let (fate, at) = claimed_fate(&root, &id, t0, &|s| {
            if s == 3605.0 {
                running.refresh(t0 + 3606.0, Busy::Free).unwrap();
            }
            if s == 3609.0 {
                write_message(&mailbox::reply_path(&root, &id), "Reply", &sample_reply(&id)).unwrap();
            }
            slept(s)
        });
        assert!(matches!(fate, Fate::Replied(_)));
        assert_eq!(at, 3610.0);
        // a program that does not come back is gone, once two looks more than a refresh interval apart found none
        let root = Root::new();
        listener(&root).start(t0).unwrap();
        let id = send(&root);
        let (fate, at) = claimed_fate(&root, &id, t0, &slept);
        assert!(matches!(fate, Fate::Gone { claimed: true }));
        assert_eq!(at, 3609.0); // first missed at 3603
        // without a sleep: written at 0, stale after 20 s, so first missed at 21
        let root = Root::new();
        listener(&root).start(t0).unwrap();
        let id = send(&root);
        let (fate, at) = claimed_fate(&root, &id, t0, &|s| s + 1.0);
        assert!(matches!(fate, Fate::Gone { claimed: true }));
        assert_eq!(at, 27.0);
    }

    #[test]
    fn a_request_released_without_a_reply() {
        // rules M9 and M11: a receiver removes the request after its reply, so a request that is gone without one gets
        // none: the sender does not wait for the deadline
        let root = Root::new();
        let t0 = mailbox::now();
        let listener = listener(&root);
        listener.start(t0).unwrap();
        let id = send(&root);
        let (fate, at) = claimed_fate(&root, &id, t0, &|s| {
            if s == 4.0 {
                mailbox::release(&mailbox::request_path(&root, "daz", PID, &id));
            }
            s + 1.0
        });
        assert!(matches!(fate, Fate::Unanswered));
        assert_eq!(at, 5.0);
        // a disk that takes no reply: the host's log says so, for both ways to answer
        fs::write(root.join("replies"), "a file where the folder belongs").unwrap();
        let id = send(&root);
        let failed = listener.tick(t0, &mut free, &mut fake);
        let Err(Stop::Mailbox(MailboxError(error))) = failed else { panic!("the tick went well") };
        assert!(error.starts_with(&format!("no reply to request {id}: cannot write ")), "{error}");
        assert_eq!(names(&mailbox::inbox_path(&root, "daz", PID)), Vec::<String>::new());
        let id = send(&root);
        let taken = listener.next().unwrap();
        let done = Outcome::Content(json!([text_block("done")]));
        let MailboxError(error) = listener.finish(&taken, Some(&done), &[]).unwrap_err();
        assert!(error.starts_with(&format!("no reply to request {id}: cannot write ")), "{error}");
    }

    #[test]
    fn a_result_that_cannot_be_written_is_not_called_invalid() {
        // rule M11: what the sender hears instead of the result, when the short answer still fits on the disk
        let error = MailboxError("cannot write replies/x.json.tmp: no space left".into());
        let mut good = sample_reply("x");
        good["content"] = json!([text_block("done")]);
        assert_eq!(unwritten(&good, &error), "the tool ran, but its result could not be written: cannot write replies/x.json.tmp: no space left");
        let bad = with(good, "content", json!([{"type": "image", "file": "../outside.png", "mime_type": "image/png"}]));
        let error = MailboxError("refusing to write an invalid Reply: why".into());
        assert_eq!(unwritten(&bad, &error), "the tool returned an invalid result: refusing to write an invalid Reply: why");
    }

    #[test]
    fn a_stopped_listener_writes_no_presence() {
        // rule M6: a tool that stops its own listener (Python that disables the extension): neither the heartbeat nor
        // the refresh after the tool brings the presence back; the reply still goes out
        let root = Root::new();
        let listener = listener_with(&root, &["slow"]);
        listener.set_heartbeat_s(Some(0.1));
        let now = mailbox::now();
        listener.start(now).unwrap();
        let id = send_with(&root, "slow", json!({}), 30.0);
        let presence = mailbox::presence_path(&root, "daz", PID);
        let mut back = 0;
        let handled = listener.tick(now, &mut free, &mut |_| {
            listener.stop();
            for _ in 0..12 {
                sleep(Duration::from_millis(50));
                back += usize::from(presence.exists());
            }
            Ok(Outcome::Content(json!([text_block("done")])))
        });
        assert_eq!((handled.unwrap(), back), (1, 0));
        assert!(!presence.exists());
        assert_eq!(take(&root, &id)["content"], json!([text_block("done")]));
        listener.refresh(now + 60.0, Busy::Plain).unwrap();
        assert!(!presence.exists());
        // started again it listens as before
        listener.start(now).unwrap();
        listener.refresh(now + 60.0, Busy::Plain).unwrap();
        assert_eq!(presence_of(&root)["busy"], true);
    }

    #[test]
    fn deadline() {
        // rule M10: the receiver drops an expired request without running it; the sender times out on a silent claim
        let root = Root::new();
        let listener = listener(&root);
        listener.start(mailbox::now()).unwrap();
        let id = send_with(&root, "get_app_info", json!({}), -1.0);
        let mut ran = 0;
        listener.tick(mailbox::now(), &mut free, &mut |_| {
            ran += 1;
            Ok(Outcome::Content(json!([])))
        })
        .unwrap();
        assert_eq!(ran, 0);
        assert!(mailbox::take_reply(&root, &id).unwrap().is_none());
        assert_eq!(names(&mailbox::inbox_path(&root, "daz", PID)), Vec::<String>::new());
        let id = send(&root);
        mailbox::claim(&mailbox::request_path(&root, "daz", PID, &id));
        let fate = mailbox::wait(&root, "daz", PID, &id, 0.3, 10.0, &|| false, 0.02).unwrap();
        assert!(matches!(fate, Fate::Timeout));
    }

    #[test]
    fn replies() {
        // rule M11
        let root = Root::new();
        let listener = listener(&root);
        listener.start(mailbox::now()).unwrap();
        let id = send(&root);
        listener.take_trace();
        tick(&listener);
        let trace: Vec<String> = listener.take_trace().into_iter().filter(|e| !e.starts_with("write Presence")).collect();
        assert_eq!(trace, ["write Reply".to_string(), format!("remove {id}.json"), format!("remove {id}.claim")]);
        let reply = take(&root, &id);
        assert_eq!(reply["ok"], true);
        assert!(reply["error"].is_null());
        let info: Value = serde_json::from_str(reply["content"][0]["text"].as_str().unwrap()).unwrap();
        assert_eq!(info["app"], "DAZ Studio");
        // an unreadable request, and one whose id does not match its file name, get an internal error
        let inbox = mailbox::inbox_path(&root, "daz", PID);
        fs::write(inbox.join("broken.json"), b"{").unwrap();
        let other = send(&root);
        fs::rename(inbox.join(format!("{other}.json")), inbox.join("renamed.json")).unwrap();
        listener.set_max_per_tick(10);
        tick(&listener);
        for id in ["broken", "renamed"] {
            let reply = take(&root, id);
            assert_eq!(reply["ok"], false);
            assert_eq!(reply["error"]["code"], "internal");
        }
    }

    #[test]
    fn image_results() {
        // rule M12
        let root = Root::new();
        let listener = listener(&root);
        listener.start(mailbox::now()).unwrap();
        let id = send_with(&root, "snapshot", json!({}), 30.0);
        tick(&listener);
        let reply = take(&root, &id);
        let kinds: Vec<&str> = reply["content"].as_array().unwrap().iter().map(|c| c["type"].as_str().unwrap()).collect();
        assert_eq!(kinds, ["text", "image"]);
        let file = reply["content"][1]["file"].as_str().unwrap();
        assert_eq!(mailbox::read_result(&root, &id, file).unwrap(), PNG);
        let outside = root.join("x.png").to_string_lossy().into_owned();
        for bad in ["../outside.png", "..", ".hidden", "sub/a.png", "sub\\a.png", &outside] {
            assert!(mailbox::result_path(&root, &id, bad).is_err(), "{bad}");
        }
        assert!(mailbox::read_result_at_most(&root, &id, "shot.png", 10).is_err());
        assert!(mailbox::read_result(&root, &id, "missing.png").is_err());
        mailbox::remove_results(&root, &id);
        assert!(!mailbox::results_dir(&root, &id).exists());
    }

    #[test]
    fn result_symlink_outside_is_refused() {
        // rule M12: a link inside the results folder that points elsewhere does not resolve into it
        let root = Root::new();
        let folder = mailbox::results_dir(&root, "r1");
        fs::create_dir_all(&folder).unwrap();
        let outside = root.join("secret.txt");
        fs::write(&outside, "secret").unwrap();
        #[cfg(windows)]
        use std::os::windows::fs::symlink_file as symlink;
        #[cfg(unix)]
        use std::os::unix::fs::symlink;
        if symlink(&outside, folder.join("link.png")).is_err() {
            eprintln!("skipped: no permission to create symbolic links here");
            return;
        }
        assert!(mailbox::result_path(&root, "r1", "link.png").is_err());
    }

    #[test]
    fn busy_program_claims_nothing() {
        // rule M13
        let root = Root::new();
        let listener = listener(&root);
        listener.start(mailbox::now()).unwrap();
        let id = send(&root);
        assert_eq!(listener.tick(mailbox::now(), &mut || Ok(Busy::Plain), &mut fake).unwrap(), 0);
        assert_eq!(mailbox::listeners(&root, "daz", true)[0]["busy"], true);
        assert!(mailbox::request_path(&root, "daz", PID, &id).exists());
    }

    #[test]
    fn presence_says_why_busy() {
        // rules M6 and M13: busy may say why; the presence carries the reason, cut to its limits, and is rewritten
        // when the reason changes while busy stays; busy without a reason; not busy, none
        let root = Root::new();
        let now = mailbox::now();
        let listener = listener(&root);
        listener.start(now).unwrap();
        let read = |pid: i64| -> Value {
            let found = mailbox::listeners_at(&root, "daz", RUN_TOOL, now + 1.0, true);
            found.into_iter().find(|p| p["pid"] == pid).unwrap()
        };
        assert!(read(PID)["busy_reason"].is_null());
        let id = send(&root);
        let dialog = json!({"kind": "dialog", "title": "Missing Files", "text": "x".repeat(900), "buttons": ["Yes", "No"],
            "class": "DzMessageBox"});
        let reason = |busy: Busy| listener.tick(now + 0.1, &mut || Ok(busy.clone()), &mut fake).unwrap();
        assert_eq!(reason(Busy::Reason(dialog.clone())), 0);
        let expected = json!({"kind": "dialog", "title": "Missing Files", "text": format!("{}…", "x".repeat(499)),
            "buttons": ["Yes", "No"]});
        assert_eq!(read(PID)["busy_reason"], expected);
        // still busy, another dialog: written at once (M6)
        reason(Busy::Reason(with(dialog, "title", json!("Replace File?"))));
        assert_eq!(read(PID)["busy_reason"]["title"], "Replace File?");
        reason(Busy::Plain);
        assert_eq!((read(PID)["busy"].clone(), read(PID)["busy_reason"].clone()), (json!(true), Value::Null));
        assert!(mailbox::request_path(&root, "daz", PID, &id).exists(), "not claimed");
        tick_at(&listener, now + 0.4);
        assert_eq!((read(PID)["busy"].clone(), read(PID)["busy_reason"].clone()), (json!(false), Value::Null));
        // a program from before busy_reason writes none; its presence is read all the same
        let mut old = listener.presence(now);
        old.as_object_mut().unwrap().remove("busy_reason");
        let old = with(with(old, "pid", json!(77)), "busy", json!(true));
        write_message(&mailbox::presence_path(&root, "daz", 77), "Presence", &old).unwrap();
        assert_eq!(read(77)["busy"], true);
        assert!(read(77).get("busy_reason").is_none());
    }

    /// Run the tool `slow`, which reads the presence 12 times over 0.6 s while it holds the tick, with heartbeats
    /// every `heartbeat_s`. Returns the presence written by `start`, those the tool read and the one after the reply.
    fn presences_while_slow(root: &Path, heartbeat_s: Option<f64>) -> (Value, Vec<Value>, Value) {
        let listener = listener_with(root, &["slow"]);
        listener.set_heartbeat_s(heartbeat_s);
        listener.start(mailbox::now()).unwrap();
        let first = presence_of(root);
        let id = send_with(root, "slow", json!({}), 30.0);
        let mut seen = Vec::new();
        let handled = listener
            .tick(mailbox::now(), &mut free, &mut |_| {
                for _ in 0..12 {
                    sleep(Duration::from_millis(50));
                    seen.push(presence_of(root));
                }
                Ok(Outcome::Content(json!([text_block("done")])))
            })
            .unwrap();
        assert_eq!(handled, 1);
        assert_eq!(take(root, &id)["content"], json!([text_block("done")]));
        (first, seen, presence_of(root))
    }

    #[test]
    fn heartbeat_names_the_tool() {
        // rules B2 and M13: while a tool holds the tick, the heartbeat's busy presence names that tool
        let root = Root::new();
        let (_, seen, after) = presences_while_slow(&root, Some(0.1));
        let reasons: Vec<&Value> = seen.iter().filter(|p| p["busy"] == true).map(|p| &p["busy_reason"]).collect();
        assert!(!reasons.is_empty());
        assert!(reasons.iter().all(|r| **r == json!({"kind": "tool", "tool": "slow"})), "{reasons:?}");
        assert!(after["busy_reason"].is_null());
    }

    #[test]
    fn long_tool_keeps_the_presence_fresh() {
        // rule B2: while a tool holds the tick, a thread rewrites the presence, marked busy; the reply follows a
        // presence that says idle again
        let beats = |heartbeat_s| {
            let root = Root::new();
            let (first, seen, after) = presences_while_slow(&root, heartbeat_s);
            let beats: BTreeSet<String> = seen
                .iter()
                .filter(|p| p["busy"] == true && p["updated"] != first["updated"])
                .map(|p| p["updated"].as_str().unwrap().to_string())
                .collect();
            (beats, after["busy"].clone())
        };
        let (fresh, busy_after) = beats(Some(0.1));
        assert!(!fresh.is_empty());
        assert_eq!(busy_after, false);
        // negative control: without the heartbeat the presence stays as it was while the tool runs
        let (fresh, busy_after) = beats(None);
        assert_eq!(fresh, BTreeSet::new());
        assert_eq!(busy_after, false);
    }

    #[test]
    fn presence_log_says_who_wrote_and_what_failed() {
        // mcp plan item 50's diagnostic: one line per presence written (host or heartbeat), per tool start and end, and a
        // heartbeat whose write failed says why; without a log nothing is written
        let root = Root::new();
        let log = root.join("presence-log.jsonl");
        let listener = listener_with(&root, &["slow"]);
        listener.set_heartbeat_s(Some(0.1));
        listener.set_presence_log(Some(&log)).unwrap();
        listener.start(mailbox::now()).unwrap();
        let presence = mailbox::presence_path(&root, "daz", PID);
        let id = send_with(&root, "slow", json!({}), 30.0);
        let handled = listener
            .tick(mailbox::now(), &mut free, &mut |_| {
                sleep(Duration::from_millis(1300)); // a beat writes
                {
                    let _beats_wait = listener.inner.lock();
                    fs::remove_file(&presence).unwrap();
                    fs::create_dir(&presence).unwrap(); // the next beats cannot rename over a folder
                }
                sleep(Duration::from_millis(1300));
                let _beats_wait = listener.inner.lock();
                fs::remove_dir(&presence).unwrap();
                Ok(Outcome::Content(json!([text_block("done")])))
            })
            .unwrap();
        assert_eq!(handled, 1);
        take(&root, &id);
        let lines: Vec<Value> =
            fs::read_to_string(&log).unwrap().lines().map(|l| serde_json::from_str(l).unwrap()).collect();
        let events: Vec<(&str, &str)> = lines
            .iter()
            .map(|l| (l["event"].as_str().unwrap(), l["by"].as_str().unwrap_or("")))
            .collect();
        assert_eq!(events.first(), Some(&("presence", "host")), "{events:?}"); // start
        assert!(events.contains(&("tool start", "")) && events.contains(&("tool end", "")), "{events:?}");
        let beats: Vec<&Value> = lines.iter().filter(|l| l["by"] == "beat").collect();
        assert!(beats.iter().any(|b| b["error"].is_null()), "{beats:?}");
        assert!(beats.iter().any(|b| b["error"].as_str().is_some_and(|e| !e.is_empty())), "{beats:?}");
        assert!(lines.iter().all(|l| l["t"].as_f64().is_some_and(|t| t > 1.7e9)), "{lines:?}");
        assert_eq!(lines.last().map(|l| (&l["event"], &l["by"])), Some((&json!("presence"), &json!("host")))); // reply
        // negative control: a listener without a log writes none
        let quiet = Root::new();
        let listener = listener_with(&quiet, &["slow"]);
        listener.start(mailbox::now()).unwrap();
        assert!(!quiet.join("presence-log.jsonl").exists());
    }

    #[test]
    fn tool_that_leaves_the_program_busy() {
        // rule M13: a tool that started something long (a render) shows as busy before its reply is written
        let root = Root::new();
        let listener = listener_with(&root, &["render"]);
        listener.start(mailbox::now()).unwrap();
        let id = send_with(&root, "render", json!({}), 30.0);
        let busy = std::cell::Cell::new(false);
        listener.take_trace();
        let handled = listener
            .tick(
                mailbox::now(),
                &mut || Ok(if busy.get() { Busy::Plain } else { Busy::Free }),
                &mut |_| {
                    busy.set(true);
                    Ok(Outcome::Content(json!([text_block("render started")])))
                },
            )
            .unwrap();
        assert_eq!(handled, 1);
        let writes: Vec<String> = listener.take_trace().into_iter().filter(|e| e.starts_with("write")).collect();
        assert_eq!(writes, ["write Presence busy=true", "write Reply"]);
        assert_eq!(mailbox::listeners(&root, "daz", true)[0]["busy"], true);
        take(&root, &id);
    }

    /// Set the modification time of a file or folder `seconds` back.
    fn age(path: &Path, seconds: f64) {
        #[cfg(windows)]
        let file = {
            use std::os::windows::fs::OpenOptionsExt;
            const FILE_WRITE_ATTRIBUTES: u32 = 0x100;
            const FILE_FLAG_BACKUP_SEMANTICS: u32 = 0x0200_0000; // also opens a folder
            fs::OpenOptions::new()
                .access_mode(FILE_WRITE_ATTRIBUTES)
                .custom_flags(FILE_FLAG_BACKUP_SEMANTICS)
                .open(path)
                .unwrap()
        };
        #[cfg(not(windows))]
        let file = fs::File::open(path).unwrap();
        file.set_modified(SystemTime::now() - Duration::from_secs_f64(seconds)).unwrap();
    }

    #[test]
    fn sweep() {
        // rule M14
        let root = Root::new();
        let old = mailbox::SWEEP_AGE_S + 10.0;
        write_message(&mailbox::reply_path(&root, "old"), "Reply", &sample_reply("old")).unwrap();
        write_message(&mailbox::reply_path(&root, "new"), "Reply", &sample_reply("new")).unwrap();
        fs::create_dir_all(mailbox::results_dir(&root, "old")).unwrap();
        let inbox = mailbox::inbox_path(&root, "daz", 1);
        fs::create_dir_all(&inbox).unwrap();
        let leftovers: Vec<PathBuf> = ["x.json.tmp", "y.json", "y.claim"].iter().map(|n| inbox.join(n)).collect();
        for path in &leftovers {
            fs::write(path, b"").unwrap();
        }
        fs::write(inbox.join("z.json"), b"").unwrap();
        for path in [mailbox::reply_path(&root, "old"), mailbox::results_dir(&root, "old")].iter().chain(&leftovers) {
            age(path, old);
        }
        // the inbox all instances share: a package may wait a day for one of them
        // and what waits for its user
        let shared = [mailbox::package_inbox(&root, "daz"), mailbox::unsent_box(&root, "daz")];
        for folder in &shared {
            fs::create_dir_all(folder).unwrap();
            for (name, age_s) in [("waits.json", 24.0 * 3600.0), ("gone.json", 37.0 * 3600.0), ("gone.claim", 37.0 * 3600.0)] {
                fs::write(folder.join(name), b"").unwrap();
                age(&folder.join(name), age_s);
            }
        }
        // a listener sweeps when it starts (a user of the package transfer alone has no server that would)
        listener(&root).start(mailbox::now()).unwrap();
        assert_eq!(names(&inbox), ["z.json"]);
        assert_eq!(names(&root.join("replies")), ["new.json"]);
        assert_eq!(names(&root.join("results")), Vec::<String>::new());
        assert!(shared.iter().all(|folder| names(folder) == ["waits.json"]));
        assert_eq!(mailbox::sweep(&root), 0);
        const { assert!(mailbox::SHARED_SWEEP_AGE_S > mailbox::MAX_AGE_S) };
        // every deadline is shorter than the sweep age, so a request still running (a long render) is never swept
        for (app, source) in [("daz", include_str!("../../../spec/tools-daz.json")), ("blender", include_str!("../../../spec/tools-blender.json"))] {
            let tools: Value = serde_json::from_str(source).unwrap();
            for tool in tools["tools"].as_array().unwrap() {
                let timeout = tool["_timeout_s"].as_f64().unwrap_or_else(|| panic!("{app}.{}: no _timeout_s", tool["name"]));
                assert!(timeout < mailbox::SWEEP_AGE_S, "{app}.{}", tool["name"]);
            }
        }
    }

    #[test]
    fn tool_outcomes() {
        // rule M15
        let root = Root::new();
        let listener = listener(&root);
        listener.set_max_per_tick(10);
        listener.start(mailbox::now()).unwrap();
        let sent: BTreeMap<&str, String> =
            ["nope", "fail", "bad_result"].into_iter().map(|t| (t, send_with(&root, t, json!({}), 30.0))).collect();
        tick(&listener);
        let codes: BTreeMap<&str, Value> = sent.iter().map(|(t, id)| (*t, take(&root, id)["error"].clone())).collect();
        assert_eq!(codes["nope"], json!({"code": "unknown_tool", "message": "unknown tool \"nope\""}));
        assert_eq!(codes["fail"], json!({"code": "failed", "message": "the fake tool failed"}));
        assert_eq!(codes["bad_result"]["code"], "internal");
    }

    #[test]
    fn requests_carry_no_code() {
        // rule M16: only the receiver's own tools run; fields a request carries are never executed
        let root = Root::new();
        let listener = listener(&root);
        listener.start(mailbox::now()).unwrap();
        let id = send_with(&root, "exec", json!({"code": "import os"}), 30.0);
        let mut ran = 0;
        listener.tick(mailbox::now(), &mut free, &mut |_| {
            ran += 1;
            Ok(Outcome::Content(json!([])))
        })
        .unwrap();
        assert_eq!(take(&root, &id)["error"]["code"], "unknown_tool");
        assert_eq!(ran, 0);
    }

    #[test]
    fn a_stopped_tick_releases_the_request() {
        // rule M7: a host that stops the tick (KeyboardInterrupt) leaves no claimed request behind and writes no reply
        let root = Root::new();
        let listener = listener(&root);
        listener.start(mailbox::now()).unwrap();
        let id = send(&root);
        let stopped = listener.tick(mailbox::now(), &mut free, &mut |_| Err(Aborted));
        assert!(matches!(stopped, Err(Stop::Aborted)));
        assert_eq!(names(&mailbox::inbox_path(&root, "daz", PID)), Vec::<String>::new());
        assert!(mailbox::take_reply(&root, &id).unwrap().is_none());
    }

    /// A listener that takes packages, and tool calls when `tools`.
    fn package_listener(root: &Path, tools: bool) -> Listener {
        let tools = tools.then(|| vec!["get_app_info".to_string()]);
        Listener::serving(root, "daz", program(), Serves { tools, packages: true }, PID).unwrap()
    }

    fn send_package(root: &Path) -> Value {
        let blender = json!({"app": "Blender", "app_version": "5.3.0", "plugin_version": "0.5.0"});
        mailbox::send_package(root, "daz", &root.join("pkg"), &json!({"pose": false}), &blender).unwrap()
    }

    #[test]
    fn one_tick_serves_both_kinds() {
        // rules M4, M6, M7 and M18: one presence lists both actions; tool calls come first, one request a tick
        let root = Root::new();
        let listener = package_listener(&root, true);
        listener.start(mailbox::now()).unwrap();
        assert_eq!(names(&root.join("presence")), [format!("daz-{PID}.json")]);
        assert_eq!(presence_of(&root)["actions"], json!(["run_tool", "import_package"]));
        let package = send_package(&root);
        let call = send(&root);
        let mut imported = Vec::new();
        let mut tick = || {
            let mut import = |request: &Value| {
                imported.push(request.clone());
                Ok((Outcome::line(true, "loaded it"), vec!["w".to_string()]))
            };
            listener.tick_all(mailbox::now(), &mut free, &mut fake, &mut import).unwrap()
        };
        assert_eq!(tick(), 1);
        assert_eq!(take(&root, &call)["action"], "run_tool");
        assert_eq!((tick(), tick()), (1, 0));
        assert_eq!(imported, [package.clone()]);
        let reply = take(&root, package["id"].as_str().unwrap());
        assert_eq!((&reply["action"], &reply["ok"], &reply["warnings"]), (&json!("import_package"), &json!(true), &json!(["w"])));
        assert_eq!(mailbox::reply_text(&reply), "loaded it");
        assert_eq!(names(&mailbox::package_inbox(&root, "daz")), Vec::<String>::new());
    }

    #[test]
    fn a_busy_program_takes_no_package() {
        // rule M13: a busy program claims no package either; one that runs no tools does not say it is busy
        for tools in [true, false] {
            let root = Root::new();
            let listener = package_listener(&root, tools);
            listener.start(mailbox::now()).unwrap();
            let package = send_package(&root);
            let render = || Ok(Busy::Reason(json!({"kind": "render"})));
            let mut never = |_: &Value| -> Result<Imported, Aborted> { panic!("claimed") };
            let now = mailbox::now() + mailbox::REFRESH_S + 1.0; // due: the presence is written
            assert_eq!(listener.tick_all(now, &mut { render }, &mut fake, &mut never).unwrap(), 0);
            let presence = presence_of(&root);
            let reason = if tools { json!({"kind": "render"}) } else { Value::Null };
            assert_eq!((&presence["busy"], &presence["busy_reason"]), (&json!(tools), &reason));
            let id = package["id"].as_str().unwrap();
            assert_eq!(names(&mailbox::package_inbox(&root, "daz")), [format!("{id}.json")]);
            // free again: taken
            let mut import = |_: &Value| Ok((Outcome::line(false, "not a package"), Vec::new()));
            assert_eq!(listener.tick_all(now, &mut free, &mut fake, &mut import).unwrap(), 1);
            assert_eq!(take(&root, id)["error"], json!({"code": "failed", "message": "not a package"}));
        }
    }

    #[test]
    fn a_long_import_keeps_the_presence_fresh() {
        // rules B2 and M13: while the host brings in a package, the heartbeat says it is loading; without tools the
        // presence is only kept fresh
        for tools in [true, false] {
            let root = Root::new();
            let listener = package_listener(&root, tools);
            listener.set_heartbeat_s(Some(0.1));
            listener.start(mailbox::now()).unwrap();
            send_package(&root);
            let first = presence_of(&root);
            let mut seen = Vec::new();
            let mut import = |_: &Value| {
                for _ in 0..12 {
                    sleep(Duration::from_millis(50));
                    seen.push(presence_of(&root));
                }
                Ok((Outcome::line(true, "loaded it"), Vec::new()))
            };
            assert_eq!(listener.tick_all(mailbox::now(), &mut free, &mut fake, &mut import).unwrap(), 1);
            seen.retain(|p| p["updated"] != first["updated"]);
            assert!(!seen.is_empty());
            let expected = if tools { (json!(true), json!({"kind": "loading"})) } else { (json!(false), Value::Null) };
            for p in &seen {
                assert_eq!((p["busy"].clone(), p["busy_reason"].clone()), expected);
            }
            assert_eq!(presence_of(&root)["busy"], false);
        }
    }

    #[test]
    fn calls_name_their_folders() {
        // rule M17: a tool finds its stop marker, and its results folder (M12), through its call
        let root = Root::new();
        let listener = listener_with(&root, &["render"]);
        listener.start(mailbox::now()).unwrap();
        let id = send_with(&root, "render", json!({"x": 1}), 30.0);
        let mut seen = None;
        listener.tick(mailbox::now(), &mut free, &mut |call| {
            seen = Some((call.stop_file(), call.results_dir().unwrap(), call.arguments.clone()));
            Ok(Outcome::Content(json!([])))
        })
        .unwrap();
        let (stop, results, arguments) = seen.unwrap();
        assert_eq!(stop, mailbox::stop_path(&root, "daz", PID, &id));
        assert_eq!(results, mailbox::results_dir(&root, &id));
        assert!(results.is_dir());
        assert_eq!(arguments, json!({"x": 1}));
    }

    #[test]
    fn listener_writes_valid_presence() {
        let root = Root::new();
        let listener = listener_with(&root, &["snapshot", "get_app_info", "snapshot"]);
        listener.start(mailbox::now()).unwrap();
        let message = presence_of(&root);
        assert_eq!(records::validate(&message, "Presence", true), Vec::<String>::new());
        assert_eq!(message["tools"], json!(["get_app_info", "snapshot"]));
        assert_eq!(message["actions"], json!(["run_tool"]));
        assert!(Listener::new(&root, "maya", program(), &[], PID).is_err());
    }

    #[test]
    fn clipping_a_busy_reason() {
        // rule M13: texts cut to their limits with an ellipsis, at most 10 buttons, only the known details
        let mut buttons = vec![json!("b".repeat(80))];
        buttons.extend((0..14).map(|i| json!(format!("B{i}"))));
        buttons.push(json!(3));
        let reason = mailbox::busy_reason(Some(&json!({"kind": "dialog", "title": "t".repeat(300),
            "text": "x".repeat(2000), "buttons": buttons, "class": "DzMessageBox", "operator": null})))
        .unwrap();
        assert_eq!(reason["title"], format!("{}…", "t".repeat(199)));
        assert_eq!(reason["text"], format!("{}…", "x".repeat(499)));
        assert_eq!(reason["buttons"].as_array().unwrap().len(), 10);
        assert_eq!(reason["buttons"][0], format!("{}…", "b".repeat(59)));
        assert_eq!(reason["buttons"][1], "B0");
        let keys: Vec<&String> = reason.as_object().unwrap().keys().collect();
        assert_eq!(keys, ["kind", "title", "text", "buttons"]);
        let presence = json!({"format": records::FORMAT, "format_version": records::VERSION, "program": program(),
            "pid": PID, "started": "2026-12-05T10:00:00.000Z", "updated": "2026-12-05T10:00:05.123Z", "actions": ["run_tool"], "busy": true,
            "busy_reason": reason, "tools": []});
        assert_eq!(records::validate(&presence, "Presence", true), Vec::<String>::new());
        assert_eq!(mailbox::busy_reason(Some(&json!({"kind": "cursor"}))), Some(json!({"kind": "cursor"})));
        let long = mailbox::busy_reason(Some(&json!({"kind": "dialog", "title": "x".repeat(200)}))).unwrap();
        assert_eq!(long["title"], "x".repeat(200));
        for nothing in [Value::Null, json!(true), json!("rendering"), json!({}), json!({"kind": ""}), json!({"kind": 1}), json!({"title": "no kind"})] {
            assert_eq!(mailbox::busy_reason(Some(&nothing)), None, "{nothing}");
        }
    }
}
