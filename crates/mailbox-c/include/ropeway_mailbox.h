// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

// The mailbox library for the Daz Studio plugins (crates/mailbox-c, Rust): Daz Studio's end of the mailbox
// (spec/MAILBOX.md). src/lib.rs describes each function; qt/RopewayMailbox.h wraps them for Qt.
// Every function returns 1 (done, yes), 0 (failed, no) or -1 (the library failed: a listener's note or rw_take_panic
// says why). Call them from Daz Studio's main thread.
#ifndef ROPEWAY_MAILBOX_H
#define ROPEWAY_MAILBOX_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// UTF-8 text the caller owns; ptr may be null when len is 0
typedef struct RwStr {
    const char *ptr;
    size_t len;
} RwStr;

// UTF-8 text the library allocated (not NUL-terminated): give it back with rw_string_free
typedef struct RwString {
    char *ptr;
    size_t len;
} RwString;

typedef struct RwListener RwListener;

int32_t rw_string_free(RwString s);
int32_t rw_take_panic(RwString *out);

int32_t rw_listener_start(RwStr root, RwStr options, int64_t pid, RwListener **out, RwString *error);
int32_t rw_listener_stop(RwListener *listener);
int32_t rw_listener_root(const RwListener *listener, RwString *out);
int32_t rw_listener_is_written(const RwListener *listener);
int32_t rw_listener_set_busy(const RwListener *listener, RwStr reason);
int32_t rw_listener_take_note(const RwListener *listener, int32_t *warning, RwString *out);
int32_t rw_listener_next(const RwListener *listener, RwString *out);
int32_t rw_listener_finish(const RwListener *listener, RwStr outcome, RwStr reason);

#ifdef __cplusplus
}
#endif

#endif
