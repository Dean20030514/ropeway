// Unit test of the plugin's mailbox core (daz/plugin/src/DbbMailbox.*), the same cases as tests/test_mailbox.py.
// Run by tools/build_daz_plugin.py. With DBB_MAILBOX_SAMPLES set it also leaves one presence and one reply there,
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
        QCOMPARE(requestIdOf("C:/m/to-daz/20261205T000000-blender-0a.json.claimed"), QStringLiteral("20261205T000000-blender-0a"));
        QCOMPARE(requestIdOf("C:/m/to-daz/20261205T000000-blender-0a.json"), QStringLiteral("20261205T000000-blender-0a"));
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
        QCOMPARE(p.value("format_version").toString(), QStringLiteral("0.1"));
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
        writeFile(inbox + "20261205T000004-blender-dddd.json.claimed", "{}", now);           // claimed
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
        writeFile(path, "{\"id\": 1}");
        const QString claimed = claim(path);
        QCOMPARE(claimed, path + ".claimed");
        QVERIFY(!QFile::exists(path));
        QCOMPARE(claim(path), QString());  // a second receiver loses
        // a leftover claimed file is never replaced: the request stays for later
        writeFile(path, "{\"id\": 2}");
        QCOMPARE(claim(path), QString());
        QVERIFY(QFile::exists(path));
        QCOMPARE(readJson(claimed).value("id").toInt(), 1);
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
