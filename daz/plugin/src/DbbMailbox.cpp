#include "DbbMailbox.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QRegularExpression>

#include <algorithm>
#include <filesystem>
#include <system_error>

#ifdef Q_OS_WIN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <unistd.h>
#endif

namespace dbb {

QString utc(const QDateTime &time)
{
    return time.toUTC().toString(QStringLiteral("yyyy-MM-dd'T'HH:mm:ss.zzz'Z'"));
}

QString defaultRoot()
{
    const QString env = qEnvironmentVariable(kEnv);
    if (!env.isEmpty()) {
        return QDir::cleanPath(QDir(env).absolutePath());
    }
    return QDir::cleanPath(QDir::tempPath() + QStringLiteral("/DazBlenderBridge/mailbox"));
}

bool isRequestId(const QString &id)
{
    static const QRegularExpression pattern(QStringLiteral("^[A-Za-z0-9_.-]+$"));
    return id != QLatin1String(".") && id != QLatin1String("..") && pattern.match(id).hasMatch();
}

QString requestIdOf(const QString &path)
{
    QString name = QFileInfo(path).fileName();
    if (name.endsWith(QLatin1String(kClaimed))) {
        name.chop(int(qstrlen(kClaimed)));
    }
    if (name.endsWith(QLatin1String(".json"))) {
        name.chop(5);
    }
    return name;
}

QString claim(const QString &requestPath)
{
    const QString target = requestPath + QLatin1String(kClaimed);
#ifdef Q_OS_WIN
    // flags 0: fails when the source is gone or the target exists (QFile::rename would fall back to copying)
    const std::wstring from = QDir::toNativeSeparators(requestPath).toStdWString();
    const std::wstring to = QDir::toNativeSeparators(target).toStdWString();
    const bool ok = MoveFileExW(from.c_str(), to.c_str(), 0) != 0;
#else
    // link() refuses an existing target, so only one receiver gets past it
    const QByteArray from = QFile::encodeName(requestPath);
    const QByteArray to = QFile::encodeName(target);
    const bool ok = ::link(from.constData(), to.constData()) == 0 && ::unlink(from.constData()) == 0;
#endif
    return ok ? target : QString();
}

Mailbox::Mailbox(const QString &root, const QJsonObject &program, qint64 pid, const QDateTime &started)
    : m_root(QDir::cleanPath(root)), m_program(program), m_pid(pid), m_started(utc(started))
{
}

QString Mailbox::presencePath() const
{
    return m_root + QStringLiteral("/presence/daz-%1.json").arg(m_pid);
}

bool Mailbox::writePresence(const QDateTime &now)
{
    QJsonObject o;
    o.insert(QStringLiteral("format"), QLatin1String(kFormat));
    o.insert(QStringLiteral("format_version"), QLatin1String(kVersion));
    o.insert(QStringLiteral("program"), m_program);
    o.insert(QStringLiteral("pid"), m_pid);
    o.insert(QStringLiteral("started"), m_started);
    o.insert(QStringLiteral("updated"), utc(now));
    o.insert(QStringLiteral("actions"), QJsonArray{QStringLiteral("import_package")});
    return writeJson(presencePath(), o);
}

bool Mailbox::removePresence() const
{
    return QFile::remove(presencePath());
}

QStringList Mailbox::pending(const QDateTime &now) const
{
    struct Entry {
        QDateTime time;
        QString name;
        QString path;
    };
    QList<Entry> found;
    const QDir inbox(m_root + QStringLiteral("/to-daz"));
    const QFileInfoList files = inbox.entryInfoList({QStringLiteral("*.json")}, QDir::Files);
    for (const QFileInfo &info : files) {
        const QString name = info.fileName();
        if (!name.endsWith(QLatin1String(".json")) || !isRequestId(name.chopped(5))) {
            continue;
        }
        const QDateTime time = info.lastModified().toUTC();
        if (!time.isValid() || time.msecsTo(now.toUTC()) > kMaxAgeMs) {
            continue;
        }
        found.append({time, name, info.absoluteFilePath()});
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

bool Mailbox::writeReply(const QString &id, bool ok, const QString &message, const QStringList &warnings,
                         double seconds, const QDateTime &now) const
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
    o.insert(QStringLiteral("sender"), m_program);
    o.insert(QStringLiteral("ok"), ok);
    o.insert(QStringLiteral("message"), message);
    o.insert(QStringLiteral("warnings"), QJsonArray::fromStringList(warnings));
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
    // readers only take *.json: write <name>.tmp, then rename it over the old file
    const QString tmp = path + QStringLiteral(".tmp");
    QFile file(tmp);
    const QByteArray data = QJsonDocument(object).toJson(QJsonDocument::Indented);
    if (!file.open(QIODevice::WriteOnly | QIODevice::Truncate) || file.write(data) != data.size() || !file.flush()) {
        m_error = QStringLiteral("cannot write %1: %2").arg(tmp, file.errorString());
        file.close();
        QFile::remove(tmp);
        return false;
    }
    file.close();
    std::error_code ec;
    std::filesystem::rename(std::filesystem::path(tmp.toStdWString()), std::filesystem::path(path.toStdWString()), ec);
    if (ec) {
        m_error = QStringLiteral("cannot rename %1: %2").arg(tmp, QString::fromStdString(ec.message()));
        QFile::remove(tmp);
        return false;
    }
    return true;
}

}  // namespace dbb
