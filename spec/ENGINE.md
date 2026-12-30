# A figure for a game engine (version 1)

What **File > Export > Daz Figure for Unity or Unreal** writes (`blender/ropeway/engine.py`, `crates/dbb-format/src/engine.rs`,
root plan items 114, 115, 119, 139 and 145): an FBX file and, next to it, `<name>.correctives.json`, which says what drives the corrective
shapes, and with pictures (2K unless told otherwise) `<name>.materials.json` and the folder `Textures`.
`tests/blender/_engine.py` reads both the way described here, without the extension's code.

**Nothing here was tried in Unity or Unreal.** The files are read back and compared with the figure in Blender; how an
engine imports them, retargets the skeleton or lights the skin is not known.

The files are written under names that end in `.tmp`, which Unity does not import, and take their places together once all
are whole: when one of the old ones is held by another program, all the old ones stay. After that, what an earlier export
of the same name wrote and this one did not (for the other engine, without pictures) is deleted and named in the report, for a
material in the engine may still use it: the pictures the old `<name>.materials.json` lists, and that file itself when the new
export has none. Deleted is only what bears a name as below in the folder `Textures`; whatever else the list says, a picture
that another `*.materials.json` of the folder lists and one that an image in Blender shows stay. When one of these files
cannot be read, nothing is deleted, and the report names that file where something would have been.

## The FBX file

- Centimetres, Y up, FBX 7.4 binary, written by Blender's own exporter from copies. No node has a scale.
- One armature object, `root`, holds everything. For Unity it is not turned and the data below it is Y up; for Unreal it
  is turned -90 degrees about X and the data below it is Z up.
- Bones: Daz's, with Daz's names and parents, at rest, with no scale of their own; none of Ropeway's helper bones and no
  `_end` bones. A bone's Y axis runs along it. A bone called `root`, in whatever case, has a number (`root_2`), as the
  armature is a node of that name: an engine and the script find a bone by its name. The JSON file has that name too.
- The figure's shape is the one it has now, its shape sliders included. The pose is left out, and so are the values of the
  ARKit names and of the face and pose sliders (named in the report); in an animation, the bones they turn have them. A
  figure mirrored by a negative scale is refused.
- Meshes: the figure, what it wears, and what one of its bones holds, if shown and rendered. A geograft is welded into its
  figure's mesh, wherever it is shown itself, and the faces it hides are gone, as is every face `Daz Hidden Parts` hides
  while it is on. Faces look outwards, also those of a mirrored mesh; smooth and sharp edges are kept. A mesh called `root`
  or like a bone has a number after its name, as those are nodes already.
- Faces whose material shows nothing are left out, as an engine may draw them solid: its opacity is 0 everywhere, without a
  picture, a driver or an animation, and it is no glass. The report names the materials, and the meshes of which nothing is
  left. An opacity of nearly 0 is one.
- The name of a mesh's data stands in the file as the name of all its shapes, and Unreal takes it and one character more off a
  shape's name that begins with it, in whatever case (`Mouth` and the shape `mouthClose`). It is the mesh's name, or, where a
  shape's name begins with that, `<mesh> mesh 1`. The node keeps its name.
- One UV map, the one that is rendered. Without pictures of Ropeway's own the report names the others, and the pictures that
  are in Blender only (packed, or never saved), to which the file cannot point.
- In any case the report names the pictures whose file is gone.
- What a bone holds has the shape its modifiers give it. What the armature deforms does not, as its shape keys would be lost
  with that: such modifiers are named in the report. Subdivision is not applied.
- Not in the file, and named in the report: hidden meshes (those only in a collection that is left out too), figures of
  their own, shells, strand hair, what the Rigify rig or a bone of the user's own holds. The weights on such a bone go to
  Daz's bones of the same vertices.
- Weights: every bone of a vertex for Unity (Genesis 9: up to 10), the 12 heaviest for Unreal, which takes no more. They add
  up to 1. Both engines keep fewer unless told otherwise; the report says so when it matters (from the manuals of Unity 6
  and Unreal 5.9, read 2026-12-29):
  - Unity keeps 4: Skin Weights in the model's Rig tab, Custom with the number of bones, **and** Skin Weights in Project
    Settings > Quality, Unlimited in every level the game uses (a new URP project has 4 on PC and 2 on phones);
  - Unreal keeps 8: Unlimited Bone Influences in Project Settings > Engine > Rendering, then a restart and a new import.
- Skinning in the engines is linear. Daz and Blender here keep the volume, so elbows, shoulders and hips look different,
  and Daz's correctives were made for Daz's way.
- Shape keys, all at 0: one per ARKit name; one per corrective, but for muted ones; the other face and pose sliders if asked
  for, except those that turn a bone of the body. A mesh has only the shapes that move it by more than 0.001 cm. When a
  formula of a mesh cannot be worked out, the mesh is without correctives, and named in the report.
  - A name has one meaning: Unreal makes one shape of those that have the same name on different meshes, in whatever case. An
    ARKit name or a slider is the same on all of them, so lashes and clothes follow the face. Correctives that follow
    something else have a number after the name: for Unreal in the whole file, for Unity in a mesh. `Basis`, the shape the
    others start from, is taken in whatever case.
  - Blender keeps 63 bytes of a name (UTF-8): a longer one is cut between two characters, with room for its number.
  - For Unreal, `_` stands for each character it replaces itself (a space, a tab, a line's end and
    ``" ' , / . : | & ! ~ @ # ( ) { } [ ] = ; ^ % $ ` \ * ? < >``), a number comes after a `_` too, and names are told apart after that.
    The JSON files have the names of the FBX file.
  - A corrective whose shape key has a vertex group moves each vertex by what it does times the vertex's weight there, as in
    Blender; the file itself has no such weights (every value of `FullWeights` is 100).
  - An ARKit shape is what the figure shows with that name at 1, at rest: what the jaw, eye and lid bones it turns do to the
    skin is in it as a straight move. Halfway, `jawOpen` is therefore not quite where the turned jaw would be.
  - Blender's own importer gives a file for Unity back with a shape key per ARKit name, each with its shape: how other
    programs that look for these names get them (root plan item 151; `check_read_back` in `tests/blender/_engine.py`).
  - Shape sliders that scale or shift neighbouring bones differently leave the vertices between those bones off by a little
    once a shape and a pose act together (0.23 cm at most on the generated figure made to provoke it).
- Animation, if asked for: the scene's frame range, or its preview range while that is on, one key per frame, for `root`, the
  bones and the shape keys, the correctives included: no script is needed to play it. The body's shape does not change in it:
  shape sliders with keys stay at the value they have now, and are named in the report.

## The pictures

An imported Daz material is layers of gloss, tiled detail and pictures of several sizes; an engine takes one picture for
each of a few things. Blender's Cycles paints them (`blender/ropeway/engine_textures.py`) from copies: PNG, 8 bits, up to
2048 or 4096 pixels across, less where the material's own pictures are smaller, 8 x 8 for a single value.

- One set of pictures is one material of the file, named after the largest of those it stands for. Materials of a mesh share
  a set when their faces lie on the same UV tile, do not repeat and are of one kind of opacity: the body of Genesis 9 has 5
  sets, not 7 materials. The UVs of the file are moved to the tile 0 to 1. A pattern that repeats across the faces stays a
  pattern that repeats: its UVs reach over the tile's edge. A material whose faces lie on several tiles that do not look the
  same (a picture for each tile, or a pattern that does not fit a tile a whole number of times) has one picture all the
  same, wrong in part, and is named in the report.
- Files: `Textures/<fbx name>_<material>_<picture>.png`, of letters, digits and `_`, with a number where another set of the
  file or another `*.materials.json` of the folder has that name, in whatever case. Unity looks for a model's pictures in a
  folder of this name.
- A material of the file has the user's name, with a number where the file has that name already (the same material on another
  mesh, painted or not). Names that differ in case only count as the same, and for Unreal, where the names are as those of the
  shapes above and of up to 255 bytes, so do those that differ in `.` and `_`. This holds without pictures too. An engine
  would have to tell such materials apart itself: Unreal 5.9 calls the second `<name>_ncl_1`, which `<name>.materials.json`
  does not say, and versions before the end of 2025 gave both the same one (from its source code, not tried).
- Unreal uses a material of the same name that is in the folder already, not the file's: two figures go into a folder each.
- A node that names no UV map reads the one that is rendered, as in Blender, in a group too.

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
A material that reads what no picture has is painted all the same, not as Blender shows it, and named in the report with what
it reads: a colour attribute or another attribute, the Generated, Object, Camera, Window or Reflection coordinates (Generated
also where nothing is linked to a noise or another pattern), Fresnel, Layer Weight. Only nodes that lead to the surface count.

## The JSON file

UTF-8, one object. No engine moves the correctives by itself: a script of the project's own has to, each frame after the
animation.

| Field | Value |
|---|---|
| `format`, `version` | `"ropeway-engine-correctives"`, `1` |
| `fbx` | the FBX file's name |
| `engine` | `"unity"` or `"unreal"` |
| `bones` | `[{"name", "order", "start"}]`: the bones whose turns are read |
| `controls` | `[{"id", "value", "factor", "min"?, "max"?, "inputs"}]`: in this order, a control reads only earlier ones; when two meshes have different formulas under one id, the second has a number after it |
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
