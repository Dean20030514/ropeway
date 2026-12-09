# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Searching Daz Studio's content directories for .duf files (protocol/SPEC.md rule S15).

The server does this itself, not Daz Studio: walking a library of tens of thousands of files would hold Daz Studio's
main thread. Daz Studio only says which directories it has mapped (get_app_info). File names are matched first; only
the files that match are opened, to read the DSON `asset_info.type` from their first bytes (a .duf may be gzipped).
Standard library only. Nothing here writes into the content directories: they are the user's licensed content.
"""

import os
import re
import threading
import time
import zlib

INDEX_TTL_S = 600.0  # a library changes when the user installs something; ten minutes is fresh enough
MAX_HEADERS = 400  # files opened per search to read their type, at most
HEAD_BYTES = 16384
SKIP_TOP = {"data", "runtime"}  # not user-facing: Daz Studio's own data files and Poser's runtime
TYPE_RE = re.compile(rb'"asset_info"\s*:\s*\{.*?"type"\s*:\s*"([^"]{0,80})"', re.S)

# The kinds the tool offers, by the DSON asset types they cover (measured on a 23,594-file library, 2026-12-05).
KINDS = {
    "character": ("character", "figure"),
    "wearable": ("wearable",),
    "prop": ("scene_subset", "prop"),
    "scene": ("scene",),
    "pose": ("preset_pose", "preset_hierarchical_pose"),
    "material": ("preset_material", "preset_shader", "preset_hierarchical_material", "preset_layered_image"),
    "shape": ("preset_shape",),
    "camera": ("preset_camera",),
    "light": ("preset_light",),
    "render_settings": ("preset_render_settings",),
}
KIND_OF = {t: k for k, types in KINDS.items() for t in types}


def kind_of(asset_type):
    """The tool's kind for a DSON asset type: one of KINDS, "other", or None when the file says nothing."""
    if not asset_type:
        return None
    return KIND_OF.get(asset_type, "other")


def read_type(path):
    """The `asset_info.type` of the .duf at `path` (plain or gzipped), or None."""
    try:
        with open(path, "rb") as f:
            head = f.read(HEAD_BYTES)
    except OSError:
        return None
    if head[:2] == b"\x1f\x8b":
        try:
            head = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(head, HEAD_BYTES)
        except zlib.error:
            return None
    found = TYPE_RE.search(head[:8192])
    return found.group(1).decode("utf-8", "replace") if found else None


def walk(directory):
    """Relative paths ("/People/Genesis 9/Genesis 9.duf") of the user-facing .duf files under `directory`."""
    out = []
    try:
        tops = list(os.scandir(directory))
    except OSError:
        return out
    for top in tops:
        if not top.is_dir() or top.name.lower() in SKIP_TOP or top.name.startswith("."):
            continue
        for dirpath, dirnames, filenames in os.walk(top.path):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            rel = os.path.relpath(dirpath, directory).replace(os.sep, "/")
            out += ["/" + rel + "/" + f for f in sorted(filenames) if f.lower().endswith(".duf")]
    return out


class Index:
    """The .duf files of a set of content directories, rebuilt when older than INDEX_TTL_S. Thread safe."""

    def __init__(self, ttl_s=INDEX_TTL_S, clock=time.monotonic):
        self.ttl_s = ttl_s
        self.clock = clock
        self._lock = threading.Lock()
        self._key = None
        self._built = 0.0
        self._files = []  # [(directory index, relative path, lower-case path, lower-case file name)]
        self._types = {}  # absolute path -> asset type (or None)

    def files(self, directories):
        key = tuple(directories)
        with self._lock:
            if key != self._key or self.clock() - self._built > self.ttl_s:
                files = []
                for i, d in enumerate(key):
                    files += [(i, rel, rel.lower(), rel.rsplit("/", 1)[-1].lower()) for rel in walk(d)]
                self._key, self._built, self._files, self._types = key, self.clock(), files, {}
            return self._files

    def asset_type(self, path):
        with self._lock:
            if path in self._types:
                return self._types[path]
        found = read_type(path)
        with self._lock:
            self._types[path] = found
        return found

    def search(self, directories, query, kind=None, max_results=25):
        """Files whose relative path holds every word of `query` (case-insensitive), best first: more words in
        the file name, then shorter paths. With `kind`, only files of that kind (their type is read from them)."""
        words = [w for w in query.lower().split() if w]
        files = self.files(directories)
        hits = [f for f in files if all(w in f[2] for w in words)]
        hits.sort(key=lambda f: (-sum(w in f[3] for w in words), len(f[1]), f[2]))
        results = []
        opened = 0
        for i, rel, _, _ in hits:
            if len(results) >= max_results or opened >= MAX_HEADERS:
                break
            path = os.path.join(directories[i], rel.lstrip("/"))
            opened += 1
            asset_type = self.asset_type(path)
            if kind is not None and kind_of(asset_type) != kind:
                continue
            # rule S20: the asset type only when the kind does not name it (a base figure and a character preset
            # are both kind character and, in the files, both type character from Genesis to Genesis 9, measured
            # 2026-12-08: the path tells them apart), the directory only when there are several (the folder under
            # People names the figure: the path says it)
            row = {"path": rel, "kind": kind_of(asset_type)}
            if row["kind"] in (None, "other"):
                row["type"] = asset_type
            if len(directories) > 1:
                row["directory"] = i
            results.append(row)
        return {"files_indexed": len(files), "matched": len(hits), "opened": opened, "results": results,
                "more": opened < len(hits)}
