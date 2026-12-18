// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The C interface of the Rust static library dbb_mailbox (daz/plugin/mailbox/src/lib.rs, which documents each
// function): Daz Studio's end of the mailbox (format/SPEC.md "Mailbox"). daz/plugin/src/DbbMailbox.h wraps it for Qt.
//
// Strings in are UTF-8 pointer and length (DbbStr, not NUL-terminated; ptr may be null when len is 0). Strings out
// (DbbString) belong to the library: give each back with dbb_string_free. Functions return 1 (done, yes), 0 (failed,
// no) or -1: the library panicked and caught it; a mailbox function then has the message as its last error, for the
// others dbb_take_panic gives it. Times are milliseconds since 1970 (UTC). A DbbMailbox is used from one thread.
#pragma once

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct DbbStr {
    const char *ptr;
    size_t len;
} DbbStr;

typedef struct DbbString {
    char *ptr;
    size_t len;
} DbbString;

typedef struct DbbMailbox DbbMailbox;

int32_t dbb_string_free(DbbString s);
int32_t dbb_take_panic(DbbString *out);

int32_t dbb_default_root(DbbString *out);
int32_t dbb_request_id_of(DbbStr path, DbbString *out);
int32_t dbb_claim(DbbStr request);
int32_t dbb_finish(DbbStr request);

int32_t dbb_mailbox_new(DbbStr root, DbbStr program_json, int64_t pid, int64_t started_ms, DbbMailbox **out);
int32_t dbb_mailbox_free(DbbMailbox *mailbox);
int32_t dbb_mailbox_root(const DbbMailbox *mailbox, DbbString *out);
int32_t dbb_mailbox_last_error(const DbbMailbox *mailbox, DbbString *out);
int32_t dbb_mailbox_write_presence(const DbbMailbox *mailbox, int64_t now_ms);
int32_t dbb_mailbox_remove_presence(const DbbMailbox *mailbox);
int32_t dbb_mailbox_pending(const DbbMailbox *mailbox, int64_t now_ms, DbbString *out);
int32_t dbb_mailbox_write_reply(const DbbMailbox *mailbox, DbbStr id, int32_t ok, DbbStr message,
                                const DbbStr *warnings, size_t warning_count, double seconds, int64_t now_ms);

#ifdef __cplusplus
}
#endif
