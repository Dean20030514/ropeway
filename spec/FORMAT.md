# Exchange package format 0.12

The format both plugins use. "Daz to Blender" writes a package from Daz Studio and Blender reads it; "Blender to Daz"
writes DSON assets (`.dsf` morphs, `.duf` shape and pose presets) and displacement maps (`.png`) into a content
directory, and
clothing made in Blender (`.duf` props) into the package, with a package that lists them, which Daz Studio reads.

The reference implementation is `crates/dbb-format` (Rust); `crates/dbb-format-py` makes it the Python module
`dbb_format` for Blender and the tools. The record tables below are parsed by `crates/dbb-format/tests/spec_sync.rs`
and must match `RECORDS` in `crates/dbb-format/src/schema.rs`: change both together.

## Package layout

A package is a folder:

```
<name>/
  manifest.json          the Manifest record
  objects/<id>.json      one Object record per entry in manifest.objects
  objects/<id>.bin       the large arrays of that Object (binary, see "Array files")
  textures/...           optional: images the writer created, referenced by MaterialValue.image
  strands/<id>.bin       optional: the strands of an Object with `strands` (binary, see "Strands")
  hd/<id>.bin            optional: the subdivided shape of an Object with `hd` (binary, see "HD shapes")
  cache/<id>.pc2         optional: the shape at every frame of an Object with `cache` (PC2, see "Vertex caches")
  clothing/<name>-<time>.duf   optional (blender_to_daz): the prop of a `clothing` asset (see "Clothing")
  clothing/textures/...  optional (blender_to_daz): images of clothing that is not saved as an asset
  props/<name>-<time>.duf      optional (blender_to_daz): `prop` assets, one and what hangs from it (see "Props")
  props/textures/...     optional (blender_to_daz): images of props that are not saved as assets
```

- `textures/` holds images that exist only while the writer runs, such as the composites Daz Studio makes of layered
  images (Layered Image Editor) in its temporary folder. Images in content libraries are referenced by absolute path,
  not copied.

- Files are JSON without a byte order mark. Numbers are JSON numbers; `NaN` and infinities are not allowed. Arrays and
  objects are at most 128 levels deep in each other (packages use 10): a reader refuses a file with more, whatever else is
  in it (`json::DEPTH`; root plan item 145: 20,000 levels ended Blender).
- Writers write pure ASCII: every non-ASCII character in a string is escaped as `\uXXXX`. DAZ Script's `DzFile`
  writes text as Latin-1 (measured in Daz Studio 6.26: other characters become `?`), so the Daz side must escape, and
  both sides follow one rule. Readers accept any UTF-8 JSON.
- Paths inside the package are relative, use `/`, and stay inside the package folder.
- Paths outside the package (textures, written assets, content directories) are absolute and use `/`
  (`C:/Users/...`), as Daz Studio writes them.

## Versions

- `format_version` is `"MAJOR.MINOR"`. A reader accepts a package with the same MAJOR; while MAJOR is 0 it also
  requires the same MINOR, because 0.x versions may change anything.
- Readers ignore fields they do not know (forward compatibility). The validator's strict mode reports them, so a
  writer's tests catch misspelled fields.
- Changes in 0.2: the optional `textures/` folder and package-relative `MaterialValue.image` paths (rule 11);
  colours of 8-bit Daz colour properties are written linear like every other colour (0.1 writers gave their sRGB
  values).
- Changes in 0.3: pose-driven correctives (Morph `kind` `corrective` with `Morph.control`), `Object.controls` and
  `Object.driven_channels` on figures (see "Controls"), rules 12-14; corrective morphs are left out of the rest shape.
- Changes in 0.4: geografts (`Object.graft` on figures, the Graft record, rule 16; see "Geografts"); fitted figures'
  own correctives and `controls` (see "Controls"), and projected morphs follow the `conform_target`'s (rule 13) rather
  than the root figure's.
- Changes in 0.5: geometry shells (`Object.shell`, the Shell record, rule 17; see "Shells").
- Changes in 0.6: hair strands (`Object.strands`, the Strands record, the `strands/` folder, rule 18; see
  "Strands").
- Changes in 0.7: HD shapes (`Object.hd`, the HD record, the `hd/` folder, rule 19; see "HD shapes"); displacement
  map assets (AssetEntry `type` `displacement` and its four fields, rule 20; see "Displacement maps").
- Changes in 0.8: clothing made in Blender (AssetEntry `type` `clothing`, `projection` and `saved_path`, rule 21, the
  package's `clothing/` folder; see "Clothing").
- Changes in 0.9: sliders (see "Sliders"): `Control.slider` and `Control.group`, Morph `kind` `expression`,
  `Object.offset_channels` and `Object.driven_pivots` (the DrivenPivot record), rules 13 and 14; the rest shape and the
  skeleton are measured with the sliders' own values at 0.
- Changes in 0.10: animation (see "Animation"): `Manifest.timeline` (the Timeline record), `Object.animation` (the
  Animation and AnimatedChannel records), `Object.node` (the Node record), rule 22; a `blender_to_daz` package with a
  timeline carries animated pose presets; `Object.cache` (the VertexCache record, `cache/<id>.pc2`, see "Vertex
  caches"), rule 23; `Manifest.content_dirs`, rule 24; `Object.fitted_to` (the FittedTo record, see "Fitted to a
  figure not in the package"), rule 25, and rules 12 and 13 for it. These were added as optional fields without a new version
  (0.10 was not released yet), so a 0.10 reader that does not know one ignores it.
- Changes in 0.11: pose updates (`Object.update` and `Object.update_of`, rule 26; see "Pose updates") and slider
  updates (`Object.update` `"sliders"`; see "Slider updates"). A 0.10 reader would take an update for a figure
  without a mesh, so the version changes, and 0.11 readers do not read 0.10 packages (rule 1). Array files
  (`objects/<id>.bin`, the Block record, rule 27; see "Array files"; plan item 15.3) were added before 0.11 was
  released: the vertices, faces, UVs, skin weights and morph deltas left the object files.
- Changes in 0.12 (plan item 17.2): pose presets "Blender to Daz" writes hold the channels' own values, as Daz's own
  presets do, so that one loaded on its own shows the pose (they held what Daz shows, and Daz added what formulas
  give once more: twist bones twice, Genesis 9's eyes at -6 and +6); `AssetEntry.shown` (rule 28) gives the loader
  what Daz should show. A channel formula that is the same in every pose and for every slider value but adds
  something (Genesis 9's eyes) is an offset channel with a constant control. A 0.11 loader would take the own values
  for what Daz shows, so the version changes. Also in 0.12 (plan item 17.3): `Bone.rotation_limits` (rule 29, see
  "Limits"); and (plan item 18.2) 8-bit colour properties are converted to linear with gamma 2.2, as Daz converts
  them (0.2-0.11 writers used the sRGB curve, which lifts dark channels: 8-bit 40 gave 0.021 instead of 0.017).
  And (plan item 19.1) cameras: `Manifest.cameras` (the Camera and CameraAnimation records, rule 30; see
  "Cameras"); a `daz_to_blender` package may hold cameras only (rule 2). And (plan item 19.2) lights, the environment
  and the tone mapper: `Manifest.lights`, `environment` and `tone_mapping` (the Light, Environment, SunSky and
  ToneMapping records, rule 31; see "Lights and environment"); a `daz_to_blender` package may hold them only. And
  (plan item 20) clothing's mesh smoothing, face groups and content type: `AssetEntry.smoothing` (the Smoothing
  record), `face_groups` and `content_type` (rule 21; see "Clothing"); without `smoothing` the item gets none, as
  0.8-0.11 loaders did. And (plan item 21.1) shape sliders: `Control.shape`, `Morph.base`, `Object.scale_channels`
  (the ScaleChannel record) and `DrivenPivot.point` (see "Sliders"), rules 13, 14 and 26; the figure's
  `Object.world_matrix` applies after the scale rule of "Space and units" (it was inside it, which dropped a figure's
  scale from bones that do not inherit scale). And (plan item 21.2c) shape presets: `AssetEntry.type` `shape`
  (rule 32; see "Sliders" and "DSON assets written by Blender to Daz"). Added as an optional field after 0.12 was
  released (root plan item 85): `Object.smoothing` and `Smoothing.collision_item` (rule 33; see "Mesh smoothing"),
  (root plan item 113) `ToneMapping.burn_per_component` and `white_point` (see "ToneMapping"),
  (root plan item 90) `Object.parent_bone` (rule 34; see "Animation") and (root plan item 96) `Object.sculpts` (the
  Sculpt record, rule 35; see "Sculpts"), and (root plan item 97) `hidden_viewport` and `hidden_render` of an Object or
  a Light and the Object's `hidden_faces` and `hidden_faces_render` (rule 36; see "Hidden things"), and (root plan item 98) the Manifest's `groups` and `instances` and an Object's
  `instanced_only` (rule 37; see "Groups and instances"), and (root plan item 132) `Camera.owner` and
  `AssetEntry.in_world` of a pose without a timeline (rules 30 and 28); a 0.12 reader that does not know them ignores them. And (root
  plan item 101) props: `AssetEntry.type` `prop` (rule 38; see "Props"), which a 0.12 loader that does not know it leaves
  out: a package of props has nothing it loads, and it says so. And (root plan item 149) `AssetEntry.owner` of a prop
  (rule 38; see "Props"): a loader that does not know it adds another one.
- Mailbox messages are not part of this format: they have a specification and a version of their own (see
  "Mailbox").

## Array files

The arrays that make up most of a package (Genesis 9 with 398 sliders: 51.4 MB of JSON objects, 15.5 MB with array
files) are kept in binary, one file per Object: `objects/<id>.bin` next to `objects/<id>.json`, little-endian, no
header. In the object file each of these fields holds a Block (`{"offset": 0, "count": 27503}`): `offset` is where
its bytes start in the array file, `count` the number of items of the array. Readers put the array in place of the
Block before anything else, so the record tables, the rules and every program after reading see the arrays.

| Field | Bytes at `offset` |
|---|---|
| `Mesh.vertices` | `count` × 3 float64 (x, y, z) |
| `Mesh.faces` | `count` uint32 corner counts, then every corner's vertex index (uint32), face after face |
| `Mesh.face_group_indices`, `Mesh.face_materials` | `count` uint32 |
| `UVSet.coords` | `count` × 2 float32 (u, v) |
| `UVSet.face_indices` | every corner's coordinate index (uint32), face after face, as `Mesh.faces` gives the corners; `count` is the number of faces |
| `Skin.weights` (each bone) | `count` uint32 vertex indices, then `count` float32 weights |
| `Morph.deltas` | `count` uint32 vertex indices, then `count` × 3 float32 offsets (dx, dy, dz) |

- Each Block starts at a multiple of 4 bytes, the vertices' at a multiple of 8. Blocks may come in any order; bytes no
  Block names are ignored.
- The vertices are float64 because the rest shape is a sum the writer works out (the morphs at their values on the
  base shape); measured on Genesis 9 (plan item 15.3, 2026-12-08), 10966 of its coordinates are not float32 values,
  and storing them as float32 would move 721 coordinates of the meshes and 27503 of the shape keys in Blender by one
  float32 step. Daz Studio keeps the UVs, weights and morph deltas it reads as float32; a delta the
  writer adds up from several morphs (a shape morph that drives others) is rounded to float32 when it is written.
- `crates/dbb-format/src/arrays.rs` (`dbb_format.arrays`) reads and writes array files; `package.read_package` and
  `package.read_object` give the Objects with their arrays in place.

## Space and units

- All coordinates are in Daz Studio's space and units: centimetres, right-handed, Y up, figures facing +Z.
- The Blender side converts: a Daz point `(x, y, z)` becomes `(x, -z, y) / 100` metres in Blender (Z up, facing -Y);
  quaternions `(w, x, y, z)` become `(w, x, -z, y)`. `crates/dbb-format/src/axes.rs` holds the conversions.
- `mat4`: 4 rows of 4 numbers, row-major, acting on column vectors; the translation is in the last column and the last
  row is `[0, 0, 0, 1]`.
- `quat`: `[w, x, y, z]`, unit length (within 1e-4), a Hamilton quaternion that rotates a vector as `q v q*`. Daz
  Studio's `DzQuat` is the conjugate (it rotates as `q* v q`): an exporter writes the conjugate of what DAZ Script
  returns, and an importer conjugates before handing a quaternion to DAZ Script (`quat_from_daz` in
  `crates/dbb-format/src/rotation.rs`). `DzMatrix3` from `getWSTransform()` already acts on column vectors.
- Angles are degrees, as in Daz Studio.
- A bone's local rotation from its rotation channels (`BonePose.rotation`) is `O * R * O^-1`, where `O` is
  `Bone.orientation` and `R` applies the axis rotations in `Bone.rotation_order`, first letter first (`"YZX"`:
  `R = Rx * Rz * Ry`). Its world rotation is the parent's world rotation times the local rotation.
  `crates/dbb-format/src/rotation.rs` implements this; `accept daz-check probe` compares it with Daz.
- `Object.world_matrix` and `BonePose.world_matrix` map rest-shape points (`Mesh.vertices`, `Bone.center`) to world
  space: Daz's `getWSTransform()` (which acts on points relative to the node's centre) times a translation by
  `-center`. A bone's matrix is `Object.world_matrix * W`, with `W` following from its channels as
  `W = W_parent * T(center + translation) * (O R O^-1) * (O S O^-1) * T(-center)`: `S` the scale channels times
  the general scale, the translation in the parent's frame, `W_parent` the parent's `W` (the identity for root
  bones). `center` is the joint centre as it is: `Bone.center`, moved where sliders move it (`driven_pivots`,
  see "Sliders"). A bone whose `Bone.inherits_scale` is false (every Genesis 9 bone but `hip`) puts its centre where
  this formula does, but its linear part is `Q * (O R O^-1) * (O S O^-1)` with `Q` the rotation of `W_parent`'s linear
  part (polar decomposition): a scaled parent moves it without scaling it. The figure's own scale (in
  `Object.world_matrix`) reaches every bone: Genesis 9 scaled to 0.9 has every bone at world scale 0.9 (2026-12-11).
  `crates/dbb-format/src/pose.rs` (`dbb_format.pose`) implements this;
  measured on Genesis 9 in Daz Studio 6.26 (138 bones, 3 poses) within 2.1e-5 cm, with scaled bones (2026-12-06,
  2 poses, per-axis and general scale on the hip, spine, arm and leg) within 2.7e-5 cm (full inheritance: 17.7 cm
  off), and with the shapes of three characters (figure scaled to 0.915-0.951, 112 bones scaled) within 3e-5 cm.
  Before 0.9 `inherits_scale` was not modelled; packages hold the same records either way.

## Shapes and morphs

- `Mesh.vertices` is the rest shape at the base resolution, in the geometry's original vertex order: what Daz Studio
  shows (before skinning) with the figure's bone channels at rest (rotations and translations 0, scales 1; what other
  properties add to a channel through ERC stays, e.g. Genesis 9's eye convergence), the pose sliders' own values at 0
  and the shape sliders at their `value` (see "Sliders"), and the morphs listed in `Object.morphs` at 0, except those
  with a `base`, which are at it. Every other morph is applied at its value in that rest
  pose, pose-driven correctives (JCMs) that are not exported included. A fitted object's rest shape is measured with
  its figure in the rest pose. The rest shape does not depend on the current pose.
- Each `shape` Morph's `deltas` are offsets from `Mesh.vertices`: the change of the rest shape when its control goes
  from 0 to 1, including every morph that control drives through formulas (exported correctives and expression
  morphs excluded). A `corrective` or `expression` Morph's `deltas` are the morph's own offsets, applied at the value
  of its control less its `base` (see "Controls" and "Sliders"). A fitted object carries a Morph of the same name when the morph of
  the figure it is fitted to moves it (projected morphs); importers drive it from that figure's (`conform_target`,
  rule 13, or the figure `fitted_to` names): a geograft on clothing follows the clothing, which follows the body.
- Setting every `shape` Morph's shape key to its `value` and every `corrective` and `expression` one to its control's
  value less its `base` in the rest pose (sliders at their `value`) reproduces the shape Daz Studio shows before
  skinning.
- Blender keeps 63 bytes of a shape key's name (UTF-8). In the place of a longer `Morph.name` a reader has its first 54
  bytes, less a character they cut in two, then `~` and the first 8 digits of the SHA-1 of the whole name, and so for
  `AnimatedChannel.morph` (`package::read_package`, `sliders::property_name`; root plan item 145). The same morph has the
  same name in every package, two that start alike have two, and what drives the shape key finds it. A morph that
  `Object.sculpts` lists keeps its name: Blender knows by it which of the user's shape keys it is (see "Sculpts").
- The original vertex order and `Source.vertex_count` are what let "Blender to Daz" write morphs Daz accepts: an
  exporter refuses a mesh whose vertex count differs from `Source.vertex_count`.

## Hard edges

Daz Studio smooths over an edge when the angle between its two faces is below the `Angle` (degrees) of both faces' materials
and `Smooth` is on for both (`Material.properties`; root plan item 138). An importer marks the other edges sharp on a mesh
whose `subd_viewport_level` and `subd_render_level` are both 0, from the points of the rest shape: a subdivided mesh is
smooth throughout in Daz Studio. A face's direction is that of its first three corners. A material without these two
properties smooths everything (`buffers::hard_edges`, `material::smoothing_angle`).

## Sculpts

Root plan item 96: a shape key sent to Daz Studio is a morph there (see "DSON assets written by Blender to Daz"). It is
the user's own sculpt, which Blender has already, not another body: without this section every later package would
measure a rest shape with the sculpt in it, and the reader would not find its figure.

- Writer: a morph is a sculpt when its file is in a folder `Morphs/DazBlenderBridge` or it is in the property group
  `/Morphs/DazBlenderBridge`; one the loader put into another group is noted on its figure (data item `RopewaySculpts`,
  setting `names`, saved with the scene). One the pose or a slider drives is an ordinary morph again. Every package,
  updates and the figure `fitted_to` names included, is measured with the sculpts at 0, and `Object.sculpts` lists them
  with their values, those at 0 too. A whole export carries each one that is on as a `shape` Morph, asked for or not.
- Reader: it notes for each shape key it sends what the morph is called, the property group it is in and the value it
  went with (the group is kept when the key is sent again without one), and for each sculpt
  that comes in as a shape key the same. When Daz Studio's value of a sculpt is not the noted one, the shape key takes
  it (pose, slider and shape updates alike), unless it is driven or the user moved it too: then it stays, and the reader
  says so. A shape update leaves the deltas of a shape key the reader sent as they are and adds no second one; a shape
  key the user deleted or renamed since does not come back.
- A sculpt that came in as a shape key can be edited and sent again under its name; other Daz morphs cannot.

## Hidden things

Root plan item 97: what Daz Studio does not show is sent like everything else and stays hidden in Blender, where a click
on the eye shows it.

- Whole objects and lights: `hidden_viewport` when the node's `isVisible()` or `isVisibleInViewport()` is false,
  `hidden_render` when `isVisible()` or `isVisibleInRender()` is. Hidden groups around the node are in these three
  already (measured). A hidden figure says nothing of its clothing: Daz Studio shows that still. A hidden light gives no
  light in Iray in any of the three ways, and none in Blender.
- Parts of the body: the base mesh's faces Daz Studio leaves out, because their bone is hidden or they are hidden in the
  Geometry Editor, as `DzFacetShape.setFacetsForNodeVisibility` marks them on a copy of the mesh: `hidden_faces` those
  left out everywhere, `hidden_faces_render` those left out in renders only ("Visible in Render" off). A bone hidden in
  the viewport only marks none there.
- Reader: hidden objects get Blender's eye (`hide_set`) and `hide_render`; a hidden figure's armature goes with it. Hidden
  faces go into two face attributes (`dbb_hidden_faces`, `dbb_hidden_faces_render`) that a modifier "Daz Hidden Parts",
  the last one, reads: the mesh keeps every face, so the way back is as before. A geograft is part of its figure's
  mesh; a hidden one has all its faces in the attributes. Clothing gets no collision (see "Mesh smoothing") with a body
  that has hidden parts, and a body strands grow on shows all of it: both need the whole surface, and the reader says so.
- Updates ("Pose updates", "Slider updates", "Shape updates") leave what Blender shows as it is.

## Groups and instances

Root plan item 98. How Daz Studio draws was measured on 2026-12-25 in renders and the viewport (`platform-facts.md`).

- Groups: a group node (`DzGroupNode`, or a plain `DzNode`, a null) that is selected is a Group, with everything below it
  in the package: figures and props with what hangs on them, lights, cameras, instances and groups within. Reader: an
  empty at its `world_matrix` that its `members` hang on, except those with a `parent` of their own. A group below a
  selected object is no level of its own (what is in it hangs on that object), unless an instance draws it.
- Instances: an instance node (`DzInstanceNode`), or each item of an instance group (`DzInstanceGroupNode`), shows its
  target again: every object below the target, or with `single` the target alone, at
  `instance's world_matrix * inverse(target's world_matrix) * object's world_matrix`, the object's points first moved by
  the instance's `shift`. Daz Studio takes the instance's own centre (the node's origin) off the points where the
  target's belongs: `world_matrix` is the instance node's with the target's centre taken off, and `shift`, the target's
  centre less the instance's, is there when the two differ. The target's own place does not matter, its children's
  places relative to it do; the writer leaves out (warned) an instance of something scaled to nothing. An object hidden
  in Daz Studio (see "Hidden things") is hidden at the instances too, lights below the target give no light there, and
  instances below the target are not drawn again. An instance of an instance has the first one's target: the writer names
  the object itself.
- `instanced_only`: a target that is not among the selected nodes comes with it, but Blender shows it at the instances only.
- Reader: a target that is a prop or a group of props gets linked copies, one object per object drawn, with the same mesh:
  ordinary objects, children of the instance's own copy of the target, or for an instance group of an empty. They carry
  `dbb_instance_of` (the target's label) and none of the marks an import leaves on an object, so a later send never
  takes one for the original. A target with a skeleton, strands or a shell in it is moved into a collection of its own,
  which an empty shows ("collection instance"): its pose, sliders and clothing are the original's at any time; moving the
  original in Blender moves its instances with it, which Daz Studio does not do.
- Hidden objects in such a collection are switched off in the viewports (`hide_viewport`), not by the eye, which a
  collection instance does not heed.
- Updates carry neither, and "Update the shape" leaves both out.

## Geografts

A geograft is a figure Daz Studio welds into the figure it follows (`DzFigure.isGraftFollowing()`), such as anatomy
on a body or a graft on clothing. Its Object names that figure in `conform_target` and says in `graft` how the two
join; every other figure has `graft` null. Measured in Daz Studio 6.26 on Genesis 9 with the Genesis 9 Toon Eye Socket
and on G9 Base Shorts with the Toon Base Shorts graft (`tests/daz/probe_graft*.dsa`):

- Daz shows one welded mesh: the target's vertices, then the graft's. A graft face uses the target's vertex at a
  paired corner (`vertex_pairs`), and the target's `hidden_faces` are left out. The materials are the target's, then
  the graft's.
- A paired vertex is drawn where the target's vertex is, at rest and posed. The graft's own position for it is not
  used; it differs by up to 0.05 cm (the graft's own morphs and skinning).
- `hidden_faces` are the target faces the weld drops: Daz's `getFollowTargetHiddenFaces()`, the faces
  `getOriginalToWeldMeshList()` maps to -1, as indices into the target's `Mesh.faces`.
- Each object keeps its own vertices in their original order (rest shape, morphs, weights), so a morph written back
  matches each one's geometry.
- Importers show the welded mesh: hidden faces left out, paired vertices at the target's positions, normals and
  subdivision computed across the seam.
- A morph that moves both sides of the seam is a morph of the same name on each object; "Blender to Daz" writes both
  (see "DSON assets written by Blender to Daz").

## Fitted to a figure not in the package

Plan item 12.4: a figure fitted to another figure (clothing, conforming hair) can be sent without that figure, to be
attached to the figure already in Blender.

- Writer: the Object is measured exactly as it would be with its figure in the package (rest shape with the figure in
  the rest pose, projected morphs, correctives and their controls reading the figure's bones), and written with
  `conform_target` and `parent` null and `fitted_to` naming the figure: its node name, label, `asset_url` and vertex
  count, every bone's rest centre (as `Bone.center` would be) and some vertices of its rest shape (as `Mesh.vertices`
  would be, morphs exported with the same settings at 0). Geografts, shells and strands are not written this way.
- Reader: a figure already imported with the same name, `asset_url` and vertex count whose bones have these centres
  and whose rest shape has these vertices (within 0.001 cm) is that figure. The Object is then imported as a follower
  of it, as if its record had been in the package: extra bones added to its armature, deformed by that armature, its
  projected morphs driven by the figure's shape keys of the same name. A Rigify control rig the importer's own operator
  added poses that armature, which still deforms the figure, so it does not stop this (plan item 14.1); the Object's
  extra bones follow the figure's bones and get no control. When only one of several such figures had the label
  `fitted_to` gives when it was imported, it is that one or none: if its shape is another by now, the Object is not given
  to a twin that has the shape (root plan item 118). Anything else (no such figure, several, another
  shape, the figure's mesh deformed by another armature such as a Rigify rig made otherwise, a slider control the
  figure was imported without, sliders moving the Object's own bones) imports the Object on
  its own, as a figure with its own armature, with a warning; control inputs that read bones only the figure has then
  read their rest value.
- A different rest shape means the figure was changed in Daz Studio (or exported with other morphs as shape keys)
  since it was imported: the Object's rest shape includes what the figure's shape moves, so it would not fit.
- Exported without the shape groups the figure was imported with (a slider update, rule 26; a send with fewer groups
  chosen), a morph that reads a bone at rest and a shape slider is a corrective there, at 0 in the rest shape, where
  the import has it at its `base` (Genesis 9's BaseAnime eye morphs, 0.0968 with Base Anime Feminine). The reader
  therefore also takes the rest shape with every morph of the import that has a `base` and whose control reads a bone
  (through other controls too) moved from its `base` to 0; within 0.001 cm either way is a fit. Its own shape keys
  give the moves.

## Pose updates

Plan item 14.2: a `daz_to_blender` package can carry only the pose, the slider values, the transform and the
animation of figures already imported, without their meshes.

- Writer: each figure asked for (a fitted figure stands for the figure it is fitted to, through every follow link)
  and the figures fitted to it, each an Object with `update` `"pose"`. An update carries `skeleton`, `pose`,
  `controls`, `driven_channels`, `offset_channels`, `scale_channels`, `driven_pivots`, `world_matrix`, `node` and
  `animation` as a whole
  export has them, and no geometry: a `mesh` without vertices (`Source.vertex_count` 0), no `materials`, `morphs` or
  skin weights. The figure itself (`conform_target` null) has `update_of`, a FittedTo naming it as it is in the
  reader's scene: name, label, `asset_url`, vertex count, bone centres and rest-shape vertices, measured as a whole
  export with the same settings measures them (morphs exported as shape keys at 0, pose sliders at 0, shape controls at
  their values). Props, geografts,
  shells and strands are left out (the writer says so). Every Object of a package with an update is an update. The
  fitted figures' controls may lack links Daz makes only when a morph is dialled (see "Sliders"); after a whole export
  in the same session they are there.
- Reader: each `update_of` figure is found as a `fitted_to` figure is (see "Fitted to a figure not in the package":
  the same name, `asset_url` and vertex count, bone centres and rest-shape samples within 0.001 cm; when several fit,
  the only one imported under the same `label`, else the selected one). When one is not found the reader changes nothing
  and says to send the whole figure first. On the
  figure's armature: the armature object takes `world_matrix`; every bone of the update and of the figures fitted to
  it that the armature has takes its `pose` as on import (bones with slider parts the user's part); every slider
  Control the armature has a property for takes its `value`, except shape sliders: the shape stays what the user set
  in Blender, and the pose's own parts go onto it. The `driven_channels` are driven anew from the update's
  controls: their controls hold the user's own part as a constant (see "Controls"), so the drivers of the import
  would keep the twist, eyelid and pectoral turns sent then. Bones and sliders it lacks are reported, with how many
  and their names; so are a fitted figure's own bones whose centres differ from the armature's, except those its
  `driven_pivots` move (Genesis 9 Mouth's tongue follows a toe corrective, so its centres move with the pose). Without `animation`, an action the armature plays would hide the pose: it is set aside, kept, and
  reported. The action of the shape keys of the meshes the armature deforms is set aside the same way, with or
  without `animation` (an update carries no morphs, so their keys would be from before). What the reader keeps of
  each mesh for slider updates (see "Slider updates") takes the update's `pose`, and its formulas the update's formulas
  of the same id that read only controls it keeps, with the update's values (a driven channel's holds the user's part
  of the new pose), so a later slider update builds on the pose sent last.
- With a Rigify control rig made by the reader (plan item 12.3), the pose goes onto its controls as the reader moves
  Daz animation onto them (plan item 10.4), the limbs at FK; when the controls only take a pose, the action they
  play is set aside as above.
- With `animation`, the keys go into a new action with a slot of its own, as an import keys them; the action the
  armature had is kept. With a Rigify control rig the Daz bones' keys are then baked onto its controls, also into a
  new action.

## Slider updates

Plan item 14.3: a `daz_to_blender` package can add slider groups (see "Sliders") to figures imported without them,
with the clothing fitted to them, without sending the figures again.

- Writer: the figures as for a pose update, each an Object with `update` `"sliders"`, exported as a whole export with
  only the new groups chosen as sliders exports them (the other sliders are then constants or formulas, see
  "Controls"), keeping of the morphs only the expression morphs (a fitted figure's: also those that follow the
  figure's). It has no vertices, `materials`, skin weights or `animation`; `Source.vertex_count` is the vertex count of
  the mesh the morphs belong to. The figure itself has `update_of`, measured with every pose control that could be a
  slider at 0 (a whole export measures its rest shape with its own pose sliders at 0 and the other controls at their
  values), its samples including every vertex its morphs move; it has at least one slider. Shape groups are not added
  this way (rule 26): their rest skeleton and scale would have to change with them; the writer refuses them.
- Reader: the figure is found as for a pose update; each fitted figure among the meshes its armature deforms, by
  name, `asset_url` and vertex count (one not found is reported and left out). The reader keeps what each mesh was
  imported with: its controls, morph kinds, driven channels, offsets and centres (an import that does not keep them
  cannot be topped up: the reader asks for the whole figure). It merges the update into that per control id: a
  slider stays one; else a slider of the update becomes one; else a formula of the update replaces a kept formula
  (with the kept own value: what the figure was imported with, the user's part of a driven channel included) or a
  kept constant; else the kept control stays. Morphs, channels and centres of the update replace those of the same
  name or bone and axis, or are added. When a merged formula reads a control or a bone that the figure does not have,
  nothing changes and the reader says which. Then shape keys of the same name are rewritten, new ones added (a
  fitted figure's following ones follow the figure's key); the new sliders get properties at their `value`, the
  sliders already there keep theirs; bones get the helper bones their new offsets and centres need; the ARKit names
  are made again with their values kept; and every driver of the figure and its clothing is made anew from the
  merged formulas.
- A whole export puts the shape and pose of the controls it does not export into the rest shape and the pose. A slider
  update is therefore exact when the new groups' sliders were at 0 when the figure was sent whole; when one was not,
  the moved vertices differ from `update_of`'s samples and the reader refuses. A bone channel a new slider adds to
  keeps what was put into the pose then.

## Shape updates

Root plan item 83: a whole export can give the figures it holds their shape in the reader's scene, instead of coming in
as new objects. The package is an ordinary one; the reader is told so (`MAILBOX.md` M18's option `update_figure`, or a box
in File > Import). Their materials: "Material updates", with it or alone.

- The reader keeps, with each mesh it imports, the rest shape Daz sent (`Mesh.vertices`), what tells every morph's
  deltas from edited ones, and with the armature the scales Daz gave the figure and its bones. What differs from them
  later is the user's: a sculpt on the reference shape, a shape key edited. A figure is also recognized by the rest
  shape kept ("Fitted to a figure not in the package"), so a sculpt does not make the reader refuse a later update or
  clothing.
- The figure is the one with the same name, `asset_url` and vertex count, whatever its shape: the only one in the scene,
  else the only one imported under the same `label`, else the selected one. Before anything changes the reader refuses, saying why, when there is none or several; when its
  mesh has other faces or another vertex order, its bones other names, parents, axes or rotation orders; when the package
  lacks a slider the figure has, a `shape` or `expression` morph it was imported with, or every `corrective` one; when a
  new morph has the name of a shape key of the user's; when its data is linked or shared, or its armature is hidden. A
  fitted figure that does not match, or whose mesh is linked or shared (with what is fitted to it), is left out with a
  warning.
- Then, in place: the vertices of the reference shape and of every shape key move by the change of the rest shape; the
  morphs of the package replace the deltas the user has not changed (a shape key they edited stays, and is named when
  Daz changed its morph), new ones are added, one the user deleted stays away, one the package has no longer is at 0;
  rest bones, helper bones, drivers, formulas, slider defaults, scales and volumes are those an import of the package
  gives. Weights, modifiers, materials, constraints, actions, collections, shape keys and bones of the user's stay, and
  so do slider and shape key values the user has moved. The pose stays: Daz's is not taken. A Rigify control rig of the
  reader's is generated again at the new joints with the user's channels, constraints, properties, drivers and animation
  on it.
- Not taken: UVs, weights, HD detail, props, geografts, shells, strands, cameras, lights, world and exposure (nor the
  materials, unless they are asked for too); the reader names the objects it left out.
- A figure from a reader that did not keep the rest shape is measured against the package it was imported from, when
  that is still there and unchanged. Without it a sculpt on the reference shape cannot be told from Daz's shape: the
  reader refuses, and goes on without the sculpt only when the user says so. It then leaves every shape key that differs
  from the package's morph as it is, and names it.

## Material updates

Plan item 100: likewise a whole export can give the figures in the reader's scene the materials it holds (`MAILBOX.md`
M18's option `update_materials`, or a box in File > Import), with their shape or alone.

- The figure is found as for "Shape updates"; what belongs to it by itself: fitted figures by name, `asset_url` and
  vertex count, shells and strands by what they are on, props on it by name. What is not in the scene is named.
- With every material the reader makes it keeps what it built and which Material record it built it from. A record is
  another one when its shader or a property differs; an image of a library counts by its path, one in the package
  (`textures/`, written anew by every export) by its contents.
- A material whose record is the same is left alone, edited or not. One whose record differs is built again in place, so
  its name, its users and where it is assigned stay, but only while it still is as it was built: any other node, link,
  setting, value or picture, or an animation, is the user's edit, and the material stays and is named. Moving, naming
  and colouring nodes, and inputs that a later version of the reader adds with their default, are no edit.
- A surface that has another material in the scene, and a material linked from another file, stay and are named.
- A material from a reader that kept nothing is compared with what the package it came in builds, when that is still
  there and the reader still builds materials the same way; otherwise it counts as edited.

## Shells

A geometry shell (Daz `DzGeometryShellNode`: shaved hair, make-up and tattoo layers, toon outlines) has no geometry of
its own: Daz draws its target's mesh as Daz deforms it (pose, morphs, the same vertices and faces in the same order),
moved along the vertex normals by the shell's push modifier "Offset". Its Object is a `prop` with an empty mesh whose
`shell` names the target. Measured in Daz Studio 6.26 (`tests/daz/probe_hair.dsa`): BJ Shaved Hair V3 on Genesis 9
(offset 0.005 cm; the cached shell is Genesis 9's 25182 vertices, 0.00499 cm from the posed body on average) and the
Genesis 9 Toon Base Anime Hair outline on its hair (0.1 cm).

- The shell's surfaces have the target's material names, and each has a visibility switch on the shell
  (`findMaterialGroupVisibilityControl`): BJ Shaved Hair V3 shows only `Head`. `shell.materials` maps each target
  material to the shell surface its faces take, or null when hidden.
- Each target face group has a visibility switch too (`findFacetGroupVisibilityControl`): BJ Shaved Hair V3 hides
  all of Genesis 9's but `head` and `neck2`, which takes 540 faces (in `neck1` and `spine4`) off its `Head` surface.
  `shell.face_groups` says which are shown. A face is drawn when both its material and its face group are shown.
- The target's push modifiers that the shell lists (`getTargetPushModifierNames`, e.g. Genesis 9's `ToonShellOffset`)
  are not written; the exporter warns when one is not 0.
- Daz pushes along normals of its own (split at hard edges, not rebuilt from the positions by any common weighting);
  they are not written. Importers draw the target as it is deformed (and subdivided), moved by `offset` along their own
  vertex normals, without the hidden faces, with the shell's materials; the shell follows the target's pose and morphs.
  Measured with Blender's normals: within 2 × `offset` of Daz everywhere, median 7e-5 cm for 0.005 cm and 0.0016 cm
  for 0.1 cm.

## Strands

dForce hair (a `DzFigure` of polyline guides that Daz's "dForce Render Hair Generator" turns into render strands, such
as G9 Base dForce Pixie Hair) is written as the strands Daz renders, not as its guides. Its Object is a `prop` with an
empty mesh whose `strands` points to a binary file. Measured in Daz Studio 6.26 (`tests/daz/probe_binary.dsa`): Pixie
has 174040 render strands of 18 or 28 points (3238640 points, a 39.6 MB file), read in about 8 s.

Strand-Based Hair (a `DzStrandHairNode`, such as the G8F Strand-Based Hair Mohawk) is written the same way, as the
render lines Daz draws for it ("Preview PR Hairs" on and "Render Line Tessellation Sides" at 1 while reading; at its
default of 3 Daz gives tubes or nothing, not polylines). The Mohawk has 29790 strands, 280909 points; its `surface` is
the figure it is fitted to (its target node).

- `strands/<id>.bin`, little-endian, no header: `strand_count` uint32 point counts, `strand_count` uint32 material
  indices (into `Object.materials`, from Daz's polyline material groups), then `point_count` × 3 float32 coordinates,
  strand after strand, root first. Its size is `8 × strand_count + 12 × point_count` bytes.
  `crates/dbb-format/src/strands.rs` reads and writes it.
- The points are where Daz draws the render strands (the generator's "Preview PR Hairs" on), in Daz world space, with
  the hair's root figure in its rest pose (bone channels at rest, as for `Mesh.vertices`) and every morph at its value:
  where the surface's rest shape lies with its morphs at their values.
- `surface` names the object Daz moves the strands with (the hair's follow target, such as its cap). Importers attach
  each strand where its root is on that surface and carry it rigidly with that part of the surface as it is posed and
  morphed; Daz moves them in its own way (dForce follow), so only the roots are expected to match. Null: the strands
  stay where they are. Measured on Pixie (`tests/daz/export_strands.dsa`, `tests/blender/check_strands.py`): each
  strand bound to its root's triangle of the cap (before subdivision) is within 0.00004 cm of Daz at rest; in three
  random poses the roots are within 0.00005 cm (median), 0.015–0.043 cm (99%) and 0.075–0.36 cm (max). Daz moves the
  8 render strands of each guide (21755 guides, 2 simulation hairs each, 4 render strands each) as one rigid block,
  with a transform that no frame of the cap tried reproduces (`tests/daz/probe_guides.dsa`). Daz moves Strand-Based Hair
  as the binding does: on the Mohawk the roots are within 0.00013 cm of Daz in three random poses
  (every point within 0.00004 cm at rest).
- Widths come from the strand materials' properties "Line Start Width (mm)" and "Line End Width (mm)" (millimetres,
  root to tip; Pixie: 0.05 and 0.02). Strand-Based Hair's materials label them "Line Start Width" and "Line End Width",
  without the unit (the Mohawk: 0.2 and 0.1), read as millimetres too. A dForce simulation result is not written: the
  strands are read at rest.

## HD shapes

At "High Resolution" (the shape's "Resolution Level") Daz Studio shows a mesh subdivided by OpenSubdiv's Catmark
scheme to its "View SubD Level", with the detail of HD morphs (morphs whose deltas name a `.dhdm` file) on top. An
Object's `hd` carries that subdivided shape, so detail that exists only above the base resolution reaches Blender.
Measured in Daz Studio 6.26 on Genesis 9 (`tests/daz/probe_hd.dsa`, `tests/daz/probe_hd2.dsa`): the cached mesh is
subdivided only once the event loop has run after the level changed (`forceCacheUpdate()` alone, also with `isRender`,
and `finalize()` keep the base resolution); levels 1, 2 and 3 have 100676, 402600 and 1610192 vertices, and reading
the vertices of level 3 takes about 3.5 s (its facets another 16 s; they are not written, the order below gives them).
Genesis 9 loads with two HD morphs on (`body_bs_Navel_HD3`, `head_bs_MouthRealism_HD3`, up to level 3).

- `hd/<id>.bin`, little-endian, no header: `vertex_count` × 3 float32 coordinates in Daz's order of the subdivided
  mesh. Its size is `12 × vertex_count` bytes. `crates/dbb-format/src/hd.rs` (`dbb_format.hd`) reads and writes it.
- The points are the subdivided mesh Daz Studio shows with the bone channels at rest and the sliders' own values at
  0 (as for `Mesh.vertices`) and every other morph at its value, the exported ones included, in object space: the
  rest shape with every `shape` Morph at its `value` and every `corrective` and `expression` one at its control's
  value there, subdivided, plus the HD detail.
- Daz's order is OpenSubdiv's uniform refinement order (`crates/dbb-format/src/subd.rs`; every facet Daz lists for
  Genesis 9 at levels 1 to 3 is checked by `accept daz-check hd-order`). Each level lists the parent level's vertices
  with their indices, then one vertex per parent face, then one per parent edge. The children of a face are consecutive,
  child k at the face's corner k, and each keeps the face's orientation. The base mesh's edges are numbered as the
  faces and their corners first visit them and run the way they were first visited; a refined level's edges are each
  parent face's four interior edges (from the face's point to the point of its edge k), then each parent edge's two
  halves (the one at the edge's first vertex first), each running from the parent's face or edge point.
- `subd.grid()` gives, for every base face, the index at each point of its (2^level + 1) × (2^level + 1) grid
  (x from corner 0 towards corner 1, y towards corner 3). Importers match their own subdivision of `Mesh.vertices`
  to Daz's through those grid points; `subd.blender_order()` gives Blender's (its Subdivision Surface and Multires
  order, which `multires_reshape` reads).
- An exporter writes `hd` at the deepest level of an HD morph that is on and leaves it out when none is on; the Daz
  exporter does so only when asked (`hd: true`, the "Export HD detail" box), the files being large (Genesis 9 at
  level 3: 19.3 MB).
- Only meshes whose faces are all quads have an `hd` (Daz figures are).

## Displacement maps

"Blender to Daz" does not write HD morphs (`.dhdm`; plan item 8.3). Detail sculpted above the base resolution (on a
Multires modifier) reaches Daz as displacement maps on the figure's materials, next to morphs for shape keys at the
base resolution. An AssetEntry of `type` `displacement` lists each map.

- A map is a square 16-bit greyscale PNG (`crates/dbb-format/src/png.rs`: one IDAT, filter type 0, no interlacing), rows
  top to bottom, the top row at v = 1. Grey value g means `displacement_min + g / 65535 × (displacement_max −
  displacement_min)` cm along the surface normal. Writers keep the range symmetric, so mid grey is about no
  displacement, and areas outside the material's UV islands are mid grey.
- UVs are those of the UV set each material reads (its `UV Set` property; `Mesh.active_uv_set` when the mesh lacks
  that set or the material names none), each material's taken modulo its UV tile (the
  integer part of the median UV of its faces; Genesis 9's materials each sit in their own tile and Daz reads textures
  repeated).
- The displacement is the sculpted top level minus a reference, along the reference's vertex normals. The reference is
  Daz's own subdivided shape (`hd`) when the object carries the package's HD shape, otherwise Blender's subdivision of
  the base mesh to the same level. Both sides are taken with the bones at rest, the imported shape keys at the values
  they were imported with, and other shape keys at 0 (they become morphs).
- Written to `<content dir>/Runtime/Textures/<author>/<figure folder>/<name>.png`. The name holds the time of writing,
  so Daz does not show an image it loaded earlier from the same path.
- The Daz loader puts the map on the material's Iray Uber properties: "Displacement Strength" gets the image with
  gamma 1 (read linear) and the value 1, "Minimum Displacement" and "Maximum Displacement" the range, and "SubD
  Displacement Level" `max(0, detail_level − the shape's render SubD level)`, so the render reaches the level the map
  was baked at. Measured in Daz Studio 6.26 on Genesis 9 (`tests/daz/probe_disp.dsa`): every material is "Iray Uber"
  with those properties (strength 0 to 2, default 0; minimum and maximum default ±0.1; SubD Displacement Level 0 to 12,
  default 0), and an image the image manager loads has gamma 0 (automatic) until it is set.

## Clothing

A mesh made in Blender (not imported from Daz) reaches Daz as clothing for a figure imported from Daz (plan item 8.4).
An AssetEntry of `type` `clothing` lists it.

- The Blender side writes the mesh as a static prop `.duf` with geometry, UVs and materials inside (see "DSON assets
  written by Blender to Daz") into the package: `clothing/<name>-<time>.duf`, a new name each time, because Daz keeps
  what it loaded from a path. Vertices are in the figure's rest space: where the clothing sits around the figure in
  Blender, relative to the figure's mesh object, converted to Daz units and axes. The figure's armature must be at
  rest, because the Transfer Utility fits to the rest pose: Pose Position "Rest Position", or a pose that moves no
  vertex of the figure's mesh more than 0.01 cm (Armature modifier blend of the posed deform bones). Daz's own rest
  pose keeps what controllers add to the bones (Genesis 9's eyes stay turned 3 degrees; no body vertex is weighted to
  them), so a figure imported at rest has such bones posed.
- The Daz loader opens the `.duf` (a new prop at the origin), puts the figure's bones, its pose controls ("Sliders") and
  its node's own channels at rest (morphs and shape controls keep their values), runs Daz's Transfer Utility from the
  figure to the prop, and puts all of them back. Settings, all set explicitly because the script object's defaults differ from Daz's dialog (DS 6.26: binding,
  fitting and face groups off): bone weights (binding), face groups, region groups and the selection map on; morph
  transfer and template morphs off (auto-follow projects the figure's morphs when they are dialled); fit to and parent
  to the figure; "Reverse Source Shape From Target" on, so morphs that are on while fitting are taken out of the
  clothing's base shape and come back through auto-follow. The result is a fitted figure named `name` that follows the
  figure; the prop is gone.
- `projection`: `figure` projects from the figure; the other values use the figure's projection template of that kind,
  as the Transfer Utility lists them: the `.dsf` in `<folder of the figure's .dsf>/Tools/Projection Templates/<prefix>
  <Kind>/`, Kind `Bodysuit Loose`, `Bodysuit Tight`, `Dress Loose`, `Dress Tight`, `Footwear` or `Long Gloves`
  (Genesis 9: `G9 Dress Loose/G9LooseDressTemplate.dsf`). Without such a template the loader warns and uses `figure`.
- `saved_path`: unless null, the fitted item is saved as Daz's File > Save As > Support Asset > Figure/Prop Assets
  does (`DzNodeSupportAssetFilter`): support files under `<content_dir>/data/<author>/Clothing/<file>/`, `<file>` being
  the name of `saved_path` without `.duf` and the author the prop's `asset_info.contributor.author`, and at `saved_path`
  a wearable `.duf` whose parent and `conform_target` are `name://@selection:`, so loading it with the figure selected
  fits it again. When `<file>/` holds a mesh already, the support files go into the first of `<file>/2/`, `<file>/3/` and so
  on that is not there, and the wearable refers to them (root plan item 147, `tests/daz/waiting_packages.dsa`): Daz Studio
  goes on showing the mesh it read from a file before, whatever is in the file by now, and a scene saved with the older item
  keeps its mesh. When `content_dir` is one of Daz's content directories, the loader then loads that wearable and removes
  the item it was saved from: that load is recorded, so an undo takes the clothing off again.
- Sent again (root plan item 131, user decision 2026-12-29): the new item takes the place of one fitted to the same
  figure that Ropeway made under the same node name, and gets its label. Ropeway's is one whose geometry is in
  `/data/<author>/Clothing/`, or one with the data item `RopewayClothing`, which the loader gives an item that was not
  saved, or that stays as fitted. Clothing of others with that name stays.
- What hangs on the older item moves over before it is removed, which would take it along (root plan item 143,
  `tests/daz/waiting_packages.dsa`): each child of the item or of one of its bones, with everything below it, goes to the
  new item's bone of the same name with its own channels, keys, locks and limits as they are, or in place when the new
  bone stands elsewhere; without such a bone it hangs on the item itself. The loader names what it could not keep where it
  was (0.001 cm) and what has no bone. Every node property that names the older item or a bone of it (what is fitted to it,
  its instances, what collides with it) names the new one. One undo puts all of it back.
- Daz keeps the mesh of a file it loaded, in the next scene too, and gives it one more UV set each time the file is loaded:
  an item saved from it has two UV sets that go into one file, and comes back without its mesh (measured in Daz Studio
  6.26). The loader therefore merges a copy of `path` with a name of its own and deletes the copy.
- Undo: the fit itself is not undoable; the loader records nothing of it, so an item that was not saved stays after an
  undo (and the one it took the place of comes back beside it). Daz Studio 6.26's Transfer Utility drops every undo item
  recorded before it in the enclosing hold: recorded, an undo brought the unfitted prop back at the scene root, left the
  figure in its rest pose and did not undo the morphs, pose and maps loaded before it. The pose and what the caller records in the same hold undo and redo as
  recorded (`tests/daz/undo_clothing.dsa`); "Load from Blender" makes the whole load one undo step, and when part of
  the package does not load it puts the scene back, the fitted item included (`tests/daz/failed_load.dsa`).
- Measured in Daz Studio 6.26 on Genesis 9 (`tests/daz/probe_clothing.dsa`): the prop keeps the vertex order, the UVs
  of every corner, face groups and materials, and Daz shows the Iray Uber values written; fitted with no morph on, the
  item's rest shape equals the prop's within 2e-5 cm, it gets 18 bones and a skin binding, a bent thigh moves it, a
  body morph moves it through a projected morph; the saved wearable loaded into a new scene with Genesis 9 selected
  is fitted again (rest shape within 1e-5 cm, materials kept). Fitted with a morph at 1 (BaseFeminine), the item with
  that morph on is within 0.77 cm of where it was modelled: the Transfer Utility's projection is not exact.
  On the default Genesis 9 (its own morphs on; `tests/daz/fit_clothing_g9.dsa`) a top fitted from the figure is
  within 0.16 cm and a skirt fitted from `G9 Dress Loose` within 0.058 cm, near the navel, the same as Daz's own
  Transfer Utility on the same mesh imported as OBJ. The fitted item's face groups are the figure's (the Transfer
  Utility replaces them); its material groups are kept.
- `smoothing` (plan item 20): unless null or absent, the loader gives the fitted item a mesh smoothing modifier
  (`DzMeshSmoothModifier`) as Daz's own clothing has: Enable Smoothing on, Smoothing Type (`base_shape_matching`
  item 0, `generic` item 1, set by index since the labels are translated), Smoothing Iterations `iterations`, Collision
  Item the figure when `collide` (none otherwise), Collision Iterations `collision_iterations`, Interactive Update off;
  the other channels keep the modifier's defaults (Weight 0.5, Secondary Weight -0.5, Lock Distance 0.001 cm, Length
  Influence 0.5, Collision Smoothing Interval 1). Genesis 9's G9 Base Shirt and G9 Base Shorts carry exactly these
  with 2 iterations, the figure and 3 collision iterations, the Blender side's defaults. Iray renders the smoothing
  while Interactive Update is off, but the geometry a script reads (`getCachedGeom`) is smoothed only while it is on
  (DS 6.26, `tests/daz/probe_smoothing.dsa`): the mesh of a "Daz to Blender" export is never smoothed; the package
  says what Daz would do instead (see "Mesh smoothing").
- `face_groups`: `figure` (or absent) lets the Transfer Utility replace the item's face groups with the figure's
  regions, as Daz's own clothing has (selecting the item in the viewport selects the figure's bone); `blender` keeps
  the face groups written in the prop (Blender's face maps), so a click on the item no longer selects a bone.
- `content_type`: the fitted item's content type (`DzPresentation` type), `Follower/Wardrobe` or a type under it as
  Daz's own clothing uses (`Follower/Wardrobe/Shirt`, `Pant`, `Skirt`, `Dress`, `Full-Body`, `Footwear`, `Gloves`,
  `Headwear`, `Outerwear/Top`, `Underwear/Bottom`, ...); a saved wearable keeps it. Absent: Daz's own default.

## Props

Meshes made in Blender (not imported from Daz) reach Daz as objects of their own (root plan item 101). An AssetEntry of
`type` `prop` lists each.

- A prop is the mesh as the viewport shows it, modifiers applied. The Blender side writes a static `.duf` (see "DSON
  assets written by Blender to Daz") for each prop without a parent among those sent, with everything that hangs from it:
  `props/<name>-<time>.duf`, a new name each time, because Daz keeps what it loaded from a path. The AssetEntry of each
  prop in it has the same `path`; `name` is its node's name in the file, `target_label` its label, the name of the Blender
  object. An object between two that are sent, or a parent that is not a mesh made in Blender, is not sent: the prop hangs
  from the nearest one above it that is, or stands on its own.
- A prop's node is where the object is and turned as it is, in its parent, with the object's origin as the point it turns
  about (`center_point` 0). The object's scale, and any skew its parents' scales give it, is in the vertices, in the
  node's own space: every node has scale 1, and the vertices of a mirrored object have the faces turned round.
- Materials are as clothing's. What Daz does not get of a material is a warning that names it.
- `saved_path`: with "Save in the Content Library" the Blender side writes the same scene also into
  `<content_dir>/Props/<author>/<name>.duf` (`name` of the prop without a parent; see "Names in the content library"),
  its new images into `Runtime/Textures/<author>/<name>`. The Daz side loads `path` in either case.
- What is not saved keeps its pictures in the package, where Daz Studio's scene goes on reading them. The package of props
  is therefore in `to-daz/props` beside the `.blend`, or in `Ropeway/to-daz/props` in the user's documents while the
  `.blend` is not saved, never in a temporary folder.
- The Daz loader merges each file once, as File > Merge does, after the clothing and before the cameras. A prop that did
  not come in fails the load. The load is one undo step.
- `owner` says which object of Blender's it is, by the id that also signs what it saves (see "Names in the content
  library"): its own for a copy of the object, the same after a new name. The loader notes it on the prop's node, in a
  data item `RopewayProp` that is saved with the scene, with the label it got and the place it came to.
- A prop sent again takes the place of the one in the scene with its `owner` (root plan item 149), when there is exactly
  one. There, what the user did in Daz Studio counts for its place, name and hierarchy, and Blender for the rest:
  - Its place is the older one's (its ten transform channels with their keys, limits and locks) when the user moved,
    turned or scaled it, keyed it to more than one value or locked a channel. Else it is where Blender has it.
  - It hangs on what the user hung it on. One that hangs where it came goes where the package has it; sent without its
    parent, it stays on that one.
  - Its label is the older one's, unless only the Blender object got a new name.
  - What hung on it hangs on the new one, with the same channels, and what pointed at it (an instance, Point At) points at
    the new one.
  - Its materials and mesh are the package's; anything else set on the older one in Daz Studio (a modifier, how it is
    subdivided, its visibility) goes with it. The report has `replaced` and, for a place kept from Daz Studio, `stays`.
- With several of that `owner` in the scene (the user copied it, and the data item goes along) nothing is replaced: the
  prop is another one, with a warning. So it is, when none has it but the scene has an object of the prop's name.

## Controls

A figure's `controls` are the Daz properties (ERC formulas) that make correctives and some bone channels follow the
pose. Measured in Daz Studio 6.26 on Genesis 9 (`tests/daz/probe_erc.dsa`, `accept daz-check erc`), a control's value
is

    clamp((value + sum of additive inputs) * product of multiplicative inputs, min, max)    (clamp when clamped)

- An `add` input contributes `scalar * source + addend` (Daz ERC DeltaAdd and Add), a `multiply` input the same as a
  factor (ERC Multiply), a `spline` input the spline of the source through its `keys` `[x, y]` (ERC Keyed). Outside
  its keys a spline holds the first or the last value. `linear` joins the keys with lines, `constant` holds each
  key's value up to the next key, and `tcb` (tension, continuity and bias 0, all Genesis 9 uses) is cubic Hermite
  per segment with slope 0 at the first and the last key and slope `(y[i+1] - y[i-1]) / (x[i+1] - x[i-1])` at the
  keys between. `crates/dbb-format/src/formula.rs` implements this.
- A source is another control or a bone's rotation channel. A bone source's value is the Daz channel in degrees as
  Daz evaluates it (`BonePose.rotation`: what the user posed plus what formulas add); importers read it from the
  posed bone (`importer.channel_map` gives the Blender Euler axis and sign).
- The exporter writes the controls the correctives and driven channels read, down to the bones, and those of the
  sliders (see "Sliders"). A control that depends neither on the pose nor on a slider (a character dial, a face
  control not exported as a slider) is written as a constant: no inputs, `value` its current Daz value, not clamped,
  `slider` false. Correctives that are 0 in every pose that way (e.g. Genesis 9's Flex morphs while Flexion Automatic
  Strength is 0) are not exported.
- `Morph.control` names the control whose value the corrective's shape key takes. `driven_channels` name bone
  channels whose value comes from a control (Genesis 9's twist bones follow the limb's twist); the control's value
  is the channel value in degrees (rotation) or centimetres (translation), the user's own part included as `value`.
- A fitted figure has `controls` of its own when Daz drives some of its morphs by formulas of their own: G9 Base
  Shorts' `body_cbs_thigh_z24n_l`, `body_cbs_thigh_z90n_lr` and others, which Genesis 9 does not have (measured in
  Daz Studio 6.26, `tests/daz/probe_graft4.dsa`). Their bone sources name the fitted figure's bones, which follow the
  figure's bones of the same name, or bones only the figure has (a control read through a follow link: Genesis 9
  Mouth's tongue centres read Genesis 9's `body_cbs_toes_x60n_r`, which reads `r_toes`; importers find them on the
  root's armature); its `driven_channels` are empty. A property that follows another (Daz's follow
  link, which projected morphs use) has the followed property's formula, under the same id (the morph names match).
  One with ERC links of its own as well keeps its own id and gets one more `add` input: the followed control, scalar
  1, addend minus its default (Daz adds the followed property's change from its default; Genesis 9 Mouth's
  `facs_bs_TongueOut` follows Genesis 9's, measured 2026-12-06). A following morph whose `conform_target` has no
  Morph of that name (Genesis 9's `facs_bs_TongueNarrow` moves none of Genesis 9's vertices, so only the Mouth has
  one) takes the followed control as its own. Its other correctives have no control and follow the `conform_target`'s morph of the same name.
- Daz Studio 6.26 sometimes reads twice the formula's value for some of Genesis 9's Flex morphs that have an alias
  property on a bone, which ones depending on what a script did before; the formula above is what is exported
  (`docs/ai/agents/platform-facts.md`).

## Sliders

Sliders are the Daz controls the user keeps setting after the import (plan item 9): the visible face and body pose
controls (`/Pose Controls/...`) of the groups the exporter was asked for, and since 0.12 (plan item 21.1) the shape
controls (`/Actor/...`: a character's shape and proportions) of the shape groups it was asked for, which have `shape`
true. A Control with `slider` true is one.
Importers give it a property the user sets, starting at `value`, with the control's `min` and `max` (hard limits when
`clamped`), and take that property as the control's own value in its formula (inputs from other sliders come on top,
as in Daz). Everything a slider drives is exported live:

- Morphs whose control depends on a slider are `expression` Morphs: own deltas and a `control`, like correctives (a
  morph whose control depends on the pose and on a slider is an `expression` one). A fitted object's projected morph
  follows its `conform_target`'s morph of the same name instead (rule 13).
- Bone channels whose property depends on a slider but not on the pose are `offset_channels`: the channel is the
  user's own value plus the control's value, as Daz adds what ERC gives to what the user dialled. The control is the
  channel property's formula with own value 0 (`value` 0, not clamped). A channel that depends on the pose stays a
  driven channel: its control's value is the whole channel, sliders included.
- A channel whose formula depends on neither the pose nor a slider (a constant, see "Controls") but adds something
  to the user's own value is an offset channel too (plan item 17.2), its control a constant whose `value` is what
  the formula adds (no inputs, not clamped): Genesis 9's eyes turn -3 and +3 degrees about Y that way, and so does a
  bone an expression moves while its group is not exported as sliders. Formulas that add nothing (within 1e-6) are
  left out. Importers keep the user's part apart from it as from a slider's part, so a pose preset made from the pose
  holds only that part.
- Joint centres whose property depends on a slider are `driven_pivots`: the control's value is the centre's
  coordinate on `axis` (cm, the object's rest space like `Bone.center`; Daz `getOriginX/Y/ZControl()`), and
  `Bone.center` holds that coordinate as measured below (pose sliders at 0, shape sliders at their `value`). A centre
  moved by Δ (the control's value less that coordinate) gives
  `W_parent * T(center + Δ + translation) * L * S * T(-center - Δ)`, which is the transform about `Bone.center` with
  `T(Δ) * (T(translation) L S) * T(-Δ)` as its local part (see "Space and units"). The control may read bones as
  well: Genesis 9 Mouth's tongue centres read the head's and the right toes' joint correctives (`body_cbs_head_x25p`,
  `body_cbs_toes_x60n_r`) besides expression morphs such as `facs_bs_JawOpen`; those links appear once Daz has made
  the projected morphs, so exporters read fitted figures' formulas after that. Joint
  centres that depend on the pose but on no slider are not written. Bone ends (`getEndX/Y/ZControl()`) that a shape
  slider moves are `driven_pivots` with `point` `end` (`Bone.end`'s coordinate); they move no vertex, and are there so
  that the rest skeleton can be made again for other shape values (plan item 21.2). Other ends are not written.
- General scales (`general_scale` of a bone, `scale/general` of the figure node) that depend on a slider but not on
  the pose are `scale_channels` (shape controls scale bones and the figure: Genesis 9's Proportion and character
  controls): the control's value is the whole general scale, the user's own value included (`value` the own value,
  not zeroed, unlike an offset channel's). A bone's is in `BonePose.general_scale`, the figure's in
  `Object.world_matrix`; the figure scales about its origin (the writer leaves a figure whose centre is elsewhere
  baked, with a warning). Per-axis scales that sliders drive are not written: their value at the export stays in
  `BonePose` (a warning; Genesis 9's shape controls have none). Importers scale the bone by the control's value; an
  importer whose bones all inherit scale divides a bone that does not inherit scale by the general scale its parent
  passes on: the parent's own from `scale_channels`, times what the parent itself is passed while it inherits scale,
  and so on up (the general scales are uniform, so this is exact, see "Space and units"). The figure's scale is not
  part of it: it scales every bone.
- Measured with every pose slider's own value at 0 and every shape slider at its `value` (the figure's shape as it
  was sent), every bone channel's own value 0 (the rest pose): `Mesh.vertices`, the `shape` Morphs' deltas,
  `Bone.center` and `Bone.end`. There a bone channel shows what its formulas add (an offset channel's control, a
  driven channel's), and a control reading it reads that: Genesis 9's eyes turn 3 degrees about Y at rest, so
  `BaseAnime_facs_cbs_EyeLookOutRight` (the eye's turn / 30 times Base Anime Head) is in `Mesh.vertices` at 0.0968
  with Base Anime Feminine at 0.968. An importer that works the rest values out again (Blender's "Apply Shape to Rest
  Pose") reads the bones so. `BonePose`, `Object.world_matrix` and the sliders' `value` are what Daz shows: an importer gives each
  offset channel the BonePose value minus its control's value as the user's own part. An `expression` Morph whose
  control reads a shape slider is in `Mesh.vertices` at its control's value then, its `base` (the other correctives
  and expression morphs are not in it): its shape key takes the control's value less `base`, 0 with the shape as
  sent. A fitted object's Morph that follows one with a `base` has the same `base`.
- Daz clamps a channel's sum to its limits (Genesis 9 limits every rotation): since 0.12 importers clamp the rotation
  channels after the offsets ("Limits"); translation limits are not modelled. Not modelled either: Daz multiplies the
  whole sum by `multiply` inputs; importers add the control's value to the user's own part without it.
- Fitted figures have offset channels and driven pivots only on bones their `conform_target` does not have (Genesis 9
  Mouth's tongue); their other bones follow the target's. A fitted figure's property with neither a formula nor a
  follow link, named like a slider of the figure it is fitted to, reads as that slider: Daz evaluates the fitted
  figure's formulas with the slider and ignores the property's own value (Genesis 9 Mouth's `facs_ctrl_TongueTwist`,
  which twists the tongue by 7 to 54 times Genesis 9's; `tests/daz/probe_tongue.dsa`). The sliders their controls read are among their controls
  under the same ids, and importers give each slider id one property per armature.
- Shape controls in groups the exporter was not asked for stay in the rest shape and the skeleton (plan item 9), and
  so do those that move nothing of the figure itself (Genesis 9's eyelash and toon-eye shapes act on fitted figures
  only: they are not sliders, history.md "已答复" 29). Shape sliders move centres and ends (24 of Genesis 9's shape
  controls, linearly), scale bones and the figure, and translate a bone (the hip, through LegsLength); no shape
  control changes a bone's orientation (plan item 21.0, `docs/ai/agents/platform-facts.md`).
- Back to Daz (plan item 9.2): the pose preset "Blender to Daz" writes sets every slider's own value by modifier name,
  `name://@selection#<modifier>:?value/value` as in Daz's own expression presets: `<figure node>:<property>` is set
  through `<property>`, `<modifier>:Value` through `<modifier>` (`sliders.modifier_name`); a slider whose id is
  neither is not written (a warning). Its bone channels are own values: what Blender shows, measured about the joint
  centres where the sliders moved them, less what the figure's formulas add, so that Daz, once the sliders are set,
  shows the same pose (see "DSON assets written by Blender to Daz"). Shape sliders are not written (a pose preset
  holds no shape, as Daz's own do not). A bone's scale is written divided by its scale channel's value in Blender,
  so that Daz's own shape scale comes on top.
- Shapes back to Daz (plan item 21.2c): when the shape sliders' values differ from the shape the figure has in Daz
  (the values it was sent with; once a shape was applied in Blender or sent back, the ones last sent: Blender
  records them when it writes the package), "Blender to Daz" also writes a shape preset (`AssetEntry.type`
  `shape`) with every shape slider's own value, 0 included, by modifier name as above; a shape slider that cannot be
  named is left out (a warning) and keeps its value in Daz. It holds no joint centres, scales or rest shape: Daz's
  own formulas move and scale the bones and morph the mesh at those values, as a "Daz to Blender" import at that
  shape shows (see "Shapes and morphs": the rest shape holds no scale). The loader loads it before the pose, whose own
  values are measured at the shape Blender has.

## Limits

Daz clamps a channel's value (the user's own value plus what formulas add, see "Controls") to the channel's `min` and
`max` while its limits are on; "Limits On" is set on the figure in the scene (`isClamped()`), not in its asset, and a
scene can turn one channel's off (plan item 17.3).

- "Daz to Blender" writes each bone's rotation channels whose limits are on as `Bone.rotation_limits` (axis to
  `[min, max]`, degrees, Daz's axes). Translation and scale limits are not written.
- The Blender importer gives such a bone a Limit Rotation constraint ("DBB Limits") in local space with the bone's
  Euler order and the legacy behaviour (`use_legacy_behavior`: each Euler angle clamped as a number, as Daz clamps a
  channel; since Blender 4.2 the default clamps to the limit nearest around the circle, which Daz does not do). It
  comes after the constraints that add the slider parts (Daz clamps their sum with the user's value) and before the
  ones that move the joint centre ("Sliders"). Drivers read the bones in local space after their constraints, so
  correctives and driven channels see the clamped angle, as Daz's formulas read the clamped value. Blender decomposes
  the bone's rotation into Euler angles to clamp them; where Daz's channels hold an equivalent set of angles (the sum
  of the limit ranges past 270 degrees: Genesis 9's thighs and upper arms) the two can differ, as the drivers already
  can. A pose update brings the limits Daz has then. The import can leave them off, and they can be turned off and on
  per armature; a channel only formulas drive stays clamped to its control's limits as exported (its driver clamps
  it, see "Controls"). Rigify's controls have none, and adding the extension's Rigify rig turns the Daz bones' limits off
  (a Daz bone held at its limit would leave the mesh behind its control).
- "Blender to Daz" measures the bones after their constraints, so a pose preset holds the clamped values.

## ARKit names

Plan item 9.3: Apple's 52 face-capture names (ARKit `ARFaceAnchor.BlendShapeLocation`, e.g. `eyeBlinkLeft`, `jawOpen`;
Left and Right are the face's own sides) as an extra layer on a figure's sliders. Nothing in the package changes:
importers find the names' sliders among the figure's (and its followers') slider Controls by Daz modifier name
(`sliders.modifier_name`), using the table in `crates/dbb-format/src/arkit.rs` (`dbb_format.arkit`, `TABLES`) whose key
the figure's Daz name (`Object.name`) begins with, `Genesis9`'s for any other. Each name adds `weight * value` to the own
value of one or more sliders (two names of a direction pair, e.g. `jawLeft` and `jawRight`, reach one signed control):

    own value = clamp(user's value + sum of weight * name, min, max)    (clamp if the slider is clamped)

which is what Daz does with an own value it is given, so the formulas read that sum wherever they read the slider.
Importers give each name all of whose sliders are there a property from 0 to 1 and keep the slider's own property for
the user; a figure some of whose names lack a slider (their groups were not exported) gets the others and a warning.

The tables (root plan item 107):

- `Genesis9`, `Genesis8_1`: Daz made a slider for each of the 52 shapes, weight 1 or -1.
- `Genesis8`, `Genesis3`: no such shapes; the names move the figure's own pose controls, up to two each, with weights
  that come closest to Genesis 8.1's shapes on the same face surface (measured per name in
  `docs/ai/agents/platform-facts.md`, "ARKit names on Genesis 8 and 3"). A control for both sides moves both. Nothing
  for `tongueOut` on either (its control scales the tongue's bones along one axis, see "Sliders") nor for `mouthClose` on
  Genesis 3. Importers say that the names only come close, and which have nothing.
"Blender to Daz" writes that sum as the slider's own value (see "Sliders"), so Daz shows the same face with no ARKit
names of its own.

Face capture recordings (plan item 9.3b; read by `crates/dbb-format/src/facecap.rs` (`dbb_format.facecap`), keyed by
the Blender extension's `capture.import_capture`) are not part of a package. Two kinds, told apart by the first line:

- Live Link Face (Epic Games) CSV: header `Timecode,BlendShapeCount,<the 52 names, UpperCamel>,HeadYaw,HeadPitch,
  HeadRoll,LeftEyeYaw,...,RightEyeRoll`; timecode `HH:MM:SS:FF.fff`, FF read at the smallest of 24, 25, 30, 48, 50, 60,
  72, 90, 100, 120 above the file's largest FF (a take of at least one second shows its rate), past midnight carried
  over; head angles in radians.
- Face Cap (Bannaflak) TXT: `info,` lines, one `bs,<names>` line, rows `k,<ms>,<head position xyz>,<head rotation xyz
  degrees>,<left eye xy>,<right eye xy>,<weights>`.

Columns match the names case-insensitively, `_L`/`_R` standing for Left/Right; other columns are reported and left
out, eye rotation columns are not used (the eyes follow the eyeLook names). Row times become scene frames, the first
row at the start frame, keys linear. Head angles as Daz-axes rotations (+X the figure's left, +Y up, +Z forward):
Live Link Face `Ry(-yaw) Rx(-pitch) Rz(roll)` (yaw to the figure's right, pitch chin up, roll top to the right), Face
Cap `Rx(x) Ry(y) Rz(z)` (x chin down, y to the figure's left, z top to the right); read as Diffeomorphic's importers
read them, not yet checked against a real recording. On request the rotation, relative to the chest, is shared out
over the two neck bones and the head (0.4, 0.4, 0.2; `neck1`, `neck2`, `head` of Genesis 9, `neckLower`, `neckUpper`,
`head` of Genesis 8.1, 8 and 3) as turns about its own axis, each seen in the bone's rest frame. What a bone's Daz limits
("Limits"), while they are on, do not let it turn goes to the others in the same proportion, and to all once none can
turn further: Genesis 8's upper neck nods 12 degrees forward, which a nod of 30 reaches, Genesis 9's 24.

iFacialMocap live (plan item 9.3c; `crates/dbb-format/src/ifacialmocap.rs` (`dbb_format.ifacialmocap`), the Blender
extension's `live.py`), from the app's developer page: the computer sends
`iFacialMocap_sahuasouryya9218sauhuiayeta91555dy3719|sendDataVersion=v2` by UDP to
the phone's port 49983, and the phone sends one text frame per datagram to the computer's port 49983, 60 a second:
`name&value` entries (`name-value` without the version suffix; values 0 to 100, sides `_L`/`_R`) separated by `|`, then
`=head#rx,ry,rz,px,py,pz`, `rightEye#x,y,z`, `leftEye#x,y,z` (degrees). Names are matched as in recordings, values
divided by 100 and clamped to 0..1; head and eye entries are not used. Only datagrams from the phone's address are
read. While nothing comes for 2 s the start message is sent again every second. Recorded frames become keys 1/60 s
apart by when they were read (frames read together spread back one slot each), so gaps stay gaps.

ARKit shape keys (plan item 9.3d; the Blender extension's `arkit_bake.py`), for programs that drive mesh shape keys by
these names: copies of the meshes the figure's armature deforms, on a copy of the armature with the Daz bones only (no
constraints, drivers, slider helper bones or custom properties), in a new collection `<armature> ARKit`. Each copy has
`Basis` and one key per name (0..1). A key holds the mesh with that name at 1 and the others at 0, measured at Daz's
rest pose (the user's bone pose cleared, Rigify's constraints muted, the animation set aside): the morphs the name dials
and what the bones it turns (jaw, eyes, lids) do to the skin. `Basis` is the figure as shaped now (its sliders at their
values) at that rest pose. The copies keep the Armature modifier only and carry no drivers, so pose correctives and
combinations that are not linear are not there; the originals end as they were.

## Animation

Plan item 10.1 (format 0.10): a `daz_to_blender` package can carry the animation of Daz Studio's play range, baked to
one value per frame.

- `Manifest.timeline` gives the frames: `frame_count` frames numbered `start_frame` to `start_frame + frame_count - 1`
  at `fps` frames per second, frame `f` at `f / fps` seconds on the writer's timeline. `current_frame` is the frame the
  rest of the package (`world_matrix`, `pose`, morph and control values) was read at; it need not be one of the
  animated frames. Daz Studio writes its play range, its frame rate (4800 ticks a second over `Scene.getTimeStep()`)
  and the frame of its current time.
- `Object.animation` holds what changes over those frames. `world_matrices`: `Object.world_matrix` at each frame.
  `channels`: one AnimatedChannel per property whose value at some frame differs from the one the rest of the package
  has, `values` one per frame, or a single value when it is the same at every frame; a property not listed has the
  package's value at every frame:
  - bone channels as `BonePose` has them (as evaluated, what formulas add included): every bone of a figure that is not
    fitted to another one; of a fitted figure only the bones the figure it follows lacks (Genesis 9 Mouth's tongue);
  - sliders (`control`, a Control with `slider` true): the own value, like `Control.value`;
  - shape morphs (`morph`, a Morph of `kind` `shape`): the own value, like `Morph.value`.
- Everything else follows from these as for a single pose: correctives, expression morphs, `driven_channels` and
  `driven_pivots` through the controls, slider offsets by subtracting `offset_channels` (worked out from the sliders'
  values at that frame) from the bone channels. Bone channels in `driven_channels` are listed as Daz shows them, but
  importers drive them rather than key them.
- Importers key the values at whole frames, linear between them. Blender's importer sets the scene's frame rate and
  frame range to the timeline's unless asked not to; then frame `f` lands at `f / fps` seconds of the scene.
- An animated property the writer cannot carry (a slider in a group that is not exported, a morph that is not exported,
  a figure's `/Actor` shape controls that are not sliders, which stay baked) is reported in the writer's warnings.
- `Object.node` (written by Daz Studio for every object: `getOrigin()`, `getOrientation()`, `getRotationOrder()`) is
  what the way back needs to turn an object transform into the node's own channels, as `Bone` is for a bone.
- An Object with `parent_bone` hangs from that bone: the importer parents it to the bone of the armature once the figure
  is posed, at the object's `world_matrix`, so it goes with the hand that holds it when the figure is posed in Blender.
  Its world matrices per frame then key what it does beyond the bone; one that only goes with it gets no keys. The way
  back takes a figure's channels relative to the bone that holds it. An importer asked to leave the figure at rest puts
  what hangs from its bones there in the pose, then the bones at rest, so that it goes with them (cameras and lights
  too). A pose update of several figures is applied to a holder before what it holds, whatever their order.

Plan item 10.2: a `blender_to_daz` package with a `timeline` carries animated pose presets.

- Every `pose` asset has, per channel and modifier value, one key `[f / fps, value]` per frame `f` from `start_frame` to
  `start_frame + frame_count - 1` (Blender's frame numbers and frame rate, `render.fps / render.fps_base`), or a single
  key at `start_frame / fps` when the value is the same at every frame. The values are those of a single pose taken at
  that frame: whatever moves the Daz bones in Blender's viewport (keys, constraints, drivers, IK, a Rigify control rig,
  another armature the bones follow) counts. `current_frame` is Blender's current frame.
- With animation the figure node's own channels are written too when the armature object's transform, relative to its
  parent object (the importer parents objects as Daz did), changes over the frames; for a single pose, and an animation
  in which it stands still, when it is not where Daz Studio has it (root plan item 132): it was moved as a whole in
  Blender since it came or was last sent, which the importer and the exporter note on the armature, the figure's own
  scale at its shape apart, or a package that Daz Studio has still to load moves it (root plan item 143: the new package may
  take that one's place). They are measured with the
  figure's `Object.node` as imported; each frame's Euler triple is the one nearest the previous frame's. A figure
  imported without `Object.node` keeps its transform in Daz, with a warning.
- The Daz loader sets Daz Studio's frame rate (`Scene.setTimeStep(4800 / fps)` ticks, rounded with a warning when not
  whole) and its animation and play range to the frames, removes the keys the preset's properties have inside them,
  and keys every frame with linear interpolation: the preset's own values, then each channel that does not show its
  `shown` value (else the preset's) the own value at which it does, as for a single pose. A property is keyed only
  from the first frame where its own value or what Daz shows would otherwise differ. Locked channels are unlocked for the moment;
  channels their limits keep from the value (by more than 0.01, as for a single pose) are listed with the first such
  frame and the number of frames. The scene
  ends at `current_frame`.

## Cameras

Plan item 19.1: a `daz_to_blender` package can carry Daz Studio's cameras (`Manifest.cameras`), those selected or given
to the exporter, and with its option `allCameras` every camera in the scene; a package may hold cameras only.

Root plan item 122: with the option `view` what the user sees in the viewport is the active camera. A camera of the scene
goes as itself. Else the viewport's perspective view, which is no node of the scene, goes as a camera named and labelled
`Daz View` with `parent` null: also while the viewport shows a light's view or one from the side, which are no pictures.
Nothing is made in the Daz scene.

- `world_matrix` is the camera node's `getWSTransform()` (not moved by the node's origin, unlike
  `Object.world_matrix`): the camera sits at its translation and looks down its local -Z axis with +Y up, as Blender's
  cameras do. `parent` and `parent_bone` say what it hangs on in Daz; `world_matrix` already holds where that puts it.
- The image, as Iray renders it (measured on markers in DS 6.26, 31 shots; `crates/dbb-format/src/camera.rs` holds the model,
  `project()` where a point lands):
  - Frame Width is the height of the image, whatever its aspect (landscape, portrait, square): a point at camera-space
    `(x, y, z)`, `z < 0`, lands `focal_length × x / -z` mm right of the image's centre on a frame `frame_width` mm
    tall. Blender: sensor fit Vertical, sensor height = Frame Width.
  - Lens Shift moves the image right (X) and up (Y) by `(focal_length / 20 − frame_width / 2160)` mm of that frame per
    mm (fits 35, 50 and 85 mm with 36 and 24 mm frames within 0.001). Blender's shift is the other way, in frame
    heights: `shift_x = −that × lens_shift[0] / frame_width`.
  - An orthographic camera (`perspective` false) shows a view `34 × focal_distance / focal_length` cm tall, whatever
    the Frame Width and aspect; Lens Shift does not move it.
  - Depth of field blurs as Cycles' thin lens does with the f-stop `f_stop / 10` (Cycles, like Iray, puts the image
    plane at the focal length: blur diameters within 1% at f/16 and f/32, 100–400 cm, focused at 150 cm).
  - `render_size` is what Iray renders at: the camera's own Pixel Size when it uses Local Dimensions (Pixel Size is a
    `DzInt2Property`: `getInt2Value()`; `getValue()` reads the mean of its two values), else the render settings'
    image size.
- `animation` holds, per frame of `Manifest.timeline`, the world matrix and the lens values Daz can key (Focal Length,
  Focal Distance, F/Stop; Frame Width, Lens Shift and DOF cannot be keyed), as `Object.animation` does.
- Daz cameras have no clipping planes, and Iray does not clip: nothing to carry. Blender clips at 0.01 and 10000 m.
- A package of pose or slider updates holds no cameras (rule 26); the exporter leaves selected cameras out of one, with
  a warning. The exporter's result lists the cameras it wrote (`cameras`: `id`, `label`, `animated`); the Blender
  importer's lists what it made (`cameras`: record `id` -> `object`, `active`, `render_size`, `parent`, `parent_bone`)
  and, with `set_camera` (default on), makes the active camera, else the first, the scene's camera at its render size.

Plan item 19.3: a `blender_to_daz` package can carry Blender's cameras too, alone (`assets` empty) or with a pose.

- Blender writes them (`exporter.plan_cameras`/`export_cameras`, or `plan_export(..., cameras=)` next to a pose):
  `dbb_format.camera.daz_camera` turns each camera's settings at the render's size into the record (any sensor fit,
  shift, orthographic, a parent scaled uniformly), `world_matrix` its world matrix with the scale taken out and
  `parent` null. `focal_distance` is where Blender focuses: a focus object's (or its bone's) distance along the view
  axis, else the focus distance. A camera Blender imported from Daz keeps its Daz name (`name`), others, copies of one
  from Daz too, get the object's name and an `owner`; `label` is the object's name; `active` marks the scene camera. With animation the record holds, per
  frame of the timeline, what Daz can key (the world matrix, Focal Length, Focal Distance, F/Stop; one entry when it
  does not change), and the package's timeline is the frames exported. Not written, with a warning: panoramic cameras;
  a warning also when the pixels are not square (Daz renders square ones), and when a value Daz cannot key (Frame
  Width, Lens Shift, depth of field on or off, the blades) changes over the frames (the current frame's holds).
- Daz loads them (`dbb_import.loadPackage`, option `cameras`, default on) onto the scene's camera of the same `name`, one
  with an `owner` onto the camera it made of that one before (data item `RopewayCamera`, setting `owner`, saved with the
  scene; root plan item 132), whatever that is called now. Else it makes a new `DzBasicCamera` named and labelled as the
  record says, with a number when a node of the scene has that name (`Camera_2`) or label (`Camera (2)`). It sets the camera's world transform whatever its
  parent (its local channels are worked out at the current time, or at every frame), its lens values, and, when it
  uses Local Dimensions, its own Pixel Size to `render_size`. Daz keys every change itself: a value that did not
  change over the frames before holds the new value at every frame; one that did gets a key at the current time
  (the timeline's `current_frame` when the package has one), as when the user changes it. An animated record replaces
  the keys of the channels it covers with one key per frame (one value where it does not change). With option `camera`
  (default on) the active camera, else the first, becomes the viewport's camera and the render settings get its
  `render_size`. Everything is read back: what Daz does not show as sent (a channel held by Point At or limits, a value
  outside its range) is a warning.

## Lights and environment

Plan item 19.2: a `daz_to_blender` package can carry Daz Studio's lights (`Manifest.lights`: those selected or given
to the exporter, and with its option `allLights` every light in the scene), its Iray environment (`environment`) and
its tone mapper (`tone_mapping`); the exporter writes the last two into every package but one of updates. A package
may hold lights or an environment only.

- `world_matrix` is the light node's `getWSTransform()`, as `Camera.world_matrix`: a light shines down its local -Z
  axis, as Blender's do; area lights emit from that side only (Two Sided: from both, each side as much). A rectangle's
  Width runs along its local X, its Height along Y; a disc's and a sphere's diameter is the Height (Width is not
  used); a cylinder is an open tube along its local X, 2 x Width long and Height across (as Iray renders it).
- Values are Daz's own: `color` linear (Daz's 8-bit colour with gamma 2.2), `flux` lumen (a distant light: lux),
  `width` and `height` cm, `spread_angle` the full angle in degrees, `temperature` kelvin.
- Units in Blender: world strength 1 (radiance 1) is Daz's dome at Environment Intensity 1 with a white map; lights,
  emission and the tone mapper are measured against it (Iray, DS 6.26, a grey plane; platform-facts.md "Lights and
  environment";
  `crates/dbb-format/src/lights.rs` holds the model and its constants):
  - 1 lux of an Iray light is Blender irradiance `LUX` = 5.06e-5 (a sun of that strength).
  - Photometric lights emit `flux x intensity` (Intensity Scale is ignored). A point light (`shape` point) shines
    4 times what an isotropic light of that flux would; sphere, disc and rectangle lights emit their flux once.
    Without photometric mode a point light is `intensity x intensity_scale` candela (pi times that in lumen), a
    cylinder a point light, a distant light that many lux, a spot light a point spot of 1000 x pi x `intensity` lumen
    falling off with exponent 4 (its `intensity_scale`, `beam_exponent` and `shape` change nothing), and
    `temperature` does not apply.
  - A photometric cylinder emits its flux from the outside of its tube as a Lambertian surface.
  - `color` and `temperature` tint and never dim: the linear colour times the temperature's colour (a black body,
    as Blender's light temperature), scaled to luminance 1.
  - A spot light shines `I0 ((cos t - cos a) / (1 - cos a))^e` at angle t inside half its spread a (Beam Exponent e),
    with `I0 = flux (e + 1) / (2 pi (1 - cos a))`. With a rectangle or disc `shape` every point of it shines that
    intensity per unit of flux in each direction (a sphere's or cylinder's: `crates/dbb-format/src/lights.rs` fits them).
  - An emissive surface (Iray Uber Luminance) of 1 cd/m^2 is Blender emission strength 1.5955e-5; kcd/m^2, cd/ft^2 and
    cd/cm^2 scale it; lm is spread over the surface, `value / area` cd/m^2 (area in m^2, no pi); W is lm times
    Luminous Efficacy. Emission Temperature tints the colour as a light's temperature does.
- `environment.map` is the Environment Map (an image path, as `MaterialValue.image`), seen at a view direction d
  where its equirectangular (u, v) has the direction `Ry(-oy) Rx(-ox) Rz(-oz) Ry(rotation) d` (Daz space; `orientation`
  `[ox, oy, oz]` degrees). `tint` multiplies it, `intensity` scales it; without a map the dome is white. `mode`:
  `dome_and_scene` the dome and the lights, `dome_only` the dome alone, `sun_sky_only` Iray's sun and sky alone,
  `scene_only` the lights alone. `draw_dome` false: the camera does not see the dome (it still lights the scene).
- `sun_sky` holds what places Iray's sun: the sun is where it stands at `day` (a Julian day number, Daz's SS Day),
  `time` (local seconds), `utc_offset` (hours) seen from `latitude` and `longitude`, with Daz's -Z north and +X east;
  when Daz's SS Sun Node is set, `sun_node` is that node's world matrix and the sun shines down its -Z.
  `multiplier` scales the sun and the sky, `sun_disk_intensity` the sun alone; the colour and the share of each
  depend on the sun's elevation (measured, `lights.rs` `SKY_TABLE`).
- `tone_mapping`: Iray's tone mapper scales a pixel per unit of radiance by `2.688 x film_iso / 100 x (128 /
  shutter_speed) x (8 / f_stop)^2 x cm2_factor` (`shutter_speed` is Daz's 1/x value); at `film_iso` 0 it is 19980 x
  `cm2_factor` whatever the shutter and f-stop (pixel values in cd/m^2), and 19800 when `enabled` is false (written
  without gamma).
  Blender's view exposure is log2 of that. What follows makes a pixel of the scaled radiance x: burn highlights b,
  `c = x (1 + b x) / (1 + x)`; saturation; crush blacks k, `c i + c^(1 + 2k) (1 - i)` with i the square root of the
  luminance, below 1; `^(1 / gamma)`, cut at white. At Daz's defaults (b 1, k 0) that is `x^(1/2.2)`, which Blender's
  view transform Standard shows within 3/255 from x = 0.05 up. With `match_colors` (default on, only with `set_world`;
  root plan item 113) the importer sets that view, look None and gamma 1, and for other `burn_highlights`,
  `crush_blacks` and `gamma` the view's curves (dbb_format `lights.view_curve`: right for greys; Daz crushes a strong
  colour by its luminance). `saturation`, `vignetting`, a `burn_per_component` that is off and a `white_point` that is
  not white are not carried over, and the importer says so, as it says that it leaves the view alone when `enabled` is
  false.
- A package of pose or slider updates holds no lights, environment or tone mapping (rule 26). The exporter's result
  lists the lights it wrote (`lights`: `id`, `label`); the Blender importer's lists what it made (`lights`: record
  `id` -> `objects`) and, with `set_world` (default on), sets the scene's world and exposure from the package.

## Vertex caches

Plan item 10.3: what a simulation does to an object (dForce clothing, dForce mesh hair) cannot be rebuilt from bones
and morphs, so a `daz_to_blender` package with a timeline can carry the shape Daz Studio shows at every frame instead.
A package whose timeline is one frame, with caches and no `animation` on any object or camera, is a still (root plan
item 84): a pose with the clothing as dForce left it.

- `cache/<id>.pc2`, a PC2 point cache, little-endian: a 32-byte header (`POINTCACHE2` and a zero byte; int32 version
  1; int32 `vertex_count`; float32 start frame, `timeline.start_frame`; float32 sampling, 1; int32 `frame_count`), then
  for each frame of the timeline `vertex_count` × 3 float32 coordinates in the order of `Mesh.vertices`. Its size is
  `32 + 12 × vertex_count × frame_count` bytes. `crates/dbb-format/src/pointcache.rs` reads and writes it.
- The points are the base mesh Daz shows at that frame (base resolution: the simulated cage, before SubD) in the
  object's space at that frame: Daz's world-space vertices through the inverse of the object's world matrix at that
  frame (`animation.world_matrices`, or `world_matrix` when it has none), the space of `Mesh.vertices`. They are
  written in Blender's frame, metres with Z up (Daz `(x, y, z)` cm is `(x, -z, y) / 100`, as the importer converts
  `Mesh.vertices`), so that Blender's Mesh Cache modifier plays the file as it is. A fitted figure has its figure's
  world matrix at every frame (measured on Genesis 9's clothing over 90 frames), so its points are in the space of
  its figure's armature.
- Daz Studio writes a cache, when asked (`exportPackage` option `simulation`, or `simulate`, which runs dForce first;
  with `animation` the frames of the play range, else a still of the current one), for every exported object that a
  simulation moves: one with a dForce modifier (`DzDForceModifier`) whose Simulation Object Type is not Static Surface
  (strand hair and geometry shells excepted), also when it is frozen or hidden and `simulate` leaves it as it is. It
  writes what Daz shows at each frame, whatever the
  simulation covered: in DS 6.26 frames past a simulated range show its last simulated shape, and an object never
  simulated shows the shape the pose gives (its cache then only replaces what the armature would do).
- Importers play the cache in place of the object's own deformation: Blender puts a Mesh Cache modifier first
  (replacing the vertices, linear between frames, package frame `start_frame + i` shown at the scene frame the
  animation's keys put it on) and turns the object's Armature modifier off. Posing the figure or changing its shape
  keys no longer moves the object; Subdivision and the other modifiers after it still apply. A still is shown at every
  frame of the scene, whose frame rate, frames and actions stay as they are; it belongs to the pose of the package, so
  an import without that pose leaves it out with a warning. So does clothing attached to a figure already in the scene
  that stands in another pose there (at the frame shown, or that of `current_frame` with an animation): a bone the
  clothing is weighted to is more than 0.1 cm off at its joint or 10 cm from it.

## Mesh smoothing

Root plan item 85. Daz's own clothing has a mesh smoothing modifier that evens it out and keeps it out of the body when
Daz Studio renders; the exported mesh does not have it (see "Clothing"). A `daz_to_blender` package names it, so that
Blender can do what it has a match for.

- Daz Studio writes `Object.smoothing` for an object whose `DzMeshSmoothModifier` is on (Enable Smoothing, at least one
  iteration): the Smoothing record. Geografts, shells and strands have none.
- The item it collides with is the figure it is fitted to (`conform_target`, or `fitted_to` for one not in the package)
  unless `collision_item` says otherwise. When that item is not exported, `collision_item` is null and the export
  warns: nothing in Blender can keep the clothing out of it.
- Importers may keep the item out of what it collides with. Blender adds a Shrinkwrap modifier right after the item's
  Armature modifier (nearest surface point, "Outside", 0.05 cm), which moves only the points inside the other object's
  surface; on in renders, as Daz's smoothing is, and off in the viewport, where it makes playback 2.3 to 3.5 times
  slower. It is an approximation: Daz alternates smoothing and collision with an algorithm Blender does not have, and
  Corrective Smooth beside it came no closer to Daz's shape (`tests/blender/check_smooth_g9.py`). An item whose
  vertex cache is played gets none: the simulation had its own collision.

## Mailbox

One-click send (plan item 7): a program that has written a package tells the other one, if it is running and
listening, to bring the package in. The package stays the only carrier of data; the small JSON messages between the
programs are specified in `MAILBOX.md` (root plan item 69; until then here, format `dazblender-mailbox`):
the request `import_package` (its rules M18 and M19) and the presence of a program that takes it.

## Records

Types: `string`, `integer`, `number`, `boolean`, `vec2`, `vec3`, `quat`, `mat4`; `T|null`; `array<T>`; `map<T>` (a JSON
object with string keys); `polygon` (array of 3 or more vertex indices); `delta` (`[vertex index, dx, dy, dz]`);
`weight` (`[vertex index, weight]`, weight from 0 to 1); `value` (number, boolean, string or array of numbers). A record
name as a type means a JSON object of that record.

Required: `yes`, `no`, or `figure` (required when the Object's `type` is `figure`, not allowed otherwise).

### Manifest

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `format` | string | yes | `dazblender-exchange` | Identifies the file. |
| `format_version` | string | yes | | `"MAJOR.MINOR"`; this document is `0.12`. |
| `direction` | string | yes | `daz_to_blender`, `blender_to_daz` | Who wrote the package for whom. |
| `created` | string | yes | | UTC time, ISO 8601 with `Z` (`2026-12-04T10:00:00Z`). |
| `generator` | Generator | yes | | The program that wrote the package. |
| `units` | string | yes | `cm` | Length unit of every coordinate. |
| `up_axis` | string | yes | `Y` | Up axis of every coordinate. |
| `objects` | array<ObjectEntry> | yes | | Scene objects. A `daz_to_blender` package has at least one object, camera, light or an environment. |
| `assets` | array<AssetEntry> | yes | | Written DSON assets. Empty for `daz_to_blender`, at least one for `blender_to_daz`. |
| `timeline` | Timeline\|null | no | | The frames of the animation, or of the caches of a still (see "Animation", "Vertex caches"); absent or null without one. |
| `content_dirs` | array<string> | no | | `daz_to_blender` only: Daz Studio's content directories when it exported, in the order of its Content Directory Manager (absolute, `/`). "Blender to Daz" saves into the first that exists when no content directory is set (plan item 12.2); absent: the user picks one. |
| `cameras` | array<Camera> | no | | `daz_to_blender` only: cameras (see "Cameras"); absent: none. |
| `lights` | array<Light> | no | | `daz_to_blender` only: lights (see "Lights and environment"); absent: none. |
| `groups` | array<Group> | no | | `daz_to_blender` only: Daz's groups (see "Groups and instances"); absent: none. |
| `instances` | array<Instance> | no | | `daz_to_blender` only: Daz's instances (see "Groups and instances"); absent: none. |
| `environment` | Environment\|null | no | | `daz_to_blender` only: Iray's environment when the package was written; absent or null: not carried. |
| `tone_mapping` | ToneMapping\|null | no | | `daz_to_blender` only: Iray's tone mapper; absent or null: not carried. |

### Timeline

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `fps` | number | yes | | Frames per second. |
| `start_frame` | integer | yes | | Number of the first animated frame on the writer's timeline. |
| `frame_count` | integer | yes | | Number of animated frames, at least 1. |
| `current_frame` | integer | yes | | The frame the rest of the package was read at. |

### Generator

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `app` | string | yes | `DAZ Studio`, `Blender` | Host application. |
| `app_version` | string | yes | | Host version, e.g. `6.26.2026.30901` or `5.3.0`. |
| `plugin_version` | string | yes | | Version of the plugin that wrote the package. |

### ObjectEntry

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `id` | string | yes | | Unique in the package; letters, digits, `_`, `-`, `.`; used as the file name. |
| `type` | string | yes | `figure`, `prop` | `figure`: has a skeleton (Daz `DzFigure`); `prop`: geometry without one. |
| `file` | string | yes | | `objects/<id>.json`. |
| `label` | string | yes | | Daz node label, for lists in the UI. |

### Object

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `id` | string | yes | | Same as the ObjectEntry. |
| `type` | string | yes | `figure`, `prop` | Same as the ObjectEntry. |
| `name` | string | yes | | Daz node name. |
| `label` | string | yes | | Daz node label. |
| `parent` | string\|null | yes | | `id` of the object this one is parented to in Daz, or null. |
| `parent_bone` | string\|null | no | | The bone of the figure in `parent` it hangs from in Daz (a sword in the hand), also through nodes the package does not carry; absent or null when it hangs from the figure itself or from hair written as strands (which has no bones here: the writer warns), and for what is fitted to a figure or grows on it. |
| `conform_target` | string\|null | yes | | `id` of the figure this one is fitted to (clothing), or null. Must be a figure. |
| `graft` | Graft\|null | figure | | For a geograft, how it joins the figure in `conform_target` (see "Geografts"); null for other figures. |
| `fitted_to` | FittedTo\|null | no | | For a figure fitted to a figure the package does not carry, which one (see "Fitted to a figure not in the package"); absent or null otherwise. |
| `update` | string\|null | no | `pose`, `sliders` | The Object updates a figure already imported (see "Pose updates", "Slider updates"); absent or null for a whole object. |
| `update_of` | FittedTo\|null | no | | For an update without a `conform_target`, the figure it updates (see "Pose updates", "Slider updates"); absent or null otherwise. |
| `shell` | Shell\|null | no | | For a geometry shell, the surface it copies (see "Shells"); absent or null for other objects. |
| `strands` | Strands\|null | no | | For hair written as strands, its strand file (see "Strands"); absent or null for other objects. |
| `hd` | HD\|null | no | | The subdivided shape at High Resolution (see "HD shapes"); absent or null when not exported. |
| `source` | Source | yes | | Where the object came from, for the way back. |
| `world_matrix` | mat4 | yes | | The node's world transform in Daz at the current pose, mapping `Mesh.vertices` to world space (see "Space and units"). |
| `mesh` | Mesh | yes | | Geometry at the base resolution. |
| `materials` | array<Material> | yes | | Surfaces; `Mesh.face_materials` indexes this list. |
| `skeleton` | array<Bone> | figure | | Bones, every parent before its children. The figure node itself is not a bone: it is the object. |
| `skin` | Skin | figure | | Skin binding. |
| `pose` | array<BonePose> | figure | | Current pose: one entry per bone in `skeleton`. |
| `morphs` | array<Morph> | yes | | Morphs exported as shape keys. |
| `controls` | array<Control> | figure | | Formulas the correctives, expression morphs and driven bones read, and the sliders (see "Controls" and "Sliders"). |
| `driven_channels` | array<DrivenChannel> | figure | | Bone channels whose value is a control's. |
| `offset_channels` | array<DrivenChannel> | figure | | Bone channels to which a control adds (see "Sliders"). |
| `scale_channels` | array<ScaleChannel> | no | | General scales of bones and of the figure that a control gives (shape sliders, see "Sliders"); none when absent. |
| `driven_pivots` | array<DrivenPivot> | figure | | Joint centres (and bone ends) a control moves (see "Sliders"). |
| `animation` | Animation\|null | no | | What changes over `Manifest.timeline` (see "Animation"); absent or null when not exported. |
| `node` | Node\|null | no | | How the node's own translation, rotation and scale channels are measured (see "Animation"); absent or null in packages written before it. |
| `cache` | VertexCache\|null | no | | The shape Daz shows at every frame of `Manifest.timeline` (see "Vertex caches"); absent or null when not exported. |
| `smoothing` | Smoothing\|null | no | | The mesh smoothing Daz Studio gives it when rendering (see "Mesh smoothing"); absent or null for none. |
| `sculpts` | array<Sculpt> | no | | The morphs Blender sent to it before, at 0 in `Mesh.vertices` (see "Sculpts"); none when absent. |
| `hidden_viewport` | boolean | no | | Daz Studio does not show it in the viewport (see "Hidden things"); false when absent. |
| `hidden_render` | boolean | no | | Daz Studio does not render it; false when absent. |
| `instanced_only` | boolean | no | | Not selected in Daz Studio: only the instances that draw it show it (see "Groups and instances"); false when absent. |
| `hidden_faces` | array<integer> | no | | Faces of `mesh` Daz Studio leaves out (see "Hidden things"); none when absent. |
| `hidden_faces_render` | array<integer> | no | | More faces it leaves out in renders only; none when absent. |

### Sculpt

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `name` | string | yes | | Daz modifier name. |
| `value` | number | yes | | Its value in Daz (its own value, without what ERC adds). |

### Node

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `center` | vec3 | yes | | The node's origin (Daz cm, at rest), the point its rotation and scale keep. |
| `orientation` | quat | yes | | The axes of its channels, as `Bone.orientation`. |
| `rotation_order` | string | yes | `XYZ`, `XZY`, `YXZ`, `YZX`, `ZXY`, `ZYX` | Order of its rotation channels. |

### Camera

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `id` | string | yes | | Unique in the package, among objects and cameras; letters, digits, `_`, `-`, `.`. |
| `name` | string | yes | | Daz node name. |
| `label` | string | yes | | Daz node label. |
| `parent` | string\|null | yes | | `id` of the object the camera is parented to in Daz, or null (also when that object is not in the package). |
| `parent_bone` | string\|null | no | | The bone of the figure `parent` the camera is parented to; absent or null for the object itself. |
| `world_matrix` | mat4 | yes | | The camera's world transform at the current frame: it sits at the translation and looks down its local -Z axis, +Y up (see "Cameras"). |
| `perspective` | boolean | yes | | Daz's Perspective; false: orthographic. |
| `focal_length` | number | yes | | Daz's Focal Length, mm. |
| `frame_width` | number | yes | | Daz's Frame Width, mm (see "Cameras"). |
| `lens_shift` | vec2 | yes | | Daz's Lens Shift X and Y, mm (see "Cameras"). |
| `depth_of_field` | boolean | yes | | Daz's DOF (labelled "Depth of Field"). |
| `focal_distance` | number | yes | | Daz's Focal Distance, cm. |
| `f_stop` | number | yes | | Daz's F/Stop (see "Cameras"). |
| `aperture_blades` | integer | yes | | Daz's Aperture Blades; below 3: a round aperture. |
| `aperture_rotation` | number | yes | | Daz's Aperture Blade Rotation, degrees. |
| `render_size` | array<integer> | yes | | `[width, height]` in pixels the camera renders at: its own dimensions when it uses them ("Use Local Dimensions"), else the render settings'. |
| `active` | boolean | yes | | The camera Daz's active viewport looks through. |
| `owner` | string\|null | no | | `blender_to_daz` only: which of Blender's cameras it is, when it did not come from Daz (see "Cameras"). |
| `animation` | CameraAnimation\|null | no | | What changes over `Manifest.timeline`; absent or null when not exported. |

### Group

A group of Daz Studio (see "Groups and instances").

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `id` | string | yes | | Unique among all ids of the package; the characters of an object's. |
| `name` | string | yes | | Node name. |
| `label` | string | yes | | Node label. |
| `world_matrix` | mat4 | yes | | As an Object's. |
| `members` | array<string> | yes | | Ids of the objects, cameras, lights, instances and groups directly in it. |
| `instanced_only` | boolean | no | | As an Object's; false when absent. |

### Instance

One node of Daz Studio that draws another one again, or a node that does so many times (see "Groups and instances").

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `id` | string | yes | | Unique among all ids of the package; the characters of an object's. |
| `name` | string | yes | | Node name. |
| `label` | string | yes | | Node label. |
| `parent` | string\|null | yes | | As a Camera's. |
| `parent_bone` | string\|null | no | | As a Camera's. |
| `world_matrix` | mat4 | yes | | The instance node's space to the world, for points about the target's centre (the node's own for an instance group): what `instance's world_matrix` is in "Groups and instances". |
| `target` | string | yes | | Id of the Object or Group it draws. |
| `shift` | vec3 | no | | How far the points of what it draws are moved first, in the space of their rest shape (cm): the target's centre less the instance's own; absent when they are the same. |
| `single` | boolean | yes | | Only the target itself, not what is below it. |
| `items` | array<InstanceItem> | no | | An instance group's entries, each of which draws the target; absent: the node itself does. |
| `hidden_viewport` | boolean | no | | As a Light's. |
| `hidden_render` | boolean | no | | Daz Studio does not render it; false when absent. |

### InstanceItem

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `label` | string | yes | | The entry's label. |
| `world_matrix` | mat4 | yes | | As an Instance's. |
| `shift` | vec3 | no | | As an Instance's, for the entry's own centre. |

### CameraAnimation

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `world_matrices` | array<mat4> | yes | | `world_matrix` at each frame, or one entry when it does not change. |
| `focal_length` | array<number> | yes | | `focal_length` at each frame, or one entry. |
| `focal_distance` | array<number> | yes | | `focal_distance` at each frame, or one entry. |
| `f_stop` | array<number> | yes | | `f_stop` at each frame, or one entry. |

### Light

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `id` | string | yes | | Unique in the package, among objects, cameras and lights; letters, digits, `_`, `-`, `.`. |
| `name` | string | yes | | Daz node name. |
| `label` | string | yes | | Daz node label. |
| `parent` | string\|null | yes | | `id` of the object the light is parented to in Daz, or null (also when that object is not in the package). |
| `parent_bone` | string\|null | no | | The bone of the figure `parent` the light is parented to; absent or null for the object itself. |
| `world_matrix` | mat4 | yes | | The light's world transform: it shines down its local -Z axis (see "Lights and environment"). |
| `kind` | string | yes | `point`, `spot`, `distant` | Daz's point, spot or distant light. |
| `illumination` | string | yes | `on`, `off`, `diffuse`, `specular` | Daz's Illumination: on, off, diffuse only, specular only. |
| `color` | vec3 | yes | | Daz's Color, linear (its 8-bit values with gamma 2.2, as Daz converts them). |
| `intensity` | number | yes | | Daz's Intensity. |
| `intensity_scale` | number | yes | | Daz's Intensity Scale (not photometric only). |
| `photometric` | boolean | yes | | Daz's Photometric Mode. |
| `flux` | number | yes | | Daz's Luminous Flux, lumen (a distant light: lux). |
| `temperature` | number | yes | | Daz's Temperature, kelvin (photometric only). |
| `shape` | string | yes | `point`, `rectangle`, `disc`, `sphere`, `cylinder` | Daz's Light Geometry. |
| `width` | number | yes | | Daz's Width, cm. |
| `height` | number | yes | | Daz's Height (Diameter), cm. |
| `two_sided` | boolean | yes | | Daz's Two Sided: an area light emits from both sides. |
| `render_emitter` | boolean | yes | | Daz's Render Emitter: the camera sees the light's shape. |
| `portal` | boolean | yes | | Daz's Light Portal. |
| `spread_angle` | number | no | | A spot light's Spread Angle, degrees (full angle); only spot lights have it. |
| `beam_exponent` | number | no | | A spot light's Beam Exponent; only spot lights have it. |
| `ies` | string\|null | no | | Daz's Light Profile, an IES file (a path as `MaterialValue.image`); absent or null: none. |
| `hidden_viewport` | boolean | no | | Daz Studio does not show it in the viewport (see "Hidden things"); false when absent. |
| `hidden_render` | boolean | no | | It gives no light in renders; false when absent. |

### Environment

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `mode` | string | yes | `dome_and_scene`, `dome_only`, `sun_sky_only`, `scene_only` | Daz's Environment Mode. |
| `intensity` | number | yes | | Daz's Environment Intensity. |
| `tint` | vec3 | yes | | Daz's Environment Tint, linear. |
| `map` | string\|null | yes | | Daz's Environment Map (a path as `MaterialValue.image`); null: none. |
| `rotation` | number | yes | | Daz's Dome Rotation, degrees. |
| `orientation` | vec3 | yes | | Daz's Dome Orientation X, Y and Z, degrees. |
| `draw_dome` | boolean | yes | | Daz's Draw Dome: the camera sees the dome. |
| `sun_sky` | SunSky | yes | | What places and scales Iray's sun and sky. |

### SunSky

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `latitude` | number | yes | | Daz's SS Latitude, degrees. |
| `longitude` | number | yes | | Daz's SS Longitude, degrees (east positive). |
| `day` | integer | yes | | Daz's SS Day, a Julian day number (2457092 is 2015-03-10). |
| `time` | number | yes | | Daz's SS Time, local seconds after midnight. |
| `utc_offset` | number | yes | | Daz's SS UTC Offset, hours. |
| `sun_node` | mat4\|null | yes | | The world matrix of Daz's SS Sun Node, or null when it is not set. |
| `multiplier` | number | yes | | Daz's SS Multiplier. |
| `haze` | number | yes | | Daz's SS Haze. |
| `sun_disk_intensity` | number | no | | Daz's SS Sun Disk Intensity: scales the sun's own light (0: the sky alone); absent: 1. |

### ToneMapping

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `enabled` | boolean | yes | | Daz's Tone Mapping Enable. |
| `film_iso` | number | yes | | Daz's Film ISO. |
| `shutter_speed` | number | yes | | Daz's Shutter Speed (1/x). |
| `f_stop` | number | yes | | Daz's tone mapper F/Stop (Aperture). |
| `cm2_factor` | number | yes | | Daz's cm^2 Factor. |
| `burn_highlights` | number | yes | | Daz's Burn Highlights. |
| `crush_blacks` | number | yes | | Daz's Crush Blacks. |
| `saturation` | number | yes | | Daz's Saturation. |
| `vignetting` | number | yes | | Daz's Vignetting. |
| `gamma` | number | yes | | Daz's Gamma. |
| `burn_per_component` | boolean | no | | Daz's Burn Highlights Per Component; absent: true. |
| `white_point` | vec3 | no | | Daz's White Point (linear) times its White Point Scale; absent: white. |

### VertexCache

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `file` | string | yes | | `cache/<id>.pc2`, the PC2 file (see "Vertex caches"). |
| `vertex_count` | integer | yes | | Points per frame: the mesh's `vertex_count`. |
| `frame_count` | integer | yes | | Frames in the file: the timeline's `frame_count`. |

### Animation

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `world_matrices` | array<mat4> | yes | | `world_matrix` at each frame, or one entry when it does not change. |
| `channels` | array<AnimatedChannel> | yes | | Animated properties. |

### AnimatedChannel

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `bone` | string | no | | A bone of the skeleton, with `channel` (and `axis` unless `channel` is `general_scale`). |
| `channel` | string | no | `rotation`, `translation`, `scale`, `general_scale` | The bone's channel, as in BonePose. |
| `axis` | string | no | `x`, `y`, `z` | The Daz axis of the channel. |
| `control` | string | no | | Id of a slider of the object: its own value. |
| `morph` | string | no | | Name of a `shape` Morph of the object: its own value. |
| `values` | array<number> | yes | | One value per frame, or one when it does not change. |

### Source

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `asset_url` | string\|null | yes | | DSON URL of the node asset, e.g. `/data/Daz%203D/Genesis%209/Base/Genesis9.dsf#Genesis9`; null when the node was not loaded from an asset. |
| `geometry_url` | string\|null | yes | | DSON URL of the geometry asset, e.g. `/data/Daz%203D/Genesis%209/Base/Genesis9.dsf#Genesis9-1`. Morphs written back name it as their `parent`. |
| `vertex_count` | integer | yes | | Vertex count of the base geometry. Equals `Mesh.vertex_count` in 0.2. |

### Graft

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `vertex_pairs` | array<array<integer>> | yes | | `[own vertex, target vertex]` for each vertex Daz welds to the target, ascending by own vertex. |
| `hidden_faces` | array<integer> | yes | | Faces of the target's `Mesh.faces` that Daz hides while the graft is on, ascending. |

### FittedTo

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `name` | string | yes | | The figure's Daz node name (its `Object.name` had it been exported). |
| `label` | string | yes | | Its Daz node label. |
| `asset_url` | string\|null | yes | | Its `Source.asset_url`. |
| `vertex_count` | integer | yes | | Its `Source.vertex_count`. |
| `centers` | map<vec3> | yes | | Bone name to the bone's rest centre (`Bone.center`), every bone of the figure. |
| `samples` | array<delta> | yes | | Some of its rest-shape vertices as `[vertex index, x, y, z]` (`Mesh.vertices`), ascending by index. |

### Shell

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `target` | string | yes | | `id` of the object whose surface the shell copies (Daz `getTarget()`). |
| `offset` | number | yes | | Distance along the target's vertex normals, in cm (the shell's push modifier "Offset"). |
| `materials` | array<integer\|null> | yes | | One entry per material of the target: the index into the shell's `Object.materials` its faces take, or null when the shell hides them. |
| `face_groups` | array<boolean> | yes | | One entry per face group of the target (`Mesh.face_groups`): false when the shell hides its faces. |

### Strands

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `file` | string | yes | | `strands/<id>.bin`, the binary strand file (see "Strands"). |
| `strand_count` | integer | yes | | Number of strands, at least 1. |
| `point_count` | integer | yes | | Number of points of all strands, at least 2 per strand. |
| `surface` | string\|null | yes | | `id` of the object the strands move with (Daz's follow target of the hair), or null. |

### HD

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `file` | string | yes | | `hd/<id>.bin`, the binary shape file (see "HD shapes"). |
| `level` | integer | yes | | Subdivision level, 1 to 4 (Daz's View SubD Level while it was read). |
| `vertex_count` | integer | yes | | Number of points: the vertex count of the mesh after `level` Catmull-Clark steps. |

### Block

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `offset` | integer | yes | | Where the array starts in the object's array file, in bytes (see "Array files"). |
| `count` | integer | yes | | Number of items of the array. |

### Mesh

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `vertex_count` | integer | yes | | Number of vertices. |
| `vertices` | array<vec3> | yes | | Rest shape in object space (see "Shapes and morphs"). In an array file (see "Array files"), as `faces` to `face_materials`. |
| `faces` | array<polygon> | yes | | Polygons as vertex indices, in Daz's winding order. |
| `face_groups` | array<string> | yes | | Polygon group names (Daz face groups). |
| `face_group_indices` | array<integer> | yes | | Per face, an index into `face_groups`. |
| `face_materials` | array<integer> | yes | | Per face, an index into `Object.materials`. |
| `uv_sets` | array<UVSet> | yes | | UV sets: the geometry's default set first, then each other set the object's materials read (a Material's `UV Set` property names the set it reads). A reader that keeps fewer (Blender keeps 8) keeps `active_uv_set` and the sets most faces read, and warns. |
| `active_uv_set` | string\|null | yes | | Name of the UV set the most faces' materials read (the first on a tie), used where a material names no set; null when there are none. |
| `subd_viewport_level` | integer | yes | | Daz SubD level for the viewport; 0 when not subdivided. |
| `subd_render_level` | integer | yes | | Daz SubD level for rendering. |

### UVSet

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `name` | string | yes | | Daz UV set name. |
| `coords` | array<vec2> | yes | | UV coordinates. |
| `face_indices` | array<array<integer>> | yes | | Per face and per corner, an index into `coords`; same shape as `Mesh.faces`. |

### Material

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `name` | string | yes | | Daz surface name. |
| `shader` | string | yes | | Daz material type, e.g. `PBRSkin`, `Iray Uber`. |
| `properties` | map<MaterialValue> | yes | | Daz property label to its value, e.g. `Base Color`. |

### MaterialValue

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `value` | value | yes | | Number, boolean, string, or colour as 3 linear numbers (DAZ Script `getFloatColorValue()`; 8-bit colour properties converted with gamma 2.2, as Daz does). |
| `image` | string\|null | yes | | The texture map: an absolute path, or a path relative to the package under `textures/`; null when there is none. |

### Bone

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `name` | string | yes | | Daz bone name, unique in the skeleton. |
| `label` | string | yes | | Daz bone label. |
| `parent` | string\|null | yes | | Parent bone name; null when the parent is the figure node. |
| `center` | vec3 | yes | | Joint centre (Daz `center_point`) at the rest shape. |
| `end` | vec3 | yes | | Bone end (Daz `end_point`) at the rest shape. |
| `orientation` | quat | yes | | Rest orientation of the bone's local axes. |
| `rotation_order` | string | yes | `XYZ`, `XZY`, `YXZ`, `YZX`, `ZXY`, `ZYX` | Daz rotation order (DSON `rotation_order`). |
| `inherits_scale` | boolean | yes | | Daz `inherits_scale`. |
| `rotation_limits` | map<array<number>> | no | | Keys `x`, `y`, `z`: the rotation channels Daz limits on the figure in the scene (the channel's `isClamped()`, "Limits On"): axis to `[min, max]` in degrees; an axis not listed is not limited (plan item 17.3, see "Limits"). |

### Skin

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `method` | string | yes | `linear`, `dual_quaternion`, `blended` | Daz binding mode. |
| `weights` | map<array<weight>> | yes | | Bone name to its vertex weights (sparse). |

### BonePose

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `bone` | string | yes | | Bone name. |
| `rotation` | vec3 | yes | | Daz rotation channels x, y, z in degrees, as evaluated (formulas included). |
| `translation` | vec3 | yes | | Daz translation channels x, y, z. |
| `scale` | vec3 | yes | | Daz scale channels x, y, z (1 = unscaled). |
| `general_scale` | number | yes | | Daz general scale channel. |
| `world_matrix` | mat4 | yes | | The bone's posed world transform as Daz evaluates it, mapping rest-shape points to world space (see "Space and units"). |

### Morph

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `name` | string | yes | | Daz modifier name, unique in the object. |
| `label` | string | yes | | Daz property label. |
| `group` | string | yes | | Daz property group path, e.g. `/Morphs/Custom`. |
| `kind` | string | yes | `shape`, `corrective`, `expression` | What drives it in Daz: `shape` a user dial, `corrective` the pose, `expression` a slider (see "Sliders"). |
| `value` | number | yes | | Current value of the control in Daz (its own value, without what ERC adds). |
| `min` | number | yes | | Slider minimum. |
| `max` | number | yes | | Slider maximum. |
| `source_url` | string\|null | yes | | DSON URL of the modifier asset, or null. |
| `deltas` | array<delta> | yes | | Sparse offsets from `Mesh.vertices`; each vertex at most once. |
| `control` | string\|null | yes | | For a `corrective` or `expression`: id of the control whose value it takes; null for a fitted object's morph that follows the morph of the same name on its `conform_target`. Null for a `shape`. |
| `base` | number | no | | For an `expression` Morph whose control reads a shape slider: the value at which it is in `Mesh.vertices`; its shape key takes the control's value less this (see "Sliders"). 0 when absent. |

### Control

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `id` | string | yes | | Unique among the object's controls: `<owner>:<property>`, the owner a Daz modifier, bone or node name (`body_cbs_thigh_z90p_l:Value`, `Genesis9:body_ctrl_basejointcorrectives`). |
| `label` | string | yes | | Daz property label. |
| `group` | string | yes | | Daz property group path, e.g. `/Pose Controls/Head/Mouth`; importers list sliders by it. |
| `value` | number | yes | | The property's own value (without what ERC adds); for a constant, its whole value. |
| `min` | number | yes | | Minimum. |
| `max` | number | yes | | Maximum. |
| `clamped` | boolean | yes | | Whether the value is clamped to `min`..`max`. |
| `slider` | boolean | yes | | True for a slider (see "Sliders"): its own value is a property the user sets, starting at `value`. |
| `shape` | boolean | no | | True for a shape slider (`/Actor`, see "Sliders"): the rest shape and the skeleton are measured with it at `value` rather than 0. False when absent. |
| `inputs` | array<Input> | yes | | ERC inputs; empty for a constant. |

### Input

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `op` | string | yes | `add`, `multiply`, `spline` | How the source enters the value (see "Controls"). |
| `source` | InputSource | yes | | What it reads. |
| `scalar` | number | no | | `add` and `multiply` only. |
| `addend` | number | no | | `add` and `multiply` only. |
| `keys` | array<vec2> | no | | `spline` only: `[x, y]` with increasing x, at least one. |
| `interpolation` | string | no | `linear`, `tcb`, `constant` | `spline` only. |

### InputSource

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `control` | string | no | | Id of a control of the same object. |
| `bone` | string | no | | A bone of the skeleton (with `channel` and `axis`, without `control`). |
| `channel` | string | no | `rotation` | The bone channel. |
| `axis` | string | no | `x`, `y`, `z` | The Daz axis of the channel. |

### DrivenChannel

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `bone` | string | yes | | Bone name. |
| `channel` | string | yes | `rotation`, `translation` | The Daz channel. |
| `axis` | string | yes | `x`, `y`, `z` | The Daz axis. |
| `control` | string | yes | | Id of the control whose value the channel takes (`driven_channels`) or adds to the user's own value (`offset_channels`). |

### DrivenPivot

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `bone` | string | yes | | Bone name. |
| `axis` | string | yes | `x`, `y`, `z` | The coordinate of the joint centre (the object's rest space, as `Bone.center`). |
| `control` | string | yes | | Id of the control whose value is that coordinate, in cm. |
| `point` | string | no | `center`, `end` | `end`: the coordinate of the bone end instead (as `Bone.end`; shape sliders only, see "Sliders"). `center` when absent. |

### ScaleChannel

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `bone` | string\|null | yes | | Bone name; null for the figure node itself. |
| `control` | string | yes | | Id of the control whose value is that general scale, the user's own value included (see "Sliders"). |

### AssetEntry

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `type` | string | yes | `morph`, `pose`, `shape`, `displacement`, `clothing`, `prop` | `morph`: a `.dsf` morph asset; `pose`: a `.duf` pose preset; `shape`: a `.duf` shape preset (see "Sliders"); `displacement`: a 16-bit greyscale `.png` displacement map for one material (see "Displacement maps"); `clothing`: a `.duf` prop to fit to the figure (see "Clothing"); `prop`: an object of its own in a `.duf` (see "Props"). |
| `path` | string | yes | | Absolute path of the written file. |
| `content_dir` | string | yes | | Absolute path of the Daz content directory the file was written into; for clothing and props, the one `saved_path` is in, empty for a prop that is not saved. |
| `name` | string | yes | | Morph name, pose or shape preset name, the map's file name without `.png`, or the node name of the clothing or the prop. |
| `target_geometry_url` | string\|null | yes | | `Source.geometry_url` of the figure it belongs to (morph `parent`, the map's or the clothing's figure); null for poses, shapes and props. |
| `target_label` | string | yes | | Label of the target figure, to find it in the scene and in messages; of a prop, its own. |
| `value` | number\|null | yes | | Morph value to set after loading; null for poses, shapes, maps, clothing and props. |
| `material` | string | no | | Displacement maps only: name of the figure's material that gets the map (`Material.name`). |
| `displacement_min` | number | no | | Displacement maps only: displacement (cm, along the normal) of grey value 0. |
| `displacement_max` | number | no | | Displacement maps only: displacement (cm) of grey value 65535. |
| `detail_level` | integer | no | | Displacement maps only: subdivision level the map was baked at (Catmull-Clark steps from the base mesh). |
| `projection` | string | no | `figure`, `bodysuit_loose`, `bodysuit_tight`, `dress_loose`, `dress_tight`, `footwear`, `long_gloves` | Clothing only: what the Transfer Utility projects weights from: the figure itself or one of its projection templates (see "Clothing"). |
| `saved_path` | string\|null | no | | Clothing and props only, inside `content_dir`: absolute path of the wearable `.duf` the fitted clothing is saved as, or of the `.duf` the Blender side saved the prop in too; null to leave it unsaved. |
| `smoothing` | Smoothing\|null | no | | Clothing only: the mesh smoothing modifier the fitted item gets; null or absent for none (see "Clothing"). |
| `face_groups` | string | no | `figure`, `blender` | Clothing only: the figure's regions (default) or the prop's own face groups (see "Clothing"). |
| `content_type` | string | no | | Clothing only: the fitted item's content type, `Follower/Wardrobe` or under it (see "Clothing"). |
| `shown` | map<array<number>> | no | | Poses only: preset URL of a channel -> what Daz should show, where that differs from the preset's own value (formulas add to it): one value, or one per frame of the `timeline` (see "DSON assets written by Blender to Daz"). |
| `in_world` | boolean | no | | Poses only: true when the preset moves the figure node itself and Blender has nothing from Daz that holds the figure, so that these channels are its place in the world. When the figure hangs on something that is moved in Daz Studio (a group that was not sent), the loader warns that they are off by that. |
| `owner` | string | no | | Props only: which of Blender's objects it is, to find it in Daz Studio when it is sent again (see "Props"). |

### Smoothing

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `type` | string | yes | `base_shape_matching`, `generic` | Smoothing Type: item 0 or 1 of Daz's mesh smoothing modifier. |
| `iterations` | integer | yes | | Smoothing Iterations, 1 to 100 (Daz's clothing: 2). |
| `collide` | boolean | yes | | Whether it has a Collision Item: the figure the item is fitted to, unless `collision_item` names another. |
| `collision_iterations` | integer | yes | | Collision Iterations, 0 to 100, at least 1 when `collide` (Daz's clothing: 3). |
| `collision_item` | string\|null | no | | Objects only: the Collision Item when it is not the figure the item is fitted to: the id of that Object, null when it is not in the package. |

## Rules across fields

The validator (`crates/dbb-format/src/schema.rs`, `dbb_format.schema`) checks these besides the tables:

1. `format_version` is compatible (see "Versions").
2. `direction` matches the lists: `daz_to_blender` has objects, cameras, lights or an environment (any of them) and
   no assets; `blender_to_daz` has assets or cameras (either).
3. Object ids are unique, match the pattern, and `file` is `objects/<id>.json`; the Object file's `id` and `type` match.
4. `parent` and `conform_target` name objects in the package; `conform_target` names a figure; nothing is its own
   parent.
5. Mesh: `vertex_count` equals the number of vertices and `Source.vertex_count`; face indices are in range;
   `face_group_indices` and `face_materials` have one entry per face and are in range; every UV set's `face_indices`
   has the shape of `faces` with indices in range; `active_uv_set` is null exactly when there are no UV sets and
   otherwise names one.
6. Skeleton: unique bone names; every parent is an earlier bone.
7. Skin: weight keys are bones; vertex indices in range; weights from 0 to 1.
8. Pose: exactly one entry per bone.
9. Morphs: unique names; delta vertex indices in range and unique; `min` ≤ `max`.
10. `quat` values have unit length within 1e-4; `mat4` last row is `[0, 0, 0, 1]`.
11. `MaterialValue.image` is null, an absolute path (`C:/...` or `/...`), or `textures/<path>` without empty, `.`
    or `..` parts; paths use `/` only. Whether the file exists is the reader's concern (Daz may reference a missing
    texture).
12. Controls: unique ids; `min` ≤ `max`; an input's source is either `control` alone, naming a control of the object,
    or `bone`, `channel` and `axis`, naming a bone of the skeleton (an object with a `conform_target`: of its skeleton
    or of the figures it is fitted to, through `conform_target`; with `fitted_to`: of its skeleton or a bone in
    `fitted_to.centers`); no control reads itself through others; `add` and
    `multiply` inputs have `scalar` and `addend` and no `keys` or `interpolation`; `spline` inputs have `keys` (at
    least one, x increasing) and `interpolation` and no `scalar` or `addend`.
13. Morph `control`: a `shape` Morph has none; a `corrective` or `expression` Morph names a control of the object, or
    has none when the object has a `conform_target` whose figure has a Morph of the same name, or has `fitted_to`
    (the figure's Morphs are not in the package; the reader checks what it has). An `expression`
    Morph's control reads a slider (is one, or reads one through others), a `corrective` Morph's control does not.
    Only an `expression` Morph has a `base`, and only a Control with `slider` true has `shape` true.
14. Driven channels, offset channels, scale channels and driven pivots: the bone is in the skeleton (a scale channel's
    may be null) and `control` names a control; no channel appears twice in `driven_channels` and `offset_channels`
    together, no bone (or null) twice in `scale_channels`, and no bone, axis and point twice in `driven_pivots`; the
    controls of offset and scale channels read no bone (directly or through others), those of scale channels and of
    ends read a slider.
15. (Mailbox messages: `MAILBOX.md` since root plan item 69.)
16. Grafts: an object with a `graft` has a `conform_target`; every pair has two indices, a vertex of the object and
    a vertex of the target, and no vertex appears twice on either side; `hidden_faces` are distinct faces of the
    target.
17. Shells: an object with a `shell` is a `prop` without vertices; `shell.target` names another object in the
    package that is not a shell; `shell.materials` has one entry per material of the target, each null or an index
    into the shell's `materials`; `shell.face_groups` has one entry per face group of the target.
18. Strands: an object with `strands` is a `prop` without vertices and not a shell, with at least one material;
    `strands.file` is `strands/<id>.bin`; `point_count` is at least 2 × `strand_count`; `strands.surface` is null or
    names another object in the package that has faces. The reader checks the file: its size, that the point counts
    add up to `point_count` and are at least 2, the material indices are in range, and the coordinates are finite.
19. HD: an object with `hd` has vertices and is not a shell or strands, and its faces are all quads; `hd.file` is
    `hd/<id>.bin`; `level` is 1 to 4; `vertex_count` is the mesh's vertex count after `level` Catmull-Clark steps
    (`counts` in `crates/dbb-format/src/subd.rs`). The reader checks the file's size (`12 × vertex_count`) and that the coordinates are finite.
20. Assets: a `displacement` asset has `material`, `displacement_min`, `displacement_max` and `detail_level`, a
    `target_geometry_url` and `value` null; its `path` ends in `.png`; `displacement_min` < `displacement_max`;
    `detail_level` is 1 to 12. Other assets have none of these four fields.
21. Clothing: a `clothing` asset has `projection` and `saved_path` (other assets have neither, but for a prop's
    `saved_path`, nor `smoothing`, `face_groups` or `content_type`), a `target_geometry_url` and `value` null; `name` uses letters, digits and `_`
    only; `path` ends in `.duf`; `saved_path` is null or a `.duf` path inside `content_dir`; `smoothing.iterations`
    is 1 to 100 and `collision_iterations` 0 to 100, at least 1 with `collide`; `content_type` is
    `Follower/Wardrobe` or a path under it (segments of letters, digits, spaces and `-`).
22. Animation: a package with an object that has `animation` has a `timeline`; `timeline.fps` is positive and
    `frame_count` at least 1; `world_matrices` and every channel's `values` have one entry or `frame_count`; a channel
    names exactly one of `bone` (with `channel`, and `axis` unless `channel` is `general_scale`; a bone of the object's
    skeleton), `control` (a slider of the object) or `morph` (a `shape` Morph of the object), and no property twice.
    In a `blender_to_daz` package `timeline.start_frame` is at least 0 (Daz Studio's timeline starts at frame 0).
23. Vertex caches: only a `daz_to_blender` package with a `timeline` has objects with `cache`; such an object has
    vertices and is not a shell or strands; `cache.file` is `cache/<id>.pc2`; `vertex_count` is the mesh's
    `vertex_count` and `frame_count` the timeline's. The reader checks the file's header (`POINTCACHE2`, version 1,
    the record's counts) and size (`32 + 12 × vertex_count × frame_count`).
24. Content directories: only a `daz_to_blender` package has `content_dirs`; each is an absolute path (`C:/...` or
    `/...`) using `/` only, and none appears twice.
25. Fitted to a figure not in the package: only a `figure` in a `daz_to_blender` package has `fitted_to`, and then
    its `conform_target` and `graft` are null; `fitted_to.vertex_count` is at least 1; `centers` has at least one
    bone; `samples` has at least one entry, with indices below `vertex_count`, ascending and unique.
26. Updates: only a `figure` in a `daz_to_blender` package has `update`, and when one Object has it every Object has
    it, all of one kind; an update has no vertices, `materials` or skin weights, `parent` and `graft` null, and no
    `fitted_to`, `shell`, `strands`, `hd` or `cache`; it has `update_of` exactly when its `conform_target` is null,
    which follows rule 25's checks of `fitted_to`. A pose update has no `morphs`. A slider update has `morphs` of kind
    `expression` only, whose vertex indices are below `Source.vertex_count` (at least 1), no `animation`, and, when its
    `conform_target` is null, at least one slider Control; it has no shape slider, `scale_channels` or ends in
    `driven_pivots`. A package with updates has no cameras, lights,
    environment or tone mapping.
27. Array files: every Object has `objects/<id>.bin`; in its object file each field "Array files" lists holds a Block
    (an array there is refused); `offset` and `count` are not negative, `offset` is a multiple of 4 (8 for
    `Mesh.vertices`), and the Block's bytes lie inside the file; a UV set's `face_indices` has the count of
    `Mesh.faces`. The numbers read are then checked as the tables and rules say (finite, weights from 0 to 1, indices
    in range).
28. Shown values: only a `pose` asset has `shown` or `in_world`; each key of `shown` is a preset URL of a bone's or the
    figure node's channel
    (`name://@selection[/<bone>]:?<channel>/<axis>/value`, `<channel>` `rotation`, `translation` or `scale`, or
    `?scale/general/value`), and each array has one value or, in a package with a `timeline`, `frame_count`.
29. Rotation limits: a Bone's `rotation_limits` keys are `x`, `y` or `z`, each value two numbers `[min, max]` with
    min not above max.
30. Cameras: camera ids match the id pattern and differ from each other and from the objects' ids; `name` is not
    empty; in a `daz_to_blender` package `parent` names an object of the package, in a `blender_to_daz` package it is
    null; only a `blender_to_daz` camera has an `owner`; `parent_bone` goes with a `parent` that
    is a figure and names one of its bones; `focal_length`, `frame_width`, `focal_distance` and `f_stop` are
    positive; `render_size` is two integers of at least 1; `aperture_blades` is not negative; at most one camera is
    `active`; a camera with `animation` needs the manifest's `timeline`, and each of its arrays holds one entry or
    `frame_count`, the lens values positive.
31. Lights and environment: only a `daz_to_blender` package has `lights`, `environment` and `tone_mapping`; light ids
    match the id pattern and differ from each other and from the objects' and cameras' ids; `parent` and
    `parent_bone` as rule 30; `intensity`, `intensity_scale`, `flux`, `width`, `height` and the colour channels are
    not negative, `temperature` positive; a spot light has `spread_angle` (0-180) and `beam_exponent`, other lights
    neither; `ies` and `environment.map` follow rule 11's paths; the environment's `intensity` and `tint` are not
    negative; `sun_sky` has `latitude` -90..90, `longitude` -180..180, `time` 0..86399, `day`, `multiplier` and `haze`
    not negative; the tone mapper's `shutter_speed`, `f_stop`, `cm2_factor` and `gamma` are positive, `film_iso` not
    negative.
32. Shape presets: a `shape` asset has `target_geometry_url` and `value` null, and its `path` ends in `.duf`.
33. Mesh smoothing of an Object: only an Object with vertices has `smoothing` (no shell, strands or update), with the
    numbers of rule 21. Its `collision_item` is there only with `collide`: null, or the id of another Object with
    vertices; an Object that is not fitted (neither `conform_target` nor `fitted_to`) and collides has it. The
    `smoothing` of a `clothing` asset has no `collision_item`.
34. An Object's `parent_bone` goes with a `parent` that is a figure and names one of its bones.
35. An Object's `sculpts` have different names, and a Morph of the Object with the name of one is a `shape` with its
    value.
36. An Object's `hidden_faces` and `hidden_faces_render` name faces of its mesh, each at most once in the two together.
    An update has none of the two, nor `hidden_viewport` or `hidden_render`.
37. `groups` and `instances` are only in a `daz_to_blender` package without updates. Their ids are unique among all ids of
    the package. A Group's members are in the package, each in one group at most, and no group is inside itself. An
    Instance's target is an Object or a Group, and its parent and parent bone are as a Camera's (rule 30).
38. Props: a `prop` asset has `target_geometry_url` and `value` null; `name` uses letters, digits and `_` only, and two
    props with the same `path` have different names; `path` ends in `.duf`; `saved_path` is a `.duf` path inside
    `content_dir`, or null with an empty `content_dir`. It has none of the other fields of rules 20 and 21; no other
    asset has an `owner`.

## DSON assets written by "Blender to Daz"

Field shapes follow DSON files Daz Studio itself loads (Genesis 9 morphs from the Daz store, `file_version` 0.6.1.0;
Genesis 9 pose presets, 0.6.0.0) and the DSON specification (<http://docs.daz3d.com/doku.php/public/dson_spec/start>).

Morph asset (`.dsf`), written to `<content dir>/data/<figure folder>/Morphs/<author>/<name>.dsf`, where
`<figure folder>` is the folder of the figure's `.dsf` in its `geometry_url`:

- `file_version` `0.6.1.0`; `asset_info` with `id` (the file's `/data/...` path, URL-encoded), `type` `modifier`,
  `contributor`, `revision`, `modified`.
- One `modifier_library` entry: `id` and `name` (the morph name), `parent` (the figure's `geometry_url`),
  `presentation` (`type` `Modifier/Shape`), `channel` (`id` `value`, `type` `float`, `label`, `value` 0, `min`, `max`,
  `clamped`, `display_as_percent`, `step_size`), `group`, `morph` (`vertex_count`, `deltas` with `count` and `values`).
- `scene.modifiers`: one entry with `id` (the morph name plus `-1`; the library id again is a "Duplicate id" that
  makes Daz drop the morph) and `url` (`#` plus the URL-encoded morph name).
- Another content directory may have a file at the same place that Daz Studio finds first, and loads instead: the Daz loader
  then puts this file's deltas and range into the morph, and names the other file (root plan item 133).

Pose preset (`.duf`), written to `<content dir>/People/<figure label>/Poses/<author>/<name>.duf`:

- `file_version` `0.6.0.0`; `asset_info` with `type` `preset_pose`.
- `scene.animations`: one entry per channel, `url` `name://@selection/<bone>:?<channel>/<axis>/value` (bones),
  `name://@selection:?<channel>/<axis>/value` (the figure node), `name://@selection#<modifier>:?value/value`
  (modifier values; the name URL-encoded, `Manic EF 01` as `Manic%20EF%2001`, and without `:/?#`), `keys`
  `[[0, value]]`. Channels: `rotation` x/y/z, `translation` x/y/z, `scale` x/y/z and `scale/general`. Values are own
  values, as in Daz's own presets (see "Poses" and "Own values" below).

Shape preset (`.duf`, plan item 21.2c), written to `<content dir>/People/<figure label>/Shapes/<author>/<name>.duf`,
shaped as the shape presets Daz Studio saves (checked read only against such files in the user's library, 2026-12-11):

- `file_version` `0.6.0.0`; `asset_info` with `id`, `type` `preset_shape`, `contributor`, `revision`, `modified`.
- `scene.animations`: one `name://@selection#<modifier>:?value/value` entry per shape slider (as the pose preset's
  modifier values), `keys` `[[0, value]]`, the slider's own value, 0 included.
- The Daz loader loads it before the pose presets, at frame 0 (Daz keys the current time when it is not 0, and a
  shape is the same at every frame), as Daz does, then sets and checks every own value as it does a pose preset's
  sliders; a shape slider with keys of its own gets frame 0's value only, with a warning.

Static props (`.duf`), written into the package: the one of a clothing asset (see "Clothing", `dson.prop_duf`), or a prop
with those that hang from it (see "Props", `dson.props_duf`); shaped like the scene files Daz Studio saves with the props'
geometry inside. What follows is there once for each prop:

- `file_version` `0.6.1.0`; `asset_info` with `id` (the file's URL), `type` `scene_subset`, `contributor.author`.
- `geometry_library`: one `polygon_mesh` with id `<name>-geometry`: `vertices`, `polygon_groups`,
  `polygon_material_groups`, `polylist` with `[group, material, v0, v1, v2(, v3)]` per polygon (3 or 4 corners),
  `default_uv_set`.
- `uv_set_library`: one UV set: a UV per vertex (that of the vertex's first corner) and, for each corner whose UV
  differs, `polygon_vertex_indices` entries `[polygon, vertex, uv]`.
- `node_library`: one node of `type` `node` with `presentation.type` `Prop`, its centre at the bottom centre of the
  bounding box; a `prop` asset's at 0, where its object's origin is.
- `material_library`: an Iray Uber material per material (`extra` `{"type": "studio/material/uber_iray", "version":
  "1.1.0.0"}`, then `studio_material_channels`): `diffuse` (Base Color) at the top level; `Metallic Weight`,
  `Glossy Layered Weight`, `Glossy Reflectivity`, `Glossy Roughness`, `Cutout Opacity` and, with an image, `Normal Map`
  in the channels; images as `image_file` URLs of absolute paths.
- `scene`: the node with its geometry instance, the UV set instance, and one material instance per material whose
  `groups` is its name. The nodes of `prop` assets come parents first, with `parent` (`#` and the parent's id) and the
  `current_value` of `translation` (centimetres in the parent's space) and `rotation` (degrees, order XYZ).
- Ids are unique in the file whatever things are called (root plan item 133: a garment and its material often have one
  name): `<name>-geometry`, `<name>-<material>-material` and `<name>-<uv map>-uvs`. Surfaces and face groups keep the
  names they have in Blender.

Names in the content library (root plan item 131): the exporter writes over nothing there that another figure or another
project saved.

- What it saves says who did, in `asset_info.ropeway_owner`: 32 hex digits the figure's armature (its mesh when it has
  none) or the prop got on its import or first export, noted on it as `dbb_owner` with the object's name, so that a copy
  of the object gets digits of its own: of those with the same digits the one with the noted name keeps them, else the one
  whose name is not the noted one with another number. For clothing, which Daz Studio saves, the exporter writes them into
  `<content_dir>/data/<author>/Clothing/<file>/ropeway.json`.
- A name is free when nothing of that name is there, or when all of it has the same owner, and no other prop of the same
  export takes it. Otherwise it gets the first of
  `_2`, `_3` and so on that is; a warning says so the first time. Clothing without a `ropeway.json` counts as another's.
  A morph that Daz Studio already has from this figure under its name ("Sculpts") keeps the name, also when its file is
  from before there were owners.
- A shape preset, or a pose preset of the other kind (animated or not), that a package Daz Studio has still to load needs
  is not written over either: the new one gets the next number.

What the Blender exporter writes:

- Morphs: the deltas are what the shape key adds to the mesh at 1 (root plan item 132): the key minus its reference key
  (`relative_key`), each vertex times its weight in the key's vertex group (none where the vertex is not in it, all of it
  when the mesh has no group of that name), converted to Daz space. `value` is the key's, 0 when it is muted; the exporter
  says so of a key at 0 or muted. The morph name
  is the shape key name with every character other than letters, digits and `_` replaced by `_`, the label is the
  shape key name, `min`/`max` the key's slider range widened to include 0 to 1. When the name has letters of another
  script than Latin (past U+024F), or nothing would be left of it, `_` and the first 8 hex digits of the SHA-256 of its
  UTF-8 text follow (`Morph_460aab42`), so that two names never become one morph (root plan item 96). A name that is
  already a Daz morph of the figure (an imported shape key) is refused, unless that morph is a sculpt ("Sculpts"),
  which keeps its Daz label; so is a shape key whose morph name another sent shape key has.
- What is sculpted on the Basis goes as a shape key too (root plan item 96): the exporter moves the difference between
  the Basis and the rest shape the figure came with into a new shape key at 1, the other shape keys keeping their
  deltas, for the figure and its grafts alike. "Send to Daz" does so by itself, the export dialog when "Sculpt on the
  Basis" is ticked; when the export fails, the mesh is as it was. The AI tools do so when a call names nothing to send, and else leave the Basis alone and say so.
- Geografts: a shape key of a geograft or of its target is written for every object of the welded group (the target
  and its grafts) that has a shape key of that name, each as its own morph asset with the same morph name. A graft
  without the key gets a morph that moves only its paired vertices, by the target's deltas: Blender leaves the rest
  of the graft in place, and without a morph of that name Daz would project the target's morph onto it. Two figures
  whose geometry files share a folder get the object name appended to the file name (not to the morph name).
  "Load from Blender" loads every morph of the package before it sets their values, and gives a morph that follows
  another (Daz links the graft's to the target's, and adds the target's value) the own value at which it shows its
  `value`.
- Daz's own morphs are never sent back: a shape key counts as one when Daz's name for a morph of the mesh, sculpts from
  Blender aside, is the key's name or what the exporter would call it (letters, digits and `_` only; Genesis 9 has names
  like `facs_bs_MouthUp-Down`). Named outright it is refused (`tests/blender/test_send_details_synth.py`).
- Before writing a morph the exporter checks that the mesh still has Daz's vertices: the vertex count equals
  `Source.vertex_count`, and the topology fingerprint (SHA-1 of the little-endian int32 sequence vertex count, face
  count, then per face its corner count and vertex indices; `dson.topology_fingerprint`) equals the one the
  importer stored. Dynamic Topology sculpting is refused with its own message, and so is a Multires modifier (other
  than the import's "Daz HD") unless its detail is baked into displacement maps ("Bake Sculpted Detail"; see
  "Displacement maps").
- Poses: every bone of the figure (not the extra bones of fitted figures, e.g. the Genesis 9 Mouth's tongue) gets
  all ten channels, computed from the posed bone transforms relative to the figure node (`pose.channels_from_world`,
  the inverse of the model in "Space and units"): the translation is where the joint centre moved, the scale is
  per axis of the bone orientation with `scale/general` 1, and the rotation channels are the Euler angles of
  `O^-1 L O` in the bone's rotation order. Of a rotation's two Euler triples the exporter writes the one the
  importer's corrective drivers read (`rotation.channels_near`: the triple with the smaller sum of absolute angles,
  shifted by whole turns toward the bone's own Euler channels as Blender's `compatible_eul` does since Blender 3.6;
  constraints, the sliders' offsets included, are not in that reference; `tests/blender/test_driver_euler.py`), so a
  middle angle past 90 degrees (Genesis 9's upper arm at Y -110) comes back as posed and Daz's correctives read the
  same values as Blender's, also where IK, Rigify or another armature turn the bone. Within 0.01 degrees of a middle angle
  of 90, where the first and the last channel turn about one axis, the first stays as the bone's own channels have it (the
  first is locked on Genesis 8's and 3's Bend bones); bones without Euler channels get the triple with the middle angle
  within [-90, 90]. The figure node's own channels are written when it moves, or was moved as a whole in Blender (see
  "Animation").
- Own values (plan item 17.2, format 0.12): Daz takes a preset's values as the channels' own values and adds what
  their formulas give (`tests/daz/probe_pose_load.dsa`), so a channel a formula drives holds the own value at which
  Daz shows what Blender shows (`sliders.own_pose`): with the figure's formulas as imported (`driven_channels`,
  `offset_channels` and their controls, sources read from the pose as Daz shows it, sliders at their own values),
  `shown / product of the multiply inputs - sum of the other inputs`; a driven channel whose formula shows the value
  with the user's part it was imported with keeps that part (usually 0: Genesis 9's twist bones, eyelids,
  pectorals). Other channels hold what Blender shows. A figure imported without its formulas (before Ferry 0.3.0)
  keeps what Blender shows, with a warning. `AssetEntry.shown` lists what Daz should show for the channels whose own
  value differs from it.
- The pose is the one of Pose Position: an armature or its Rigify rig at Rest Position is set to it while the exporter
  reads it, and back (root plan item 132).
- A morph that is in the figure already gets the file's deltas and its `min`/`max`, and its `value` at every frame unless
  the user animated the slider, which gets a key at the current time; a value the slider then does not show is a warning
  (root plan item 132).
- The Daz loader (`Load from Blender`) loads the preset as Daz does, sets every own value the preset holds (Daz's
  loading leaves locked channels as they were; they are unlocked for the moment), then gives each channel that does
  not show its `shown` value (else the preset's) the own value at which it does, read with the channel's limits off
  for the moment (at a limit, what Daz shows minus the raw value is not what ERC adds). A channel its limits keep at
  most 0.01 (cm or degrees) from the value is left as a double click leaves it (no own value set, even when locked;
  no correction, no warning):
  Blender's single precision, not a pose (Genesis 9's face rigs move 0 to 0; 7e-4 cm there after a shape applied in
  Blender, plan item 21.2). Without anything to correct the scene is what a double click on the preset gives.
- Sliders (plan item 9.2): the preset also holds each slider's own value (see "Sliders"), shape sliders excepted. A
  bone with a scale channel has its scale divided by the channel's value in Blender (Daz multiplies its own shape
  scale back in). A joint centre the sliders
  moved (the bone's "pivot+" helper) is the centre the
  bone's channels are measured about; the Euler triple is picked as above (what its "offset" helper adds is not in
  the reference, plan item 10.2). Bones of fitted figures stay out as above: a tongue the sliders move follows them in Daz, a
  tongue posed by hand in Blender does not come back.
- Clothing: the mesh as the viewport shows it (modifiers and shape keys evaluated), in the figure's rest space (see
  "Clothing"); a face with more than 4 corners, and a four-sided one that is not convex, becomes the triangles Blender
  draws it with (root plan item 132: a fan from its first corner covers what lies outside a concave face); one face group named
  after the object; the active UV map (none without one); a material per material slot (an empty slot becomes
  `Default`), with Iray Uber values from its Principled BSDF: Base Color (image texture, or the value to the power of
  1/2.2: a `.duf` holds colours as Daz's 8-bit channels show them, which Daz reads with gamma 2.2; before plan item 101
  the linear value was written, too dark in Daz) to `diffuse`,
  Metallic to `Metallic Weight`, Roughness to `Glossy Roughness`, Specular IOR Level to `Glossy Reflectivity` (with
  `Glossy Layered Weight` 1, the inverse of the importer's reading), Alpha to `Cutout Opacity`, a Normal Map node's
  image and strength to `Normal Map`. Daz Studio reads the colours of an opacity picture, not its alpha (root plan item
  133), so where a number comes from an image texture's Alpha output, the alpha goes along as a picture of its own: 16-bit
  grey, `<image>_alpha_<8 digits>.png` beside the ones below; an alpha that is the same all over goes as the value, and a
  picture without alpha, or one Blender ignores it in, as 1. An image without a file that shows it as it is (packed into the .blend, generated,
  painted and not saved) goes along as a new file: a packed one as it was packed when Daz Studio reads its kind, any other
  as a PNG of its pixels now, named `<image>_<the first 8 digits of its SHA-256>.<ext>`, in
  `Runtime/Textures/<author>/<clothing>` of the content directory when the clothing is saved as an asset, else in
  `clothing/textures` of the package (plan item 99). A film, an image sequence, a UDIM set or a missing file is left out
  with a warning. A mesh
  imported from Daz, a figure without a geometry asset, or an armature posed so that it moves the figure's mesh is
  refused.
