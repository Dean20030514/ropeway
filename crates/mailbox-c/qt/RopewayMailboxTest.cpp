// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

// The mailbox library through its Qt wrapper, built as the plugins build it: every function once, texts beyond ASCII
// both ways. The rules themselves are tested in crates/mailbox. Run by cargo xtask build-daz-plugin.
#include "RopewayMailbox.h"

#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QTemporaryDir>
#include <QtTest>

using namespace ropeway;

namespace {

const QJsonObject kProgram{{"app", "DAZ Studio"}, {"app_version", "6.26.2026.30901"}, {"plugin_version", "0.4.0"}};
const QString kChinese = QStringLiteral("\u4fe1\u7bb1 \u00e4");  // written as codes: this file is ASCII

QJsonObject readJson(const QString &path)
{
    QFile f(path);
    return f.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(f.readAll()).object() : QJsonObject();
}

void writeJson(const QString &path, const QJsonObject &object)
{
    QVERIFY(QDir().mkpath(QFileInfo(path).absolutePath()));
    QFile f(path);
    QVERIFY(f.open(QIODevice::WriteOnly));
    f.write(QJsonDocument(object).toJson(QJsonDocument::Compact));
}

QJsonObject requestJson(const QString &id, const QJsonObject &more)
{
    QJsonObject o{{"format", "ropeway-mailbox"}, {"format_version", "0.1"}, {"id", id},
                  {"created", "2026-12-05T00:00:01.000Z"},
                  {"sender", QJsonObject{{"app", "Blender"}, {"app_version", "5.3.0"}, {"plugin_version", "0.4.0"}}}};
    for (auto it = more.begin(); it != more.end(); ++it) {
        o.insert(it.key(), it.value());
    }
    return o;
}

}  // namespace

class RopewayMailboxTest : public QObject
{
    Q_OBJECT

private slots:
    void toolCall()
    {
        QTemporaryDir dir;
        const QString root = dir.path() + QLatin1Char('/') + kChinese;
        QString error;
        auto listener = Listener::start({root, kProgram, QStringList{"render_image", "get_app_info"}}, 77, &error);
        QVERIFY2(listener, qPrintable(error));
        QCOMPARE(listener->root(), QDir::cleanPath(root));
        QTRY_VERIFY(listener->isWritten());
        const QString presence = root + "/presence/daz-77.json";
        QCOMPARE(readJson(presence).value("tools").toArray(), (QJsonArray{"get_app_info", "render_image"}));
        QCOMPARE(readJson(presence).value("program").toObject(), kProgram);
        QVERIFY(!listener->next());

        const QJsonObject reason{{"kind", "dialog"}, {"title", kChinese}};
        listener->setBusy(reason);
        QTRY_COMPARE(readJson(presence).value("busy_reason").toObject(), reason);
        listener->setBusy({});
        QTRY_VERIFY(!readJson(presence).value("busy").toBool(true));

        const QString id = QStringLiteral("20261205T000001-aaaa");
        writeJson(root + "/inbox/daz-77/" + id + ".json",
                  requestJson(id, {{"action", "run_tool"}, {"tool", "render_image"}, {"arguments", QJsonObject{{"node", kChinese}}},
                                   {"deadline", QDateTime::currentDateTimeUtc().addSecs(60).toString(Qt::ISODateWithMs)}}));
        const auto request = listener->next();
        QVERIFY(request);
        QCOMPARE(request->id, id);
        QCOMPARE(request->tool, QStringLiteral("render_image"));
        QCOMPARE(QJsonDocument::fromJson(request->arguments.toUtf8()).object().value("node").toString(), kChinese);
        QCOMPARE(request->path, listener->root() + "/inbox/daz-77/" + id + ".json");
        QCOMPARE(request->resultsDir, listener->root() + "/results/" + id);
        QTRY_COMPARE(readJson(presence).value("busy_reason").toObject(),
                     (QJsonObject{{"kind", "tool"}, {"tool", "render_image"}}));
        listener->finish(toolError(QStringLiteral("disabled"), kChinese), {});
        QVERIFY(!readJson(presence).value("busy").toBool(true));  // before the reply
        const QJsonObject reply = readJson(root + "/replies/" + id + ".json");
        QCOMPARE(reply.value("error").toObject(), (QJsonObject{{"code", "disabled"}, {"message", kChinese}}));
        QVERIFY(!QFile::exists(request->path));

        QString text;
        bool warning = false;
        QVERIFY(!listener->takeNote(&text, &warning));
        writeJson(root + "/inbox/daz-77/late.json",
                  requestJson("late", {{"action", "run_tool"}, {"tool", "get_app_info"}, {"arguments", QJsonObject()},
                                       {"deadline", "2026-12-05T00:01:01.500Z"}}));
        QVERIFY(!listener->next());
        QVERIFY(listener->takeNote(&text, &warning));
        QCOMPARE(text, QStringLiteral("request late (get_app_info) dropped: its deadline passed"));
        QVERIFY(!warning);
        listener.reset();
        QVERIFY(!QFile::exists(presence));
    }

    void package()
    {
        QTemporaryDir dir;
        QString error;
        auto listener = Listener::start({dir.path(), kProgram, std::nullopt, true, QStringLiteral("packages")}, 77, &error);
        QVERIFY2(listener, qPrintable(error));
        QTRY_VERIFY(listener->isWritten());
        const QString presence = dir.path() + "/presence/daz-77-packages.json";
        QCOMPARE(readJson(presence).value("actions").toArray(), QJsonArray{"import_package"});
        const QString id = QStringLiteral("20261205T000001-blender-aaaa");
        const QString path = listener->root() + "/inbox/daz/" + id + ".json";
        writeJson(path, requestJson(id, {{"action", "import_package"}, {"manifest", "C:/x/manifest.json"}, {"options", QJsonObject()}}));
        const auto request = listener->next();
        QVERIFY(request);
        QCOMPARE(request->path, path);
        QVERIFY(request->tool.isEmpty());
        QVERIFY(QFile::exists(path) && QFile::exists(path.chopped(5) + ".claim"));
        listener->finish({}, {});  // the script answered it
        QVERIFY(!QFile::exists(path) && !QFile::exists(path.chopped(5) + ".claim"));
        QVERIFY(!QFile::exists(dir.path() + "/replies/" + id + ".json"));
    }

    void whatCannotListen()
    {
        QString error;
        QVERIFY(!Listener::start({QDir::tempPath(), kProgram, QStringList(), false, QStringLiteral("NO")}, 77, &error));
        QCOMPARE(error, QStringLiteral("part must be 1 to 20 lower-case letters, not \"NO\""));
    }
};

QTEST_GUILESS_MAIN(RopewayMailboxTest)
#include "RopewayMailboxTest.moc"
