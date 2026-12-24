// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

// Unit test of what the plugin reads from a modal dialog for the presence's busy_reason (daz/plugin/src/DbmcpBusy.*,
// protocol/SPEC.md rule D2, spec/MAILBOX.md rule M13), on real Qt widgets. Run by cargo xtask build-daz-plugin on the offscreen platform.
#include "DbmcpBusy.h"

#include <QApplication>
#include <QCheckBox>
#include <QDialog>
#include <QJsonArray>
#include <QJsonObject>
#include <QLabel>
#include <QLineEdit>
#include <QMessageBox>
#include <QProgressDialog>
#include <QPushButton>
#include <QToolButton>
#include <QVBoxLayout>
#include <QtTest>

using namespace dbmcp;

namespace {

QStringList strings(const QJsonValue &value)
{
    QStringList out;
    for (const QJsonValue &v : value.toArray()) {
        out.append(v.toString());
    }
    return out;
}

}  // namespace

// A window that only shows progress, named like Daz Studio's own (not a QProgressDialog)
class FakeProgressWindow : public QDialog
{
    Q_OBJECT
};

class DbmcpBusyTest : public QObject
{
    Q_OBJECT

private slots:
    // rules D2, M13: a message box gives its title, text and informative text as plain text, and its buttons
    void messageBox()
    {
        QMessageBox box(QMessageBox::Warning, QStringLiteral("Missing Files"),
                        QStringLiteral("<b>3</b> files are missing &amp; cannot load"),
                        QMessageBox::Yes | QMessageBox::No);
        box.setInformativeText(QStringLiteral("Skip them?"));
        box.addButton(QStringLiteral("&Retry"), QMessageBox::AcceptRole);
        box.show();
        const QJsonObject r = dialogReason(&box);
        QCOMPARE(r.value("kind").toString(), QStringLiteral("dialog"));
        QCOMPARE(r.value("title").toString(), QStringLiteral("Missing Files"));
        QCOMPARE(r.value("text").toString(), QStringLiteral("3 files are missing & cannot load\nSkip them?"));
        QStringList buttons = strings(r.value("buttons"));
        buttons.sort();
        QCOMPARE(buttons, (QStringList{"No", "Retry", "Yes"}));  // standard "&Yes" and "&No" without their markers
        QVERIFY(box.isVisible());  // only read
        QVERIFY(box.clickedButton() == nullptr);
    }

    // rules D2, M13: another dialog gives its visible labels, one per line, and its visible, enabled buttons in
    // widget order; reading clicks nothing
    void plainDialog()
    {
        QDialog dlg;
        dlg.setWindowTitle(QStringLiteral("Load Options[*]"));
        auto *layout = new QVBoxLayout(&dlg);
        layout->addWidget(new QLabel(QStringLiteral("  Line one  "), &dlg));
        layout->addWidget(new QLabel(QStringLiteral("Waiting for <b>you</b> &amp; me"), &dlg));
        auto *hiddenLabel = new QLabel(QStringLiteral("not shown"), &dlg);
        layout->addWidget(hiddenLabel);
        hiddenLabel->hide();
        auto *nameLabel = new QLabel(QStringLiteral("&Name:"), &dlg);
        auto *name = new QLineEdit(&dlg);
        nameLabel->setBuddy(name);
        layout->addWidget(nameLabel);
        layout->addWidget(name);
        layout->addWidget(new QLabel(QStringLiteral("Fish & Chips (no buddy)"), &dlg));
        int clicks = 0;
        QList<QAbstractButton *> all;  // made one by one: widget order is the order they were made in
        all.append(new QPushButton(QStringLiteral("&Accept"), &dlg));
        all.append(new QPushButton(QStringLiteral("Fish && Chips"), &dlg));
        all.append(new QPushButton(QStringLiteral("Disabled"), &dlg));
        all.append(new QPushButton(QStringLiteral("Hidden"), &dlg));
        all.append(new QToolButton(&dlg));  // an icon only: no text, left out
        all.append(new QCheckBox(QStringLiteral("&Remember"), &dlg));
        for (QAbstractButton *b : all) {
            layout->addWidget(b);
            connect(b, &QAbstractButton::clicked, this, [&clicks] { ++clicks; });
        }
        all[2]->setEnabled(false);
        all[3]->hide();
        dlg.show();
        const QJsonObject r = dialogReason(&dlg);
        QCOMPARE(r.value("title").toString(), QStringLiteral("Load Options"));
        QCOMPARE(r.value("text").toString(),
                 QStringLiteral("Line one\nWaiting for you & me\nName:\nFish & Chips (no buddy)"));
        QCOMPARE(strings(r.value("buttons")), (QStringList{"Accept", "Fish & Chips", "Remember"}));
        QCOMPARE(clicks, 0);
        QVERIFY(dlg.isVisible());
        QCOMPARE(dlg.result(), 0);
    }

    // rule M13: a dialog with more than the presence keeps (500 characters of text, 10 buttons) is read that far, and
    // not much further; the mailbox library cuts it and marks that (crates/mailbox)
    void enoughIsRead()
    {
        QDialog dlg;
        dlg.setWindowTitle(QString(300, QLatin1Char('t')));
        auto *layout = new QVBoxLayout(&dlg);
        for (int i = 0; i < 40; ++i) {
            layout->addWidget(new QLabel(QString(50, QLatin1Char('a' + i % 26)), &dlg));
        }
        layout->addWidget(new QPushButton(QString(100, QLatin1Char('b')), &dlg));
        for (int i = 0; i < 14; ++i) {
            layout->addWidget(new QPushButton(QStringLiteral("Button %1").arg(i), &dlg));
        }
        dlg.show();
        const QJsonObject r = dialogReason(&dlg);
        QCOMPARE(r.value("title").toString(), QString(300, QLatin1Char('t')));
        const QStringList lines = r.value("text").toString().split(QLatin1Char('\n'));
        QCOMPARE(lines.size(), 10);  // 10 labels of 50 characters and a line end: 510
        QCOMPARE(lines[0], QString(50, QLatin1Char('a')));
        QCOMPARE(lines[9], QString(50, QLatin1Char('j')));
        const QStringList buttons = strings(r.value("buttons"));
        QCOMPARE(buttons.size(), 10);
        QCOMPARE(buttons[0], QString(100, QLatin1Char('b')));
        QCOMPARE(buttons[1], QStringLiteral("Button 0"));
    }

    // rule D2: the active modal widget is read, unless it only shows progress; nothing modal, nothing read; while
    // Daz Studio's progress shows, only a message box counts as a dialog
    void modalAndProgress()
    {
        QCOMPARE(modalDialogReason(false), QJsonObject());
        QDialog dlg;
        dlg.setWindowTitle(QStringLiteral("Question"));
        dlg.setWindowModality(Qt::ApplicationModal);
        dlg.show();
        QVERIFY(QApplication::activeModalWidget() == &dlg);
        QCOMPARE(modalDialogReason(false).value("title").toString(), QStringLiteral("Question"));
        QCOMPARE(modalDialogReason(true), QJsonObject());  // taken for the progress window

        QProgressDialog progress(QStringLiteral("Loading..."), QStringLiteral("Cancel"), 0, 100);
        progress.setWindowModality(Qt::ApplicationModal);
        progress.show();
        QVERIFY(QApplication::activeModalWidget() == &progress);
        QVERIFY(isProgressWindow(&progress));
        QCOMPARE(modalDialogReason(false), QJsonObject());
        progress.hide();

        FakeProgressWindow named;
        named.setWindowModality(Qt::ApplicationModal);
        named.show();
        QVERIFY(isProgressWindow(&named));
        QCOMPARE(modalDialogReason(false), QJsonObject());
        named.hide();

        QMessageBox box(QMessageBox::Question, QStringLiteral("Replace?"), QStringLiteral("Replace the file?"),
                        QMessageBox::Yes | QMessageBox::No);
        box.setWindowModality(Qt::ApplicationModal);
        box.show();
        QVERIFY(QApplication::activeModalWidget() == &box);
        QCOMPARE(modalDialogReason(true).value("title").toString(), QStringLiteral("Replace?"));  // a question
        box.hide();

        QCOMPARE(modalDialogReason(false).value("title").toString(), QStringLiteral("Question"));
        QVERIFY(!isProgressWindow(&dlg));
        dlg.hide();
        QCOMPARE(modalDialogReason(false), QJsonObject());
    }

    void mnemonics()
    {
        QCOMPARE(withoutMnemonics("&Save"), QStringLiteral("Save"));
        QCOMPARE(withoutMnemonics("Fish && Chips"), QStringLiteral("Fish & Chips"));
        QCOMPARE(withoutMnemonics("Save (&S)"), QStringLiteral("Save"));
        QCOMPARE(withoutMnemonics("Yes to &All"), QStringLiteral("Yes to All"));
        QCOMPARE(withoutMnemonics("Tom (&&Jerry)"), QStringLiteral("Tom (&Jerry)"));
        QCOMPARE(withoutMnemonics("end&"), QStringLiteral("end"));
    }

    void plainTextOfRichText()
    {
        QCOMPARE(plainText(QStringLiteral("a <i>b</i>"), Qt::AutoText), QStringLiteral("a b"));
        QCOMPARE(plainText(QStringLiteral("a <i>b</i>"), Qt::PlainText), QStringLiteral("a <i>b</i>"));
        QCOMPARE(plainText(QStringLiteral("x &lt; y"), Qt::RichText), QStringLiteral("x < y"));
        QCOMPARE(plainText(QStringLiteral("x < y"), Qt::AutoText), QStringLiteral("x < y"));
    }
};

QTEST_MAIN(DbmcpBusyTest)
#include "DbmcpBusyTest.moc"
