// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

#include "DbmcpBusy.h"

#include "DbmcpMailbox.h"

#include <QAbstractButton>
#include <QApplication>
#include <QJsonArray>
#include <QLabel>
#include <QMessageBox>
#include <QStringList>
#include <QTextDocument>
#include <QTextDocumentFragment>
#include <QWidget>

namespace dbmcp {

namespace {

// more raw text than this is never read: what is shown is cut at kReasonTextMax anyway, and parsing a long rich text
// every tick would cost Daz Studio's main thread
constexpr qsizetype kRawTextMax = 20 * kReasonTextMax;

bool isRichText(const QString &text, Qt::TextFormat format)
{
    return format == Qt::RichText || (format == Qt::AutoText && Qt::mightBeRichText(text));
}

}  // namespace

QString plainText(const QString &text, Qt::TextFormat format)
{
    return isRichText(text, format) ? QTextDocumentFragment::fromHtml(text).toPlainText() : text;
}

bool isProgressWindow(const QWidget *window)
{
    return window
           && (window->inherits("QProgressDialog")
               || QString::fromLatin1(window->metaObject()->className())
                      .contains(QStringLiteral("Progress"), Qt::CaseInsensitive));
}

QJsonObject dialogReason(const QWidget *dialog)
{
    QJsonObject reason{{QStringLiteral("kind"), QStringLiteral("dialog")}};
    if (!dialog) {
        return reason;
    }
    QString title = dialog->windowTitle();
    title.remove(QStringLiteral("[*]"));  // the "modified" placeholder, which Qt never shows
    reason.insert(QStringLiteral("title"), title.trimmed());

    QStringList lines;
    qsizetype length = 0;
    const auto add = [&](const QString &shown, Qt::TextFormat format, bool mnemonics) {
        const QString raw = shown.left(kRawTextMax);
        QString line = plainText(raw, format).trimmed();
        if (mnemonics && !isRichText(raw, format)) {
            line = withoutMnemonics(line);  // a label naming a field ("&Name:") marks a letter like a button does
        }
        if (!line.isEmpty()) {
            lines.append(line);
            length += line.size() + 1;
        }
    };
    if (const auto *box = qobject_cast<const QMessageBox *>(dialog)) {
        add(box->text(), box->textFormat(), false);
        add(box->informativeText(), box->textFormat(), false);
    } else {
        for (const QLabel *label : dialog->findChildren<QLabel *>()) {
            if (length > kReasonTextMax) {
                break;  // enough: the rest would be cut
            }
            if (label->isVisible()) {
                add(label->text(), label->textFormat(), label->buddy() != nullptr);
            }
        }
    }
    reason.insert(QStringLiteral("text"), lines.join(QLatin1Char('\n')));

    QJsonArray buttons;
    for (const QAbstractButton *button : dialog->findChildren<QAbstractButton *>()) {
        if (buttons.size() >= kReasonButtonsMax) {
            break;
        }
        if (button->isVisible() && button->isEnabled()) {
            const QString text = withoutMnemonics(button->text()).trimmed();
            if (!text.isEmpty()) {
                buttons.append(text);
            }
        }
    }
    reason.insert(QStringLiteral("buttons"), buttons);
    return clipReason(reason);
}

QJsonObject modalDialogReason(bool progressShowing)
{
    const QWidget *modal = QApplication::activeModalWidget();
    if (!modal || isProgressWindow(modal) || (progressShowing && !qobject_cast<const QMessageBox *>(modal))) {
        return QJsonObject();
    }
    return dialogReason(modal);
}

}  // namespace dbmcp
