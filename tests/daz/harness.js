// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// Shared by the tests/daz/*.dsa jobs. cargo xtask daz-run copies it next to job.dsa, so a job loads it with
// require(<its folder> + "/harness.js") before it knows the repository (job.json's repoRoot).
"use strict";

function readJob(dir) {
    const f = new DzFile(dir + "/job.json");
    f.open(DzFile.ReadOnly);
    const j = JSON.parse(f.read());
    f.close();
    return j;
}

// step(name, fn) for the result `out`: runs fn and returns its result, or null after an exception, which goes to
// out.errors[name]; the time goes to out.timings[name] when out has timings (added up when a name runs again). With
// `keep`, a result other than undefined also goes to out[keep][name].
function stepper(out, keep) {
    return function step(name, fn) {
        const t = Date.now();
        try {
            const r = fn();
            if (keep && r !== undefined) {
                out[keep][name] = r;
            }
            return r;
        } catch (e) {
            out.errors[name] = String(e) + (e.stack ? " @ " + e.stack : "");
            return null;
        } finally {
            if (out.timings) {
                out.timings[name] = (out.timings[name] || 0) + Date.now() - t;
            }
        }
    };
}

function noErrors(out) {
    return Object.keys(out.errors).length === 0;
}

// Writes the files in `extra` (name -> value, compact JSON), result.json and then done.json, which daz-run waits
// for. dbb is the dbb_export.js the job loaded (its ASCII JSON writer).
function finish(dbb, dir, out, extra) {
    Object.keys(extra || {}).forEach(function (name) {
        dbb.writeText(dir + "/" + name, dbb.asciiJson(extra[name], false));
    });
    dbb.writeText(dir + "/result.json", dbb.asciiJson(out, true));
    dbb.writeText(dir + "/done.json", "{}");
}

// fn() until it returns something, which it returns; throws "<what> within <s> s" after ms. Keeps Daz responsive.
function waitFor(fn, ms, what) {
    const t = Date.now();
    for (;;) {
        const v = fn();
        if (v) { return v; }
        if (Date.now() - t > ms) { throw new Error(what + " within " + ms / 1000 + " s"); }
        processEvents();
        sleep(100);
    }
}

module.exports = { readJob: readJob, stepper: stepper, noErrors: noErrors, finish: finish, waitFor: waitFor };
