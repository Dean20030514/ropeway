# A figure for a game engine (version 1)

What **File > Export > Daz Figure for Unity or Unreal** writes (`blender/ropeway/engine.py`, `crates/dbb-format/src/engine.rs`,
root plan items 114 and 115): an FBX file and, next to it, `<name>.correctives.json`, which says what drives the corrective
shapes, and with pictures (2K unless told otherwise) `<name>.materials.json` and the folder `Textures`.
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

## The pictures

An imported Daz material is layers of gloss, tiled detail and pictures of several sizes; an engine takes one picture for
each of a few things. Blender's Cycles paints them (`blender/ropeway/engine_textures.py`) from copies: PNG, 8 bits, up to
2048 or 4096 pixels across, less where the material's own pictures are smaller, 8 x 8 for a single value.

- One set of pictures is one material of the file, named after the largest of those it stands for. Materials of a mesh share
  a set when their faces lie on the same UV tile, do not repeat and are of one kind of opacity: the body of Genesis 9 has 5
  sets, not 7 materials. The UVs of the file are moved to the tile 0 to 1. A pattern that repeats across the faces stays a
  pattern that repeats: its UVs reach over the tile's edge.
- Files: `Textures/<fbx name>_<material>_<picture>.png`. Unity looks for a model's pictures in a folder of this name.

| Picture | Unity | Unreal |
|---|---|---|
| base colour, sRGB; opacity in the alpha unless opaque | `_BaseMap` | `_BaseColor` |
| normal, tangent space; none where nothing bends the surface | `_Normal`, green up | `_Normal`, green down |
| mask, not sRGB | `_MaskMap`: R metal, G 1 (occlusion), B 1 (detail), A smoothness (1 - roughness) | `_ORM`: R 1 (occlusion), G roughness, B metal |

The channels are those of the engines' manuals for Unity's Lit shaders (read 2026-12-29); for Unreal, roughness and metal in
one "ORM" picture is a custom, not a rule.

`<name>.materials.json`: `format` (`"ropeway-engine-materials"`), `version` (1), `fbx`, `engine`, `mask` (what each channel
holds), `normal` (`"green up"` or `"green down"`) and `materials`: `[{"material", "mesh", "of", "opacity", "color", "mask",
"normal"?}]`, with the name in the file, the figure's materials it stands for, `"opaque"`, `"cutout"` (hair cards, lashes)
or `"blend"` (what one looks through: the eyes' moisture, tears, glass), and the paths beside the FBX file.

**The FBX file links base colour and normal only.** The rest is to be set in the engine:

- Unity: the normals as texture type Normal Map; the masks without sRGB, in Metallic and in Occlusion of a URP Lit or
  Standard material (the same picture twice), in Mask Map of an HDRP one, with Smoothness at 1. Surface type by `opacity`:
  alpha clipping for `cutout`, Transparent for `blend`.
- Unreal: the masks with compression Masks and without sRGB, the normals as Normalmap; roughness from green, metal from
  blue. Blend mode Masked for `cutout`, Translucent for `blend`.
- `blend` materials are clear with a shine: keep the engine's highlights on what is transparent (Unity: Preserve Specular
  Lighting; Unreal: a translucent lighting mode with specular).

**Not in the pictures**: the light that skin scatters (set it up with the engine's own skin shading), how strong the gloss is
(engines assume the 4 % of plain surfaces; Daz skin and cloth often have much less, so they look oily until Unreal's
Specular is turned down: 7 to 11 of 255 on average in the renders of the check, most of all that is lost), a second layer of gloss (its roughness
is mixed in), glow (named in the report), displacement, and occlusion.
A material with a node that cannot be read as colour, roughness, metal, opacity and normal is left as it is, and named; so is
one whose faces have no place in the UV map.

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
