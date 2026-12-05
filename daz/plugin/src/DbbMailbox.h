// Daz Studio's end of the DazBlenderBridge mailbox (format/SPEC.md "Mailbox"). The Python reference is
// src/dbb_format/mailbox.py and the DAZ Script one daz/Scripts/DazBlenderBridge/dbb_link.js: all three follow the
// same rules. Qt Core only, so it builds and is tested without the Daz Studio SDK.
#pragma once

#include <QDateTime>
#include <QJsonObject>
#include <QString>
#include <QStringList>

namespace dbb {

inline constexpr char kFormat[] = "dazblender-mailbox";
inline constexpr char kVersion[] = "0.1";
inline constexpr int kRefreshMs = 5000;                  // a listener rewrites its presence at least this often
inline constexpr qint64 kMaxAgeMs = 24LL * 3600 * 1000;  // older requests are ignored (by file time)
inline constexpr char kEnv[] = "DBB_MAILBOX";
inline constexpr char kClaimed[] = ".claimed";

// UTC time as ISO 8601 with milliseconds and Z: 2026-12-05T13:15:30.592Z
QString utc(const QDateTime &time);
// $DBB_MAILBOX, else <system temp>/DazBlenderBridge/mailbox
QString defaultRoot();
// A request id as SPEC.md rule 15 allows it: letters, digits, "_", "." and "-", not "." or ".."
bool isRequestId(const QString &id);
// <inbox>/<id>.json or <inbox>/<id>.json.claimed -> <id>
QString requestIdOf(const QString &path);
// Rename <path> to <path>.claimed. Returns the claimed path, or an empty string when the request is gone or another
// receiver claimed it first (the rename is atomic and never replaces a file).
QString claim(const QString &requestPath);

class Mailbox
{
public:
    // `program` is the Generator record (app, app_version, plugin_version); `pid` this process.
    Mailbox(const QString &root, const QJsonObject &program, qint64 pid, const QDateTime &started);

    const QString &root() const { return m_root; }
    QString presencePath() const;
    // presence/daz-<pid>.json, written as <name>.tmp and renamed over the old one
    bool writePresence(const QDateTime &now);
    bool removePresence() const;
    // Unclaimed requests for Daz Studio not older than a day, oldest first (file time, then name).
    QStringList pending(const QDateTime &now) const;
    // replies/<id>.json, for requests the plugin cannot hand to Load from Blender
    bool writeReply(const QString &id, bool ok, const QString &message, const QStringList &warnings, double seconds,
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

}  // namespace dbb
