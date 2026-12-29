# A figure for a game engine (version 1)

What **File > Export > Daz Figure for Unity or Unreal** writes (`blender/ropeway/engine.py`, `crates/dbb-format/src/engine.rs`,
root plan item 114): an FBX file and, next to it, `<name>.correctives.json`, which says what drives the corrective shapes.
`tests/blender/_engine.py` reads both the way described here, without the extension's code.

**Nothing here was tried in Unity or Unreal.** The files are read back and compared with the figure in Blender; how an
engine imports them, retargets the skeleton or lights the skin is not known.

## The FBX file

- Centimetres, Y up, FBX 7.4 binary, written by Blender's own exporter from copies. No node has a scale.
- One armature object, `root`, holds everything. For Unity it is not turned and the data below it is Y up; for Unreal it
  is turned -90 degrees about X and the data below it is Z up.
- Bones: Daz's, with Daz's names and parents, at rest, with no scale of their own; none of Ropeway's helper bones and no
  `_end` bones. A bone's Y axis runs along it.
- The figure's shape is the one it has now, its shape sliders included. The pose is left out, and so are the values of the
  face and pose sliders (named in the report); in an animation, the bones they turn have them.
- Meshes: the figure, what it wears, and what one of its bones holds, if shown and rendered. A geograft is welded into its
  figure's mesh and the faces it hides are gone, as is every hidden face. Not in the file, and named in the report: hidden
  meshes, figures of their own, shells, strand hair. Subdivision is not applied.
- Weights: every bone of a vertex for Unity (Genesis 9: up to 10; Unity keeps 4 unless the import settings say otherwise);
  the 12 heaviest for Unreal, which takes no more. They add up to 1.
- Skinning in the engines is linear. Daz and Blender here keep the volume, so elbows, shoulders and hips look different,
  and Daz's correctives were made for Daz's way.
- Shape keys, all at 0: one per ARKit name; one per corrective; the other face and pose sliders if asked for, except those
  that turn a bone of the body. A mesh has only the shapes that move it by more than 0.001 cm.
  - An ARKit shape is what the figure shows with that name at 1, at rest: what the jaw, eye and lid bones it turns do to the
    skin is in it as a straight move. Halfway, `jawOpen` is therefore not quite where the turned jaw would be.
  - Shape sliders that scale or shift neighbouring bones differently leave the vertices between those bones off by a little
    once a shape and a pose act together (0.23 cm at most on the generated figure made to provoke it).
- Animation, if asked for: the scene's frame range, one key per frame, for `root`, the bones and the shape keys, the
  correctives included: no script is needed to play it.

## The JSON file

UTF-8, one object. No engine moves the correctives by itself: a script of the project's own has to, each frame after the
animation.

| Field | Value |
|---|---|
| `format`, `version` | `"ropeway-engine-correctives"`, `1` |
| `fbx` | the FBX file's name |
| `engine` | `"unity"` or `"unreal"` |
| `bones` | `[{"name", "order", "start"}]`: the bones whose turns are read |
| `controls` | `[{"id", "value", "factor", "min"?, "max"?, "inputs"}]`: in this order, a control reads only earlier ones |
| `shapes` | `[{"mesh", "shape", "control", "less"}]`: the shape keys to set |

**1. The angles of each bone of `bones`.** `turn` is how the bone is turned from its rest in its own axes: with its local
rotation `rest` in the file and `now` in the pose, `turn = conjugate(rest) * now`. Then `start * turn` (`start` is a
quaternion w, x, y, z), written as Euler angles in degrees in the bone's `order` (`"XYZ"`: about X first). Two sets of
angles give the same rotation; take the one whose absolute values, each brought into -180 to 180, add up to less.

Both engines mirror the file. Give the formulas the file's quaternion, not the engine's:

| | file's (x, y, z, w) from the engine's (x, y, z, w) |
|---|---|
| Unity (mirrors X) | (x, -y, -z, w) |
| Unreal (mirrors Y) | (-x, y, -z, w) |

**2. The value of each control**, from its `inputs`, each with either a `bone` with `axis` (`"x"`, `"y"`, `"z"`) and `sign`
(read: `sign` times that angle) or a `control` (read: its value), and an `op`:

- `"add"`: `read * scalar + addend` is added to the sum;
- `"spline"`: the curve's value at `read` is added to the sum. `keys` is `[[x, y, slope before, slope after], ...]`: a
  cubic (Hermite) between two keys, as Unity's `AnimationCurve` and Unreal's rich curves have, and the end keys' values
  outside them. With `"step": true` each key's value holds until the next key;
- `"multiply"`: `read * scalar + addend` multiplies the product.

The value is `(value + sum) * factor * product`, kept within `min` and `max` where they are given.

**3. The weight of each shape** (1 is 100 %): the value of its `control`, minus `less` (what is already in the mesh). It
may be negative.
