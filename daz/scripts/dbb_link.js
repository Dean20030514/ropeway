// DAZ Studio version 6 filetype DAZ Script
// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// One-click send, Daz Studio's end of the mailbox (spec/MAILBOX.md at the repository root; every other program uses
// the crate crates/mailbox, which DAZ Script cannot call: this file follows the same rules in its own code).
// CommonJS module: const link = require("./dbb_link.js");
// - Send to Blender: link.listeners(root, "blender"), link.sendRequest(root, "blender", manifest), link.wait(...)
// - Send to Blender when nobody took it: link.keepUnsent(root, "blender", manifest), Blender's sidebar offers it (M20)
// - Load from Blender: link.offers(root) for the question, then link.loadOffered(root, one of them); without a question
//   link.loadNewestPending(root); a request the plugin claimed: link.handleClaimed(root, claimed, true). What Blender sent
//   while no Daz Studio listened, or for a figure that was not in the scene, waits in unsent/daz, which no listener reads
//   (M20)
// A claim (and a withdrawal) creates the marker <id>.claim next to the request with exclusive creation, which exactly
// one program wins; a rename or a delete is not exclusive on Windows.
// A DAZ Script cannot listen (a DzTimer stops when its script returns, measured in Daz Studio 6.26): Daz Studio's
// presence and the automatic loading come from the Ropeway plugin (daz/plugin), which runs Load from Blender with a
// claimed request. Without it, Load from Blender loads the newest pending request when the user runs it.
"use strict";

// not dbb_export.js: polling for requests (Load from Blender, the plugin) need not load the whole exporter (plan item 34)
const util = require("./dbb_util.js");

const FORMAT = "ropeway-mailbox";
const VERSION = "0.1";
const ACTION = "import_package";
const INBOX = { blender: "inbox/blender", daz: "inbox/daz" };
const APP_NAMES = { blender: "Blender", daz: "DAZ Studio" };
const STALE_MS = 20000;
const CLAIM_WAIT_MS = 10000;
const MAX_AGE_MS = 24 * 3600 * 1000;
const CLAIM = ".claim"; // <inbox>/<id>.claim: whoever created it owns request <id>
// QIODevice::NewOnly: open fails when the file exists, and the operating system lets exactly one creator succeed
// <root>/unsent/blender.json: the last package no Blender took; <root>/unsent/daz/<id>.json: those no Daz Studio took (M20)
const UNSENT = "unsent";
const NEW_ONLY = typeof DzFile.NewOnly === "number" ? DzFile.NewOnly : 0x0040;
const ID_PATTERN = /^(?!\.{1,2}$)[A-Za-z0-9_.-]{1,100}$/;
const RETRY_MS = 800; // Windows: another program (a virus scanner, the other end) may hold a file for a moment (M2)

function sender() {
    return { app: "DAZ Studio", app_version: String(App.longVersionString), plugin_version: util.PLUGIN_VERSION };
}

function slashes(path) {
    return String(path).replace(/\\/g, "/").replace(/\/+$/, "");
}

function nameOf(path) {
    return slashes(path).replace(/^.*\//, "");
}

// ---------------------------------------------------------------- where the mailbox is

// The environment variable `name`, "" when it is not set.
function env(name) {
    try {
        const p = new DzProcess();
        const all = typeof p.systemEnvironment === "function" ? p.systemEnvironment() : p.systemEnvironment;
        const list = all ? Array.prototype.slice.call(all) : [];
        for (let i = 0; i < list.length; i++) {
            const s = String(list[i]);
            if (s.toUpperCase().indexOf(name + "=") === 0) {
                return s.slice(name.length + 1);
            }
        }
    } catch (e) {
        // no environment access: the default folder
    }
    return "";
}

// The mailbox when no variable names one: in the user's home folder (App.getHomePath() is Daz Studio's own folder).
function homeRoot() {
    return slashes(env("USERPROFILE") || new DzDir(App.getHomePath()).homePath()) + "/.ropeway/mailbox";
}

function defaultRoot() {
    return slashes(env("ROPEWAY_MAILBOX") || homeRoot()); // M1
}

// The mailbox folder: `custom` (tests), else the default.
function root(custom) {
    return custom ? slashes(custom) : defaultRoot();
}

// ---------------------------------------------------------------- messages

function newId() {
    const d = new Date().toISOString(); // 2026-12-05T13:23:46.242Z
    const compact = d.slice(0, 4) + d.slice(5, 7) + d.slice(8, 10) + "T" + d.slice(11, 13) + d.slice(14, 16) + d.slice(17, 19);
    const hex = ("00000000" + Math.floor(Math.random() * 0x100000000).toString(16)).slice(-8);
    return compact + "-daz-" + hex;
}

function ensureDir(path) {
    const d = new DzDir(path);
    if (!d.exists() && !d.mkpath(path)) {
        throw new Error("cannot create folder " + path);
    }
}

// Call `done` until it returns true, for RETRY_MS at most; whether it did.
function retry(done) {
    const t0 = Date.now();
    while (!done()) {
        if (Date.now() - t0 > RETRY_MS) {
            return false;
        }
        sleep(20);
    }
    return true;
}

// Remove the file `path`: true when this call removed it, false when it was gone already or stays held.
function removeFile(path) {
    let removed = false;
    retry(function () {
        removed = new DzFile(path).remove();
        return removed || !new DzFile(path).exists();
    });
    return removed;
}

// written as <name>.tmp, then renamed: readers only take *.json
function writeMessage(path, message) {
    const folder = util.folderOf(path);
    const name = nameOf(path);
    ensureDir(folder);
    util.writeText(path + ".tmp", util.asciiJson(message, true));
    const dir = new DzDir(folder);
    if (!dir.rename(name + ".tmp", name)) {
        removeFile(path); // a stale file of the same name
        if (!retry(function () { return dir.rename(name + ".tmp", name); })) {
            throw new Error("cannot write " + path);
        }
    }
}

function readMessage(path) {
    let text = null;
    retry(function () {
        text = util.readText(path);
        return text !== null || !new DzFile(path).exists();
    });
    if (text === null) {
        return null;
    }
    const m = JSON.parse(text);
    if (!m || m.format !== FORMAT) {
        throw new Error(path + " is not a mailbox message");
    }
    if (m.format_version !== VERSION) {
        throw new Error(path + " has mailbox version " + m.format_version + "; this script reads " + VERSION
            + " (close both programs, run ropeway.exe of the newer package and choose 1)");
    }
    return m;
}

function requestPath(rootPath, to, id) {
    return rootPath + "/" + INBOX[to] + "/" + id + ".json";
}

function replyPath(rootPath, id) {
    return rootPath + "/replies/" + id + ".json";
}

function requestIdOf(path) {
    const name = nameOf(path);
    if (name.slice(-5) === ".json") {
        return name.slice(0, -5);
    }
    return name.slice(-CLAIM.length) === CLAIM ? name.slice(0, -CLAIM.length) : name;
}

// <inbox>/<id>.json -> <inbox>/<id>.claim
function markerPath(path) {
    return (path.slice(-5) === ".json" ? path.slice(0, -5) : path) + CLAIM;
}

// Create `marker` only if it does not exist: true for exactly one of any number of concurrent callers.
function takeMarker(marker) {
    const f = new DzFile(marker);
    if (!f.open(NEW_ONLY | DzFile.WriteOnly)) {
        return false; // exists, or the inbox is gone
    }
    f.close();
    return true;
}

// ---------------------------------------------------------------- presence

// Fresh presences of `app` ("blender" or "daz") that import packages (M6).
function listeners(rootPath, app) {
    const folder = rootPath + "/presence";
    const dir = new DzDir(folder);
    if (!dir.exists()) {
        return [];
    }
    const now = Date.now();
    const out = [];
    const pattern = new RegExp("^" + app + "-([0-9]+)\\.json$"); // <app>-<pid>.json
    dir.entryList([app + "-*.json"], DzDir.Files).forEach(function (n) {
        try {
            const m = readMessage(folder + "/" + n);
            const named = pattern.exec(String(n));
            const age = now - Date.parse(m.updated);
            if (named && Number(named[1]) === m.pid && m.program.app === APP_NAMES[app] && age <= STALE_MS
                    && m.actions.indexOf(ACTION) >= 0) {
                out.push(m);
            }
        } catch (e) {
            // unreadable or another version: not a listener we can talk to
        }
    });
    return out;
}

// ---------------------------------------------------------------- sending

function newRequest(manifest, options) {
    return {
        format: FORMAT, format_version: VERSION, id: newId(), created: new Date().toISOString(), sender: sender(),
        action: ACTION, manifest: slashes(manifest), options: options || {},
    };
}

function sendRequest(rootPath, to, manifest, options) {
    const request = newRequest(manifest, options);
    writeMessage(requestPath(rootPath, to, request.id), request);
    return request;
}

function unsentPath(rootPath, to) {
    return rootPath + "/" + UNSENT + "/" + to + ".json";
}

// Rule M20: note a written package that `to` did not take, for its user to bring in with one click. One is kept, the
// last. Whether it was noted: it is a help, never a reason to fail.
function keepUnsent(rootPath, to, manifest, options) {
    try {
        writeMessage(unsentPath(rootPath, to), newRequest(manifest, options));
        return true;
    } catch (e) {
        return false;
    }
}

function readReply(rootPath, id, keep) {
    const path = replyPath(rootPath, id);
    if (!new DzFile(path).exists()) {
        return null;
    }
    const reply = readMessage(path);
    if (!keep) {
        removeFile(path);
    }
    return reply;
}

// The line for the user in a reply: what was imported, or why not (M11, M18).
function replyText(reply) {
    if (!reply.ok) {
        return String(reply.error ? reply.error.message : "no reason given");
    }
    return (reply.content || []).filter(function (b) { return b.type === "text"; })
        .map(function (b) { return String(b.text); }).join("\n");
}

// Remove an unclaimed request: true when removed, false when a receiver had claimed it (its reply may still come).
// The sender takes the marker a receiver claims with, so exactly one of them wins.
function withdraw(rootPath, to, id) {
    const path = requestPath(rootPath, to, id);
    const marker = markerPath(path);
    if (!takeMarker(marker)) {
        return false;
    }
    const removed = removeFile(path);
    removeFile(marker);
    return removed;
}

// True while a receiver holds the request's marker, and once the request is gone (handled or withdrawn).
function isClaimed(rootPath, to, id) {
    const path = requestPath(rootPath, to, id);
    return new DzFile(markerPath(path)).exists() || !new DzFile(path).exists();
}

// Wait for a request's fate, keeping Daz responsive: { state: "replied", reply }, { state: "withdrawn" } when
// nobody claimed it in `claimMs` (it is removed), or { state: "no_reply" } when claimed but not answered in `replyMs`.
// `cancelled(claimed)` (optional) is asked at every look: once it gives true, an unclaimed request is removed ({ state:
// "cancelled" }) and a claimed one is no longer waited for ("no_reply": the receiver goes on).
function wait(rootPath, to, id, claimMs, replyMs, cancelled) {
    let start = Date.now();
    let claimed = false;
    for (;;) {
        const reply = readReply(rootPath, id);
        if (reply) {
            return { state: "replied", reply: reply };
        }
        if (cancelled && cancelled(claimed)) {
            return { state: !claimed && withdraw(rootPath, to, id) ? "cancelled" : "no_reply", reply: null };
        }
        if (!claimed) {
            claimed = isClaimed(rootPath, to, id);
            if (!claimed && Date.now() - start > claimMs) {
                if (withdraw(rootPath, to, id)) {
                    return { state: "withdrawn", reply: null };
                }
                claimed = true;
            }
            if (claimed) {
                start = Date.now();
            }
        } else if (Date.now() - start > replyMs) {
            return { state: "no_reply", reply: null };
        }
        processEvents();
        sleep(50);
    }
}

// The plugin versions of presences `found` (from listeners()) that differ from this side's, sorted: anything here
// means the two sides come from different releases (plan item 11.1).
function otherVersions(found) {
    const seen = {};
    found.forEach(function (m) {
        if (m.program.plugin_version !== util.PLUGIN_VERSION) { seen[m.program.plugin_version] = true; }
    });
    return Object.keys(seen).sort();
}

// One-click send of a written package (Send to Blender): never throws.
// { state: "not_listening" } when no fresh presence of `to` exists (nothing is written), else the request's fate from
// wait() ("replied" with reply, "withdrawn", "cancelled", "no_reply") with `otherVersions` (see there), or { state:
// "error", message }. One nobody took is kept for the receiver's user (`kept`, M20) and "withdrawn" has `busy`: the
// receiver's busy_reason (M13), null when it tells none.
function sendPackage(rootPath, to, manifest, options, claimMs, replyMs, cancelled) {
    try {
        const found = listeners(rootPath, to);
        if (!found.length) {
            return { state: "not_listening", mailbox: rootPath, kept: keepUnsent(rootPath, to, manifest, options) };
        }
        const request = sendRequest(rootPath, to, manifest, options || {});
        const w = wait(rootPath, to, request.id, claimMs || CLAIM_WAIT_MS, replyMs || 300000, cancelled);
        const out = { state: w.state, reply: w.reply, id: request.id, mailbox: rootPath,
            otherVersions: otherVersions(found), kept: false, busy: null };
        if (w.state === "withdrawn") {
            out.busy = busyReason(listeners(rootPath, to));
            out.kept = keepUnsent(rootPath, to, manifest, options);
        } else if (w.state !== "cancelled") {
            removeFile(unsentPath(rootPath, to)); // an earlier package: this one came after it
        }
        return out;
    } catch (e) {
        return { state: "error", message: String(e && e.message ? e.message : e), mailbox: rootPath };
    }
}

// Why the first busy one of the presences `found` takes nothing now (M13), or null.
function busyReason(found) {
    const busy = found.filter(function (m) { return m.busy; })[0];
    return (busy && busy.busy_reason) || null;
}

// What the user can do about a Blender that took nothing for `reason` (busyReason()).
function busyText(reason) {
    const kind = reason ? String(reason.kind) : "";
    if (kind === "render") { return "Blender is rendering."; }
    if (kind === "bake") { return "Blender is baking."; }
    if (kind === "loading") { return "Blender is still bringing in another package."; }
    if (kind === "tool") { return "Blender is busy with an AI assistant's tool."; }
    if (kind === "modal_operator") {
        return "A command is still open in Blender (" + String(reason.operator || "unknown")
            + "): finish it, or press Esc there.";
    }
    return "It may be busy, or not responding.";
}

// Up to 12 of `warnings`, a line each, and how many more there are.
function warningLines(warnings) {
    const shown = warnings.slice(0, 12);
    if (warnings.length > shown.length) { shown.push("... and " + (warnings.length - shown.length) + " more"); }
    return shown.join("\n");
}

// The warnings of the export `r` that are more than notes (dbb_export.js note()).
function realWarnings(r) {
    const notes = r.notes || [];
    return (r.warnings || []).filter(function (w) { return notes.indexOf(w) < 0; });
}

// Whether Send to Blender can end without its report dialog (plan item 12.1): the export `r` worked with no warning but
// notes, and Blender replied that it imported the package with no warning, from the same release. Anything else,
// including "nobody listens", is worth a dialog.
function quietSend(r) {
    const l = r && r.link;
    return !!(r && r.ok && !realWarnings(r).length && l && l.state === "replied" && l.reply && l.reply.ok
        && !(l.reply.warnings || []).length && !(l.otherVersions || []).length);
}

// What Load from Blender puts into the status bar when it can end without its report dialog (root plan item 160), "" when
// it cannot: one of the packages `results` tell of was not loaded or warns of something, `more` packages still wait, or a
// morph has the value 0, so nothing of it is to be seen. Its parts are "<kind>: <how many>" with "; " between them, which
// DAZ汉化 can translate one by one.
function quietLoad(results, more) {
    const all = results.every(function (r) {
        return r.ok && !r.warnings.length && r.morphs.every(function (m) { return Math.abs(m.value) > 1e-6; });
    });
    if (more || !all) {
        return "";
    }
    const kinds = [["morphs", "morphs"], ["shapes", "body shapes"], ["poses", "poses"], ["maps", "detail maps"],
        ["clothing", "clothing"], ["props", "props"], ["cameras", "cameras"]];
    const seconds = results.reduce(function (t, r) { return t + r.timings.total; }, 0) / 1000;
    return "Load from Blender: loaded in " + seconds.toFixed(1) + " s (" + kinds.map(function (k) {
        const n = results.reduce(function (t, r) { return t + (r[k[0]] || []).length; }, 0);
        return n ? k[1] + ": " + n : "";
    }).filter(function (t) { return t; }).join("; ") + ")";
}

// ---------------------------------------------------------------- receiving

// Unclaimed requests (no marker) in `inbox` not older than a day, oldest first (newest first when `newestFirst`).
function pending(rootPath, inbox, newestFirst) {
    return unclaimed([rootPath + "/" + INBOX[inbox]], newestFirst);
}

// All that Blender sent and no Daz Studio has loaded, newest first: in the inbox, or set aside for the user (M20).
function waiting(rootPath) {
    return unclaimed([rootPath + "/" + INBOX.daz, rootPath + "/" + UNSENT + "/daz"], true);
}

function unclaimed(folders, newestFirst) {
    const found = [];
    folders.forEach(function (folder) { unclaimedIn(folder, found); });
    found.sort(function (a, b) { return a.t - b.t || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0); });
    if (newestFirst) {
        found.reverse();
    }
    return found.map(function (f) { return f.path; });
}

function unclaimedIn(folder, found) {
    const dir = new DzDir(folder);
    if (!dir.exists()) {
        return;
    }
    const now = Date.now();
    const claimed = {};
    dir.entryList(["*" + CLAIM], DzDir.Files).forEach(function (n) { claimed[requestIdOf(String(n))] = true; });
    dir.entryList(["*.json"], DzDir.Files).forEach(function (n) {
        const name = String(n);
        const id = name.slice(0, -5);
        if (!ID_PATTERN.test(id) || claimed.hasOwnProperty(id)) {
            return;
        }
        const path = folder + "/" + name;
        const t = new Date(new DzFileInfo(path).lastModified()).getTime();
        if (isFinite(t) && now - t <= MAX_AGE_MS) {
            found.push({ t: t, name: name, path: path });
        }
    });
}

// Claim the request <inbox>/<id>.json by creating its marker: `path` when this program now owns it, or null when
// another receiver or a withdrawing sender was first, or the request is gone. The request stays until finish().
function claim(path) {
    const marker = markerPath(path);
    if (!takeMarker(marker)) {
        return null;
    }
    if (!new DzFile(path).exists()) {
        removeFile(marker); // withdrawn (or handled) before our marker existed: not ours
        return null;
    }
    return path;
}

// Keep the claimed `request` for the user (M20): where it is when it waited for them already, else moved there; the
// caller still finishes with the inbox's. Whether it is kept.
function keepForUser(rootPath, claimedPath, request) {
    const kept = rootPath + "/" + UNSENT + "/daz/" + request.id + ".json";
    if (claimedPath === kept) {
        return true;
    }
    try {
        writeMessage(kept, request);
        return true;
    } catch (e) {
        return false; // the reply says what went wrong; Blender sends it again
    }
}

// After the reply: remove the claimed request, then its marker (in this order, so nobody can claim it again).
function finish(path) {
    removeFile(path);
    removeFile(markerPath(path));
}

// `message`: what was imported; with `code` ("failed", or "internal" for a request that cannot be read), why not.
function writeReply(rootPath, id, code, message, warnings, seconds) {
    const reply = {
        format: FORMAT, format_version: VERSION, id: id, created: new Date().toISOString(), action: ACTION,
        program: sender(), ok: !code, content: code ? [] : [{ type: "text", text: String(message) }],
        error: code ? { code: code, message: String(message) } : null,
        warnings: (warnings || []).map(String), seconds: Number(seconds) || 0,
    };
    writeMessage(replyPath(rootPath, id), reply);
    return reply;
}

function summary(r) {
    const parts = [];
    r.morphs.forEach(function (m) { parts.push("morph " + m.label + (m.updated ? " (updated)" : "")); });
    (r.shapes || []).forEach(function (s) { parts.push("shape " + s.name + " (" + s.sliders + " sliders)"); });
    r.poses.forEach(function (p) {
        parts.push("pose " + p.name + " (" + p.channels + " channels" + (p.frames ? ", " + p.frames + " frames" : "")
            + ")");
    });
    (r.maps || []).forEach(function (m) { parts.push("displacement map on " + m.material); });
    (r.clothing || []).forEach(function (c) {
        parts.push("clothing " + c.label + (c.saved ? " (saved)" : "") + (c.replaced ? " in place of the older one" : ""));
    });
    const first = r.morphs[0] || (r.shapes || [])[0] || r.poses[0] || (r.maps || [])[0] || (r.clothing || [])[0];
    const on = first ? first.figure : "";
    const props = (r.props || []).map(function (p) {
        return "prop " + p.label + (p.saved ? " (saved)" : "") + (p.replaced ? " in place of the older one (with Blender's "
            + "materials" + (p.stays ? ", where it was in Daz Studio" : "") + ")" : "");
    });
    const cams = (r.cameras || []).map(function (c) {
        return "camera " + c.label + (c.created ? " (new)" : "") + (c.animated ? " (" + c.frames + " frames)" : "");
    });
    return "Daz Studio loaded " + (parts.length ? [parts.join(", ") + (on ? " on " + on : "")] : []).concat(props, cams).join(", ");
}

// Load the package of a claimed request with dbb_import.js, reply, and remove the request and its marker. A failed
// load is put back before the reply says so; when its figure was not in the scene (the plugin takes a package whenever
// Daz Studio is idle) the package is kept for the user (`result.kept`, M20). `auto`: the user did not ask for this one
// just now (the plugin claimed it, or it is one of several), so the figure's label comes before the selection.
// Returns { reply, result, message } (result: loadPackage's report, or null when the request could not be read;
// message: the reply's; reply: null when it could not be written, which changes nothing of what was loaded and is one
// more of result's warnings).
function handleClaimed(rootPath, claimedPath, auto) {
    const t0 = Date.now();
    let code = "internal";
    let message = "";
    let warnings = [];
    let result = null;
    let kept = false;
    try {
        const request = readMessage(claimedPath);
        if (!request) {
            throw new Error("the request is gone");
        }
        if (request.id !== requestIdOf(claimedPath)) {
            throw new Error("the request's id " + request.id + " is not its file's");
        }
        if (request.action !== ACTION) {
            throw new Error("unknown action " + request.action);
        }
        code = "failed";
        const opts = request.options || {};
        const dbbIn = require("./dbb_import.js");
        result = dbbIn.loadOrPutBack({ manifest: request.manifest, morphs: opts.morphs !== false, pose: opts.pose !== false,
            auto: !!auto });
        warnings = result.warnings;
        if (result.ok) {
            code = null;
        }
        kept = !!result.no_figure && keepForUser(rootPath, claimedPath, request);
        result.kept = kept;
        message = result.ok ? summary(result) : dbbIn.failureText(result);
    } catch (e) {
        message = "Daz Studio could not load it: " + (e && e.message ? e.message : e);
    }
    let reply = null;
    try {
        reply = writeReply(rootPath, requestIdOf(claimedPath), code, message, warnings, (Date.now() - t0) / 1000);
    } catch (e) {
        warnings.push("Blender was not told the outcome: " + (e && e.message ? e.message : e));
    } finally {
        if (kept && claimedPath.indexOf(rootPath + "/" + UNSENT + "/") === 0) {
            removeFile(markerPath(claimedPath)); // it stays where it waited
        } else {
            finish(claimedPath);
        }
    }
    return { reply: reply, result: result, message: message };
}

// The requests for Daz that wait and can be read, not claimed, oldest first, each with its path: for the question to the
// user; loadOffered() then loads one. `manifest`: only those of this package. One whose files are gone is none (M20).
function offers(rootPath, manifest) {
    const same = function (p) { return slashes(p).toLowerCase(); };
    const out = [];
    waiting(rootPath).reverse().forEach(function (path) {
        try {
            const request = readMessage(path);
            if (new DzFile(request.manifest).exists() && (!manifest || same(request.manifest) === same(manifest))) {
                out.push({ path: path, request: request });
            }
        } catch (e) {
            // skip what cannot be read; the user can still pick a file
        }
    });
    return out;
}

// Claim and load the request of `offer` (offers()), which the user was asked about, and never another one:
// handleClaimed()'s answer, or { gone: why it was not loaded, for the user }. `several`: it is one of those the user loads
// at once, and what is selected may be for another of them.
function loadOffered(rootPath, offer, several) {
    const claimed = claim(offer.path);
    return claimed ? handleClaimed(rootPath, claimed, several)
        : { gone: "The package is not waiting any more: another Daz Studio loaded it, or Blender took it back" };
}

// Claim and load the newest pending request; null when there is none (or another receiver took it).
function loadNewestPending(rootPath) {
    const paths = waiting(rootPath);
    for (let i = 0; i < paths.length; i++) {
        const claimed = claim(paths[i]);
        if (claimed) {
            return handleClaimed(rootPath, claimed);
        }
    }
    return null;
}

module.exports = {
    FORMAT: FORMAT,
    VERSION: VERSION,
    CLAIM_WAIT_MS: CLAIM_WAIT_MS,
    root: root,
    defaultRoot: defaultRoot,
    homeRoot: homeRoot,
    listeners: listeners,
    sendRequest: sendRequest,
    readReply: readReply,
    replyText: replyText,
    withdraw: withdraw,
    isClaimed: isClaimed,
    wait: wait,
    sendPackage: sendPackage,
    keepUnsent: keepUnsent,
    unsentPath: unsentPath,
    busyText: busyText,
    quietSend: quietSend,
    quietLoad: quietLoad,
    warningLines: warningLines,
    realWarnings: realWarnings,
    pending: pending,
    waiting: waiting,
    claim: claim,
    finish: finish,
    writeReply: writeReply,
    handleClaimed: handleClaimed,
    offers: offers,
    loadOffered: loadOffered,
    loadNewestPending: loadNewestPending,
    requestPath: requestPath,
    readMessage: readMessage,
};
