# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Which bone of a motion file is which bone of a Genesis figure (plan item 27): bone name tables and their matching.

A motion file's skeleton (Mixamo, CMU, DAZ-style BVH, Genesis 9, Genesis 8 and 3) and a figure (Genesis 9, or 8 and
3) meet in a canonical set of names, Genesis 9's own ("hip", "spine1", "l_upperarm", "l_index1", ...). Names are
compared without case, separators or namespaces ("mixamorig:", "mixamorig1:", "Armature|"); a Mixamo name may also
start with "mixamorig" and an underscore or nothing. The tables follow those of Diffeomorphic's retarget_bvh
(GPL-2.0-or-later, known_rigs/, 1a97054): facts about these skeletons' names, written here anew.

A motion of the figure's own kind maps every bone to the bone of the same name. Otherwise each canonical bone the two
share is mapped; Genesis 8's Twist bones carry the whole limb's turn on the motion side (their world rotation is the
Bend's and the Twist's together), and on the figure side the Bend takes it and the turn about the limb moves to the
Twist afterwards (TWISTS). Plan item 29 replaces this module with Rust (plan.md item 27, "已答复" 39).
"""

import re

SIDES = (("l_", "Left", "l"), ("r_", "Right", "r"))
FINGERS = (("thumb", "Thumb", "Thumb"), ("index", "Index", "Index"), ("mid", "Middle", "Mid"),
           ("ring", "Ring", "Ring"), ("pinky", "Pinky", "Pinky"))

# canonical bones the retargeting needs: the hips (position and turn), the legs and the head (the motion's up and left)
ESSENTIAL = ("hip", "l_thigh", "r_thigh", "l_shin", "r_shin", "l_upperarm", "r_upperarm", "l_forearm", "r_forearm")
UP_FROM = ("hip",)
UP_TO = ("head", "neck1", "spine4", "spine3", "spine2")  # the first the two skeletons share
LEFT = (("l_thigh", "r_thigh"), ("l_upperarm", "r_upperarm"), ("l_shoulder", "r_shoulder"))
# bones turned onto the motion's rest direction (from their joint to the next joint's) in the reference pose
CALIBRATED = (("l_upperarm", "l_forearm"), ("r_upperarm", "r_forearm"), ("l_thigh", "l_shin"), ("r_thigh", "r_shin"))
FEET = ("l_foot", "r_foot", "l_toes", "r_toes")  # the lowest of these, with the hip, gives the hip height


def _middle(pairs):
    return dict(pairs)


def _sided(entries):
    """{name pattern with {side} / {s}: canonical without its side prefix} -> both sides."""
    out = {}
    for prefix, side, s in SIDES:
        for pattern, canonical in entries:
            out[pattern.format(side=side, s=s)] = prefix + canonical
    return out


def _mixamo():
    t = _middle((("Hips", "hip"), ("Spine", "spine1"), ("Spine1", "spine2"), ("Spine2", "spine3"),
                 ("Neck", "neck1"), ("Head", "head")))
    t.update(_sided((("{side}Shoulder", "shoulder"), ("{side}Arm", "upperarm"), ("{side}ForeArm", "forearm"),
                     ("{side}Hand", "hand"), ("{side}UpLeg", "thigh"), ("{side}Leg", "shin"), ("{side}Foot", "foot"),
                     ("{side}ToeBase", "toes"))))
    t.update(_sided([(f"{{side}}Hand{mixamo}{j}", f"{canonical}{j}") for canonical, mixamo, _daz in FINGERS
                     for j in (1, 2, 3)]))
    return t


def _cmu():
    t = _middle((("Hips", "hip"), ("LowerBack", "spine1"), ("Spine", "spine2"), ("Spine1", "spine3"),
                 ("Neck", "neck1"), ("Neck1", "neck2"), ("Head", "head")))
    t.update(_sided((("{side}Shoulder", "shoulder"), ("{side}Arm", "upperarm"), ("{side}ForeArm", "forearm"),
                     ("{side}Hand", "hand"), ("{side}UpLeg", "thigh"), ("{side}Leg", "shin"), ("{side}Foot", "foot"),
                     ("{side}ToeBase", "toes"), ("{s}Thumb", "thumb1"), ("{side}HandIndex1", "index1"))))
    return t  # its LHipJoint and RHipJoint have no length; its LeftFingerBase no Genesis bone


def _daz_bvh():
    """DAZ-style BVH (the CMU conversions with DAZ names) and Genesis 1 and 2."""
    t = _middle((("hip", "hip"), ("abdomen", "spine1"), ("abdomen2", "spine2"), ("chest", "spine3"),
                 ("neck", "neck1"), ("head", "head")))
    t.update(_sided((("{s}Collar", "shoulder"), ("{s}Shldr", "upperarm"), ("{s}ForeArm", "forearm"),
                     ("{s}Hand", "hand"), ("{s}Thigh", "thigh"), ("{s}Shin", "shin"), ("{s}Foot", "foot"),
                     ("{s}Toe", "toes"))))
    t.update(_sided([(f"{{s}}{daz}{j}", f"{canonical}{j}") for canonical, _mixamo, daz in FINGERS for j in (1, 2, 3)]))
    return t


G38_MIDDLE = (("hip", "hip"), ("pelvis", "pelvis"), ("abdomenLower", "spine1"), ("abdomenUpper", "spine2"),
              ("chestLower", "spine3"), ("chestUpper", "spine4"), ("neckLower", "neck1"), ("neckUpper", "neck2"),
              ("head", "head"))
G38_SIDE = (("{s}Collar", "shoulder"), ("{s}Hand", "hand"), ("{s}Shin", "shin"), ("{s}Foot", "foot"),
            ("{s}Toe", "toes"))


def _genesis38_source():
    t = _middle(G38_MIDDLE)
    t.update(_sided(G38_SIDE + (("{s}ShldrTwist", "upperarm"), ("{s}ForearmTwist", "forearm"),
                                ("{s}ThighTwist", "thigh"))))
    t.update(_sided([(f"{{s}}{daz}{j}", f"{canonical}{j}") for canonical, _mixamo, daz in FINGERS for j in (1, 2, 3)]))
    return t


def _genesis38_target():
    t = _middle(G38_MIDDLE)
    t.update(_sided(G38_SIDE + (("{s}ShldrBend", "upperarm"), ("{s}ForearmBend", "forearm"),
                                ("{s}ThighBend", "thigh"))))
    t.update(_sided([(f"{{s}}{daz}{j}", f"{canonical}{j}") for canonical, _mixamo, daz in FINGERS for j in (1, 2, 3)]))
    return {canonical: name for name, canonical in t.items()}


def _genesis9():
    t = {n: n for n in ("hip", "pelvis", "spine1", "spine2", "spine3", "spine4", "neck1", "neck2", "head")}
    t.update(_sided((("{s}_shoulder", "shoulder"), ("{s}_upperarm", "upperarm"), ("{s}_forearm", "forearm"),
                     ("{s}_hand", "hand"), ("{s}_thigh", "thigh"), ("{s}_shin", "shin"), ("{s}_foot", "foot"),
                     ("{s}_toes", "toes"))))
    t.update(_sided([(f"{{s}}_{canonical}{j}", f"{canonical}{j}") for canonical, _mixamo, _daz in FINGERS
                     for j in (1, 2, 3)]))
    return t


# motion skeletons: source name -> canonical name
SOURCES = {"mixamo": _mixamo(), "cmu": _cmu(), "daz_bvh": _daz_bvh(), "genesis9": _genesis9(),
           "genesis38": _genesis38_source()}
SOURCE_LABELS = {"mixamo": "Mixamo", "cmu": "CMU", "daz_bvh": "DAZ-style BVH", "genesis9": "Genesis 9",
                 "genesis38": "Genesis 8/3"}
# figures: canonical name -> the figure's bone
TARGETS = {"genesis9": {c: c for c in _genesis9().values()}, "genesis38": _genesis38_target()}
TARGET_LABELS = {"genesis9": "Genesis 9", "genesis38": "Genesis 8/3"}
# bones that tell a figure's kind apart (all of them present)
FINGERPRINTS = {"genesis9": ("spine1", "l_upperarm", "r_upperarm"), "genesis38": ("abdomenLower", "lShldrBend",
                                                                                   "rShldrBend")}
# Genesis 8 and 3: Bend bone -> its Twist bone, which takes the Bend's turn about the limb
TWISTS = {"genesis38": {s + part + "Bend": s + part + "Twist" for s in ("l", "r")
                        for part in ("Shldr", "Forearm", "Thigh")}}

_NAMESPACE = re.compile(r"^.*[:|]")  # "mixamorig:", "mixamorig1:", "Armature|"
_MIXAMO = re.compile(r"^mixamorig\d*_?", re.IGNORECASE)  # "mixamorigHips", "mixamorig_Hips"
_LEAF = re.compile(r"(_end|_nub|nub)$|^(left|right)hand(thumb|index|middle|ring|pinky)4$", re.IGNORECASE)


def _bare(name):
    return _MIXAMO.sub("", _NAMESPACE.sub("", name))


def normalize(name):
    """A bone name as the tables compare it: no namespace, no Mixamo prefix, no case or separators."""
    return re.sub(r"[\s_.\-]", "", _bare(name)).lower()


_KEYS = {kind: {normalize(k): v for k, v in table.items()} for kind, table in SOURCES.items()}


def is_leaf(name, children=0):
    """An end bone that FBX files carry (Mixamo's HeadTop_End, LeftHandIndex4, LeftToe_End; 3ds Max's "Nub"): of no
    use to the retargeting. Only a bone without children."""
    return children == 0 and bool(_LEAF.search(_bare(name)))


def target_kind(names):
    """"genesis9" or "genesis38" for a figure with those bone names, else None."""
    have = set(names)
    for kind, bones in FINGERPRINTS.items():
        if all(b in have for b in bones):
            return kind
    return None


def source_kind(names):
    """The table that recognises the most of `names` (ties: the first in SOURCES), and how many: (kind, count)."""
    keys = [normalize(n) for n in names]
    best, count = None, 0
    for kind, table in _KEYS.items():
        hits = len({table[k] for k in keys if k in table})
        if hits > count:
            best, count = kind, hits
    if best is not None:
        own = target_kind(names)
        if own is not None and len({k for k in keys if k in _KEYS[own]}) >= count:
            best = own  # a Genesis figure's own skeleton: its own table
    return best, count


def bone_map(source_names, target_names, kind=None, leaves=()):
    """How a motion's bones (`source_names`) map onto a figure's (`target_names`): {"source": the motion's kind
    (source_kind, or `kind`), "target": the figure's kind, "map": {motion bone: figure bone}, "unknown": motion bones
    the tables do not know (end bones in `leaves` left out), "missing": ESSENTIAL canonical bones the motion or the
    figure lacks}. A motion of the figure's own kind maps every bone to the one of the same name."""
    tkind = target_kind(target_names) or ""
    if kind is None:
        kind, _count = source_kind(source_names)
    kind = kind or ""
    out = {"source": kind or None, "target": tkind or None, "map": {}, "unknown": [], "missing": []}
    tset = set(target_names)
    targets = TARGETS.get(tkind, {})
    canon = {}
    if tkind and kind == tkind:
        out["map"] = {n: n for n in source_names if n in tset}
        out["unknown"] = [n for n in source_names if n not in tset and n not in leaves]
        for n in source_names:
            c = SOURCES[kind].get(n)
            if c is not None:
                canon[c] = n
    else:
        table = _KEYS.get(kind, {})
        for n in source_names:
            c = table.get(normalize(n))
            if c is None or c in canon:
                if n not in leaves:
                    out["unknown"].append(n)
                continue
            canon[c] = n
            t = targets.get(c)
            if t in tset:
                out["map"][n] = t
    out["missing"] = [c for c in ESSENTIAL if c not in canon or targets.get(c) not in tset]
    return out


def canonical_pairs(mapping, source_kind_, target_kind_):
    """canonical name -> (motion bone, figure bone) for the bones of `mapping` (bone_map's "map", maybe edited by the
    user) that the retargeting places by name: the up and left directions, the hip height, the reference pose."""
    src = {normalize(k): v for k, v in SOURCES.get(source_kind_, {}).items()}
    tgt = {v: k for k, v in TARGETS.get(target_kind_, {}).items()}
    out = {}
    for s, t in mapping.items():
        c = tgt.get(t)
        if c is None:
            c = src.get(normalize(s))
            if c is None or TARGETS.get(target_kind_, {}).get(c) != t:
                continue
        out.setdefault(c, (s, t))
    return out


def twist_pairs(target_kind_, mapping):
    """(Bend, Twist) bones of the figure whose Bend `mapping` drives and whose Twist it does not: the Bend's turn
    about the limb goes to the Twist."""
    driven = set(mapping.values())
    return [(b, t) for b, t in sorted(TWISTS.get(target_kind_, {}).items()) if b in driven and t not in driven]
