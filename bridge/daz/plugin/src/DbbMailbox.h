// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// Daz Studio's end of the DazBlenderBridge mailbox (format/SPEC.md "Mailbox"): a Qt wrapper of the Rust static
// library in daz/plugin/mailbox (its C interface: daz/plugin/mailbox/include/dbb_mailbox.h; the rules and their tests
// are there). Blender's end, dbb_format.mailbox (crates/dbb-format/src/mailbox.rs), takes its rules from that library,
// and the DAZ Script one, daz/Scripts/DazBlenderBridge/dbb_link.js, follows the same rules. Qt Core only.
#pragma once

#include "dbb_mailbox.h"

#include <QByteArray>
#include <QDateTime>
#include <QJsonDocument>
#include <QJsonObject>
#include <QString>
#include <QStringList>

#include <vector>

namespace dbb {

inline constexpr int kRefreshMs = 5000;  // a listener rewrites its presence at least this often

namespace detail {

// A QString for the library, valid while this lives
class Utf8
{
public:
    explicit Utf8(const QString &text) : m_bytes(text.toUtf8()) {}
    DbbStr str() const { return {m_bytes.constData(), static_cast<size_t>(m_bytes.size())}; }

private:
    QByteArray m_bytes;
};

// A string the library returned, given back to it
inline QString take(DbbString s)
{
    QString text = s.ptr ? QString::fromUtf8(s.ptr, static_cast<qsizetype>(s.len)) : QString();
    dbb_string_free(s);
    return text;
}

// The message of a panic the library caught (r == -1) outside a mailbox function, else empty
inline QString panicMessage(int32_t r)
{
    DbbString message{nullptr, 0};
    return r < 0 && dbb_take_panic(&message) == 1 ? take(message) : QString();
}

// Logs a panic the library caught (a mailbox function's goes to its last error instead)
inline int32_t warnPanic(int32_t r)
{
    const QString message = panicMessage(r);
    if (!message.isEmpty()) {
        qWarning("DazBlenderBridge mailbox: %s", qUtf8Printable(message));
    }
    return r;
}

// A string out of a library function (empty when it failed)
template <typename Call>
QString text(Call call)
{
    DbbString out{nullptr, 0};
    const int32_t r = warnPanic(call(&out));
    QString result = take(out);
    return r == 1 ? result : QString();
}

}  // namespace detail

// $DBB_MAILBOX, else <system temp>/DazBlenderBridge/mailbox
inline QString defaultRoot()
{
    return detail::text([](DbbString *out) { return dbb_default_root(out); });
}

// <inbox>/<id>.json or <inbox>/<id>.claim -> <id>
inline QString requestIdOf(const QString &path)
{
    const detail::Utf8 p(path);
    return detail::text([&](DbbString *out) { return dbb_request_id_of(p.str(), out); });
}

// Claim <inbox>/<id>.json by creating its marker <inbox>/<id>.claim exclusively. Returns `requestPath` when this
// receiver now owns the request, or an empty string when another receiver or a withdrawing sender was first, or the
// request is gone. The request stays in place until finish().
inline QString claim(const QString &requestPath)
{
    return detail::warnPanic(dbb_claim(detail::Utf8(requestPath).str())) == 1 ? requestPath : QString();
}

// After the reply: remove the claimed request, then its marker (in this order, so nobody can claim it again).
inline void finish(const QString &requestPath)
{
    detail::warnPanic(dbb_finish(detail::Utf8(requestPath).str()));
}

class Mailbox
{
public:
    // `program` is the Generator record (app, app_version, plugin_version); `pid` this process.
    Mailbox(const QString &root, const QJsonObject &program, qint64 pid, const QDateTime &started)
    {
        const detail::Utf8 r(root);
        const detail::Utf8 p(QString::fromUtf8(QJsonDocument(program).toJson(QJsonDocument::Compact)));
        const int32_t made = dbb_mailbox_new(r.str(), p.str(), pid, started.toMSecsSinceEpoch(), &m_handle);
        if (made != 1) {
            m_handle = nullptr;
            m_error = QStringLiteral("the mailbox library failed: %1").arg(detail::panicMessage(made));
        }
        m_root = detail::text([this](DbbString *out) { return dbb_mailbox_root(m_handle, out); });
    }
    ~Mailbox() { dbb_mailbox_free(m_handle); }
    Mailbox(const Mailbox &) = delete;
    Mailbox &operator=(const Mailbox &) = delete;

    const QString &root() const { return m_root; }
    // presence/daz-<pid>.json, written as <name>.tmp and renamed over the old one
    bool writePresence(const QDateTime &now) { return dbb_mailbox_write_presence(m_handle, ms(now)) == 1; }
    bool removePresence() const { return dbb_mailbox_remove_presence(m_handle) == 1; }
    // Unclaimed requests (no marker) for Daz Studio not older than a day, oldest first (file time, then name).
    QStringList pending(const QDateTime &now) const
    {
        return detail::text([&](DbbString *out) { return dbb_mailbox_pending(m_handle, ms(now), out); })
            .split(QLatin1Char('\n'), Qt::SkipEmptyParts);
    }
    // replies/<id>.json, for requests the plugin cannot hand to Load from Blender
    bool writeReply(const QString &id, bool ok, const QString &message, const QStringList &warnings, double seconds,
                    const QDateTime &now) const
    {
        const detail::Utf8 i(id), m(message);
        std::vector<detail::Utf8> w;
        w.reserve(static_cast<size_t>(warnings.size()));
        std::vector<DbbStr> ws;
        for (const QString &warning : warnings) {
            ws.push_back(w.emplace_back(warning).str());
        }
        return dbb_mailbox_write_reply(m_handle, i.str(), ok ? 1 : 0, m.str(), ws.data(), ws.size(), seconds, ms(now))
            == 1;
    }
    QString lastError() const
    {
        if (!m_handle) {
            return m_error;
        }
        return detail::text([this](DbbString *out) { return dbb_mailbox_last_error(m_handle, out); });
    }

private:
    static int64_t ms(const QDateTime &time) { return time.toMSecsSinceEpoch(); }

    DbbMailbox *m_handle = nullptr;
    QString m_root;
    QString m_error;
};

}  // namespace dbb
