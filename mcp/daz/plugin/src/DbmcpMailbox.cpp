// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The DazBlenderMCP mailbox (DbmcpMailbox.h). Adapted from DazBlenderBridge daz/plugin/src/DbbMailbox.cpp (same
// author, GPL-3.0-or-later).

#include "DbmcpMailbox.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QRegularExpression>
#include <QSet>
#include <QThread>

#include <algorithm>
#include <filesystem>
#include <system_error>

#ifdef Q_OS_WIN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#endif

namespace dbmcp {

namespace {

// M2: a virus scanner or the other end may hold a file for a moment on Windows: retry for about 0.8 s
constexpr int kRetryDelaysMs[] = {10, 20, 50, 100, 200, 400};

const QRegularExpression &idPattern()
{
    static const QRegularExpression p(QStringLiteral("^[A-Za-z0-9_.-]{1,100}$"));
    return p;
}

// Create `marker` only if it does not exist: true for exactly one of any number of concurrent callers
bool takeMarker(const QString &marker)
{
#ifdef Q_OS_WIN
    const std::wstring path = QDir::toNativeSeparators(marker).toStdWString();
    const HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        return false;  // exists (or is being removed), or the inbox is gone
    }
    CloseHandle(h);
    return true;
#else
    QFile file(marker);
    if (!file.open(QIODevice::NewOnly)) {  // O_CREAT | O_EXCL
        return false;
    }
    file.close();
    return true;
#endif
}

bool readAll(const QString &path, QByteArray *data, QString *error)
{
    QFile file(path);
    for (int delay : kRetryDelaysMs) {
        if (file.open(QIODevice::ReadOnly)) {
            *data = file.readAll();
            return true;
        }
        if (!file.exists()) {
            break;
        }
        QThread::msleep(delay);
    }
    if (file.open(QIODevice::ReadOnly)) {
        *data = file.readAll();
        return true;
    }
    *error = QStringLiteral("cannot read %1: %2").arg(path, file.errorString());
    return false;
}

}  // namespace

QString utc(const QDateTime &time)
{
    return time.toUTC().toString(QStringLiteral("yyyy-MM-dd'T'HH:mm:ss.zzz'Z'"));
}

QString clipText(const QString &text, int max)
{
    if (text.size() <= max) {
        return text;
    }
    qsizetype keep = max - 1;
    if (keep > 0 && text.at(keep - 1).isHighSurrogate()) {
        --keep;  // never half a character
    }
    return text.left(keep) + QChar(0x2026);
}

QString withoutMnemonics(const QString &text)
{
    // as QPlatformTheme::removeMnemonics: "&&" is a literal "&", another "&" marks the next letter, and the "(&S)"
    // after a translated label (Chinese UI texts put the letter there) goes with the spaces before it
    QString out;
    out.reserve(text.size());
    for (qsizetype i = 0; i < text.size(); ++i) {
        const QChar c = text.at(i);
        if (c == QLatin1Char('(') && i + 3 < text.size() && text.at(i + 1) == QLatin1Char('&')
            && text.at(i + 2) != QLatin1Char('&') && text.at(i + 3) == QLatin1Char(')')) {
            while (!out.isEmpty() && out.back().isSpace()) {
                out.chop(1);
            }
            i += 3;
            continue;
        }
        if (c == QLatin1Char('&')) {
            if (i + 1 < text.size() && text.at(i + 1) == QLatin1Char('&')) {
                out.append(c);
                ++i;
            }
            continue;
        }
        out.append(c);
    }
    return out;
}

QJsonObject clipReason(const QJsonObject &reason)
{
    const QString kind = reason.value(QStringLiteral("kind")).toString();
    if (kind.isEmpty()) {
        return QJsonObject();
    }
    QJsonObject out{{QStringLiteral("kind"), kind}};
    const struct {
        const char *key;
        int max;
    } texts[] = {{"title", kReasonTitleMax}, {"text", kReasonTextMax}, {"tool", kReasonNameMax}};
    for (const auto &t : texts) {
        const QJsonValue value = reason.value(QString::fromLatin1(t.key));
        if (value.isString()) {
            out.insert(QString::fromLatin1(t.key), clipText(value.toString(), t.max));
        }
    }
    const QJsonValue buttons = reason.value(QStringLiteral("buttons"));
    if (buttons.isArray()) {
        QJsonArray kept;
        for (const QJsonValue &b : buttons.toArray()) {
            if (kept.size() >= kReasonButtonsMax) {
                break;
            }
            if (b.isString()) {
                kept.append(clipText(b.toString(), kReasonButtonMax));
            }
        }
        out.insert(QStringLiteral("buttons"), kept);
    }
    return out;
}

QString defaultRoot()
{
    const QString env = qEnvironmentVariable(kEnv);
    if (!env.isEmpty()) {
        return QDir::cleanPath(QDir(env).absolutePath());
    }
    return QDir::cleanPath(QDir::homePath() + QStringLiteral("/.dazblendermcp/mailbox"));
}

bool isRequestId(const QString &id)
{
    return id != QLatin1String(".") && id != QLatin1String("..") && idPattern().match(id).hasMatch();
}

bool isResultName(const QString &name)
{
    return !name.startsWith(QLatin1Char('.')) && idPattern().match(name).hasMatch();
}

bool isReadableVersion(const QString &version)
{
    static const QRegularExpression p(QStringLiteral("^(\\d+)\\.(\\d+)$"));
    const auto mine = p.match(QString::fromLatin1(kVersion));
    const auto theirs = p.match(version);
    if (!theirs.hasMatch() || mine.captured(1) != theirs.captured(1)) {
        return false;
    }
    return mine.captured(1) != QLatin1String("0") || mine.captured(2) == theirs.captured(2);
}

QString requestIdOf(const QString &path)
{
    QString name = QFileInfo(path).fileName();
    for (const QLatin1String suffix : {QLatin1String(".json"), QLatin1String(kClaim)}) {
        if (name.endsWith(suffix)) {
            name.chop(suffix.size());
            break;
        }
    }
    return name;
}

QString markerPath(const QString &requestPath)
{
    return (requestPath.endsWith(QLatin1String(".json")) ? requestPath.chopped(5) : requestPath)
        + QLatin1String(kClaim);
}

QString claim(const QString &requestPath)
{
    const QString marker = markerPath(requestPath);
    if (!takeMarker(marker)) {
        return QString();
    }
    if (!QFileInfo::exists(requestPath)) {
        QFile::remove(marker);  // withdrawn (or handled) before our marker existed: not ours
        return QString();
    }
    return requestPath;
}

void finish(const QString &requestPath)
{
    QFile::remove(requestPath);
    QFile::remove(markerPath(requestPath));
}

bool readRequest(const QString &path, Request *request, QString *error)
{
    QByteArray data;
    if (!readAll(path, &data, error)) {
        return false;
    }
    if (data.startsWith("\xEF\xBB\xBF")) {
        *error = QStringLiteral("starts with a UTF-8 byte order mark");
        return false;
    }
    QJsonParseError parse;
    const QJsonDocument doc = QJsonDocument::fromJson(data, &parse);
    if (!doc.isObject()) {
        *error = QStringLiteral("not a JSON object: %1").arg(parse.errorString());
        return false;
    }
    const QJsonObject o = doc.object();
    if (o.value(QStringLiteral("format")).toString() != QLatin1String(kFormat)) {
        *error = QStringLiteral("format is not %1").arg(QLatin1String(kFormat));
        return false;
    }
    if (!isReadableVersion(o.value(QStringLiteral("format_version")).toString())) {
        *error = QStringLiteral("format_version %1 is not readable by %2")
                     .arg(o.value(QStringLiteral("format_version")).toString(), QLatin1String(kVersion));
        return false;
    }
    const QString id = o.value(QStringLiteral("id")).toString();
    const QDateTime deadline = QDateTime::fromString(o.value(QStringLiteral("deadline")).toString(), Qt::ISODateWithMs);
    const QJsonValue tool = o.value(QStringLiteral("tool"));
    const QJsonValue arguments = o.value(QStringLiteral("arguments"));
    if (!isRequestId(id)) {
        *error = QStringLiteral("id is missing or not a request id");
        return false;
    }
    if (!deadline.isValid()) {
        *error = QStringLiteral("deadline is missing or not a time");
        return false;
    }
    if (!tool.isString() || !arguments.isObject()) {
        *error = QStringLiteral("tool must be a string and arguments an object");
        return false;
    }
    request->id = id;
    request->deadline = deadline.toUTC();
    request->tool = tool.toString();
    request->arguments = arguments.toObject();
    return true;
}

Mailbox::Mailbox(const QString &root, const QJsonObject &program, qint64 pid, const QDateTime &started)
    : m_root(QDir::cleanPath(root)), m_program(program), m_pid(pid), m_started(utc(started))
{
}

QString Mailbox::presencePath() const
{
    return m_root + QStringLiteral("/presence/daz-%1.json").arg(m_pid);
}

QString Mailbox::inboxPath() const
{
    return m_root + QStringLiteral("/inbox/daz-%1").arg(m_pid);
}

QString Mailbox::resultsDir(const QString &id) const
{
    return m_root + QStringLiteral("/results/") + id;
}

bool Mailbox::writePresence(const QDateTime &now, bool busy, const QStringList &tools, const QJsonObject &reason)
{
    if (!QDir().mkpath(inboxPath())) {
        m_error = QStringLiteral("cannot create folder %1").arg(inboxPath());
        return false;
    }
    QStringList sorted = tools;
    sorted.sort();
    QJsonObject o;
    o.insert(QStringLiteral("format"), QLatin1String(kFormat));
    o.insert(QStringLiteral("format_version"), QLatin1String(kVersion));
    o.insert(QStringLiteral("program"), m_program);
    o.insert(QStringLiteral("pid"), m_pid);
    o.insert(QStringLiteral("started"), m_started);
    o.insert(QStringLiteral("updated"), utc(now));
    o.insert(QStringLiteral("busy"), busy);
    const QJsonObject why = busy ? clipReason(reason) : QJsonObject();
    o.insert(QStringLiteral("busy_reason"), why.isEmpty() ? QJsonValue(QJsonValue::Null) : QJsonValue(why));
    o.insert(QStringLiteral("tools"), QJsonArray::fromStringList(sorted));
    return writeJson(presencePath(), o);
}

void Mailbox::removePresence() const
{
    QFile::remove(presencePath());
    QDir().rmdir(inboxPath());  // only when empty: requests left there are swept by the server (M14)
}

QStringList Mailbox::pending() const
{
    struct Entry {
        QDateTime time;
        QString name;
        QString path;
    };
    QList<Entry> found;
    const QDir inbox(inboxPath());
    QSet<QString> claimed;
    for (const QString &marker : inbox.entryList({QStringLiteral("*") + QLatin1String(kClaim)}, QDir::Files)) {
        claimed.insert(requestIdOf(marker));
    }
    for (const QFileInfo &info : inbox.entryInfoList({QStringLiteral("*.json")}, QDir::Files)) {
        const QString name = info.fileName();
        const QString id = name.chopped(5);
        if (!name.endsWith(QLatin1String(".json")) || !isRequestId(id) || claimed.contains(id)) {
            continue;
        }
        found.append({info.lastModified().toUTC(), name, info.absoluteFilePath()});
    }
    std::sort(found.begin(), found.end(), [](const Entry &a, const Entry &b) {
        return a.time != b.time ? a.time < b.time : a.name < b.name;
    });
    QStringList out;
    for (const Entry &e : found) {
        out.append(e.path);
    }
    return out;
}

bool Mailbox::writeReply(const QString &id, const QJsonArray &content, const QJsonObject &error, double seconds,
                         const QDateTime &now) const
{
    if (!isRequestId(id)) {
        m_error = QStringLiteral("not a request id: %1").arg(id);
        return false;
    }
    QJsonObject o;
    o.insert(QStringLiteral("format"), QLatin1String(kFormat));
    o.insert(QStringLiteral("format_version"), QLatin1String(kVersion));
    o.insert(QStringLiteral("id"), id);
    o.insert(QStringLiteral("created"), utc(now));
    o.insert(QStringLiteral("program"), m_program);
    o.insert(QStringLiteral("pid"), m_pid);
    o.insert(QStringLiteral("ok"), error.isEmpty());
    o.insert(QStringLiteral("content"), error.isEmpty() ? content : QJsonArray());
    o.insert(QStringLiteral("error"), error.isEmpty() ? QJsonValue(QJsonValue::Null) : QJsonValue(error));
    o.insert(QStringLiteral("seconds"), seconds);
    return writeJson(m_root + QStringLiteral("/replies/") + id + QStringLiteral(".json"), o);
}

bool Mailbox::writeJson(const QString &path, const QJsonObject &object) const
{
    const QFileInfo info(path);
    if (!QDir().mkpath(info.absolutePath())) {
        m_error = QStringLiteral("cannot create folder %1").arg(info.absolutePath());
        return false;
    }
    // M2: readers only take *.json: write <name>.tmp, then rename it over the old file
    const QString tmp = path + QStringLiteral(".tmp");
    QFile file(tmp);
    const QByteArray data = QJsonDocument(object).toJson(QJsonDocument::Compact);
    if (!file.open(QIODevice::WriteOnly | QIODevice::Truncate) || file.write(data) != data.size() || !file.flush()) {
        m_error = QStringLiteral("cannot write %1: %2").arg(tmp, file.errorString());
        file.close();
        QFile::remove(tmp);
        return false;
    }
    file.close();
    const std::filesystem::path from(tmp.toStdWString());
    const std::filesystem::path to(path.toStdWString());
    std::error_code ec;
    std::filesystem::rename(from, to, ec);
    for (int delay : kRetryDelaysMs) {
        if (!ec) {
            break;
        }
        QThread::msleep(delay);
        ec.clear();
        std::filesystem::rename(from, to, ec);
    }
    if (ec) {
        m_error = QStringLiteral("cannot rename %1: %2").arg(tmp, QString::fromStdString(ec.message()));
        QFile::remove(tmp);
        return false;
    }
    return true;
}

}  // namespace dbmcp
