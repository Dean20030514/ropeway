// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// Daz Studio's end of the DazBlenderMCP mailbox (protocol/SPEC.md "Mailbox"); the Python reference is
// src/dbmcp/mailbox.py. Qt Core only, so it builds and is tested without the Daz Studio SDK.
// Adapted from DazBlenderBridge daz/plugin/src/DbbMailbox.* (commit 029c519, same author, GPL-3.0-or-later): the same
// writing (M2), presence (M6) and marker claims (M7); this mailbox has one inbox per listening program, a busy flag,
// its reason and a tool list in the presence, and tool-call requests and replies.
#pragma once

#include <QDateTime>
#include <QJsonArray>
#include <QJsonObject>
#include <QString>
#include <QStringList>

namespace dbmcp {

inline constexpr char kFormat[] = "dazblender-mcp-mailbox";
inline constexpr char kVersion[] = "0.1";
inline constexpr int kRefreshMs = 5000;  // M6: a listener rewrites its presence at least this often
inline constexpr char kEnv[] = "DBMCP_MAILBOX";
inline constexpr char kClaim[] = ".claim";  // <inbox>/<id>.claim: whoever created it owns request <id>
// M13: limits of a presence's busy_reason (characters; as records.BUSY_LIMITS, MAX_BUTTONS, MAX_BUTTON_CHARS)
inline constexpr int kReasonTitleMax = 200;
inline constexpr int kReasonTextMax = 500;
inline constexpr int kReasonNameMax = 100;  // "tool"
inline constexpr int kReasonButtonsMax = 10;
inline constexpr int kReasonButtonMax = 60;

// UTC time as ISO 8601 with milliseconds and Z: 2026-12-05T13:15:30.592Z
QString utc(const QDateTime &time);
// M13: `text` cut to at most `max` characters, the last of them an ellipsis (never inside a surrogate pair)
QString clipText(const QString &text, int max);
// A button's text without its accelerator markers: "&Save" -> "Save", "Fish && Chips" -> "Fish & Chips"
QString withoutMnemonics(const QString &text);
// M13: `reason` as a presence's busy_reason: its kind, title, text, buttons and tool cut to their limits, other keys
// left out; an empty object when it has no kind (not busy, or busy for no reason the plugin can tell)
QJsonObject clipReason(const QJsonObject &reason);
// M1: $DBMCP_MAILBOX, else <home>/.dazblendermcp/mailbox
QString defaultRoot();
// M5: a request id is 1 to 100 letters, digits, "_", "." or "-", and not "." or ".."
bool isRequestId(const QString &id);
// M5: a result file name: the same characters, not starting with "."
bool isResultName(const QString &name);
// M3: while MAJOR is 0 a reader reads only its own MAJOR.MINOR
bool isReadableVersion(const QString &version);
// <inbox>/<id>.json or <inbox>/<id>.claim -> <id>
QString requestIdOf(const QString &path);
// <inbox>/<id>.json -> <inbox>/<id>.claim
QString markerPath(const QString &requestPath);
// M7: claim <inbox>/<id>.json by creating its marker exclusively (exactly one creator succeeds; a rename is not
// exclusive on Windows). Returns `requestPath` when this receiver now owns the request, or an empty string when
// another receiver or a withdrawing sender was first, or the request is gone. The request stays until finish().
QString claim(const QString &requestPath);
// M7: after the reply, remove the request, then its marker (in this order, so nobody can claim it again).
void finish(const QString &requestPath);

// A request as read from the inbox (SPEC.md "Request"); only the fields the plugin uses.
struct Request {
    QString id;
    QDateTime deadline;
    QString tool;
    QJsonObject arguments;
};

// Read and check `path` as a Request (M3, M5); on failure returns false and sets `error`.
bool readRequest(const QString &path, Request *request, QString *error);

class Mailbox
{
public:
    // `program` is the Program record (app, app_version, plugin_version); `pid` this process.
    Mailbox(const QString &root, const QJsonObject &program, qint64 pid, const QDateTime &started);

    const QString &root() const { return m_root; }
    const QJsonObject &program() const { return m_program; }
    QString presencePath() const;
    QString inboxPath() const;
    QString resultsDir(const QString &id) const;
    // M6: presence/daz-<pid>.json (and the inbox folder), written as <name>.tmp and renamed over the old one.
    // M13: `reason` (clipReason) becomes busy_reason while `busy`; null otherwise or when it is empty
    bool writePresence(const QDateTime &now, bool busy, const QStringList &tools,
                       const QJsonObject &reason = QJsonObject());
    // M6: remove the presence and the inbox when it is empty
    void removePresence() const;
    // M7: unclaimed requests (no marker) in this program's inbox, oldest first (file time, then name)
    QStringList pending() const;
    // M11: replies/<id>.json. `error` is null for ok, else {code, message}
    bool writeReply(const QString &id, const QJsonArray &content, const QJsonObject &error, double seconds,
                    const QDateTime &now) const;
    QString lastError() const { return m_error; }

private:
    bool writeJson(const QString &path, const QJsonObject &object) const;

    QString m_root;
    QJsonObject m_program;
    qint64 m_pid;
    QString m_started;
    mutable QString m_error;
};

}  // namespace dbmcp
