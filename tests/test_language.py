# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The Chinese of what Blender's interface shows (root plan item 79), checked without Blender: every message the
extension can show has its sentence in blender/ropeway/language.py, whether it comes from the extension, the compiled
module or Daz Studio's side; every fixed text has a translation; the marks of a sentence and its Chinese go together.
tests/blender/test_language_synth.py checks what Blender itself looks up.
"""

import ast
import importlib.util
import os
import re
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ADDON = os.path.join(ROOT, "blender", "ropeway")
CORE = os.path.join(ROOT, "crates", "dbb-format", "src")
SCRIPTS = os.path.join(ROOT, "daz", "scripts")

spec = importlib.util.spec_from_file_location("ropeway_language", os.path.join(ADDON, "language.py"))
assert spec is not None and spec.loader is not None
language = importlib.util.module_from_spec(spec)
spec.loader.exec_module(language)

FILLED = "7"  # what a sample has in place of a name or number: it fits every mark
ENGLISH = re.compile(r"\b[a-z]{2,} [a-z]{2,}\b")  # two English words in a row; names have capitals
WORDS = re.compile(r"[A-Za-z]{2,}\S* \(?[A-Za-z]{2,}")

# Not shown to a user: a mistake in the code or a test, not in what the user gave
INTERNAL = {"7 returned 7", "unknown channel 7", "unknown point kind 7", "the importer returned 7"}
# dbb_link.js cannot send its reply, or Daz Studio cannot send a package: only Daz Studio shows it
DAZ_ONLY = {"cannot create folder 7", "cannot write 7", "Blender was not told the outcome: "}
SAME = {"iFacialMocap", "Daz Studio", "Ropeway", "Mixamo", "CMU", "Genesis 9", "Genesis 8/3"}  # names: the same in Chinese


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def untranslated(sample):
    """Whether English is left of a message once it is in Chinese."""
    shown = language.chinese(sample)
    return shown == sample or ENGLISH.search(shown) is not None


# ---------------------------------------------------------------- the extension's messages

SHOWN_BY = {"warn", "refuse", "report", "ui", "draw_text", "_say", "_say_import", "show_message", "_note", "_settle",
            "_popup", "poll_message_set"}
LISTS = {"warnings", "problems", "out"}


def samples(node):
    """The texts an expression can be, names and numbers as FILLED; [] when nothing of it is written there."""
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else []
    if isinstance(node, ast.JoinedStr):
        texts = [""]
        for part in node.values:
            new = [part.value] if isinstance(part, ast.Constant) else [FILLED]
            texts = [t + str(n) for t in texts for n in new]
        return texts
    if isinstance(node, ast.IfExp):
        return samples(node.body) + samples(node.orelse)
    if isinstance(node, ast.BoolOp):
        return [t for v in node.values for t in samples(v)]
    if isinstance(node, (ast.Tuple, ast.List)):
        return [t for e in node.elts for t in samples(e)]
    if isinstance(node, ast.Dict):
        return [t for v in node.values for t in samples(v)]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get":
        return samples(node.func.value) + [t for a in node.args[1:] for t in samples(a)]
    if isinstance(node, ast.BinOp):  # only whole sentences can be looked up
        return [ast.unparse(node)] if any(WORDS.search(t) for t in samples(node.left) + samples(node.right)) else []
    return []


def messages(source):
    """(line, text) of each message a module can show: what it raises, warns, reports, and what the names and functions
    in between hold (`why = ...`, `return "..."`)."""
    out = []
    tree = ast.parse(source)
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)}
    for n in ast.walk(tree):
        found = []
        if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call):
            found = n.exc.args
        elif isinstance(n, ast.Call):
            name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            if name in SHOWN_BY or name == "note" and ast.unparse(n.func).endswith("report.note"):
                found = n.args
            elif name == "append" and isinstance(n.func, ast.Attribute) and getattr(n.func.value, "id", "") in LISTS:
                found = n.args
        elif isinstance(n, ast.Assign) and any(re.fullmatch(r"why|hint|problem|message|text|done|ask|out|warnings|"
                                                            r"mesh_obj|WAITING_TEXT|WRITTEN|UNKNOWN_NAMES|RESTART|REPLACES",
                                                            getattr(t, "id", "")) for target in n.targets
                                               for t in ast.walk(target)):
            found = [n.value]
        elif isinstance(n, ast.Return) and n.value is not None:
            found = [n.value]
        elif isinstance(n, ast.ListComp):
            found = [n.elt]
        for value in found:
            out += [(value.lineno, t) for t in samples(value) if id(value) not in docs]
    return [(line, t) for line, t in out if WORDS.search(t)]


def modules():
    """The extension's modules whose messages the interface shows (the AI tools' own are English)."""
    names = [n for n in sorted(os.listdir(ADDON)) if n.endswith(".py")] + [os.path.join("ai", "panel.py")]
    return {n: read(ADDON, n) for n in names if n != "language.py"}


# what `messages` also finds and no interface shows: titles for Blender's own data, console and AI texts
OTHER = re.compile(r"^compiled module 7, installed 7$")


# ---------------------------------------------------------------- the messages of the other two languages

def rust_strings(source, before):
    """The string literals of a Rust file (its tests left out) that follow one of `before`, `{...}` as FILLED."""
    source = source.split("#[cfg(test)]")[0]
    out = []
    for m in re.finditer(r"(?:%s)\s*(?:format!\(\s*)?\"((?:[^\"\\]|\\.)*)\"" % before, source, re.DOTALL):
        text = re.sub(r"\\\n\s*", "", m.group(1)).replace('\\"', '"').replace("{{", "\0").replace("}}", "\1")
        text = re.sub(r"\{[^{}]*\}", FILLED, text).replace("\0", "{").replace("\1", "}")
        out.append((source.count("\n", 0, m.start()) + 1, text))
    return [(line, t) for line, t in out if WORDS.search(t)]


def script_messages(source):
    """The texts a DAZ Script file throws or warns with, each part that is not written out as FILLED. A part in brackets
    that is there only sometimes, `(a ? b : "")`, is left out: test_filled_in has the longer forms."""
    tokens = re.compile(r'"(?:[^"\\]|\\.)*"|[()\[\]{}+?:]|[^"()\[\]{}+?:]+')
    out = []
    for m in re.finditer(r"(?:throw new Error|(?:warnings|problems|out)\.push)(?=\()", source):
        texts, term, depth, group = [""], "", 0, ""
        for t in (token.group() for token in tokens.finditer(source, m.end())):
            if t in ("(", "[", "{"):
                depth += 1
                group = "" if depth == 2 else group + t
            elif t in (")", "]", "}"):
                depth -= 1
                if depth == 0:
                    break
                if depth == 1 and not term:
                    term = "" if "?" in group else FILLED
            elif depth > 1:
                group += t
            elif t == "+":
                texts[-1], term = texts[-1] + term, ""
            elif t == "?":  # what came before was the condition
                texts[-1], term = "", ""
            elif t == ":":
                texts[-1], term = texts[-1] + term, ""
                texts.append("")
            elif t.startswith('"'):
                term = ast.literal_eval(t)
            elif t.strip():
                term = "" if t.strip() == "at" else FILLED  # `at`: " at frame 3", or nothing
        texts[-1] += term
        out += [(source.count("\n", 0, m.start()) + 1, t) for t in texts if WORDS.search(t)]
    return out


class MessagesTest(unittest.TestCase):
    maxDiff = None

    def assert_translated(self, found, least):
        self.assertGreater(len(found), least)  # the search itself still finds them
        missing = [f"{where}: {text}" for where, text in found
                   if text not in INTERNAL and not OTHER.search(text) and untranslated(text)]
        self.assertEqual("\n".join(missing), "", "messages without Chinese in blender/ropeway/language.py")

    def test_extension(self):
        found = [(f"{name}:{line}", text) for name, source in modules().items() for line, text in messages(source)]
        self.assert_translated(found, 230)

    def test_compiled_module(self):
        kinds = r"Error::Formula\(|formula_err\(|(?:problems|warnings)\.push\(|\"approximate\", Out::Str\("
        found = []
        for name in sorted(os.listdir(CORE)):
            before = kinds + {"facecap.rs": r"|Error::Value\(", "camera.rs": r"|Error::Value\(",
                              "sliders.rs": r"|Ok\(Some\("}.get(name, "")
            found += [(f"{name}:{line}", text) for line, text in rust_strings(read(CORE, name), before)]
        self.assert_translated(found, 35)

    def test_daz_scripts(self):
        """What Daz Studio's reply can say: dbb_link.js answers with what it or dbb_import.js throws or warns of."""
        found = {name: [(f"{name}:{line}", text) for line, text in script_messages(read(SCRIPTS, name))
                        if text not in DAZ_ONLY] for name in ("dbb_import.js", "dbb_link.js")}
        self.assert_translated(found["dbb_import.js"], 40)
        self.assert_translated(found["dbb_link.js"], 4)
        parts = ["morph A", "morph A (updated)", "shape A (3 sliders)", "pose A (3 channels)",  # dbb_link.js, summary()
                 "pose A (3 channels, 2 frames)", "displacement map on A", "clothing A", "clothing A (saved)"]
        cameras = ["camera A", "camera A (new)", "camera A (2 frames)", "camera A (new) (2 frames)"]
        parts += [f"{p} in place of the older one" for p in ("clothing A", "clothing A (saved)")]
        props = [f"prop A{saved}{more}" for saved in ("", " (saved)") for more in (
            "", " in place of the older one (with Blender's materials)",
            " in place of the older one (with Blender's materials, where it was in Daz Studio)")]
        for loaded in parts + [f"{p} on G9" for p in parts] + cameras + props + [f"morph A on G9, {c}" for c in cameras + props]:
            shown = language.chinese(f"Daz Studio loaded {loaded}")
            self.assertRegex(shown.replace("Blender", ""), r"^DAZ Studio 已载入[^a-z]+$", loaded)


class SentencesTest(unittest.TestCase):
    def test_marks(self):
        """The Chinese of a sentence uses each of its marks, and no other."""
        for english, zh in language.MESSAGES.items():
            marks = language._MARK.findall(english)
            used = {int(k) for k in re.findall(r"\{(\d+)\}", zh)}
            unused = {0} if "[Errno {#}]" in english else set()
            self.assertEqual(used, set(range(len(marks))) - unused, english)
            self.assertNotRegex(re.sub(r"\{\d+\}", "", zh), r"[{}]", english)

    def test_each_is_found(self):
        """No sentence is taken for another one: filled in with a sample, each gives its own Chinese."""
        for english, zh in language.MESSAGES.items():
            sample = language._MARK.sub(FILLED, english)
            want = zh.format(*[FILLED] * len(language._MARK.findall(english)))
            self.assertEqual(language.chinese(sample), want, english)

    def test_filled_in(self):
        for english, zh in (
                ("Imported 3 objects and 1 cameras in 2.5 s", "已导入 3 个物体、1 台相机，用时 2.5 秒"),
                ("Imported 3 objects with 1 groups, 3 instances of Chair in 2.5 s",
                 "已导入 3 个物体（1 个群组、Chair 的实例 3 个），用时 2.5 秒"),
                ("Genesis 9: controls not driven: unknown control 'a b'", "Genesis 9：控制项没有生效：控制项 'a b' 不存在"),
                ("Blender imported 2 objects: Cube, Hat", "Blender 已导入 2 个物体：Cube, Hat"),
                ("1 warnings, 2 notes", "1 条警告，2 条说明"),
                ("Skirt: imported on its own, not attached (no Genesis 9 from Daz Studio in this scene)",
                 "Skirt：单独导入，没有接到人物上（场景里没有从 DAZ Studio 导入的 Genesis 9）"),
                ("G9: 9 sliders not in Rig, left out: a, b, c and 3 more", "G9：9 个滑块在 Rig 里没有，已略过：a, b, c 和另外 3 个"),
                ("Wrote morph Smile, pose Idle into D:/lib. Sent to Daz Studio; the Ropeway tab in the sidebar shows its "
                 "answer", "已写出形变 Smile、姿势 Idle（存到 D:/lib）。已发给 DAZ Studio；它的回复会显示在侧栏的 Ropeway 标签里"),
                ("Send to Daz: Daz Studio loaded morph A (updated), pose B (120 channels, 30 frames) on Genesis 9",
                 "发送到 DAZ：DAZ Studio 已载入形变 A（已更新）、姿势 B（Genesis 9，120 个通道，30 帧）"),
                ("Blender could not import it: G9: the package updates Rig twice; nothing was changed",
                 "Blender 导入不了：G9：交换包里有两份对 Rig 的更新；什么都没有改动"),
                ("RuntimeError: half a sentence; nothing was changed", "RuntimeError：half a sentence；什么都没有改动"),
                ("FileNotFoundError: [Errno 2] No such file or directory: 'D:/a b/manifest.json'; nothing was changed",
                 "找不到文件或文件夹 'D:/a b/manifest.json'；什么都没有改动"),
                ("P: 7 levels", "P: 7 levels")):  # no message: as it is
            self.assertEqual(language.chinese(english), zh)

    def test_long_texts(self):
        """A text no sentence fits is given up soon, however many places it has to split at (plan item 88: the first of
        these took 29 s)."""
        for text in ("a: b. " * 100,
                     "the name of a thing: what it says. " * 50,  # slow without looking for a sentence's words first
                     "a: b: a: b is a: b instead of a: b at frame a: b. " * 48):  # slow without MOST_JOINTS
            t0 = time.perf_counter()
            self.assertEqual(language.chinese(text), text)
            self.assertLess(time.perf_counter() - t0, 1.0, text[:60])

    def test_some(self):
        self.assertEqual(language.some("abc", 3), "a, b, c")
        self.assertEqual(language.some("abcde", 3), "a, b, c and 2 more")
        self.assertEqual(language.some([]), "")

    def test_wrap(self):
        """Chinese breaks between characters, other text at spaces, and no line starts with a comma or full stop."""
        fits = lambda line: len(line) <= 6
        self.assertEqual(language.wrap("已经写出两个文件，然后停下", fits), ["已经写出两个", "文件，然后停", "下"])
        self.assertEqual(language.wrap("已写出两个文，停", fits), ["已写出两个", "文，停"])
        self.assertEqual(language.wrap("one two three_four 五六", fits), ["one", "two", "three_four", "五六"])
        self.assertEqual(language.wrap("", fits), [])


# ---------------------------------------------------------------- the fixed texts

LABELLED = {"label", "operator", "prop", "prop_search", "menu"}  # layout calls whose `text` Blender translates


def table(source):
    """A module's TRANSLATIONS (names in it as their values)."""
    tree = ast.parse(source)
    names = {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
             for t in n.targets if isinstance(t, ast.Name)}
    for n in tree.body:
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "TRANSLATIONS" and isinstance(n.value, ast.Dict):
            return {names.get(k.id) if isinstance(k, ast.Name) else ast.literal_eval(k): ast.literal_eval(v)
                    for k, v in zip(n.value.keys, n.value.values) if k is not None}
    return {}


class FixedTextsTest(unittest.TestCase):
    def test_labels(self):
        """Every text of a label or button that Blender translates is in a table. What the code puts together goes
        through `ui` or `draw_text` with `translate=False`, or Blender would look up the finished text."""
        known, found, bad = {}, 0, []
        for source in modules().values():
            known.update(table(source))
        for name, source in modules().items():
            for n in ast.walk(ast.parse(source)):
                if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in LABELLED):
                    continue
                given = {k.arg: k.value for k in n.keywords}
                if "text" not in given or "translate" in given:
                    continue
                texts = samples(given["text"])
                if not texts or isinstance(given["text"], ast.JoinedStr):
                    bad.append(f"{name}:{n.lineno}: {ast.unparse(given['text'])} without translate=False")
                found += len(texts)
                bad += [f"{name}:{n.lineno}: {t}" for t in texts if t and t not in known and t not in SAME]
        self.assertGreater(found, 15)
        self.assertEqual(bad, [])

    def test_operator_and_property_texts(self):
        """Names and descriptions, as far as they are written out in the class (test_language_synth.py: all of them)."""
        known, found, missing = {}, 0, []
        for source in modules().values():
            known.update(table(source))
        for name, source in modules().items():
            for n in ast.walk(ast.parse(source)):
                texts = []
                if isinstance(n, ast.Call) and getattr(n.func, "id", "").endswith("Property"):
                    texts = [k.value for k in n.keywords if k.arg == "description"]
                elif isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("bl_label", "bl_description"):
                    texts = [n.value]
                for t in (t for value in texts for t in samples(value)):
                    found += 1
                    if t not in known and t not in SAME:
                        missing.append(f"{name}:{n.lineno}: {t}")
        self.assertGreater(found, 60)
        self.assertEqual(missing, [])

    def test_one_table(self):
        """Every text is in one table only: a message among the sentences, a fixed text with its module."""
        seen = {}
        for name, source in modules().items():
            for english, zh in table(source).items():
                self.assertNotIn(english, seen, name)
                self.assertNotIn(english, language.MESSAGES, name)
                seen[english] = zh
                self.assertNotEqual(english, zh) if english not in SAME else None


if __name__ == "__main__":
    unittest.main()
