// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

// Unit test of the plugin's mailbox core (daz/plugin/src/DbmcpMailbox.*), the cases of tests/test_mailbox.py that
// apply to a listener. Run by cargo xtask build-daz-plugin. With ROPEWAY_MAILBOX_SAMPLES set it also leaves a presence and
// replies there, which the build script checks with the Python validator (src/dbmcp/records.py).
// Adapted from DazBlenderBridge daz/plugin/tests/DbbMailboxTest.cpp (same author, GPL-3.0-or-later).
#include "DbmcpMailbox.h"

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

using namespace dbmcp;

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

QByteArray requestJson(const QJsonObject &changes = {}, const QStringList &drop = {})
{
    QJsonObject o{{"format", "dazblender-mcp-mailbox"}, {"format_version", "0.1"}, {"id", "20261205T000001-a1b2"},
                  {"created", "2026-12-05T00:00:01.000Z"}, {"deadline", "2026-12-05T00:01:01.500Z"},
                  {"sender", QJsonObject{{"app", "DazBlenderMCP"}, {"app_version", "0.1.0"}, {"plugin_version", "0.1.0"}}},
                  {"sender_pid", 7}, {"tool", "get_node_details"}, {"arguments", QJsonObject{{"node", "Genesis 9"}}}};
    for (auto it = changes.begin(); it != changes.end(); ++it) {
        o.insert(it.key(), it.value());
    }
    for (const QString &key : drop) {
        o.remove(key);
    }
    return QJsonDocument(o).toJson(QJsonDocument::Compact);
}

}  // namespace

class DbmcpMailboxTest : public QObject
{
    Q_OBJECT

private slots:
    void utcFormat()
    {
        const QDateTime t = QDateTime::fromMSecsSinceEpoch(1796476530592LL, QTimeZone::UTC);
        QCOMPARE(utc(t), QStringLiteral("2026-12-05T13:15:30.592Z"));
        QCOMPARE(utc(t.toTimeZone(QTimeZone::fromSecondsAheadOfUtc(8 * 3600))), QStringLiteral("2026-12-05T13:15:30.592Z"));
    }

    // rule M1
    void defaultRootFromEnvironment()
    {
        QTemporaryDir dir;
        const QByteArray saved = qgetenv(kEnv);
        qputenv(kEnv, dir.path().toUtf8());
        QCOMPARE(defaultRoot(), QDir::cleanPath(dir.path()));
        qunsetenv(kEnv);
        QCOMPARE(defaultRoot(), QDir::cleanPath(QDir::homePath() + "/.dazblendermcp/mailbox"));
        if (!saved.isEmpty()) {
            qputenv(kEnv, saved);
        }
    }

    // rules M3, M5
    void namesAndVersions()
    {
        QVERIFY(isRequestId("20261205T134235-0a1b2c3d"));
        QVERIFY(!isRequestId("not a request!"));
        QVERIFY(!isRequestId("a/b"));
        QVERIFY(!isRequestId(".."));
        QVERIFY(!isRequestId(""));
        QVERIFY(!isRequestId(QString(101, QLatin1Char('a'))));
        QVERIFY(isResultName("viewport.jpg"));
        QVERIFY(!isResultName(".hidden"));
        QVERIFY(!isResultName("../x.png"));
        QVERIFY(isReadableVersion("0.1"));
        QVERIFY(!isReadableVersion("0.2"));
        QVERIFY(!isReadableVersion("1.1"));
        QVERIFY(!isReadableVersion("0.1.0"));
        QCOMPARE(requestIdOf("C:/m/inbox/daz-1/20261205T000000-0a.claim"), QStringLiteral("20261205T000000-0a"));
        QCOMPARE(requestIdOf("C:/m/inbox/daz-1/20261205T000000-0a.json"), QStringLiteral("20261205T000000-0a"));
        QCOMPARE(markerPath("C:/m/inbox/daz-1/20261205T000000-0a.json"),
                 QStringLiteral("C:/m/inbox/daz-1/20261205T000000-0a.claim"));
    }

    // rule M6
    void presence()
    {
        QTemporaryDir dir;
        const QDateTime start = QDateTime::currentDateTimeUtc();
        Mailbox mb(dir.path(), kProgram, 4242, start);
        QVERIFY2(mb.writePresence(start, false, {"get_scene_summary", "get_app_info"}), qPrintable(mb.lastError()));
        QVERIFY(mb.writePresence(start.addMSecs(5000), true, {"get_scene_summary", "get_app_info"}));  // over the old one
        const QJsonObject p = readJson(dir.path() + "/presence/daz-4242.json");
        QCOMPARE(p.value("format").toString(), QStringLiteral("dazblender-mcp-mailbox"));
        QCOMPARE(p.value("format_version").toString(), QStringLiteral("0.1"));
        QCOMPARE(p.value("pid").toInteger(), qint64(4242));
        QCOMPARE(p.value("started").toString(), utc(start));
        QCOMPARE(p.value("updated").toString(), utc(start.addMSecs(5000)));
        QCOMPARE(p.value("busy").toBool(false), true);
        QVERIFY(p.contains("busy_reason") && p.value("busy_reason").isNull());  // busy for no reason it can tell
        QCOMPARE(p.value("tools").toArray(), (QJsonArray{"get_app_info", "get_scene_summary"}));
        QCOMPARE(p.value("program").toObject(), kProgram);
        QCOMPARE(QDir(dir.path() + "/presence").entryList(QDir::Files), QStringList{"daz-4242.json"});  // no .tmp left
        QVERIFY(QDir(mb.inboxPath()).exists());
        mb.removePresence();
        QVERIFY(!QFile::exists(mb.presencePath()));
        QVERIFY(!QDir(mb.inboxPath()).exists());  // empty: removed with it
        // a request left in the inbox keeps the inbox (the server sweeps it, M14)
        QVERIFY(mb.writePresence(start, false, {}));
        writeFile(mb.inboxPath() + "/20261205T000001-a1b2.json", "{}");
        mb.removePresence();
        QVERIFY(QFile::exists(mb.inboxPath() + "/20261205T000001-a1b2.json"));
    }

    // rules M6, M13: the presence carries why the program is busy, cut to its limits, and null when it is not busy
    void presenceReason()
    {
        QTemporaryDir dir;
        const QDateTime now = QDateTime::currentDateTimeUtc();
        Mailbox mb(dir.path(), kProgram, 4242, now);
        const QJsonObject dialog{{"kind", "dialog"}, {"title", "Missing Files"},
                                 {"text", QString(600, QLatin1Char('x'))}, {"buttons", QJsonArray{"Yes", "No"}},
                                 {"class", "DzMessageBox"}};
        QVERIFY(mb.writePresence(now, true, {"get_app_info"}, dialog));
        QJsonObject p = readJson(mb.presencePath());
        const QJsonObject r = p.value("busy_reason").toObject();
        QCOMPARE(r.value("kind").toString(), QStringLiteral("dialog"));
        QCOMPARE(r.value("title").toString(), QStringLiteral("Missing Files"));
        QCOMPARE(r.value("text").toString(), QString(kReasonTextMax - 1, QLatin1Char('x')) + QChar(0x2026));
        QCOMPARE(r.value("buttons").toArray(), (QJsonArray{"Yes", "No"}));
        QVERIFY(!r.contains("class"));  // only the fields SPEC.md names
        QVERIFY(mb.writePresence(now, false, {"get_app_info"}, dialog));  // not busy: no reason
        p = readJson(mb.presencePath());
        QCOMPARE(p.value("busy").toBool(true), false);
        QVERIFY(p.contains("busy_reason") && p.value("busy_reason").isNull());
        QVERIFY(mb.writePresence(now, true, {"get_app_info"}, {{"kind", "tool"}, {"tool", "render_image"}}));
        QCOMPARE(readJson(mb.presencePath()).value("busy_reason").toObject(),
                 (QJsonObject{{"kind", "tool"}, {"tool", "render_image"}}));
    }

    // rule M13: the texts of a busy_reason
    void reasonTexts()
    {
        QCOMPARE(clipText("abc", 3), QStringLiteral("abc"));
        QCOMPARE(clipText("abcd", 3), QStringLiteral("ab") + QChar(0x2026));
        // never half a character: a pair of surrogates at the cut goes whole
        const QString emoji = QStringLiteral("\U0001F600");
        QCOMPARE(emoji.size(), 2);
        QCOMPARE(clipText("ab" + emoji + "cd", 4), QStringLiteral("ab") + QChar(0x2026));
        QCOMPARE(clipText("a" + emoji + "cd", 4), QStringLiteral("a") + emoji + QChar(0x2026));
        QCOMPARE(withoutMnemonics("&Save"), QStringLiteral("Save"));
        QCOMPARE(withoutMnemonics("Fish && Chips"), QStringLiteral("Fish & Chips"));
        QCOMPARE(withoutMnemonics("Save (&S)"), QStringLiteral("Save"));
        QCOMPARE(withoutMnemonics("Yes to &All"), QStringLiteral("Yes to All"));
        QCOMPARE(withoutMnemonics("Tom (&&Jerry)"), QStringLiteral("Tom (&Jerry)"));
        QCOMPARE(withoutMnemonics("end&"), QStringLiteral("end"));
        QJsonArray many;
        for (int i = 0; i < 12; ++i) {
            many.append(i == 0 ? QString(70, QLatin1Char('b')) : QStringLiteral("B%1").arg(i));
        }
        many.append(3);  // not a text: left out
        const QJsonObject r = clipReason({{"kind", "dialog"}, {"title", QString(250, QLatin1Char('t'))},
                                          {"buttons", many}, {"operator", "X"}});
        QCOMPARE(r.value("title").toString().size(), kReasonTitleMax);
        const QJsonArray buttons = r.value("buttons").toArray();
        QCOMPARE(buttons.size(), kReasonButtonsMax);
        QCOMPARE(buttons.at(0).toString(), QString(kReasonButtonMax - 1, QLatin1Char('b')) + QChar(0x2026));
        QVERIFY(!r.contains("operator"));  // Blender's, not written by this plugin
        QCOMPARE(clipReason({{"title", "no kind"}}), QJsonObject());
        QCOMPARE(clipReason({}), QJsonObject());
    }

    // rule M7
    void pendingOrderAndNames()
    {
        QTemporaryDir dir;
        const QDateTime now = QDateTime::currentDateTimeUtc();
        const Mailbox mb(dir.path(), kProgram, 1, now);
        const QString inbox = mb.inboxPath() + "/";
        writeFile(inbox + "20261205T000002-bbbb.json", "{}", now.addSecs(-60));
        writeFile(inbox + "20261205T000001-aaaa.json", "{}", now.addSecs(-120));
        writeFile(inbox + "20261205T000003-cccc.json", "{}", now.addSecs(-60));   // same time: by name
        writeFile(inbox + "20261101T000000-0e0e.json", "{}", now.addDays(-2));    // old: still pending (deadline decides)
        writeFile(inbox + "not a request!.json", "{}", now);                     // not an id
        writeFile(inbox + "20261205T000004-dddd.json", "{}", now);                // claimed: its marker
        writeFile(inbox + "20261205T000004-dddd.claim", "", now);
        writeFile(inbox + "20261205T000006-ffff.claim", "", now);                 // a marker alone
        writeFile(inbox + "20261205T000005-eeee.json.tmp", "{}", now);            // being written
        QStringList names;
        for (const QString &p : mb.pending()) {
            names.append(QFileInfo(p).fileName());
        }
        QCOMPARE(names, (QStringList{"20261101T000000-0e0e.json", "20261205T000001-aaaa.json",
                                     "20261205T000002-bbbb.json", "20261205T000003-cccc.json"}));
        QCOMPARE(Mailbox(dir.path() + "/nowhere", kProgram, 1, now).pending(), QStringList());
    }

    // rule M7
    void claimOnce()
    {
        QTemporaryDir dir;
        const QString path = dir.path() + "/inbox/daz-1/20261205T000001-aaaa.json";
        const QString marker = dir.path() + "/inbox/daz-1/20261205T000001-aaaa.claim";
        writeFile(path, "{\"id\": 1}");
        QCOMPARE(claim(path), path);  // the request stays in place while it is handled
        QVERIFY(QFile::exists(path) && QFile::exists(marker));
        QCOMPARE(claim(path), QString());  // a second receiver loses
        QCOMPARE(readJson(path).value("id").toInt(), 1);
        finish(path);  // after the reply
        QCOMPARE(QDir(dir.path() + "/inbox/daz-1").entryList(QDir::Files), QStringList());
        QCOMPARE(claim(path), QString());  // handled: gone, and the failed claim leaves no marker
        QCOMPARE(QDir(dir.path() + "/inbox/daz-1").entryList(QDir::Files), QStringList());
        // a marker left behind (a sender withdrew, or a program ended holding it) keeps the request claimed (M9)
        writeFile(path, "{\"id\": 2}");
        writeFile(marker, "");
        QCOMPARE(claim(path), QString());
        QVERIFY(QFile::exists(path));
    }

    // rule M7: two receivers claim one request at the same moment, many times: exactly one may win each time
    // (a rename-based claim let both win in most trials on Windows)
    void claimRace()
    {
        QTemporaryDir dir;
        const QString inbox = dir.path() + "/inbox/daz-1/";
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

    // rules M3, M5
    void readRequests()
    {
        QTemporaryDir dir;
        const QString path = dir.path() + "/20261205T000001-a1b2.json";
        Request r;
        QString error;
        writeFile(path, requestJson());
        QVERIFY2(readRequest(path, &r, &error), qPrintable(error));
        QCOMPARE(r.id, QStringLiteral("20261205T000001-a1b2"));
        QCOMPARE(r.tool, QStringLiteral("get_node_details"));
        QCOMPARE(r.arguments.value("node").toString(), QStringLiteral("Genesis 9"));
        QCOMPARE(r.deadline, QDateTime::fromMSecsSinceEpoch(1796428861500LL, QTimeZone::UTC));
        writeFile(path, requestJson({{"format_version", "0.2"}, {"extra", 1}}));
        QVERIFY(!readRequest(path, &r, &error));
        QVERIFY(error.contains("format_version"));
        const QList<QByteArray> bad{
            "\xEF\xBB\xBF" + requestJson(), "[1]", "{", requestJson({{"format", "dazblender-mailbox"}}),
            requestJson({{"id", "../x"}}), requestJson({{"deadline", "tomorrow"}}), requestJson({}, {"deadline"}),
            requestJson({{"tool", 3}}), requestJson({{"arguments", QJsonArray{}}})};
        for (const QByteArray &data : bad) {
            writeFile(path, data);
            QVERIFY2(!readRequest(path, &r, &error), data.constData());
            QVERIFY(!error.isEmpty());
        }
        QVERIFY(!readRequest(dir.path() + "/missing.json", &r, &error));
    }

    // rule M11
    void replies()
    {
        QTemporaryDir dir;
        const QDateTime now = QDateTime::currentDateTimeUtc();
        const Mailbox mb(dir.path(), kProgram, 9, now);
        const QJsonArray content{QJsonObject{{"type", "text"}, {"text", "{\"a\":1}"}}};
        QVERIFY(mb.writeReply("20261205T000001-aaaa", content, {}, 0.25, now));
        QJsonObject r = readJson(dir.path() + "/replies/20261205T000001-aaaa.json");
        QCOMPARE(r.value("id").toString(), QStringLiteral("20261205T000001-aaaa"));
        QCOMPARE(r.value("ok").toBool(false), true);
        QVERIFY(r.value("error").isNull());
        QCOMPARE(r.value("content").toArray(), content);
        QCOMPARE(r.value("seconds").toDouble(), 0.25);
        QCOMPARE(r.value("program").toObject(), kProgram);
        QCOMPARE(r.value("pid").toInteger(), qint64(9));
        const QJsonObject error{{"code", "disabled"}, {"message", "Running DAZ Script is off."}};
        QVERIFY(mb.writeReply("20261205T000002-bbbb", content, error, 0, now));
        r = readJson(dir.path() + "/replies/20261205T000002-bbbb.json");
        QCOMPARE(r.value("ok").toBool(true), false);
        QCOMPARE(r.value("error").toObject(), error);
        QCOMPARE(r.value("content").toArray(), QJsonArray());  // an error carries no content
        QVERIFY(!mb.writeReply("../escape", content, {}, 0, now));
        QCOMPARE(QDir(dir.path() + "/replies").entryList(QDir::Files).size(), 2);  // no .tmp left
    }

    void samplesForTheValidator()
    {
        const QString out = qEnvironmentVariable("ROPEWAY_MAILBOX_SAMPLES");
        if (out.isEmpty()) {
            QSKIP("ROPEWAY_MAILBOX_SAMPLES not set");
        }
        const QDateTime now = QDateTime::currentDateTimeUtc();
        Mailbox mb(out, kProgram, QCoreApplication::applicationPid(), now);
        // a reason at every limit, with a pair of surrogates at the cut: Python's validator counts characters (M13)
        QJsonArray buttons;
        for (int i = 0; i < 12; ++i) {
            buttons.append(QString(59, QLatin1Char('b')) + QStringLiteral("\U0001F600"));
        }
        const QString chinese = QString(QChar(0x4E2D)) + QChar(0x6587);  // two CJK characters, written as codes
        const QJsonObject reason{{"kind", "dialog"},
                                 {"title", QString(198, QLatin1Char('t')) + QStringLiteral("\U0001F600t")},
                                 {"text", QString(498, QLatin1Char('x')) + QStringLiteral("\U0001F600 ") + chinese},
                                 {"buttons", buttons}};
        QVERIFY(mb.writePresence(now, true, {"get_app_info", "run_daz_script"}, reason));
        const QJsonArray content{QJsonObject{{"type", "image"}, {"file", "viewport.jpg"}, {"mime_type", "image/jpeg"}},
                                 QJsonObject{{"type", "text"}, {"text", QStringLiteral("Genesis 9 \u00e4\u4e2d")}}};
        QVERIFY(mb.writeReply("20261205T000001-aaaa", content, {}, 1.5, now));
        QVERIFY(mb.writeReply("20261205T000002-bbbb", {}, {{"code", "failed"}, {"message", "x"}}, 0.01, now));
    }
};

QTEST_GUILESS_MAIN(DbmcpMailboxTest)
#include "DbmcpMailboxTest.moc"
