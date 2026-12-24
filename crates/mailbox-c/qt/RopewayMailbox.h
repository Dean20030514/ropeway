// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

// Daz Studio's end of the mailbox (spec/MAILBOX.md) for the plugins: a Qt wrapper of the Rust static library
// crates/mailbox-c, whose rules and tests are in crates/mailbox. Qt Core only. For Daz Studio's main thread.
#pragma once

#include "ropeway_mailbox.h"

#include <QByteArray>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QString>
#include <QStringList>

#include <memory>
#include <optional>

namespace ropeway {

namespace detail {

inline RwStr str(const QByteArray &utf8)
{
    return {utf8.constData(), static_cast<size_t>(utf8.size())};
}

// A string the library returned, given back to it
inline QByteArray take(RwString s)
{
    const QByteArray bytes = s.ptr ? QByteArray(s.ptr, static_cast<qsizetype>(s.len)) : QByteArray();
    rw_string_free(s);
    return bytes;
}

inline QByteArray json(const QJsonObject &object)
{
    return object.isEmpty() ? QByteArray() : QJsonDocument(object).toJson(QJsonDocument::Compact);
}

}  // namespace detail

// What a tool that failed answers (M15): `code` invalid_arguments, disabled, busy or failed
inline QByteArray toolError(const QString &code, const QString &message)
{
    const QJsonObject error{{QStringLiteral("code"), code}, {QStringLiteral("message"), message}};
    return detail::json({{QStringLiteral("ok"), false}, {QStringLiteral("error"), error}});
}

// A claimed request
struct Request {
    QString id;
    QString path;  // its file, there until Listener::finish
    // a tool call's (empty for a package)
    QString tool;
    QString arguments;   // a JSON object as text, its keys in the client's order
    QString resultsDir;  // where the files its image blocks name go (M12); not made yet
};

// One listener on one mailbox folder. A thread of the library's keeps its presence fresh from start to the destructor,
// which removes it; the main thread never waits for that, except in finish (at most a second).
class Listener
{
public:
    struct Options {
        QString root;         // the mailbox folder; empty: the default one (M1)
        QJsonObject program;  // Program record: app, app_version, plugin_version
        std::optional<QStringList> tools;  // the tools it runs; nullopt: it takes no tool calls
        bool packages = false;             // whether it takes packages
        QString part;                      // for a second listener in one process (M6)
    };

    // Null and `error` set when it cannot listen
    static std::unique_ptr<Listener> start(const Options &options, qint64 pid, QString *error)
    {
        QJsonObject o{{QStringLiteral("program"), options.program}, {QStringLiteral("packages"), options.packages}};
        if (options.tools) {
            o.insert(QStringLiteral("tools"), QJsonArray::fromStringList(*options.tools));
        }
        if (!options.part.isEmpty()) {
            o.insert(QStringLiteral("part"), options.part);
        }
        const QByteArray root = options.root.toUtf8();
        const QByteArray json = detail::json(o);
        RwListener *handle = nullptr;
        RwString why{nullptr, 0};
        const int32_t r = rw_listener_start(detail::str(root), detail::str(json), pid, &handle, &why);
        QString message = QString::fromUtf8(detail::take(why));
        if (r == 1) {
            return std::unique_ptr<Listener>(new Listener(handle));
        }
        RwString panic{nullptr, 0};
        if (r < 0 && rw_take_panic(&panic) == 1) {
            message = QStringLiteral("the mailbox library failed: ") + QString::fromUtf8(detail::take(panic));
        }
        *error = message;
        return nullptr;
    }

    ~Listener() { rw_listener_stop(m_handle); }
    Listener(const Listener &) = delete;
    Listener &operator=(const Listener &) = delete;

    // The folder: absolute, with "/"
    const QString &root() const { return m_root; }
    // Whether its presence is on disk: before that nobody sends to it
    bool isWritten() const { return rw_listener_is_written(m_handle) == 1; }

    // Why Daz Studio is busy, a busy_reason (M13); empty: it is not. Cheap: ask it at every tick.
    void setBusy(const QJsonObject &reason)
    {
        if (reason != m_reason) {
            m_reason = reason;
            rw_listener_set_busy(m_handle, detail::str(detail::json(reason)));
        }
    }

    // Claim the next request, if there is one. A tool call shows as busy at once (setBusy need not say so).
    std::optional<Request> next()
    {
        RwString out{nullptr, 0};
        if (rw_listener_next(m_handle, &out) != 1) {
            return std::nullopt;
        }
        const QJsonObject o = QJsonDocument::fromJson(detail::take(out)).object();
        const auto text = [&](const char *key) { return o.value(QLatin1String(key)).toString(); };
        Request request{text("id"), text("path"), text("tool"), text("arguments"), text("results_dir")};
        if (!request.tool.isEmpty()) {
            m_reason = QJsonObject{{QStringLiteral("kind"), QStringLiteral("tool")}, {QStringLiteral("tool"), request.tool}};
        }
        return request;
    }

    // Answer the request from next() and remove it. `outcome` is what the tool script wrote or toolError(), checked by
    // the library (M12, M15); empty: a script already answered. `reason`: what Daz Studio is busy with now.
    void finish(const QByteArray &outcome, const QJsonObject &reason)
    {
        m_reason = reason;
        const QByteArray busy = detail::json(reason);
        rw_listener_finish(m_handle, detail::str(outcome), detail::str(busy));
    }

    // The oldest line for Daz Studio's log not taken yet
    bool takeNote(QString *text, bool *warning)
    {
        int32_t isWarning = 0;
        RwString out{nullptr, 0};
        if (rw_listener_take_note(m_handle, &isWarning, &out) != 1) {
            return false;
        }
        *text = QString::fromUtf8(detail::take(out));
        *warning = isWarning != 0;
        return true;
    }

private:
    explicit Listener(RwListener *handle) : m_handle(handle)
    {
        RwString out{nullptr, 0};
        rw_listener_root(m_handle, &out);
        m_root = QString::fromUtf8(detail::take(out));
    }

    RwListener *m_handle;
    QString m_root;
    QJsonObject m_reason;  // what the library was told last
};

}  // namespace ropeway
