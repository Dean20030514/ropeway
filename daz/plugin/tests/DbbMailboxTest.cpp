// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// Unit test of the plugin's mailbox core (daz/plugin/src/DbbMailbox.*), the same cases as tests/test_mailbox.py.
// Run by cargo xtask build-daz-plugin. With DBB_MAILBOX_SAMPLES set it also leaves one presence and one reply there,
// which the build script checks with the Python validator (src/dbb_format/schema.py, SPEC.md rule 15).
#include "DbbMailbox.h"

#include <QDir>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTemporaryDir>
#include <QTimeZone>
#include <QtTest>

#include <atomic>
#include <thread>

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

void writeFile(const QString &path, const QByteArray &data, const QDateTime &mtime = QDateTime())
{
    QDir().mkpath(QFileInfo(path).absolutePath());
    QFile f(path);
    QVERIFY(f.open(QIODevice::WriteOnly));
    f.write(data);
    QVERIFY(f.flush());  // a later flush would move the file time again
    if (mtime.isValid()) {
        QVERIFY(f.setFileTime(mtime, QFileDevice::FileModificationTime));
    }
}

}  // namespace

class DbbMailboxTest : public QObject
{
    Q_OBJECT

private slots:
    void utcFormat()
    {
        const QDateTime t = QDateTime::fromMSecsSinceEpoch(1796476530592LL, QTimeZone::UTC);
        QCOMPARE(utc(t), QStringLiteral("2026-12-05T13:15:30.592Z"));
        QCOMPARE(utc(t.toTimeZone(QTimeZone::fromSecondsAheadOfUtc(8 * 3600))), QStringLiteral("2026-12-05T13:15:30.592Z"));
    }

    void defaultRootFromEnvironment()
    {
        QTemporaryDir dir;
        const QByteArray saved = qgetenv(kEnv);
        qputenv(kEnv, dir.path().toUtf8());
        QCOMPARE(defaultRoot(), QDir::cleanPath(dir.path()));
        qunsetenv(kEnv);
        QCOMPARE(defaultRoot(), QDir::cleanPath(QDir::tempPath() + "/DazBlenderBridge/mailbox"));
        if (!saved.isEmpty()) {
            qputenv(kEnv, saved);
        }
    }

    void requestIds()
    {
        QVERIFY(isRequestId("20261205T134235-blender-ed91e347"));
        QVERIFY(!isRequestId("not a request!"));
        QVERIFY(!isRequestId("a/b"));
        QVERIFY(!isRequestId(".."));
        QVERIFY(!isRequestId(""));
        QCOMPARE(requestIdOf("C:/m/to-daz/20261205T000000-blender-0a.claim"), QStringLiteral("20261205T000000-blender-0a"));
        QCOMPARE(requestIdOf("C:/m/to-daz/20261205T000000-blender-0a.json"), QStringLiteral("20261205T000000-blender-0a"));
        QCOMPARE(markerPath("C:/m/to-daz/20261205T000000-blender-0a.json"), QStringLiteral("C:/m/to-daz/20261205T000000-blender-0a.claim"));
    }

    void presence()
    {
        QTemporaryDir dir;
        const QDateTime start = QDateTime::currentDateTimeUtc();
        Mailbox mb(dir.path(), kProgram, 4242, start);
        QVERIFY2(mb.writePresence(start), qPrintable(mb.lastError()));
        QVERIFY(mb.writePresence(start.addMSecs(5000)));  // rewritten over the old one
        const QJsonObject p = readJson(dir.path() + "/presence/daz-4242.json");
        QCOMPARE(p.value("format").toString(), QStringLiteral("dazblender-mailbox"));
        QCOMPARE(p.value("format_version").toString(), QStringLiteral("0.2"));
        QCOMPARE(p.value("pid").toInteger(), qint64(4242));
        QCOMPARE(p.value("started").toString(), utc(start));
        QCOMPARE(p.value("updated").toString(), utc(start.addMSecs(5000)));
        QCOMPARE(p.value("actions").toArray(), QJsonArray{"import_package"});
        QCOMPARE(p.value("program").toObject(), kProgram);
        QCOMPARE(QDir(dir.path() + "/presence").entryList(QDir::Files), QStringList{"daz-4242.json"});  // no .tmp left
        QVERIFY(mb.removePresence());
        QVERIFY(!QFile::exists(mb.presencePath()));
    }

    void pendingOrderAgeAndNames()
    {
        QTemporaryDir dir;
        const QDateTime now = QDateTime::currentDateTimeUtc();
        const QString inbox = dir.path() + "/to-daz/";
        writeFile(inbox + "20261205T000002-blender-bbbb.json", "{}", now.addSecs(-60));
        writeFile(inbox + "20261205T000001-blender-aaaa.json", "{}", now.addSecs(-120));
        writeFile(inbox + "20261205T000003-blender-cccc.json", "{}", now.addSecs(-60));      // same time: by name
        writeFile(inbox + "20261101T000000-blender-0e0e.json", "{}", now.addDays(-2));       // older than a day
        writeFile(inbox + "not a request!.json", "{}", now);                                 // not an id
        writeFile(inbox + "20261205T000004-blender-dddd.json", "{}", now);                   // claimed: its marker
        writeFile(inbox + "20261205T000004-blender-dddd.claim", "", now);
        writeFile(inbox + "20261205T000006-blender-ffff.claim", "", now);                    // a marker alone
        writeFile(inbox + "20261205T000005-blender-eeee.json.tmp", "{}", now);               // being written
        const Mailbox mb(dir.path(), kProgram, 1, now);
        QStringList names;
        for (const QString &p : mb.pending(now)) {
            names.append(QFileInfo(p).fileName());
        }
        QCOMPARE(names, (QStringList{"20261205T000001-blender-aaaa.json", "20261205T000002-blender-bbbb.json",
                                     "20261205T000003-blender-cccc.json"}));
        QCOMPARE(Mailbox(dir.path() + "/nowhere", kProgram, 1, now).pending(now), QStringList());
    }

    void claimOnce()
    {
        QTemporaryDir dir;
        const QString path = dir.path() + "/to-daz/20261205T000001-blender-aaaa.json";
        const QString marker = dir.path() + "/to-daz/20261205T000001-blender-aaaa.claim";
        writeFile(path, "{\"id\": 1}");
        QCOMPARE(claim(path), path);  // the request stays in place while it is handled
        QVERIFY(QFile::exists(path) && QFile::exists(marker));
        QCOMPARE(claim(path), QString());  // a second receiver loses
        QCOMPARE(readJson(path).value("id").toInt(), 1);
        finish(path);  // after the reply
        QCOMPARE(QDir(dir.path() + "/to-daz").entryList(QDir::Files), QStringList());
        QCOMPARE(claim(path), QString());  // handled: gone, and the failed claim leaves no marker
        QCOMPARE(QDir(dir.path() + "/to-daz").entryList(QDir::Files), QStringList());
        // a marker left behind (a program ended while holding it) keeps the request claimed: never run twice
        writeFile(path, "{\"id\": 2}");
        writeFile(marker, "");
        QCOMPARE(claim(path), QString());
        QVERIFY(QFile::exists(path));
    }

    // Two receivers claim one request at the same moment, many times: exactly one may win each time (tests/test_mailbox.py
    // race(); a rename-based claim let both win in most trials on Windows).
    void claimRace()
    {
        QTemporaryDir dir;
        const QString inbox = dir.path() + "/to-daz/";
        constexpr int kTrials = 1000;
        int both = 0;
        int neither = 0;
        for (int i = 0; i < kTrials; ++i) {
            const QString path = inbox + QStringLiteral("20261205T000000-race-%1.json").arg(i, 5, 10, QLatin1Char('0'));
            writeFile(path, "{}");
            std::atomic<int> ready{0};
            std::atomic<bool> go{false};
            bool won[2] = {false, false};
            auto racer = [&](int slot) {
                ready.fetch_add(1);
                while (!go.load()) {
                }
                won[slot] = !claim(path).isEmpty();
            };
            std::thread a(racer, 0);
            std::thread b(racer, 1);
            while (ready.load() < 2) {
            }
            go.store(true);
            a.join();
            b.join();
            both += won[0] && won[1];
            neither += !won[0] && !won[1];
        }
        QVERIFY2(both == 0 && neither == 0,
                 qPrintable(QStringLiteral("two receivers at once, %1 trials: both claimed %2, neither %3")
                                .arg(kTrials).arg(both).arg(neither)));
    }

    void reply()
    {
        QTemporaryDir dir;
        const QDateTime now = QDateTime::currentDateTimeUtc();
        const Mailbox mb(dir.path(), kProgram, 1, now);
        QVERIFY(mb.writeReply("20261205T000001-blender-aaaa", false, "Load from Blender.dsa not found", {"w1"}, 0.25, now));
        const QJsonObject r = readJson(dir.path() + "/replies/20261205T000001-blender-aaaa.json");
        QCOMPARE(r.value("id").toString(), QStringLiteral("20261205T000001-blender-aaaa"));
        QCOMPARE(r.value("ok").toBool(true), false);
        QCOMPARE(r.value("message").toString(), QStringLiteral("Load from Blender.dsa not found"));
        QCOMPARE(r.value("warnings").toArray(), QJsonArray{"w1"});
        QCOMPARE(r.value("seconds").toDouble(), 0.25);
        QCOMPARE(r.value("sender").toObject(), kProgram);
        QVERIFY(!mb.writeReply("../escape", true, "x", {}, 0, now));
    }

    void samplesForTheValidator()
    {
        const QString out = qEnvironmentVariable("DBB_MAILBOX_SAMPLES");
        if (out.isEmpty()) {
            QSKIP("DBB_MAILBOX_SAMPLES not set");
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
