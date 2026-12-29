# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A layout that takes what a panel, a menu or a dialog draws: background Blender draws none itself."""

import types


class Layout:
    """`drawn`: what was put down, in order: (what, name, text, icon), `what` being "label", "operator" (`name`: its id),
    "prop" (its property) or "panel" (its id; `text`: "open" or "closed" at first). A panel that starts closed keeps its
    contents to itself unless `unfold`."""

    def __init__(self, unfold=False, drawn=None):
        self.unfold = unfold
        self.drawn = [] if drawn is None else drawn

    def label(self, text="", icon="NONE", **_k):
        self.drawn.append(("label", "", text, icon))

    label_multiline = label

    def operator(self, idname, text=None, icon="NONE", **_k):
        self.drawn.append(("operator", idname, text, icon))
        return types.SimpleNamespace()

    def prop(self, _data, name, text=None, icon="NONE", **_k):
        self.drawn.append(("prop", name, text, icon))

    def panel(self, idname, default_closed=False):
        self.drawn.append(("panel", idname, "closed" if default_closed else "open", ""))
        return self.row(), self.row() if self.unfold or not default_closed else None

    def row(self, **_k):
        return Layout(self.unfold, self.drawn)

    column = box = row

    def __getattr__(self, _name):
        return lambda *_a, **_k: types.SimpleNamespace()

    def of(self, what):
        return [d for d in self.drawn if d[0] == what]

    @property
    def labels(self):
        return [text for _what, _name, text, _icon in self.of("label")]

    @property
    def buttons(self):
        """{operator: text}"""
        return {name: text for _what, name, text, _icon in self.of("operator")}

    @property
    def props(self):
        return [name for _what, name, _text, _icon in self.of("prop")]

    @property
    def panels(self):
        """{id: "open" or "closed"}"""
        return {name: state for _what, name, state, _icon in self.of("panel")}


def drawn(cls, context, unfold=False, **values):
    """What the panel or operator class `cls` draws; `values`: what its draw() reads of itself."""
    layout = Layout(unfold)
    cls.draw(types.SimpleNamespace(layout=layout, **values), context)
    return layout
