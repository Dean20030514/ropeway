// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// The plugin's mailbox through its Qt wrapper (daz/plugin/src/DbbMailbox.h): each function of the Rust library's C
// interface once, with a non-ASCII folder, and where Qt computed a value before the library did (cleaned folders, the
// default folder, times) the library's value against Qt's. The rules themselves are tested in daz/plugin/mailbox. Run
// by cargo xtask build-daz-plugin. With ROPEWAY_MAILBOX_SAMPLES set it also leaves one presence and one reply there,
// which the build checks with the validator (crates/dbb-format/src/schema.rs, SPEC.md rule 15).
#include "DbbMailbox.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTemporaryDir>
#include <QtTest>

using namespace dbb;

namespace {

const QJsonObject kProgram{{"app", "DAZ Studio"}, {"app_version", "6.26.2026.30901"}, {"plugin_version", "0.1.0"}};

QJsonObject readJson(const QString &path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly)) {
        return {};
    }
    return QJsonDocument::fromJson(f.readAll()).object();
}

QString qtUtc(const QDateTime &time)
{
    return time.toUTC().toString(QStringLiteral("yyyy-MM-dd'T'HH:mm:ss.zzz'Z'"));
}

}  // namespace

class DbbMailboxTest : public QObject
{
    Q_OBJECT

private slots:
    void everyFunction()
    {
        QTemporaryDir dir;
        const QString root = dir.path() + QStringLiteral("/\u4fe1\u7bb1 \u00e4");
        const QDateTime started = QDateTime::currentDateTimeUtc().addSecs(-10);
        const QDateTime now = QDateTime::currentDateTimeUtc();
        Mailbox mb(root, kProgram, 4242, started);
        QCOMPARE(mb.root(), QDir::cleanPath(root));

        QVERIFY2(mb.writePresence(now), qPrintable(mb.lastError()));
        const QJsonObject p = readJson(root + "/presence/daz-4242.json");
        QCOMPARE(p.value("format").toString(), QStringLiteral("dazblender-mailbox"));
        QCOMPARE(p.value("pid").toInteger(), 4242);
        QCOMPARE(p.value("started").toString(), qtUtc(started));
        QCOMPARE(p.value("updated").toString(), qtUtc(now));
        QCOMPARE(p.value("program").toObject(), kProgram);
        QCOMPARE(p.value("actions").toArray(), QJsonArray{"import_package"});

        const QString id = QStringLiteral("20261205T000001-blender-aaaa");
        const QString request = root + "/to-daz/" + id + ".json";
        QVERIFY(QDir().mkpath(root + "/to-daz"));
        QFile f(request);
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write("{}");
        f.close();
        const QStringList pending = mb.pending(QDateTime::currentDateTimeUtc());
        QCOMPARE(pending, QStringList{QFileInfo(request).absoluteFilePath()});
        QCOMPARE(requestIdOf(pending.first()), id);
        QCOMPARE(claim(pending.first()), pending.first());
        QCOMPARE(claim(pending.first()), QString());  // a second receiver loses
        QVERIFY(mb.pending(QDateTime::currentDateTimeUtc()).isEmpty());

        QVERIFY(mb.writeReply(id, false, QStringLiteral("n\u00f6"), {"w1", QStringLiteral("w2 \u00fc")}, 0.25, now));
        const QJsonObject r = readJson(root + "/replies/" + id + ".json");
        QCOMPARE(r.value("id").toString(), id);
        QCOMPARE(r.value("created").toString(), qtUtc(now));
        QCOMPARE(r.value("ok").toBool(true), false);
        QCOMPARE(r.value("message").toString(), QStringLiteral("n\u00f6"));
        QCOMPARE(r.value("warnings").toArray(), (QJsonArray{"w1", QStringLiteral("w2 \u00fc")}));
        QCOMPARE(r.value("seconds").toDouble(), 0.25);
        QCOMPARE(r.value("sender").toObject(), kProgram);
        QVERIFY(!mb.writeReply("../escape", true, "x", {}, 0, now));
        QCOMPARE(mb.lastError(), QStringLiteral("not a request id: ../escape"));

        finish(pending.first());
        QVERIFY(QDir(root + "/to-daz").entryList(QDir::Files).isEmpty());
        QVERIFY(mb.removePresence());
        QVERIFY(!QFileInfo::exists(root + "/presence/daz-4242.json"));
        QVERIFY(!mb.removePresence());

        DbbString none{nullptr, 0};
        QCOMPARE(dbb_take_panic(&none), 0);  // nothing panicked
    }

    // DbbPlugin compares root() with QDir::cleanPath of the setting: the two must agree
    void rootsAsQtCleansThem()
    {
        const QStringList roots{QStringLiteral("C:/a/./b/../c//"), QStringLiteral("C:\\x\\y\\"),
                                QStringLiteral("//server/share/x/"), QDir::tempPath() + "/DazBlenderBridge/mailbox",
                                QDir::tempPath() + QStringLiteral("/\u4fe1\u7bb1/../\u4fe1\u7bb1 \u00e4/")};
        for (const QString &root : roots) {
            QCOMPARE(Mailbox(root, kProgram, 1, QDateTime::currentDateTimeUtc()).root(), QDir::cleanPath(root));
        }
    }

    // Blender's side finds the folder in the same place: the one Qt found before
    void defaultRootAsQtFindsIt()
    {
        const QByteArray saved = qgetenv("DBB_MAILBOX");
        const bool wasSet = qEnvironmentVariableIsSet("DBB_MAILBOX");
        qunsetenv("DBB_MAILBOX");
        QCOMPARE(defaultRoot(), QDir::cleanPath(QDir::tempPath() + "/DazBlenderBridge/mailbox"));
        QTemporaryDir dir;
        const QString set = dir.path() + QStringLiteral("/env/../mailbox");  // ASCII: qputenv takes the ANSI code page
        qputenv("DBB_MAILBOX", QDir::toNativeSeparators(set).toLocal8Bit());
        QCOMPARE(defaultRoot(), QDir::cleanPath(QDir(set).absolutePath()));
        if (wasSet) {
            qputenv("DBB_MAILBOX", saved);
        } else {
            qunsetenv("DBB_MAILBOX");
        }
    }

    void samplesForTheValidator()
    {
        const QString out = qEnvironmentVariable("ROPEWAY_MAILBOX_SAMPLES");
        if (out.isEmpty()) {
            QSKIP("ROPEWAY_MAILBOX_SAMPLES not set");
        }
        const QDateTime now = QDateTime::currentDateTimeUtc();
        Mailbox mb(out, kProgram, QCoreApplication::applicationPid(), now);
        QVERIFY(mb.writePresence(now));
        QVERIFY(mb.writeReply("20261205T000001-blender-aaaa", true, QStringLiteral("Daz Studio loaded morph \u00e4"),
                              {}, 1.5, now));
    }
};

QTEST_GUILESS_MAIN(DbbMailboxTest)
#include "DbbMailboxTest.moc"
