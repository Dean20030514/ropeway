# Platform facts measured in Daz Studio and Blender

What Daz Studio 6.26 and Blender 5.2/5.3 do, measured by this repository's probes and acceptance runs (moved out of
`live-testing.md` on 2026-12-07, plan item 13.1). Read the section for the area you change; how to run Daz and
Blender safely is in `live-testing.md`. Notes marked "sibling" come from `..\DAZ汉化`.

## Daz Script (DS 6.26, measured with `tests/daz/probe_api.dsa`)

- The engine is Qt 6 `QJSEngine` with ES7 (`const`, arrow functions, classes, `for...of`); `JSON` is built in.
- **Text files are Latin-1.** `DzFile.write` turns every character above U+00FF into `?`. Write JSON with every
  character above U+007F escaped (`s.replace(/[\u007f-\uffff]/g, c => "\\u" + ("000" + c.charCodeAt(0).toString(16)).slice(-4))`),
  or write `unescape(encodeURIComponent(s))` to get UTF-8 bytes. Both were checked. The DS4 reference also lists
  `DzFile.writeUtf8` (not tried in DS6).
- **Rotations.** `DzQuat` is the conjugate of the Hamilton quaternion (`q.multVec(v)` = Hamilton `q* v q`); the bone
  rotation model is in `spec/FORMAT.md` "Space and units" and `crates/dbb-format/src/rotation.rs`. It matched four posed
  Genesis 9 bones (rotation orders XYZ, XZY, YZX) within 5e-8 and a child bone's world position within 4e-6 cm; the
  three wrong variants (no conjugation, reversed order, `O^-1 R O`) all fail the check.
- `DzMatrix3` (`getWSTransform()`) is 3x4 with fields `m11` to `m34`, acting on column vectors, translation in `m14`,
  `m24`, `m34`.
- `bone.getRotationOrder()` returns an object; `String(...)` gives `"YZX"`.
- Geometry: `figure.getObject().getCurrentShape().getGeometry()` is a `DzFacetMesh`: `getNumVertices()`,
  `getVertex(i)`, `getNumFacets()`, `getFacet(i)` (fields `vertIdx1` to `vertIdx4`, `uvwIdx1` to `uvwIdx4`,
  `materialIndex`, `faceGroupIndex`), `getUVs()` (a `DzUVSet`: `getNumValues()`, `getPnt2Vec(i)`). `uvwIdx*` index
  the UV set, which has more values than the mesh has vertices (seams: Genesis 9 has 25182 vertices, 27087 UVs).
  How triangles look in `getFacet` is not checked yet (Genesis 9 has none).
- Asset URLs: figures, meshes, UV sets, skin bindings, bones and morphs have `assetUri` and `assetId` properties (not
  `getAssetUri()` methods), percent-encoded like DSON: `/data/Daz%203D/Genesis%209/Base/Genesis9.dsf#Genesis9`.
  `App.getAssetMgr().getAssetUriForNode(node)` gives the same.
- Skin: `figure.getSkinBinding()`; `getBoneBinding(i).getWeights()` is a `DzWeightMap` (`getNumWeights()`,
  `getFloatWeight(i)`) with one entry per vertex, mostly zero (Genesis 9: 3.5 million entries, 62282 non-zero): keep
  only non-zero weights. Binding modes: see the skin enums below.
- Morph deltas load lazily: every Genesis 9 morph reported `usesDeferredLoading()`; before `loadDeltas()` the 1207
  morphs held 5330 deltas, after it 3.04 million.
- Materials: `shape.getMaterial(i)` is a `DzUberIrayMaterial` with 121 properties; image maps through
  `property.getMapValue().getFilename()`.
- Timings for Genesis 9: loading the figure 9 to 13 s, all vertices 50 ms, all facets 160 ms, all weights 1.8 s,
  loading the deltas of all 1207 installed morphs 5.7 s.
- Modules: `require(<absolute or relative path>)` loads a CommonJS file (`module.exports`); `include()` is broken in
  6.26 ("Legacy Include"). `DzScript.execute(args)` runs another script, which reads `getArguments()`.
- Plain objects (DS 6.26.2026.30901, 2026-12-05, DazBlenderMCP commit 7af401c): `Object.prototype`
  carries getter-only accessors named after the Qt signals of the registered widget classes. Most have the signature
  in the name (`clicked(int)`), `selected` is bare, and the set changes with the classes and plugins loaded
  (`Object.getOwnPropertyNames(Object.prototype)` lists them). Outside strict mode `obj.selected = true` on a plain
  object is ignored without an error and the key is missing from the JSON; an object literal (`{selected: true}`),
  `Object.defineProperty` and objects from `Object.create(null)` are not affected. The AI tools lost the "selected"
  flag of its scene summaries this way. Here the exporter's maps keyed by Daz names (material property labels,
  `skin.weights` bone names, morph and control ids, node keys) would drop a key named like that; none seen so far.
- Since DAZ Script 6.25 every object has `className()` and `inherits()`, plain objects and arrays too (a plain
  object's `className()` is `"Object"`): tell Daz objects from plain ones by `className() !== "Object"`, not by
  `typeof x.className` (sibling, same date).
- `setBusyCursor()` is a slot of the running script's `DzScriptContext`, like progress and undo: a busy cursor a
  script set is gone once the script returns (sibling, same date). The plugin's `uiBusy()` sees it only while that
  script runs.
- Cached geometry: at base resolution (the shape's LOD, "Resolution Level", at 0) `getCachedGeom()` has the base
  vertex count and order after `object.forceCacheUpdate(node, false)`. At "High Resolution" it is subdivided only once
  the event loop has run after the level changed: `forceCacheUpdate(node, false)` then `processEvents()` (alone, with
  `isRender` true, or `finalize()`, it keeps the base resolution; plan item 8.3, see "Daz: HD shapes").
- Properties: `getValue()` includes what ERC controllers add, `getRawValue()` is the property's own value and
  `setValue()` sets that. Genesis 9 loads with `l_eye`/`r_eye` Y rotation at -3/+3 from ERC: `setValue(0)` does not
  remove it, and eyelid correctives driven by it stay on (about 0.17 mm on 624 vertices). Pose-driven test: follow
  `getController(i).getProperty()`, `getLinkProperty()` and `getFollowProperty()` to a node transform channel.
- Colours: `getFloatColorValue()` is linear 0–1, `getColorValue()` 0–255. Daz converts between the two with gamma
  2.2, not the sRGB curve (the AI tools, DS 6.26, 2026-12-08, on the Environment Options node's float
  colours: linear (0.5, 0.2, 0.1) reads 186, 123, 90; 186 reads 0.4995, 128 0.2195, 26 0.0066; the curves differ by up
  to 0.0085, at 191). `setFloatColorValue` clamps components above 1. To set one from a script, change the value
  `getFloatColorValue()` returns (`f.setValue(r, g, b)`) and set it back. `getMaterialName()` gives the type, e.g.
  `Iray Uber`, `PBRSkin`.
- Skin enums: `getBindingMode()` General 0, Local 1, Blended 2; `getGeneralMapMode()` Linear 0, DualQuat 1. Genesis 9
  is General with DualQuat.
- Genesis 9 loads as a family: the figure plus fitted `Genesis9Eyelashes`, `Genesis9Tear`, `Genesis9Eyes`,
  `Genesis9Mouth`, `G9EyebrowCards`. Fitted clothing (G9 Base Shirt) follows through its own rotation channels, with
  bone centres equal to the figure's; eyes and mouth follow the target bone's world transform with their own channels
  at 0. `Genesis9Mouth` has extra bones `tongue01`-`05`, and brow bones whose centres differ from the figure's (no
  weights). Fitted items carry projected morphs that follow the figure's morph of the same name.
- Auto-follow: Daz adds a projected morph to fitted figures (eyelashes, eyes, brows, clothing) when the figure's morph
  becomes non-zero, but only from the event loop: nothing appears until `processEvents()` (`Scene.update()`,
  `node.update()`, `forceCacheUpdate()` do not do it). Right after loading Genesis 9 the eye-look morphs driven by the
  eye convergence (`facs_bs_EyeLookOut*` at 0.1) are missing on the followers until then, about 0.12 mm on the
  eyelashes. Values of existing follower morphs follow bone and morph changes at once (`tests/daz/probe_autofollow.dsa`).
- Viewport capture: `MainWindow.getViewportMgr().getActiveViewport().get3DViewport()` has `setCamera()` and
  `captureImage(w, h)`, which ignores the size and returns the viewport at device pixels (770x852 logical, 1155x1278
  captured at 150 %). A new `DzBasicCamera` starts with the active view's orientation: set its channels.
  With the NVIDIA Iray preview the image is Qt's format 18 (RGBA8888, premultiplied): the background is transparent with
  its colour kept, so a JPEG of it shows black and white noise. `convertedTo()` divides by the alpha as well; a copy with
  `reinterpretAsFormat(16)` (RGBX8888, the same byte order) is what the viewport shows, `Image.Format_RGB32` swaps red
  and blue. For some seconds after `setUserDrawStyle("NVIDIA Iray")` the preview shows gray surfaces
  (root plan item 91, runs `20261224-184709-Daz2Probe` and before).
- Export timings (Genesis 9 with the shirt, 7 objects): about 4 s per package, of which 3.6 to 4 s is writing JSON
  (about 30 MB of text); measuring 5 morphs 0.1 s.
- Two Daz sessions, same scene and the same `dbb_export.js` (plan item 34, runs `20261218-035947-SlidersOld` and
  `20261218-040026-SlidersNew`): the fitted figures' morphs and the figure's controls come in another order, so the
  `.bin` files differ (same sizes) and the morphs' `deltas.offset` too; with order and offsets left out the objects'
  JSON is the same. Cached vertices of fitted figures differ by up to 4e-5 cm (brows, clothing; probably the order
  morphs are added in), Genesis 9's and the bones' not. Within one session two exports are the same bytes
  (`tests/daz/same_scripts.dsa`). Compare runs from two sessions without the order and within 1e-4 cm.
- `new DzWidget(w).findChildOfWidget(name)` reaches inner widgets; walking `getChildrenOfWidget` recursively hangs Daz
  (sibling).
- Exit: `Process.CloseMainWindow()` closes a fresh Daz in about 15 s. Save a modified scene first, or Daz asks.
  Daz's `log.txt` is flushed late (sibling).

## Daz: loading what Blender wrote (DS 6.26, `tests/daz/probe_load.dsa`, `tests/daz/load_g9.dsa`)

- `App.getContentMgr().openFile(path, true)` merges a `.dsf` or `.duf` into the scene from any folder, also one that
  is not a content directory. `contentDirectoryIsMapped(path)` and `isDirectoryMapped(path)` tell whether it is one.
  A file outside the content directories gets an asset URI like `/C%3A/Users/.../x.dsf#name`.
- A morph `.dsf` merged on its own logs "Parent for modifier not found (parent: )": its scene instance has no parent.
  A small loader `.duf` (asset type `scene_subset` or `preset_properties`, both work) with `scene.modifiers`
  `[{"id": "<name>-1", "url": "<asset id or file URL>#<name>", "parent": "name://@selection:"}]` attaches it to the
  selected figure; at value 1 it moved Genesis 9 by the deltas within 1.5e-5 cm. Material presets in the user's
  library use the same `name://@selection:` parent.
- A `scene.modifiers` id equal to the library id is a "Duplicate id found" error: Daz's own morph files use
  `<name>-1` (rechecked in shipped Genesis 9 morphs).
- Merging a morph file again after rewriting it keeps the deltas Daz cached. `DzMorphDeltas` (`modifier.getDeltas()`)
  replaces them in place: `removeAllDeltas()`, then `addDelta(index, new DzVec3(x, y, z))` per delta
  (`getNumDeltas()`, `getDeltaIndex(i)`, `getDeltaVec(i)` read them). A scene saved after that holds the new deltas
  and loads them back (within 6e-7 cm, plan item 39).
- What a morph's `assetUri` is (plan item 39, `tests/daz/resend_morph.dsa`, run 20261218-044135-ResendMorph): loaded
  from a file outside the content directories, the file (`/C%3A/.../x.dsf#name`); from a mapped content directory,
  its asset id (`/data/.../x.dsf#name`, also when Daz loaded it with the figure); once its deltas were replaced in
  the scene, `#name`; loaded from a saved scene after that, the scene file (`/C%3A/.../scene.duf#name`). Its control's
  group (`getValueControl().getPath()`) is the file's `group` in all four (what a scene saved with the morph unchanged
  gives was not measured). The loader before plan item 39 accepted only the first two as its own, so it refused
  the same shape key sent again: the third send with the same content directory, the second with a new content
  directory for each send or with the content directory mapped, and any send after the scene was saved and loaded.
  Since then (`ferryMorph` in `dbb_import.js`) a `.dsf` URI must be the package's file or end in its asset id, any
  other URI needs the group `/Morphs/DazBlenderBridge`. A user's own morph of the same name (another folder and
  group: as loaded, edited in the scene, and that saved and loaded again) is still refused and keeps its deltas; a
  negative control that takes every morph as Ferry's fails exactly those checks (run 20261218-044600-ResendMorphMut).
- Two content directories with a morph file at the same place (root plan item 133, runs 20261229-205321 and
  20261229-205416-ResendMorph): Daz loads the file of the directory that comes first in the Content Directory Manager, with
  a loader `.duf` that names the asset id and with the figure in a new scene, and says nothing.
  `getAbsolutePaths(DzContentMgr.NativeDirs, "/data/...")` gives the files that exist, that one first. So `loadMorph` puts
  the package's own deltas and range in when another file comes first, and names that file.
- What is saved with a scene (root plan item 96, run 20261225 `BxNote`): a persistent `DzSimpleElementData` on a figure
  node (`addDataItem`) comes back from the saved scene, one on a modifier does not. So the loader notes the morphs it
  puts into another group than `/Morphs/DazBlenderBridge` on the node (`RopewaySculpts`). Reading `assetUri` of the 255
  morphs of a Genesis 9 takes 4 ms, their `getPath()` 2 ms.
- Such a note goes along when the figure is copied (root plan item 125, run 20261229 `BxProbe125`): with
  `DzDuplicateNodeAction`, `DzDuplicateNodeHierarchyAction` and when the same scene file is merged again, each copy
  with an object of its own. Nothing on the node says which one is the copy: `getName()` and `assetUri` are the same,
  `elementID` differs but is given anew each time the scene is opened. A copy's label gets a number ("Genesis 9 (2)",
  "Anna (2)"), and opening the scene can change those numbers ("(3)" came back as "(2)", the only "(2)" as none). So
  a note holds an id and the label, and counts among those with one id only on the figure with that label
  (`dbb_sent.js`): after such a renumbering nobody's counts, and the dialog's choice is used as before.
- What is hidden (root plan item 97, runs 20261225 `BxHidden`, `BxProbeGE`): `isVisible()`, `isVisibleInViewport()` and
  `isVisibleInRender()` of a node include its hidden groups. A hidden figure hides neither its bones nor its followers,
  a hidden bone hides no other bone. `DzFacetShape.setFacetsForNodeVisibility(node, mesh, isRender)` marks a hidden
  bone's face group: "Visible" off with both values, "Visible in Render" off with true only, "Visible in Viewport" off
  never. On the shape's own mesh the marks would stay: give it `mesh.makeCopy()`. Hidden faces of the Geometry Editor
  are left out of the viewport and of Iray; hidden by a script they are only inside `mesh.beginEdit()` and
  `finishEdit()`, else the mesh has the marks and is drawn whole. A light hidden in any way gives no light in Iray.
- Instances (root plan item 98, runs 20261225 `BxGroups`, `BxProbeInst*`): `DzInstanceNode` and `DzInstanceGroupNode`
  draw a node of their target at `M_i * inverse(M_t) * M_n * T(c_t - c_i - c_n)`, with M = `getWSTransform()`, c =
  `getOrigin()` (an item's: `getOriginValues()`), i the instance, t the target, n the node; fitted to 12 Iray pictures
  of boxes with centres on and off the origin, turned, skewed, below one another and in a group. A new instance made by
  a script has the centre 0, whatever its target's. `getWSBoundingBox()` of an instance is exact for one box, a loose
  box around the parts otherwise, and wrong by the centres for a target with children.
- What an instance draws: every node below the target that its own effective visibility shows (a hidden prop's shown
  child too); with "Single Node" the target alone, nothing for a group. Instances below the target are not drawn
  again, a light below it gives no light there, an instance of an instance draws the first target. An instance of a
  figure has its pose, what it wears and what it holds. An instance group of 5,000 is made in 32 ms and read in 20 ms.
  `new DzNode()` has the class name `DzNode` (a null), a group `DzGroupNode`.
- Blender: setting `Object.parent` from Python resets `matrix_parent_inverse` to the identity. Location, rotation and
  scale cannot hold a skewed matrix (a turned child of a prop with unequal scales): Blender drops the skew silently,
  `matrix_parent_inverse` holds it.
- A pose preset sets raw values: what ERC adds comes on top (Genesis 9's eyes: the preset's 1 degree showed as
  1 - 3), and locked channels ignore `setValue()`; `lock(false)`, `setValue()`, `lock(true)` works. Setting
  raw += target - `getValue()` reaches the target in one pass for the eyes. Genesis 9: 138 bones, 294 locked
  translation channels, 52 locked rotation channels, all 414 rotation channels clamped (limits on), hip translation
  not locked. `dbb_import.js` applies the preset, then corrects every channel this way.
- Opening a character's `.duf` from a script while another figure is selected opens `DzDsonCharacterLoadOptionsDlg` ("Apply
  to selected"), which stops an unattended run: `Scene.selectAllNodes(false)` first (root plan item 153).
- Setting every bone channel and dial back to 0 does not bring a posed Genesis 8 or 3 back: `lForearmBend`'s Z then shows
  -0.24 degrees, the skin 0.14 to 0.2 cm (cause not looked for). Load the figure again between two poses (item 153).
- A figure node's size is `Scale` (general) times its X, Y and Z Scale; a preset that writes 1.1 into the three axes and 1
  into the general one looks the same, but `Scale` reads 100 % (item 153; the exporter writes the general one).
- `DzScript.execute(args)` returns `true`; `DzScript.result()` gives `null` afterwards, so a calling script does not
  get the called script's return value.
- Bone transforms: `getWSTransform()` maps (rest point - `getOrigin()`) to the posed point, so rest-to-posed is
  `M * T(-origin)`; at rest it is the identity for every Genesis 9 bone except the eyes (3 degrees by ERC).
- Comparing Daz rotation matrices (float32): take the angle as `atan2(|antisymmetric part|, (trace - 1) / 2)`;
  `acos((trace - 1) / 2)` alone showed 0.08 degrees for matrices that agree within 1e-5 degrees.
- Morphs that adjust the rigging (`body_bs_ProportionToesLength`, nose asymmetry morphs) move bone centres. A pose
  comparison against Blender needs the figure with the same morph values as the one sent to Blender: without them
  toe and nostril heads differed by 0.2 cm.
- Timings: loading the morph (loader file, deltas) 0.2 to 0.4 s, the menu script with morph and 138-bone pose 0.25
  to 0.5 s.

## Daz: ERC formulas (DS 6.26, `tests/daz/probe_erc.dsa`, `accept daz-check erc`)

- `DzERCLink` fields: `type`, `scalar`, `addend`, `keyInterpolation`, `active`; keys through `getNumKeyValues()`,
  `getKey(i)`, `getKeyValue(i)`, `getKeyParamT/C/B(i)` (all 0 on Genesis 9), `getKeyOpValue(x)` evaluates the spline.
  Types seen: 0 DeltaAdd and 5 Add (both add), 3 Multiply, 6 Keyed (spline). Interpolation 0 linear, 1 constant,
  2 TCB.
- Measured rule (24 random poses, every Genesis 9 property the graph reaches, worst relative error 2.75e-7): value =
  clamp((raw + sum of add inputs `scalar * x + addend` or spline(x)) * product of multiply inputs, min, max). TCB
  splines are Hermite pieces with slope 0 at both end keys and Catmull-Rom slopes inside; outside the keys they hold
  the end values. `spec/FORMAT.md` "Controls" has the rule; `crates/dbb-format/src/formula.rs` implements it.
- Aliases (`isAlias()`, `getAliasTarget()`): a bone's alias of a morph reads the target. Anomaly: Daz reads some
  Genesis 9 Flex morphs (`body_bs_Flex*`, aliased on bones) at twice the formula (clamped), which ones depending on
  what the script did before (one run: hamstring, triceps, calf, upper back; another: biceps). Within one script run it
  is repeatable. The exporter writes the formula; on base Genesis 9 the Flex correctives are 0 anyway
  (`FlexionAutoStrength` is 0), so nothing exported changes.
- Genesis 9 counts: 280 pose-driven morphs with deltas, 111 of them not constant (103 `body_cbs_*`, 8 `facs` eye
  look); 327 bone channels with formulas, 30 of them pose-driven (twist bones, metatarsals, eyelids, pectorals);
  316 channels follow non-pose controls (expressions, shapes) and are exported as their current values.
- Blender drivers (5.2.3, 5.3.0): an expression longer than 255 characters is cut without an error, so the importer
  checks `driver.expression` after setting it. A simple expression (`is_simple_expression`, no Python) accepts
  conditionals, `clamp()` and parenthesized negative numbers, not `**`; `formula.driver_expression` writes splines in
  Horner form (longest Genesis 9 expression 243 characters).
- The check in Daz turns limits and locks off (`setIsClamped(false)`, `lock(false)`): Blender has neither, and
  Genesis 9 limits every rotation. A Blender pose beyond Daz's limits therefore drives the correctives further than
  Daz would let the bone go. It also sets raw += target - `getValue()` when they differ (the eyes' -3/+3 degrees;
  `rawAdjustedChannels` lists 376 channels because float32 rounding of random values already exceeds its 1e-6
  threshold).
- Driver variables (TRANSFORMS, rotation mode Auto) on a bone in an Euler mode read, of the two triples of the
  rotation, the one with the smaller sum of absolute angles, shifted by whole turns toward the bone's own Euler
  channels (`compatible_eul` with half-turn thresholds since Blender 3.6), so the middle angle may pass 90 degrees.
  With Rigify moving the Daz bones by constraints the bones' own channels stay 0 and the drivers still read a triple
  past 90 for some poses (r_thigh, spine2): the exporter takes the same triple (`rotation.channels_near`), otherwise
  Daz read other channels (twist off by 42 degrees, correctives off by up to 1.6).
  **Corrected in plan item 10.2** (`tests/blender/test_driver_euler.py`, Blender 5.2.5 and 5.3.0, 600 bones a
  constraint turns away from their own channels): the earlier model (each triple shifted toward the own channels,
  the closer one; thresholds from before 3.6) agreed in 298 of 600, the new one in 600. With own channels 0, as above,
  the two agree, so plan item 6's runs could not tell them apart; an IK-turned cube bone with own channels
  [60, 10, 5] read X -67.5 where the old model wrote 112.5 (corrective 0 instead of 1, 0.5 cm). The reference is the
  bone's own channels only: with the sliders' offset (Copy Rotation, Add) in it 527 of 600 agreed.
- Plan item 6 acceptance (run 20261205-044815-Jcm): 31 native and 24 Rigify poses from each of Blender 5.2.3 and
  5.3.0, 115 correctives and 30 driven channels each, worst 9.3e-5 (correctives) and 7.2e-5 relative (driven
  channels, 0.0013 degrees at 18.67); Daz load 11.8 s, setting and reading 55 poses 5-7 s.

## Daz: user controls and bone pivots (DS 6.26, plan item 9, `tests/daz/probe_pivot.dsa`)

- Run: `daz-run transfer --script tests\daz\probe_pivot.dsa --instance Pivot --timeout 900` (about 80 s of script time),
  then read `pivot.json` in the run folder. It lists every bone pivot property with controllers and, for each visible
  control under `/Pose Controls` and `/Actor`, what setting it to its extremes moves.
- `DzBone.getOriginX/Y/ZControl()` and `getEndX/Y/ZControl()` are scriptable properties; their value is the centre or
  end coordinate (cm, figure space) and `getOrigin()` follows it. On Genesis 9, 834 of them on 143 bones have ERC
  links (all DeltaAdd, sources are morph values; 20 on Genesis9Mouth); no formula drives `getOrientX/Y/ZControl()`.
- Run 20261206-011531-Pivot: face controls move centres in 233 of 389 settings (median of the per-setting maximum
  0.29 cm; tongue 2.2 cm, lips 1.4 cm, cheeks 1.1 cm), and in 122 cases the same control also rotates that bone; body
  pose controls only through the breast controls (0.42 cm); shapes up to 23 cm (Proportion Legs Length). Followers'
  bones (eyelashes, tear, brows, mouth) move with Genesis 9's. Restoring every value brought all bones back.
- Census from the plan item 6 graph (run 20261205-035645-Erc): the 316 bone channels that follow non-pose controls
  have at most 6 direct inputs, depth at most 4, at most 33 visible controls upstream; all their links are DeltaAdd
  except two Keyed ones.

## Sliders in Daz and Blender (DS 6.26, Blender 5.2.5 and 5.3.0, plan item 9.1)

- Blender 5.2 and 5.3 give a new driver's F-curve two Bezier keys on the identity line, which turn values within about
  1e-4 of 0 into 0 (3e-5 came out 0.0; a moved joint centre is often that small). The importer clears them
  (`importer.new_driver`); `test_sliders_synth.py` checks for keyless curves and an exact 3e-5.
- Follow links (`getFollowProperty()`): a property with ERC links of its own that also follows another gets the
  followed property's change from its default added (`getFollowValue()`; Genesis 9 Mouth's `facs_bs_TongueOut`,
  tongue centres off by up to 1.88 cm without it).
- Projected morphs, and the ERC links from them to fitted figures' bone centres, appear only after the target morph has
  been non-zero (event loop): the exporter primes first and reads fitted figures' formulas after that (tongue centres
  off by 0.004 cm otherwise). Daz projects a morph only once its value is non-zero, so a combined corrective
  (`facs_cbs_EBR_NSR` = blink x factor nose sneer) needs its factor set too (`primeValue`; probe 2026-12-06: own value
  1 alone made nothing, both inputs or own value plus factor made the eyelashes' and tear's copies). Ones with no
  deltas there are not made at all (`facs_cbs_MP_*`, `JO_*` on the eyelashes): eyelashes and tear now carry 16 of
  Genesis 9's 25, before 8 (vertex errors 0.1-0.26 cm in 3 combinations).
- The Daz check keeps the limits of channels only formulas drive: Blender clamps the exported control the same way
  (`l_eyelidlower` XRotate stops at -10 when presets add up past it; 0.31 degrees off when unlimited).
- `inherits_scale` is false on 137 of Genesis 9's 138 bones (all but `hip`). Daz then moves a bone with its parent's
  scale without scaling it: centre where `W_parent * T(center + translation)` puts it, linear part the rotation of
  `W_parent`'s (polar decomposition) times the bone's own (`tests/daz/probe_scale.dsa`, run 20261206-034238-Scale:
  2.7e-5 cm; full inheritance 17.7 cm off). `pose.rs` follows this; Blender bones stay `FULL`, and the
  channels written for Daz carry the scale Blender's inheritance gives each bone.
- Rigify's IK stretch (default on) scales Daz bones when an IK target is out of reach. With the rule above the bones
  then match Daz within 0.0002 cm, but the vertices that blend bones of different scale do not (run
  20261206-033610-Sliders: 20 of 25 Rigify combinations, up to 0.51 cm, 2038 of 25182 body vertices; every scaled
  combination fails, every unscaled one passes, in 5.2.5 and 5.3.0). Single-bone vertices and those blending bones of
  equal scale are exact, so it is how dual-quaternion skinning blends scale. Blender's rule (scale matrices about each
  bone's head blended linearly, then the blended rigid dual quaternion) reproduces Blender exactly; it, linear blend
  skinning, scale about the origin, scale after the rigid part, per-bone full transforms as dual quaternions and three
  other variants all miss Daz (best median 0.0015 cm). Not solved: the limbs start with IK stretch off instead (user
  decision 2026-12-06, plan item 9; `rigify_rig.stretch_off`).
- IK_Stretch = 0 alone still stretches a limb by up to 3.5%: Rigify gives the MCH IK chain bones `ik_stretch = 0.1`.
  `stretch_off` drives each IK chain bone's `ik_stretch` by the limb's switch (`0.1 * IK_Stretch`) and sets the
  switch and its default to 0. The Blender check fails if a switch or an IK bone is not 0; its stretch negative control
  (IK_Stretch 1, IK targets at 1.3 times the limb's reach: bones scaled by 1.30) is off by 0.024 cm in Daz.
- Run 20261206-033347-Sliders (export) / 20261206-033610-Sliders (check): 398 sliders, 123 helper bones; import 2.7 s
  with sliders, 1.0 s without; package 80.8 MB (46.5 MB without), .blend 16.6 MB (7.0 MB); slider animation 244 fps
  (5.2.5) and 196 fps (5.3.0), bone animation without sliders 1088 and 930 fps. Native combinations worst 0.00033 cm,
  regression (sliders at the export values) 0.00015 cm.
- Run 20261206-042628-Sliders (check, same export, stretch off): 25 native and 25 Rigify combinations pass in 5.2.5
  and 5.3.0 (worst 0.00033 and 0.00041 cm); 3 negative controls fail as expected. The largest scale left on a Rigify
  combination's Daz bone is 7.3e-5 away from 1 (fingers).
- No driver on an armature object except on `pose.bones[...]` and custom properties (Blender 5.2.5 and 5.3.1, plan
  item 21.1, 2026-12-11). Any other driven path of an object (here `delta_scale`) makes the depsgraph add a
  DRIVER_UNSHARE operation that writes every driven value of the object back as it stands, the pose bones' included,
  but only the drivers of "maybe shared" paths wait for it (`data_path_maybe_shared` in
  `deg_builder_relations_drivers.cc`): a pose bone driver that ran first loses its value, at random. A figure scale
  driven on `delta_scale` put 13 of 100 random shape combinations 0.05-1.97 cm off (7 of 100 with the scale not even
  changing), a second `view_layer.update()` corrected each; with the scale on a helper bone 0 of 200. The figure scale
  is a helper bone at the origin that the root bones follow (Armature constraint); `test_shape_sliders_synth.py`
  checks the armature's driver paths.
- Shape keys that follow a figure's (`_drive_from`) get the full slider range: a shape slider's morph is driven to its
  value less its `base`, below 0 when the slider is below the value sent (follower clamped at 0: sleeve 4.7 cm off).
- Single precision: the synthetic shape figure (40 cm, turned and scaled) is up to 1.1e-4 cm off `pose.rs`; scaling
  only the armature object (mesh mathematically the same) moves its deformed vertices by up to 9e-5 cm.
- On Genesis 9 the shape sliders' helper constraints cost about 0.014 cm (Blender 5.2.5 and 5.3.1 alike; export run
  20261211-050145-Shape211, Daz check 20261211-052108-Shape211c): at the shape sent, against the exporter before 21.1
  (shape baked, no helpers), Genesis 9 0.0069 cm, Genesis 9 Mouth 0.0138 cm (tongue05), G9 Base Shirt 0.0030 cm; over
  25 shape x pose combinations against Daz, vertices 0.011-0.0175 cm and bone heads 0.007-0.013 cm, about the same in
  every combination (the rest pose of the shape sent included). It is float32 error of local-space constraints along
  the deep chains (lips, fingers, tongue): a deep bone's pose matrix bottom row drifts (w 0.999996 at l_index3 against
  0.9999992 without the constraints). Muting the 286 centre constraints (143 bones) leaves 0.0008 cm (mouth 0.0014);
  also moving the 121 helper scales onto the bones' own scale channels (no Copy Scale) leaves 6e-5 cm. Setting the
  centre helpers' location exactly to 0 changes nothing. The constraints cannot simply be switched off at the shape
  sent: 12 helper scales are not 1 there (feet 0.849 with the Proportion foot size sent). Accepted at 0.02 cm (history.md
  "已答复" 32).
- A fitted figure can have bones of its own with scale channels of its own under the figure's scaled bones (Genesis 9
  Mouth: tongue01-05 under the jaw, their scale from the head size controls through the mouth's own copies of them).
  Built per record, the mouth's helpers replaced the figure's and lost the division by the figure bones' scales: the
  tongue 1.11 cm off at the shape sent. Helpers are built per figure chain (`importer.owned_scale_helpers`: a fitted
  figure's own bones with every scale channel of the chain); `test_shape_sliders_synth.py`'s mouth guards it (0.51 cm
  off without the division).
- Costs measured on Genesis 9 (Kat 0.6, Base Feminine 0.3, Proportion head size 0.4 and foot size -0.3 sent) with
  every shape group ticked (17 groups, 117 shape sliders): package 61.6 MB against 39.9 MB with the shape baked
  (objects 34.1 against 12.3 MB); import 3.9 s against 1.0 s; bones animated 278-284 fps against 706-808, with a shape
  slider animated too 276-296 fps; Daz export 7.1 s against 3.6 s. The dialog's line for People/Masculine: 5 controls,
  529 shape keys, 135.4 MB, 394 helper bones.

## Slider values back to Daz (DS 6.26, Blender 5.2.5 and 5.3.0, plan item 9.2)

- Genesis 9 Mouth's own `facs_ctrl_TongueTwist` has no formula and no follow link, yet Daz turns the tongue by Genesis
  9's slider of that name (tongue02-05 Z = 7/14/28/54 times it) and ignores the Mouth's own value
  (`tests/daz/probe_tongue.dsa`, run 20261206-054852-Probe). The exporter treats a fitted figure's property like that
  (same name as a figure slider, no controllers, no follow link) as the slider (`dbb_export.js` `standIn`); before,
  the tongue twist was missing in Blender and 9.1's Daz check hid it (it sets non-offset channels to the shown value).
- Daz's own `openFile` of a pose preset writes each channel's value into its raw (own) value; on a channel formulas
  also drive (lower eyelids, pectorals, metatarsals) Daz then shows about twice the value or stops at a limit. At a
  limit shown minus raw is not what the formulas add: stepping the raw value with the limits on converges to raw =
  preset (`tests/daz/probe_pose_load.dsa`, run 20261206-060143-Probe; no value is read stale). The loader keeps the
  raw value from before the preset when that shows the preset's value, else sets it with the channel's limits off
  for that one write (`dbb_import.js` `setShown`).
- `dbb_import.js` `channelOf(fig, url)` returns the property: `load_g9.dsa` and `link_g9.dsa` call it.
- Constant formulas (plan item 17.2, run 20261208-221653-Sliders, 9.1 export): with every pose control group kept as
  sliders (`pkg-sliders`) Genesis 9 has no channel whose formula is a non-zero constant: its eyes' -3/+3 degrees
  about Y come from the slider `facs_ctrl_EyeRestingFocalPoint` (value 1, times -3 and +3). With none kept
  (`pkg-plain`) all 37 of Genesis 9's offset channels are constants (the eyes and every channel the dialled
  controls move: spine1-4 X 12, the right thumb, the jaw, the lips) and Genesis 9 Mouth's 3 (tongue01-03 X).
- Run 20261206-055115-Sliders (9.1 export, Blender side) / 20261206-060317-Sliders (round trip): per file 24 native
  combinations, one native combination with the largest joint-centre move (Manic EF 06, brow centres 1.30 cm) and 24
  Rigify ones, loaded one after another without a reset; worst 0.00029 cm (native) and 0.0005 cm (Rigify), 398 slider
  own values within 3e-8, morphs and driven channels within 4.1e-5, no warnings. Negative controls: channels measured
  about the rest centres 0.47 cm; a preset without the slider values 1.16 cm. Export per combination 0.02-0.12 s,
  loading 160-210 ms (the first 1.6 s). 9.1 re-checked with the tongue fix: run 20261206-055322-Sliders, worst
  0.00039 cm.

## Joint limits in Daz and Blender (DS 6.26, Blender 5.2.5 and 5.3.1, plan item 17.3)

- Daz: "Limits On" is the scene instance's (`isClamped()` on the bone's `getXRotControl()` etc.), `getMin()`/`getMax()`
  the range. Genesis 9 limits all 414 rotation channels of its 138 bones (export run 20261208-225902-Sliders):
  head Y -22..22, `l_upperarm` X -95..80, Y -110..40, Z -40..90, `l_index2` Z -105..12 (X, Y 0..0), `l_thigh`
  X -115..35, Y -75..75, Z -24..90, `l_eyelidlower` X -10..20; its fitted figures carry limits on their own bones
  too (Mouth 43 bones, Eyes 13); in Blender 143 bones get a constraint (Mouth adds its own).
- Blender's Limit Rotation (`LIMIT_ROTATION`) decomposes the owner's matrix into Euler angles in `euler_order`, clamps
  them and puts the matrix back together. `use_legacy_behavior` clamps each angle as a number, as Daz clamps a
  channel; the default since 4.2 clamps to the limit nearest around the circle: on the cube of
  `test_limits_synth.py` a turn of 170 degrees with limits -95..50 goes to 50 (legacy, Daz) or -95 (default), 18.9 cm
  apart. A constraint that clamps nothing leaves the matrix bit for bit (0.0 cm on the cube).
- Order on a Daz bone: slider rotation and location, the limits, then the joint-centre pair. With the limits after the
  centre pair a clamped turn keeps the translation of the unclamped turn about the moved centre (0.41 cm on the cube).
- Drivers read bones as TRANSFORMS in local space after the constraints, so a corrective reads the clamped angle (the
  cube's Bend Fix 0.658 at the 50 degree limit, 0.888 unclamped at 70), and "Blender to Daz" (which measures the bones
  after their constraints) writes the clamped value.
- A channel only formulas drive (Genesis 9's eyelids) is clamped by its driver to its control's limits (the control is
  the channel); the Limit Rotation on it changes nothing. `facs_bs_EyeLookDownRight` at 1 drives `r_eyelidlower` X to
  its -10 limit.
- `setIsClamped()` alone does not make Daz evaluate the bones again: a pose evaluated with the limits on stayed clamped
  after `setIsClamped(false)` and setting the same own values (no value changed), 20.15 cm off (run
  20261208-230113-Sliders). Changing each value and back after toggling makes Daz evaluate them
  (`sliders_g9.dsa` `setLimits`). Values set with the limits off and then clamped on are evaluated clamped.
- 9.1 check (runs 20261208-225902-Sliders, 20261208-230358-Sliders; 5.2.5, 5.3.1): the head 20 degrees past Y 22, the
  left upper arm past Z 90, `l_index2` past Z 12 and `r_eyelidlower` driven to -10, limits on in both 0.00019 cm,
  off in both 0.00017 cm; Blender without its limits against Daz with them 20.15 cm.

## Daz: geografts and fitted figures (DS 6.26, plan item 8.1, `tests/daz/probe_graft*.dsa`)

- Graft API on the graft figure: `isGraftFollowing()`, `getNumWeldPoints()`, `getFollowerWeldIndex(i)` (own vertex),
  `getFollowTargetWeldIndex(i)` (target vertex), `getFollowTargetHiddenFaces()` (the target faces the weld drops:
  the same as the faces `getOriginalToWeldMeshList()` of the target's current shape maps to -1), and on the target's
  shape `getWeldMeshToOriginalList()` (kept faces in weld order). `getCachedGeom()` of the target stays its own mesh
  (vertex count unchanged); Daz's welded mesh is built from both as spec/FORMAT.md "Geografts" says.
- Genesis 9 Toon Eye Socket: 400 vertices, 116 paired, 398 hidden body faces (25124 welded faces); Toon Base Shorts
  graft: 318 vertices, 106 paired, no hidden faces. Both targets and the socket carry a push modifier
  (`ToonShellOffset`) at 0 with zero weights; the shorts' Toon Outline prop has 0 vertices and a push `Offset` of 0.1
  (the exporter warns about non-zero push modifiers). G9 Base Shorts has a mesh smoothing modifier, on (an earlier
  note here said `Enable Smoothing` 0; see "Daz: mesh smoothing").
- A fitted figure can carry pose-driven correctives of its own: G9 Base Shorts has `body_cbs_thigh_z24n_l` (1 in the
  test's pose3), `body_cbs_thigh_z24p_r`, `body_cbs_thigh_z90n_lr` and `body_cbs_thigh_x90n_lr`, which Genesis 9 does
  not have. Without them posed shorts differed from Blender by up to 0.45 cm while the skinning itself was exact (a
  vertex weighted only to `pelvis` is the pelvis transform of base plus morphs, 0 difference; `probe_graft4.dsa`).
  The graft on the shorts gets projected copies of them once they are non-zero. Skin binding enums are readable from
  the instance (`General` 0, `Blended` 2, `DualQuat` 1); both shorts objects are General with dual quaternions.
- Priming projected morphs by setting a corrective's raw value to 1 does not create the ones a multiplicative factor
  keeps at 0 in the rest pose (`body_cbs_thigh_x115n_z90p_l` and `_z90n_r`): the rest package's shorts have 21
  morphs, the pose3 package's 23. Since plan item 9.1 the exporter sets the factors too (see "Sliders"), but these
  factors (`r_thigh:CTRLMD_N_ZRotate_n90`, `l_thigh:CTRLMD_N_ZRotate_90`) are locked, and `setValue()` leaves a locked
  property at 0: the G9 Base Shirt sent alone at rest still lacked both until plan item 12.4, which unlocks them for
  the moment (`setRaw`; `tests/daz/probe_prime_cbs.dsa`; a pose making the formula non-zero projects them at once).
- Test side: reading cached geometry at base resolution (`LOD` 0) must put the level back before the next export, or
  that export records subdivision level 0.
- Loading a morph of the same name onto a target and its graft (`load_graft.dsa`): Daz gives the graft's morph a
  follow link to the target's (`getFollowProperty()` is the target's morph; `pointersAreEqual(follow, targetCtl)` is
  true). The link adds: the graft's `getValue()` is its own value (`getRawValue()`) plus `getFollowValue()`, the
  target's value minus its default, clamped to the graft's limits (0 to 1 for Blender's morphs); `getLocalValue()` is
  the own value; `getScaledFollowValue()` needs arguments (not used). Both at own value 1 show 1 only because of the
  clamp: at 0.5 the graft showed 1 (moved twice as far), and the target at 0 left it at 1. Since plan item 31 the
  loader gives a following morph the own value at which it shows the package's value, with the limits off for the
  moment (`showValue`): own value 0 for a graft whose target got the same value, so the graft follows the target's
  slider afterwards. Measured with `tests/daz/graft_follow.dsa` (Toon Eye Socket, Toon Base Shorts graft; values 1,
  0.5, 0.25, 0; a saved scene loads back the same; the graft figure's `getFollowModeControl()` is 0,
  "Redirect Transforms"). The target's morph also goes, by projection, to the figures fitted to it (Genesis 9's
  eyelashes, tear, eyes, mouth and eyebrows got the eye socket's seam morph).
- Sending the same morph again (`loadMorph`'s update path, `graft_follow.dsa` info `resend_*`): before plan item 39
  the third send was refused on the target and the graft alike ("already a morph ...; rename the shape key"), with
  the package's content directory mapped already the second (Daz loads the morph with the figure, so the first send
  updates it). Since item 39 all three are taken on both (run 20261218-044802-GraftFollow); the `assetUri` forms
  are in "Daz: loading what Blender wrote".

## Daz: hair and shells (DS 6.26, plan item 8.2, `tests/daz/probe_hair.dsa`)

- What the test hair is: G9 Base dForce Pixie Hair is a `DzFigure` "dForce Pixie Cut" with polyline geometry
  (21755 guide polylines, 236136 vertices, no facets) following its own cap figure (1085 vertices), which follows
  Genesis 9. Mavick Hair is a mesh (433512 vertices) with a cap surface (Iray Uber) and four "Blended Dual Lobe Hair"
  surfaces. BJ Shaved Hair V3 is a `DzGeometryShellNode`; Genesis 9 Toon Base Anime Hair is a mesh (FilaToon
  surfaces) plus a shell outline on it. Loading the G8F Strand-Based Hair Mohawk onto a selected Genesis 9 also loads
  Genesis 8 Female (`/data/DAZ 3D/Genesis 8/Female/Genesis8Female.dsf`) and fits the hair to it.
- dForce hair modifiers: `DzDForceHairFollowModifier`, two `DzDForceHairGenerationModifier` ("dForce Hair
  Generator" for the simulation, "dForce Render Hair Generator" with `getGeneratesForRender()` true), `DzDForceModifier`,
  `DzLineTessellationModifier` (`getViewportSidesControl()`, `getNumRenderSides()`). The SDK documents
  `getHairSeed()`, which DAZ Script does not have. Property names differ from labels: "Preview Pre Render Hairs" is
  labelled "Preview PR Hairs"; use `getPreviewRenderHairsControl()` of the render generator.
- Strands are read from the cache: `obj.forceCacheUpdate(node, false)` then `obj.getCachedGeom()` (posed world space,
  polylines, no facets, with the viewport tessellation sides at 0). Pixie: 43510 preview strands of 8 points
  (0.3 s for the indices, 1.4 s for the points); with "Preview PR Hairs" on, 174040 render strands of 18 or 28 points
  (3.24 million points; 1.6 s for the indices, 13.4 s for the points), the same strands on a second read. Strands share
  vertices (index 236136 appears in several), so read each strand's points through its index list. Turning the head
  moves the cached strands rigidly with the head bone.
- Strand-Based Hair (`DzStrandHairNode`): no shape geometry (`getGeometry()` null), cache null until
  `setPreviewPreRenderHairs(true)`; then a `DzFacetMesh` of 842727 vertices and 753357 facets (tubes: "Render Line
  Tessellation Sides" is 3), no polylines. `setTargetNode(Genesis 9)` leaves no target and no cache: the G8F sample does
  not fit onto Genesis 9. Its materials: "Blended Dual Lobe Hair" on the fit-to surfaces, "DAZ Studio Strand-Based
  Hair RSL" (Line Start/End Width 0.1).
- Strand-Based Hair as polylines (`tests/daz/probe_sbh.dsa`): `setRenderLineTessellationSides(1)` (or 0), then
  `processEvents()`, then the cache read gives 29790 polylines, 280909 vertices, no facets, material groups 0 (25510
  strands) and 1 (4280), which are the hair's "Torso" and "Face" materials (Blended Dual Lobe Hair, "Line Start
  Width" 0.2, "Line End Width" 0.1, no unit in the label); the RSL material is not used. Without `processEvents()`
  between the switch and `forceCacheUpdate` the cache stays null (the first exporter run failed so). Node API:
  `getTargetNode()` (Genesis 8 Female, 16556 vertices; the hair has no parent), `getPreviewPreRenderHairs()`,
  `getRenderLineTessellationSides()`. The exporter switches both and puts them back (`tests/daz/export_strands.dsa`
  case `sbh` checks that): every point within 0.00004 cm at rest, roots within 0.00013 cm in three random poses (Blender 5.2.3
  and 5.3.0); the strands step takes about 1 s.
- Shells: `getTarget()`; the shape is a `DzShellDummyFacetGeometry` with 0 vertices; the shell's own `DzPushModifier`
  "Offset" is the distance (BJ Shaved Hair V3 0.005, the anime outline 0.1); the cached shell has the target's
  vertices and facets in the target's order, pushed along the vertex normals (mean 0.00499 for 0.005).
  `findMaterialGroupVisibilityControl(name)` per target surface (BJ Shaved Hair V3: only `Head` on); the shell's
  surfaces have the target's names (hidden ones are "DAZ Studio Default"). `getTargetPushModifierNames()` was empty for
  both; Genesis 9 carries a `ToonShellOffset` push modifier at 0.
- Face groups hide shell faces too: `findFacetGroupVisibilityControl(name)` per target face group. BJ Shaved Hair V3
  shows only `head` and `neck2`, which takes 540 `Head` faces (in `neck1`, `spine4`) off. A face is drawn when its
  surface and its face group are both shown (`tests/daz/export_shell.dsa`, `tests/blender/check_shell.py`).
- The push direction is Daz's own normal, which Blender does not reproduce (`tests/daz/probe_shell_normals.dsa`, at
  rest). The cached target's normals are split per corner (`getNumNormals()`, facet `normIdx1-4`; Genesis 9 25623
  normals for 25182 vertices, 417 vertices with more than one; the anime hair 28453 for 26467, 1860) and equal the base
  geometry's normals of the same index (median difference 0 to 6e-7). Where a vertex has one normal the push follows it
  (8.5e-6 cm, float noise); where it has several the push is near their average weighted by how many corners use each
  (Genesis 9: 14 of 417 off by more than 0.001 cm, the hair: 675 of 1860, up to 0.13 cm). Rebuilding the normals from
  the cached positions does not give Daz's: unit, area, corner-angle and two triangle-split weightings are 0.8 to
  2.7 degrees off at the median, and Catmull-Clark limit normals (Blender, 3 and 4 levels on the limit surface) are no
  closer. Carrying the rest push direction by a local frame (Blender normal and an edge) into three poses cut the
  outline's vertices off by more than 0.001 cm from 68% to 11%, the largest error staying about 0.18 cm: Daz recomputes
  the normals when posed. Blender's own normals give, over the drawn vertices: shaved hair (0.005 cm) median 7e-5 cm,
  largest 0.0094 cm; outline (0.1 cm) median 0.0016 cm, largest 0.195 cm, at split vertices (plan item 8.2's acceptance
  was changed for this, history.md "已答复" 11).
- Binary files from DAZ Script (`tests/daz/probe_binary.dsa`): DS 6.26 has ES2016 typed arrays; `DzFile.writeBytes()`
  writes an `ArrayBuffer` (returns its byte length) but 0 bytes for a typed array, and `new ByteArray()` is empty. Pass
  `typed.buffer` and compare the return value with `byteLength`. 3.3 million float32 points: 0.4 s to fill, 0.1 s to
  write. The exporter's strands step for Pixie (rest pose, preview on, read, write 39.6 MB) takes 8–11 s.
- The strand material widths are the properties "Line Start Width (mm)" and "Line End Width (mm)" (with the unit in the
  label; Pixie 0.05 and 0.02 mm).
- How dForce hair follows a pose (`tests/daz/export_strands.dsa`, `tests/daz/probe_guides.dsa`, three seeded random
  poses): Pixie's 21755 guides become 43510 simulation hairs (preview off, 8 points each) and 174040 render strands
  (preview on), in order: render strands 8g to 8g+7 belong to guide g, and Daz moves each such block as one rigid body
  (Kabsch residual at most 0.00002 cm). "dForce Hair Follow" has "Hair Mesh Association" "Closest To Root Segment"; the
  hair's own skin binding has no joints. The cap's cached mesh is its 1085-vertex cage (the SubD level is 1) and
  Blender's posed cap matches it (median 0.00002–0.00005 cm). The block transforms do not come from any cap frame tried:
  nearest triangle or quad (rigid fit or frame), the face closest to the guide's root segment, interpolated vertex
  normals with an edge, on the cage or the subdivided cap; a few blocks turn 30–93 degrees away from the surface under
  their roots, and Daz's own rotation with a barycentric origin still leaves up to 0.2 cm. Binding each strand to its
  root's triangle (what the importer does) gives roots within 0.00005 cm (median), 0.015–0.043 cm (99%),
  0.075–0.36 cm (max); plan item 8.2's pose acceptance for dForce hair was relaxed for this (history.md "已答复" 11).
- Strands against Iray (`accept make-job render --set strands`, `tests/blender/render_compare.py`, run
  20261205-113712-Render; Iray 4–23 s a shot): with a Principled Hair BSDF (colour parametrisation) fed Daz's colour,
  Cycles shows Pixie light and see-through (hair region 2.92–3.51 of Iray) and the Mohawk red (1.24–1.26); EEVEE
  shows the Mohawk flat and bright (4.47–5.41: no occlusion between strands). The colour parametrisation means the
  colour of a whole lock after multiple scattering; Daz's colour is the fibre surface's. With the recipe's surface
  nodes in Cycles too and EEVEE's screen-space ray tracing on (the importer since 2026-12-05, history.md "已答复" 11):
  Pixie Cycles 1.13–1.18, EEVEE 0.87–1.00; the Mohawk Cycles 1.69, EEVEE 1.53–2.20, close to Iray's colours (Blender
  5.2.3 and 5.3.0 the same). `render_compare.py` keeps the old shading as a negative control. Blender 5.2 and 5.3
  start with EEVEE's ray tracing off and its method at "SCREEN".

## Daz: UV sets (DS 6.26, plan item 17.1, `tests/daz/probe_uvsets.dsa`, `tests/daz/export_uvsets.dsa`)

- Each surface reads the UV set its "UV Set" property names (`DzMaterial.getUVSetControl()`, a DzEnumProperty whose
  items are the geometry's set labels); `getActiveUVSet(shape)` returns that set, also right after `setValue`. A
  character preset switches every surface: after Genevieve 7's, all 17 Genesis 3 Female surfaces read "Genevieve 7".
- `DzGeometry.getUVs()` is the geometry's default set whatever the surfaces read ("Base Female" on Genesis 3 Female,
  "Base Multi UDIM" on Genesis 9, "Default UVs" on its followers), the same script object as `getUVSet(0)`, and the
  facets' `uvwIdx*` index it (68000 of 68000 corners). `getNumUVSets()`/`getUVSet(i)` list all of them: Genesis 3
  Female with Genevieve 7 has 6, each 19008 values for 17418 vertices (1569 discontinuous).
- `DzUVSet.getMapIndex(vertex, facet)` gives a corner's value index in that set; with `getPnt2Vec` it reproduces the
  library's DSON uv_set corner by corner (max 2.4e-7; checked for "Base Female" and "Genevieve 7"). Sets do not share
  the default set's indices: Victoria 7's differ from the facets' at 2473 corners. About 80–110 ms a set over Genesis 3
  Female's 17000 facets. DS 6.26 has no
  `DzUVSet.getAssetUri` (the checks find the DSON file by label under the libraries' "UV Sets" folders).
- The default set is a different layout, not a near copy: on Genevieve 7, 16210 of 17000 faces differ, by up to 0.017
  (71 px on a 4K map). Genesis 9 with Laura G9's materials reads the default set on every surface.
- Labels are what the "UV Set" property shows and the exporter's UV set names (`Mesh.uv_sets[].name`).

## Daz: which edges are hard (DS 6.26, root plan item 138, `tests/daz/probe_surface_angles.dsa`, run 20261229-205511-Angles)

- Two faces share a normal when the angle between them is below the `Angle` of their surface: 89.9, the default, leaves a
  box hard and smooths a cylinder of 12 sides; a hinge of 60 degrees is hard at 59.99 and 60, smooth at 60.01.
  At just the angle the last digit decides: 60 at 60, 89.9 at 89.9 and a box at 90 were hard, 30 at 30 was smooth.
- Between two surfaces the smaller angle counts, in either order of the faces and of the surfaces. `Smooth` off makes every
  edge of that surface hard, also where it meets one with `Smooth` on.
- A face's direction is that of its first three corners, also of one that is not flat (a mean over all corners gave other
  counts on a creased grid). At a vertex the faces share one normal that are joined by edges that are not hard, as in
  Blender: a crease that ends inside a mesh splits nothing at its end.
- With SubD the subdivided faces are smooth throughout. Genesis 9 at base resolution has 25,623 normals for 25,182 vertices;
  marked by the rule Blender's corners share theirs exactly where Daz's do (`tests/blender/test_hard_edges_synth.py
  --run`). The groups do not change with the pose.
- All 18 surfaces of a Genesis 9 (PBRSkin and Iray Uber) have `Smooth` on and 89.9. Both settings are in the package
  since its first version, as the material properties `Smooth` and `Angle`.

## Daz: HD shapes (DS 6.26, plan item 8.3, `tests/daz/probe_hd*.dsa`, `tests/daz/export_hd.dsa`)

- Genesis 9 loads with two HD morphs on: `body_bs_Navel_HD3` and `head_bs_MouthRealism_HD3` (value 1,
  `getDeltas().getHDUrl()` set, `getMaxFacetVertexLevel()` 3); Genesis 9 Mouth carries the mouth one too. Its shape
  loads at "High Resolution" (LOD 1) with View SubD Level 1 and Render SubD Level 3, whose own value is 2 (ERC adds
  1): restoring it from `getValue()` raised it to 4. Save and restore `getRawValue()`; the exporter leaves the render
  level alone (the viewport cache does not need it).
- Moving the HD morphs' effect: at level 3, with both on against both off, 20153 of 1610192 vertices move more than
  0.0001 cm, up to 1.09 cm (`tests/daz/export_hd.dsa`, run 20261205-222029-Hd). Exporting with `hd: true` adds about
  5–7 s per package for Genesis 9 and Genesis 9 Mouth (both level 3); Genesis 9's file is 19.3 MB.
- Subdivided levels 1/2/3 have 100676/402600/1610192 vertices; Daz's order is OpenSubdiv's uniform refinement
  (`crates/dbb-format/src/subd.rs`), checked facet by facet at levels 1–3 by `accept daz-check hd-order`
  (the other three edge-orientation rules fail at level 3). Reading level 3: about 1.8 s for the cache, 3.5 s for the
  vertices with `getVertex()` (facets another 16 s; not needed). `getCachedGeom()` is in world space (the exporter takes
  it back with the inverse of the record's `world_matrix`).
- Comparing HD morphs on and off at level 3 needs the level to change in between (lod 0 then 1 with
  `processEvents()`); setting the same level again keeps the old cache.
- Blender: `bpy.ops.object.multires_reshape(modifier=...)` (from a script with `context.temp_override(object=...,
  active_object=..., selected_editable_objects=[target, source])`) reads only the source's vertex positions, in
  Blender's subdivision order at the modifier's level (`subd.blender_order()`: base vertices, then each edge's points
  from its first vertex in Blender's edge order, then each quad's inner grid row by row), and keeps them relative to
  the base as deformed at that moment (shape keys, armature): reshape with the pose at rest. Checked on the synthetic
  cube in 5.2.3 and 5.3.0 (`tests/blender/test_hd_synth.py`): Blender's subdivided faces equal Daz's renumbered,
  0.0000008 cm at rest; reshaping in the pose leaves 6.8 cm.

## Daz: displacement maps (DS 6.26, plan item 8.3 Blender to Daz, `tests/daz/probe_disp.dsa`)

- Genesis 9's seven materials (Fingernails, Toenails, Legs, Mouth Cavity, Arms, Head, Body) are all "Iray Uber"
  (`DzUberIrayMaterial`). Property names equal their labels: "Displacement Strength" (float 0–2, default 0, mappable),
  "Minimum Displacement" / "Maximum Displacement" (±0.1 default, range ±10000), "SubD Displacement Level" (int 0–12,
  default 0), "Displacement Adaptive Quality", "Normal Map", "Horizontal Offset" / "Vertical Offset", "UV Set". No
  displacement map on the base figure.
- `App.getImageMgr().getImage(path)` loads any image file (a 16-bit greyscale PNG outside the content directories
  too) as a `DzImageTexture` with gamma 0 (automatic); `setGamma(1.0)` sticks; `prop.setMap(tex)` then
  `prop.setValue(1)` shows the map with strength 1. Texture methods: `getFilename`, `getGamma`, `setGamma`,
  `getOriginalImageSize`, `getTempFilename`, `getGLTextureSize`.
- Live acceptance: `accept make-job render --set bake`, then `render_compare.dsa` (Genesis 9 at High
  Resolution, torso camera, sky dome; exports with the HD shape), `tests/blender/bake_live.py -- --run <run>` (sculpt,
  bake, Cycles renders, `job2.json`), `render_compare.dsa` with that `job2.json` (loads the package, renders), and
  `bake_live.py -- --run <run> --run2 <run2> --compose 1`.

## Daz: clothing made in Blender (DS 6.26, plan item 8.4, `tests/daz/probe_clothing.dsa`)

- `new DzTransferUtility()` works in a module loaded with `require()`. Its defaults are not the dialog's: binding,
  fitting, face groups, region groups and the selection map are off; set every option (the loader's `transfer()`).
  `doTransfer()` returns true; `getTargetOutputFigure()` gives the new `DzFigure`, named `<prop name>_<vertex count>`
  and labelled with the prop's **name** (not its label); the prop node is gone from the scene.
- `setSourceBaseCurrent()` fits to the figure as it is (morphs on); with `setAdjustTargetBase(true)` a morph on while
  fitting comes back through auto-follow, 0.77 cm off where it was modelled (BaseFeminine_body_bs_Body at 1).
  Genesis 9's installed body shapes here: `BaseFeminine_body_bs_Body`, `BaseMasculine_body_bs_Body`.
- The OBJ importer keeps the last preset across runs (here "Bryce", Scale 243.84): set Scale, the axes, the inverts
  and the `Include*` keys every time. It keeps vertex order, one material group per `usemtl`, one face group per `g`.
- `DzWearablesAssetFilter` run silent needs "NodeNames" (error 98 without). Not needed: `DzNodeSupportAssetFilter`
  (RunSilent the string "yes", BaseDataPath, VendorName, ProductName, ItemName; `doSave(settings, path, "")`) writes the
  `.dsf` files under `<BaseDataPath>/data/<Vendor>/<Product>/<Item>/` and at `path` a wearable `.duf` whose parent and
  conform target are `name://@selection:`.
- Daz's rest pose is the bones' own values at 0; what controllers add stays: Genesis 9's eyes stay turned 3 degrees
  (Y) after every rotation channel is set to 0, and the exporter writes that. The Blender clothing export therefore
  measures how far the pose moves the figure's mesh instead of comparing bone matrices (no body vertex is weighted to
  the eyes).
- Live acceptance (plan item 8.4), in order: `tests/daz/export_g9_rest.dsa` (Instance ClothFig), then
  `cargo xtask blender-run --version all tests/blender/make_clothing_g9.py -- --src <run>/pkg-rest --out
  work/clothing-g9`, then `tests/daz/fit_clothing_g9.dsa` (Instance ClothFit, `--job work\clothing-g9\job.json`,
  `--timeout 2400`), then `tests/blender/check_clothing_g9.py -- --run <run> --root work/clothing-g9`. Plan item 20
  extends it (smoothing, content type, face groups, the G9 Base Shirt yardstick, the navel control): the fit
  needs a G9 rest package in the current format, so export it again after a format change.

- A saved garment's geometry has `assetUri` `/data/<author>/Clothing/<item>/<item>.dsf#...`, one that is not saved
  only `#<name>-geometry` (root plan item 131, as are the next two).
- Daz keeps the mesh of a file it loaded, over a new scene too. Loading the same path again adds the file's UV set once
  more; an item saved from that mesh has two sets of one name that go into one `UV Sets/.../Blender UVs.dsf`, the last one
  wins, the item's `.dsf` names the other id, and it loads without a mesh ("UV Set definition not found ... Material not
  created"). `DzUVSet.assetId`, an id of our own and saving twice did not help reliably; loading a copy with a new name
  does. Daz gives a UV set a new id (`Blender UVs-0xab87283`) at each save.
- A file changed at a path already loaded shows the old mesh while an item from it is in the scene: a garment saved over its
  own files and loaded again had the shape of the first time, three times in a row, also 2.5 s later or with other packages
  in between (root plan item 147, run 20261230-010150-Again). `DzNodeSupportAssetFilter` takes an `ItemName` with a slash:
  each time in a folder of its own (`<item>/2`) it has the new shape, and undo and redo change the shapes too.

## Daz: props made in Blender (DS 6.26, Blender 5.2.6 and 5.3.1, root plan item 101, `tests/daz/props.dsa`)

- A `.duf`'s colours (`diffuse`, `[r, g, b]` 0 to 1) are what Daz's colour controls show, 8 bits a channel, and Iray
  reads them with gamma 2.2: a linear colour written as it is came out too dark (clothing too until this item). Blender's
  colour inputs are linear, so the exporter writes `c ^ (1 / 2.2)`.
- `openFile(path, true)` of a file with props undoes and redoes in one step with the rest of the hold, unlike the
  Transfer Utility's clothing. The loader clears the selection before it, in case Daz would parent them there (not
  measured).
- A second node of the same name gets the label "Crate (2)"; its name stays "Crate".
- A scene saved after the merge holds the props' geometry itself: it opens the same when the package's `.duf` files are
  gone. Its pictures are still paths into the package folder.
- A child node's `translation` is in its parent's space, the parent's rotation applied; the exporter writes parents first.
- `DzProperty.copyFrom(other)` (root plan item 149) takes over the value, all keys, the limits and whether they are on, not
  the lock. `setLabel()` lets two nodes have one label. A prop whose place another takes in one hold (parent, channels,
  children moved, the older one removed) comes back whole on undo, and redo gives the new one (`tests/daz/props_again.dsa`).
- `addDataItem()` is not recorded for undo. Edit > Duplicate copies the item with the node, and a saved scene keeps it.
- A picture at `Cutout Opacity` (root plan item 133, `tests/daz/leaf.dsa`, run 20261229-212013-Leaf): Iray reads its colours
  as grey and never its alpha. The colour picture of a leaf there, whose alpha runs from 0 to 1, showed 6 to 12 % everywhere
  (0.95 off at worst); its alpha as a 16-bit grey picture of its own showed 0, 0.254, 0.502, 0.748, 1 where Blender shows 0,
  0.249, 0.501, 0.749, 1 (0.05 off at worst, along the outline).
- Daz's automatic gamma (0) for such a picture: 16-bit grey is read as linear (1), 8-bit grey with 2.2, so half opaque comes
  out at 0.217. So the exporter writes 16 bits, and no gamma.
- Blender: `evaluated_get()` of an object that is disabled in viewports, or in a collection excluded from the view layer,
  gives the object itself, without its modifiers and with a stale `matrix_world` (`is_evaluated` is false). One hidden
  with the eye is evaluated.
- Blender: the geometry `evaluated_geometry()` returns has to be kept in a variable while its parts are read: they are
  freed with it.

## Daz: parenting and pose presets (DS 6.26, root plan item 104, `tests/daz/hand_and_pose.dsa`, run 20261229-063303-HandPose)

- **`parent.addNodeChild(node, true)` and `removeNodeChild(node, true)` keep the place the node has at time 0**, not at the
  current time: a cup taken off a hand that moves landed 14 cm away at frame 7. Set the world transform again
  (`setWSTransform` with the values read before) and leave one key at time 0. A node with keys of its own gets keys that
  keep its path. Both return 0 when done; a node onto itself or below itself returns 96 and changes nothing.
- **Straight from one parent to another `addNodeChild(node, true)` does not keep the place**: the node keeps its channels
  and lands 104 cm away, with error 0 (run 20261229-142735-Probe121c). Take it off the old parent first
  (`removeNodeChild(node, true)`): then it stays within 0.0001 cm. The same with a locked X Translate (51 cm off) and
  with limits that are on (24 cm): Daz says nothing, compare `getWSTransform()` before and after.
- **Genesis 9's PowerPose turns 17 hidden dials**, `powerpose_ctrl_*` in the group `/Hidden/PowerPose`, type
  `Modifier/Pose`; the `facs_bs_*` they drive keep 0 as their own value. A saved pose needs these dials.
- **`removeNodeChild(node, false)` then `addNodeChild(node, false)`** leaves the node's channels, keys, locks and limits as
  they are: from a bone to the bone of the same name on another garment of the same figure it stands where it stood, at
  every frame (0 cm; root plan item 143, `tests/daz/waiting_packages.dsa`, run 20261230-001809-Waiting). Undo and redo of
  that, with the garment removed in the same hold, give everything back. What names a node (an instance's target, Fit to, a
  smoothing modifier's collision item) is a `DzNodeProperty` that can be found in a node's or modifier's properties and set.
- `new DzMatrix3()` holds indeterminate numbers, `new DzMatrix3(true)` the identity. DAZ Script has no `DzTime`: times are
  plain numbers.
- `DzFileInfo.isWritable()` tells a read-only file, not one that another program holds: that one shows only when
  `DzFile.remove()` and `rename()` return false (run 20261229-141627-Probe121).
- A child's own Translate is measured along the axes of the figure at rest, whatever the bone's own axes are: a node's
  centre lands on `parent.getOrigin() + offset - node.getOrigin()` turned with the bone (0.00003 cm).
- Genesis 9 has bones for things held, `l_hand_anchor` and `r_hand_anchor`, in the palms: at rest 54.13, 93.1, 2.82 cm.
- **A pose preset that holds a value beyond a property's limits switches the limits off when it is loaded**: a control set
  by a script to more than Daz shows came back 70 degrees further. Save what Daz shows (`setIsClamped(false)` for a
  moment, compare, put back).
- `DzPoseAssetFilter` stores own values of every bone channel and `Modifier/Pose` control, zeros too; error 0 says
  nothing about what is in the file. **`DzHierarchicalPoseAssetFilter` does not work the same way** (noted wrongly on
  2026-12-25): it wrote 10 channels, all of the fitted mouth's chin. Ropeway writes the file itself.
- `DzSkeleton.getAllBones()` does not hold the bones of clothing that is fitted to the figure.

## Daz: undo (DS 6.26, `tests/daz/probe_undo.dsa`, `tests/daz/undo_clothing.dsa`, `tests/daz/undo_timeline.dsa`)

Reported by the AI tools (2026-12-06), which wrap `loadPackage` in `UndoStack.beginHold()` / `accept()`: one undo
removed the fitted clothing and brought its unfitted prop back at the scene root. Measured with the package of
`accept make-job undo` (a 416-vertex generated skirt and a five-bone pose preset for Genesis 9).

- `UndoStack.push()` fails outside a hold, so a script's own changes outside a hold are not recorded. Daz's file loads
  record themselves: `openFile(path, true)` pushes its own entry outside a hold (caption `Load: <name>`, translated in
  the Chinese UI: `加载: <name>`), inside a hold its add belongs to the hold. A hold undoes its items in reverse order.
- **The Transfer Utility (`doTransfer()`) drops every undo item recorded before it in the enclosing hold**, at any
  nesting depth (a nested hold around the transfer does not help); items after it stay, its own removal of the
  original target included. Undo then re-adds the prop (the same node, the same element id) and leaves the figure as
  the loader's rest-pose step put it (the step is dropped, putting the pose back is not); a change recorded earlier in
  the hold (here a null's X, the package's pose preset) is not undone. Daz's redo of a recorded transfer is broken:
  the fitted figure comes back without its bones in the scene, and a further undo leaves 138 stray bones.
- With the stack locked (`UndoStack.lock()` / `unlock()`) for the whole clothing step (open, rest pose, transfer,
  rename, pose back, save) nothing of it is recorded and the transfer drops nothing: the hold's other items undo and
  redo as recorded, no prop comes back, no stray bones, the fit is the same (0.111465 cm from where modelled, equal
  to the digits before). The fitted item itself stays after undo: the loader does this (`dbb_import.js`
  `loadClothing`).
- **A saved garment can be undone all the same** (root plan item 131, `tests/daz/waiting_packages.dsa`): merge its
  wearable `.duf` recorded with only the figure selected, then remove the fitted item unrecorded. The merged one has the
  same shape within 0.00005 cm, the same smoothing and content type, in about 0.3 s; it gets a numbered label ("... (3)").
  An older garment removed in the same recorded hold comes back whole on undo, with its old shape, also when its files
  were written over meanwhile (the mesh in the scene stays; the merged one has the new shape within 0.00003 cm).
- A recorded selection change that names a node deleted unrecorded afterwards crashes Daz on undo: select the figure with
  the stack locked before the merge.
- `lock()` counts: after `lock()` twice and `unlock()` once nothing is recorded, after the second `unlock()` it is.
- Rejected: taking the prop out unrecorded and adding it back recorded before the transfer (the drop takes it too);
  `setRemoveOriginalTarget(false)` with our own recorded removal (dropped too; with it unrecorded undo is clean, but
  the fit moves 0.124 cm from the default transfer's, 0.247 against 0.123 cm from where modelled, which would break plan
  item 8.4's match with Daz's own Transfer Utility); removing the fitted figure with the stack locked to add it back
  recorded (it is destroyed: the script wrapper throws `getAllBones is not a function`).
- `beginUndo()` / `acceptUndo(caption)` in the running script (Load from Blender.dsa) make one step, also when the
  script runs through `DzScript.execute()`. With nothing recorded inside (a package with clothing only) it still
  pushes an entry under the caption.
- **Undo replays the timeline's changes backwards, and Daz keeps the play range within the animation range while
  undoing too** (reported by the AI tools 2026-12-07, `tests/daz/undo_timeline.dsa`): the loader set the animation
  range, then the play range, so undoing put the play range back first, cut to the loaded animation range (from 24 fps,
  animation 0-20000, play 2000-12000 ticks, a 30 fps package of frames 1-14: play 2000-2240 after undo). `setTimeline`
  now widens the animation range to hold both ranges, sets the play range, then the animation range: undo, redo and
  undo again give each timeline exactly, in a hold and through Load from Blender. `setTimeStep` and `setTime` undo as
  recorded. Run 20261207-051955-UndoTimeline (old loader in the same run as the negative control).
- **What cancelling a hold (`UndoStack.cancel()`) leaves of a load, and how it goes** (plan item 75,
  `tests/daz/failed_load.dsa`, which compares 14,335 entries of a scene): the morph a merged file brought and
  auto-follow's copies of it on fitted items (all at 0), fitted clothing, deltas replaced in place, the viewport camera
  and the render size; nodes the script added, values, keys, maps and the timeline come back. With the stack locked,
  `Scene.removeNode()` takes a fitted item with its bones, `DzObject.removeModifier()` a morph (the controls on the
  figure go with it), and `DzMorphDeltas.copyDeltas()` before, `removeAllDeltas()` and `copyDeltasTo()` after, put
  replaced deltas back exactly; the user's undo stack is then as it was. Listing every modifier by `elementID` first
  costs little: the whole comparison takes 0.3 s.
- Runs: probe 20261206-095501 to 100807-Undo (rounds 1 to 5); `undo_clothing.dsa` on the old loader
  20261206-193734-UndoCloth (11 checks fail), on the fixed one 20261206-193937-UndoCloth (all pass, `--baseline` the
  old run). The Daz Script fit of the same prop outside a hold differed from the loader's by 0.0025 cm in both: it
  depends on what the scene loaded before, so compare fits within one scene history.

## Daz: animation (DS 6.26, plan item 10.1, `tests/daz/probe_anim.dsa`, `tests/daz/anim_g9.dsa`)

- Time is in ticks, 4800 a second: `Scene.getTimeStep()` gives 160 at 30 fps (a number). `getPlayRange()` and
  `getAnimRange()` give `DzTimeRange` objects with numeric `start` and `end`; a new scene plays 0-4800 (frames 0-30).
  **The play range stays within the animation range**: `setPlayRange(0-89)` alone gave 0-30; set `setAnimRange`
  first.
- **Read a frame with `Scene.setTime(t)` first, then `getValue()` / `getWSTransform()`.** `getValue(t)` and
  `getWSTransform(t)` without it gave other values where formulas take part, between keys (frame 5 of Genesis 9 with
  `body_ctrl_WaistBend` keyed: bone channels 14.5 degrees and world translations 33 cm off); `getRawValue(t)` agreed.
  The cached geometry follows `setTime` (`forceCacheUpdate` after it) and is the same when read again.
- Genesis 9's pose controls (`body_ctrl_WaistBend`, `facs_ctrl_vW`) are figure properties that alias their morph's
  value control: keying the figure's shows keys on both, so compare animated properties after `resolveProperty()`.
- `setValue(t, v)` keys time t. A property without keys has one (`getNumKeys()` 1). Default interpolation 2 (TCB);
  `setKeyInterpolationType(i, p.InterpTCB | p.InterpLinear | p.InterpConstant)` sets a key's.
- **`setValue(v)` keys the current time**: on a keyed property (3 keys, then 4; setting the old value back leaves the
  key, with the value the curve had there, which changes a TCB curve around it), and on a property without keys when
  the time is not 0 (the exporter's measuring left 377 controls of Genesis 9 keyed at frame 7 before it put the keys
  back first, 20261207-010626-Anim). `deleteKeys(new DzTimeRange(t, t))` removes the key at t,
  but never the last one a property has (its value stays keyed there; `deleteAllKeys()` takes that one too,
  20261224-191928-SimTwo); `setKeyValue(i, v)` sets one back. A cancelled undo hold (`beginUndo()`, `cancelUndo()`) also took the key away. `dbb_export.js` notes
  each property it changes (`change()`) and puts the keys back (`finishKeys()`), before sampling the frames too.
- **A scaled bone where its weights blend with a turned neighbour's differs from Daz in Blender**, animated or not:
  with `l_hand` keyed to scale 1.3, its wrist vertices (weights shared with `l_forearmtwist2`) were 0.006 cm off at
  frame 31 (scale 1.30, the two bones 3.8 degrees apart), 0.00058 cm at frame 37 (1.24, 0.4 degrees) and 0.00013 cm
  at frame 25 (1.0, 3.8 degrees); bones and morph values agreed. With Blender's preserve volume off: 0.012 cm at the
  wrist and 0.74 cm elsewhere. Daz's blended dual quaternion skinning with scale is not modelled (plan item 3's known
  limitation); `anim_g9.dsa` keys no bone scale since.
- **What else can have keys** (20261229-041342-B7, a script's `setValue(t, v)`): `canAnimate()` is true for a light's
  colour, intensity, flux, temperature, spread, beam exponent, size and `Illumination`, and their keys are saved with the
  scene. It is false for every property of an Iray Uber material and of the Environment and Tonemapper nodes. A
  material's keys can still be made after `setCanAnimate(true)` and `getValue()` follows them, but the saved scene has
  none of them; the render settings' stay at one key. There is no aniMate pane or action in 6.26.
- Runs: probe 20261207-005646-Anim; `anim_g9.dsa` 20261207-010626-Anim (13 frames, no shirt), 20261207-011153-Anim
  (play range not widened: 31 frames), 20261207-011820-Anim (the scaled wrist), then the passing run below.

## Daz: animation from Blender (DS 6.26, Blender 5.2.5 and 5.3.0, plan item 10.2, `tests/daz/anim_to_daz_g9.dsa`)

- The loader keys a property only from the first frame where Daz does not show the preset's value with it as it is,
  then at every frame (the frames before with the raw values they had): of Genesis 9's 1788 preset properties a
  native animation keyed 131, Rigify 298. Loading 12-14 frames took 0.5-1.3 s; a static pose 0.5-2 s.
- **A preset without the figure node (Blender's armature object did not move) leaves the figure's keys as they are**,
  also keys an earlier package set: in one Daz scene, packages loaded after one that moved the figure showed that
  movement (21-77 cm off Blender, run 20261207-023445-AnimToDaz). The design (spec/FORMAT.md "Animation"); the test
  checks the keys stay, then puts the figure at rest.
- Locks stay on in the check; the loader unlocks what it keys and locks it again (5 to 79 locked channels per
  package; a package after one that keyed everything counts each locked channel whose keys it deleted: 346).
- Genesis 9's head Y rotation is limited to -22..22: a preset rising past it from frame 7 is listed once
  (`/head:?rotation/y/value`, frame 7, 6 frames, limited), and the frames before match.
- Load from Blender with `{ pending: true, mailbox }` and the plugin (claimed 2 s after the request appeared, loaded
  in 1.8 s) load an animated package as a file load does; the reply says "(1788 channels, 14 frames)".
- Daz's results of one package differ by up to 0.0001 cm with what earlier loads left (raw values within the loader's
  1e-4 tolerance stay): the worst, 0.00092 cm, is in Genesis 9 Mouth (the tongue: the sliders move it, it is not in
  the preset), as in plan item 10.1 (0.00085 cm).
- Runs: 20261207-023123-Sliders (export, Blender data), 20261207-023445-AnimToDaz (the figure kept an earlier
  package's keys), 20261207-023938-AnimToDaz and 20261207-024225-AnimPlugin (passing).

## Daz: dForce simulation (DS 6.26, plan item 10.3, `tests/daz/probe_dforce.dsa`, `tests/daz/sim_g9.dsa`)

- `App.getSimulationMgr()` is a `DzSimulationMgr`: `simulate()`, `clearSimulation()`, `isSimulating()`,
  `getSimulationEngine(i)` (one: `DzDForceEngine`, "dForce").
- **`simulate()` returns when the simulation is over** (corrected 2026-12-24: it was noted here as returning at once).
  Its `DzError` has `valueOf()` 0 for success and 98 when the scene has nothing to simulate (236 ms, no dialog, the reason
  in the signal `simulationError(QString)`); `simulationFinished(bool)` comes too.
- While it runs no `DzTimer` of the script fires. The preparation (about 5.7 s) sends nothing at all; the main phase sends
  `Scene.timeChanged(DzTime)` several times a frame, and a handler connected to it runs: it can count frames and report.
- **A script cannot stop it**: `cancelProgress()` and `cancelBackgroundProgress()` called from that handler changed
  nothing (`progressIsActive()` is false, `backgroundProgressIsActive()` true); both runs went to the end with 0.
- Simulating is no undo step: undoing the hold around it leaves the draped shape; `clearSimulation()` gives the posed one
  back exactly. In a scene without dForce items `clearSimulation()` opens no dialog under `-noPrompt`.
- `engine.simulate(nodes, [], settings)` with a plain object as settings did not come back within three minutes (the
  isolated instance was ended): set the pane's own properties and put them back instead.
- A still drape can be exported as it is: since root plan item 84 with `simulation` alone (a timeline of one frame, only
  caches), before with the play range set to that one frame, `animation` and `simulation`.
- **Never call the dForce engine's `getPropertyHolder()`, nor `getOwner()` of one of its properties: the user's dForce
  settings are lost.** The script engine takes an object without a reference (`getRefCount()` 0) that a method returns
  by itself for its own, and once the script lets go, a full garbage collection deletes the engine's
  `DzDForceEngineSettings`: null from then on in that Daz Studio, with the Simulation Settings pane shown too
  (`tests/daz/probe_sim_settings.dsa`, 2026-12-24). In the array `App.getSimulationMgr()
  .getSimulationElementObjects()` gives, the same object is not taken: reading and setting its properties survived every
  collection. Found by item 84's first live runs (20261224-132734-Simulate, 20261224-133841-Simulate: the settings
  missing the second time). Iray's `getPropertyHolder()` (`getRefCount()` 1) is safe. `getGlobalSimulationSettings()`
  gives a copy of the values.
- "Frames To Simulate" (this case: `findProperty` minds it) is a property of those settings. Choices: Current Frame,
  Animated (Use Timeline Play Range), Animated (Custom); pick by "play range": "Animated (Custom)" simulated about 30
  frames and Daz then showed the last simulated shape at every later frame.
- The clothing's simulation modifier is a `DzDForceModifier` ("dForce Simulation"); its Simulation Object Type is
  Static Surface, Dynamic Surface or Dynamic Surface Add-On (`getSimulationObjectType()` 0, 1, 2). LVA Shirt: Dynamic
  Surface, 10438 vertices; its cached geometry has the base count at either resolution level and shows the simulated
  shape, read in about 30 ms a frame. `clearSimulation()` gives the posed shirt back exactly; switching the level
  after simulating keeps the result.
- The shirt on Genesis 9 took 53 s to simulate the current frame, 45 s for the custom range (about 30 frames) and
  134 s for 60 frames of the play range. On 2026-12-24: the current frame 5.7 to 15.7 s (the first run of a
  session is the slow one), 10 frames 7.4 s, 30 frames 11.5 to 14.3 s; the shirt drapes up to 6.9 cm from the posed shape,
  16 cm with a raised thigh under it (20261224-134117-Simulate).
- **A motion that pushes the arm into the shirt blows the simulation up**: with `l_upperarm` keyed to -50 degrees the
  shirt's vertices ended hundreds of cm away from frame 33 on and simulating took 23 minutes (the cache still matched
  Daz at every frame). `sim_g9.dsa` keys a gentler motion since; `check_sim_g9.py` fails a shirt more than 30 cm from
  the posed one.
- Reading the shirt at every frame for the cache cost 4.6 s over 60 frames in the export (the animation step 4.9 s
  with it, 0.25 s without).
- Runs: probes 20261207-031357-DForce (current frame only) and 20261207-032053-DForce2 (custom range);
  20261224-080957-SimSmooth, 20261224-081622-SimTwo and
  20261224-081835-SimThree (scripts in `work/audit-20261224`, not committed);
  `sim_g9.dsa` 20261207-032413-Sim (blown up), 20261207-035222-Sim2 (passing).

## Rigify and Daz animation (Blender 5.2.5 and 5.3.0, plan items 10.4 and 14.2, `tests/blender/check_rigify_anim_g9.py`)

- Rigify's `generate` keeps the new rig object's own transform (identity) and builds the bones in the metarig's
  object space: a figure away from the origin got a rig off its body (104 cm in the transfer) until the rig was put at
  the metarig's matrix.
- A custom property set from Python (`pb["IK_FK"] = 0.0`) tags nothing: drivers reading it keep their old value until
  `rig.update_tag()`. The first IK checks evaluated FK without it; the negative control caught it.
- A new key on the rig makes the next update evaluate its F-curves again: a value set but not keyed yet goes back.
  Align every control of a frame before keying any.
- Rigify limbs: the lower IK bone (`MCH-forearm_ik`, `MCH-shin_ik`) is a hinge (`lock_ik_y`, `lock_ik_z`), pole off
  by default (`pole_vector`), IK stretch 0 here. The chain's target (`MCH-*_ik_target`) has Copy Location plus Limit
  Distance in custom spaces (arms 0.523 m, 1.035 times the chain), so a control far from the limb (the figure moved a
  lot since the last frame) leaves the target short of it: place the IK controls by their rest relation to the bones
  they move first, then correct by what is left.
- Genesis 9's elbow rests bent 13.6 degrees in a plane 23.3 degrees beside the axis its forearm bends about in Daz, the
  knee 1.9 and 3.3 degrees. Rigify's automatic axis is that plane's, so at IK a forearm bent 45 degrees leaves the upper
  arm twisted by 19.3 degrees and the skin 1.11 cm off, with elbow and hand in place (item 153); straighter it was worse,
  2.8 cm at 10 degrees the other way, and with the pole on 5.8 cm at 90. Since root plan item 161 `_limb_axes` gives its
  arms Daz's axis too: up to 0.0038 cm from 135 to -10 degrees, 0.008 with the pole. Its legs keep the automatic axis.
- Genesis 8.1, 8 and 3 at IK: arms up to 0.026 cm off to 90 degrees and 0.08 at 135; with the pole 0.08 and 0.18-0.21. The
  pole sets the upper arm's X axis square to the plane of the three joints, and Daz's elbow axis is not quite that.
- Rigify's `super_finger` bends segments 2 and 3 with the Y scale of the master control, about `primary_rotation_axis`;
  the master's own turn about its X bends the first. "automatic" takes the axis from the bend at rest, which these
  fingers barely have: 39-67 degrees beside Daz's at the index, 76-80 at the pinky, 79-84 at worst. Since item 161 the
  metarig's fingers are rolled so that X is Daz's bend channel (z of fingers, y of thumbs, the side with the wider limit)
  and the parameter is "X": within 0.54 degrees on Genesis 9, 0.70 on the others, all curling into the hand.
- With Daz's limits left on the finger bones (item 162) the skin stays within 0.028 cm of the control to scale 0.7; the
  limits hold it back from 0.6 on (0.6 cm there, 1.9 at 0.5). `rigify_rig.bake_to_daz` and `_Matcher.own_pose` mute them
  while they read.
- A figure moved 100 m and turned 90 degrees by its armature, hip or Rigify rig changes its shape by up to 0.013 cm, a
  mesh of the same vertices on one bone by 0.0014: single precision, added up along the chain of bones (item 153).
- Rigify's own IK->FK snap (`pose.rigify_limb_ik2fk`) on Daz animation: arms 2–3.5 cm off, legs 26–52 cm when the
  torso moved far.
- Blender's IK solver (legacy, 500 iterations) stops about 2e-7 m from its target; with a near-straight leg that moves
  the knee by up to about 6e-5 m, differently each round of alignment (not converging): the check allows 0.01 cm at
  IK joints (user decision 2026-12-07).
- Plan item 26.1 (Blender 5.2.6 and 5.3.1, the stick person, `tests/blender/test_rigify_ik_synth.py`,
  `probe_rigify_ik.py`): the chain's first IK control (`upper_arm_ik`, `thigh_ik`) hangs from `MCH-*_ik_swing`,
  which aims at the chain's target. Set before the main control is placed, it starts from wherever the controls'
  earlier keys left the target: joints up to 9.8 cm off at IK on random animation, and a second conversion of the
  same animation 9.8 cm from the first. Place the main control first.
- The legacy solver starts from the pose before the IK (the controls' keys; the lower `MCH-*_ik` bone at rest, not
  keyed), not from the last result. A chain about straight stops short: up to 0.099 cm at a knee bent 0.02 degrees,
  0.08 cm at 0.06. Bent the other way round from how the rig rests it can stop straight: an elbow bent 61 degrees came
  out 15 cm off (random animation, 45 degrees; 1 of 60 frames, none of 120 at 15 degrees). A constant start bend of the
  lower `MCH-*_ik` bones of 30 degrees left no such frame in 180 (15 degrees left one, 3.3 cm), but the random
  animation was made on a rig with it too, it moves the Daz bones at rest at IK by 0.005 cm (0.0006 without), and it
  changes every rig: not kept. Neither was turning the first control half a turn when a round stalled (no help).
  Accepted as a known limitation of plan item 26 (user decision 2026-12-17, history.md "已答复" 42): FK is exact and the
  limbs stay at FK after the conversion.
- G9's joints and the Rigify ORG bones' heads coincide within 3e-7 m at rest.
- Hands (plan item 14.2 found it, 17.4 fixed it; `tests/blender/test_rigify_hands_synth.py`): Rigify's
  `super_finger` makes the first segment's ORG bone copy the transforms of its stretch bone `MCH-<f>.01`, which hangs
  from the palm's ORG bone, copies location and scale of the control `<f>.01` and then aims at `<f>.02` (Stretch To,
  swing Y): it drops the control's twist. Segments 2 and 3 have stretch bones under their own controls and keep it.
  In the stretch bone's own space the control's rotation is a pure Y twist, so a Copy Rotation of Y alone (Euler
  YXZ, Replace, custom space `MCH-<f>.01`) after the first constraint gives it back exactly: Ferry adds it ("DBB
  finger twist") to the ten first segments. Without it a 30 degree twist with bends lands 0.25 cm off at the index
  and pinky tips, 0.15 cm at the thumb; 14.2's G9 pose 1 was 0.31 cm off, 0.0003 cm with it.
- Rigify's human metarig hangs `thumb.01` from `palm.01`; Genesis 9's thumb hangs from the hand, so Ferry's metarig
  puts it under `hand` (`super_palm` lists only siblings without a rig type: the palms are unchanged). Daz poses come
  out the same either way, because Ferry places the controls by world matrix, parents first; the parent shows in
  poses made in Blender: the index palm control turned 30 degrees moves the thumb tip 3.92 cm with the thumb under
  the palm, 0 under the hand (the index tip 9.32 cm).
- With both, every hand bone turned 30 degrees about each axis (240 poses) matches the figure without Rigify within
  8.3e-5 cm; 20 random poses and a 5-frame animation within 1.43e-4 and 1.67e-4 cm. That is float32 piling up at the
  end of the deepest chain (about 1.4e-4 cm at 1.6 m, the same with the fingers at rest and every bone angle equal),
  so those use 2e-4 cm. A rig generated before 0.4.0 (no `dbb_rigify_version` 2) keeps the old hands: generate again.
- Euler channels near gimbal lock (plan item 17.4's 9.1 rerun, rigify-14): `rotation.channels_from_matrix` took the
  middle angle as asin(s) and the outer two from elements scaled by cos(b), multiplying the noise of Blender's
  single-precision pose by about 1/cos(b). l_upperarm at a middle angle of 89.88 degrees (24 of its own plus 65.9 from
  Arms Front-Back) came to Daz 0.005 degrees off in twist, the hand 0.0025 cm. Now atan2 with cos(b) from the same row
  and the last angle from full-size elements given the first (as Eigen): 0.00046 cm. Blender's drivers still split
  the first and last angle by that noise (`mat3_normalized_to_eulO`): the twist bones' values stay 0.004 degrees
  apart there, within tolerance.
- Forearm twist after a shape (plan item 21.2b, `tests/blender/test_shape_rigify_synth.py`): Ferry's `DBB-<p>forearm`
  helper took the wrist's and the twist control's Y rotation in its own space, about the Daz forearm's axis, while
  Rigify's hand stays on its ORG forearm's axis (elbow to wrist). On Genesis 9 as sent the two axes meet at the wrist;
  once a shape moves the elbow and the wrist apart from the Daz forearm's axis, the twist carries the wrist round while
  Rigify's hand stays put, and the Daz hand moves on its forearm: 0.1-0.2 cm on the synthetic person with straight
  arms, 1.1-1.3 cm with its elbows bent 2 cm (the negative control). Since 0.4.0 both Copy Rotation constraints use
  custom space `ORG-forearm.<s>` with mix Before, so the twist turns about the Rigify forearm's axis and the Daz hand
  keeps its place on its forearm; `_Matcher` takes the twist back in that space too (a rig made before 0.4.0 keeps the
  old constraints and the old measure). Genesis 9's own checks are unchanged: 10.4 at FK 1.2e-4 cm, 14.2's
  `rigify_pose1_as_daz`, 14.1's shirt on the rig (runs below, 2026-12-11).
- Rigify's `generate` fails on a limb that is straight to rounding ("zero length vectors" in `Vector.angle`, choosing
  the IK pole). The synthetic person bends its elbows (-2 cm) and knees (1 cm) for it (`synth.PERSON_BENDS`); Genesis
  9's limbs are bent.
- Generated again in place (`rigify_rig.rebuild`, the same object, its metarig built anew from the Daz bones) against a
  rig `add_rigify` makes for the same figure: the Ferry helpers and the rig's world matrix within 2.7e-5 cm over 8
  seeds; Rigify's own foot bones (`ORG-foot`, `MCH-foot_roll`, `MCH-thigh_ik_target`) 0.034 degrees turned and their
  heads up to 5e-4 cm apart with 3 of the 8 (the metarigs the same to 1e-6 degrees, also with the rig's transform reset
  before generating; cause not found). The Daz bones follow the helpers.
- Genesis 8, 8.1 and 3 (root plan item 106, six base figures, `check_rigify_older.py`, `test_rigify_older_synth.py`):
  - A limb's turn cut into its Bend bone (two axes) and Twist bone (one): with the Bend bone's angles worked out from the
    limb's in closed form and the Twist bone given the limb's whole turn in world space, all vertices are within 0.0009 cm
    at FK. The Twist bone's axis is 0.2 to 1 degree beside the Bend bone's; leaving that out moves the skin up to 1 cm
    where the upper arm's middle angle nears 90 degrees.
  - Within half a degree of 90 there two sets of Daz angles give one turn, and only Daz's own say which. A helper's
    custom property (`dbb_side`), keyed where it changes, carries it; the rig alone takes the nearer one.
  - Legs: a man's knee rests 0.1 cm behind the line from hip to ankle and the IK bends it backwards. A Limit Rotation
    at the top of `MCH-shin_ik`'s stack gives a start bend (1 to 45 degrees did the same; 5 is used); at rest at IK the
    knees then come 0.19 to 0.25 cm forward. Women's knees need none.
  - Daz's knee and elbow axes are 0.3 to 1 degree from square to the lower bone, Rigify's hinge is square: with both
    joints in place the limb is turned about its length by that times tan(bend / 2), 3.2 degrees at most (bend 150).
    A knee bent the wrong way, or its own side bend and twist, has no counterpart at IK.
  - Euler angles read back at a middle angle of exactly 90 degrees come out on the other outer axis
    (`rotation.channels_near` keeps the bone's own first channel now). Blender's drivers read [30, -90, 0] there for
    [0, -90, 30], so a corrective shape driven by that axis may be off at that one angle.
  - A set of 6 figures, 35 frames each: 12 to 18 s to convert the keys. Into Daz and back (20261229-061542-RigBack): a
    pose made at IK and the baked keys within 0.0005 cm at every vertex.
- Results on the synthetic person (8 seeds, 5.3.1; 2122 on 5.2.5 too): an animation baked onto the Daz bones and
  converted back matches the baked one within 2.4e-4 to 5.9e-4 cm at every frame (10.4's FK measure: head, tail and a
  point along X of every Daz bone), a pose alone 2.1e-4 to 3.9e-4 cm; against the figure before applying (the shape on
  helpers) up to 1.8e-3 cm, which is the helper's float32 drift (see "Daz: shape (`/Actor`) controls").
- Runs: `check_rigify_anim_g9.py` on 20261207-012608-Anim (10.1's package); results `rigify-anim-check-*.json` there.
  17.4: 14.2 on 20261208-231119-Pose, 9.1's Daz check 20261209-000017-Sliders, 10.2's 20261209-000219-AnimToDaz.
  21.2b's twist: 10.4 on 20261208-231458-Anim, 14.2 on 20261208-231119-Pose, 14.1 on 20261209-000637-Attach.

## Motion files: Blender's BVH and FBX importers (Blender 5.2.6 and 5.3.1, plan item 27, `tests/blender/test_retarget_synth.py`)

- `import_anim.bvh` (`rotate_mode="NATIVE"`) reproduces BVH's own meaning: each imported bone's world rotation relative
  to its rest is the BVH joint's global rotation, so a retarget can read world rotations off the imported armature
  instead of parsing the file (within 6e-5 degrees of an independent computation from the BVH data).
- `frame_start` puts the file's first frame at that scene frame.
- `use_fps_scale=True` re-times the keys by the scene's fps times the file's frame time. Blender's own BVH exporter
  writes `Frame Time: 0.033333` at 30 fps, so a re-imported motion drifts by 1e-5 of its length: 0.025 degrees on a
  round trip by frame 24. Load Motion (`motion.load_motion`) imports with `use_fps_scale=False` and
  `update_scene_fps=True`, takes the file's fps from what the importer set, puts the scene's fps back and samples the
  source at the rate file fps / scene fps, taken as exactly 1 within 1e-4.
- `export_anim.bvh` writes Blender's axes (Z up) and has no axis option; imported again with the default axes (Y up)
  the motion lies turned 90 degrees about X. `motion.Setup` turns a source to the nearest of the 24 quarter turns when
  the measured turn is within 25 degrees of it, which takes this back exactly.
- `wm.fbx_import` (ufbx) sets the scene's fps to the file's (Load Motion puts it back). The keys of an FBX Blender's
  exporter wrote come in one frame later (frames 2-25 for 1-24). Without a skinned mesh the armature's rest is the
  pose the file was exported at, not the bind pose (Load Motion warns: Mixamo's downloads without skin); with a mesh
  skinned to every bone the bind pose is right and the motion matches the BVH's within 7e-5 degrees.
- `Quaternion.angle` (an `acos` of w in single precision) reads 0 below about 0.04 degrees; the tests measure angles
  as 2·atan2(|xyz|, |w|).
- A driver variable of type Transform Channel on a bone depends on that bone's whole pose (`BONE_DONE`), in every
  space. When it drives a channel of an ancestor (Genesis 8 Female: `lMetatarsals` Y = `lToe` Y, clamped at 20
  degrees, `lToe` hanging from it), Blender logs a dependency cycle and posed the ancestor before its driver ran: the
  channel is right, its pose matrix one evaluation behind (in playback the previous frame's toe), in `LOCAL_SPACE` and
  `TRANSFORM_SPACE` alike (5.3.1, 2026-12-17: 5.7-28.6 degrees, gone after a second evaluation). A Single Property
  variable on `pose.bones["lToe"].rotation_euler[i]` depends on the toe's channels only and is in time; the importer
  makes such variables read the channel (`importer.read_channels_below`, `tests/blender/test_driver_reads_synth.py`).
  A cycle through a bone whose own channels a driver sets from a bone below the ancestor stays (not in Genesis 9 or
  8). The depsgraph writes the warning to the process's stdout/stderr, where a script catches it with `os.dup2`; on
  the cube figure the cycle was logged without the lag showing (which side goes first is Blender's choice).
- Genesis 9's eyes: the slider parts' Copy Rotation adds a constant 3 degrees to `l_eye` and `r_eye` even with no
  slider sent; a key computed from a pose without it ends 3 degrees off. The bones whose formulas turn them partly
  (Genesis 9's twist bones about the limb, the pectorals, the eyelids; Genesis 8's metatarsals) keep their other
  channels free. Settling the keys against both (`motion._settle`) takes at most 4 evaluations per frame on Genesis 8's
  toes (Broyden's estimate of how a toe and the metatarsal it moves respond) and 2 on Genesis 9's own animation; what
  is left is about 4e-7 radians, the pose matrices' single precision.

## Mailbox and one-click send (DS 6.26, plan item 7, `tests/daz/probe_*.dsa`, `accept link`)

- A `DzTimer` fires only while its script runs: after the script returns it never fires again. A script that never
  returns can poll (`processEvents()` plus `sleep(20)`: 409 rounds in 12 s, worst gap 58 ms, other scripts still run
  from it), but it holds the menu action. Daz's automatic loading therefore needs the C++ plugin.
- Temp folders: `App.getTempPath()` is the instance's own (`%APPDATA%\DAZ 3D\Studio6 [Bx<Name>]\temp`);
  `new DzDir(App.getHomePath()).tempPath()` is `%TEMP%`, the same folder Python's `tempfile.gettempdir()` gives in
  Blender (`tempPath()` is not static: `DzDir.tempPath()` is a TypeError). `DzProcess.systemEnvironment` lists the
  environment (`NAME=value`).
- A rename is not an exclusive claim on Windows: two renames of one file both succeed in most trials (Python
  `os.rename`, C++ `MoveFileExW`; `DzDir.rename` was not measured but goes the same way). Mailbox 0.2 claims and
  withdraws by creating `<id>.claim` exclusively; in DAZ Script `DzFile.open(0x0040 | DzFile.WriteOnly)`
  (`QIODevice::NewOnly`) does it (`tests/daz/link_g9.dsa` step `claimMarker`).
  `new Date(new DzFileInfo(path).lastModified())` gives the file time (the 24-hour limit works on it).
- `DzScript.execute()` gives no return value (see above), so tests call `dbb_link.js` (`sendPackage`,
  `loadOffered`) for states and read the menu scripts' effects from the mailbox (requests gone, reply files).
- Live round trip (run 20261205-054158-LinkG9): Send to Blender with export 11-13 s (Blender's import 1.0 s by its
  reply), Load from Blender of a pending package 0.26-0.37 s. Headless Blender never listens by itself
  (`link.start` writes the presence, no timer): `tests/blender/link_g9.py` polls with `refresh_presence` and
  `handle_next`.
- The default mailbox is in the user's home folder since root plan item 69 (`spec\MAILBOX.md` M1), found through
  `USERPROFILE` by every program, `dbb_link.js` included (without the variable, `new DzDir(App.getHomePath()).homePath()`
  gives the same folder: `accept link`'s `fallback_in_home`). The Claude app's package virtualization covers `AppData`,
  `%TEMP%` with it, not the home folder.

### The Daz plugin (`daz\plugin`, DS6 SDK)

- One plugin for both sides since root plan item 70, `dsp_Ropeway.dll`.
- Build: `cargo xtask build-daz-plugin --sdk "<SDK>"` (VS 2026, Qt 6.10.3 devkit; writes
  `build\daz-plugin\Release\dsp_Ropeway.dll` and runs the C++ tests). The user installed the SDK
  with DAZ Install Manager into the Public content library: `C:\Users\Public\Documents\My DAZ 3D Library\Daz Studio
  6.26+ BETA SDK Latest` (SDK 6.26.2026.27900; `docs\DAZScript\` there is the DAZ Script API reference). Read only,
  never copied into the repository. The SDK's own CMakeLists wants Qt WebEngine, 3D, Multimedia and more; ours uses
  only `include\`, `x64\lib\dzcore.lib`, `dzsdkmemory.lib` and `include\dzsdkmemorydefines.cpp`.
- Its mailbox is the Rust static library `crates\mailbox-c` (root plan item 69; plan item 28 made the first one
  here): the crate `mailbox` with `serde_json` behind a plain C interface, `catch_unwind` in every
  export (since Rust 1.81 a panic crossing `extern "C"` ends the process, Daz with it), wrapped for Qt by
  `qt/RopewayMailbox.h`. `mailbox-c.cmake` has cargo build it into the build folder and links the system libraries rustc
  lists for the standard library, without its `msvcrt`. The DLL is 738,304 bytes (the last two separate ones 665,600 and
  709,120; 108,032 and 177,152 before the Rust mailbox); it exports the same three functions as they did and besides Daz's,
  Qt's and the C runtime's imports `bcryptprimitives.dll`, `ntdll.dll`, `USERENV.dll` and
  `api-ms-win-core-synch-l1-2-0.dll`. One MSVC binary cannot link two Rust static libraries (rust-lang/rust#143931,
  open 2026-12-17): the DLL links only this one.
- Install (asked in chat every time, root AGENTS.md): an elevated copy into `C:\Program Files\DAZ 3D\DAZStudio6\plugins`
  (the user clicks UAC), with no Daz running; then compare hashes with the build. Every Daz instance, the user's real
  one included, loads it.
- It always listens for AI tool calls; for packages (`inbox/daz`) only while it finds `Load from Blender.dsa`:
  `ROPEWAY_SCRIPTS` (a folder) when set, else `Scripts/Ropeway/Load from Blender.dsa` in the
  content directories. Its one presence `daz-<pid>.json` lists `import_package` only then. `ROPEWAY_LISTEN=0`
  stops both.
- `daz-run` here sets the scripts variables to the repository's scripts for a job with `"plugin": true`, else to a
  missing folder with `ROPEWAY_LISTEN` 0, so other tests are not raced; `accept daz-check link-g9` checks Daz saw them.
- Its log lines start with `Ropeway: ` (plugin ... started, listening on, loading request, request ... done, stopped
  listening). It skips a tick while a modal dialog or popup is open, the busy cursor shows, or a render runs.
- Live test with the plugin: `cargo xtask accept link --plugin` (refuses to start unless the installed DLL is the
  build); after Daz closed it checks the copied `daz-log.txt` and that the plugin's presence is gone.
- Menu items (plan item 11.1): `DbbSendToBlenderAction` and `DbbLoadFromBlenderAction` (group "Bridges", default menu
  `&File/Send To`) find their script as the plugin does and run it. Under `-noPrompt` Daz quits when any dialog
  opens, so with prompts off they only log ("... was not found ...", "prompts are off (-noPrompt), so ... was not
  run"): `accept menu` triggers them before and after mapping a content directory for the session and reads
  those lines. Clicking them with prompts on (the dialogs) is not covered by a test.
- A script's dialog and progress window (root plan item 80, 2026-12-24, `tests/daz/send_dialog.dsa` and
  `send_dialog_shown.dsa`):
  - Under `-noPrompt` `show()` ends Daz like `exec()`, and `startProgress()` does nothing (`progressIsActive()` stays
    false; the background progress works). A dialog that is never shown still answers `checked`, `enabled` and `hidden`,
    sends its signals, and `grab()` draws it; its size is not worked out anew.
  - On the screen, `adjustSize()` right after a widget was hidden keeps the old size; `processEvents()` before it helps.
  - The window's Cancel, pressed by hand (UI Automation): `progressIsCancelled()` is true from then until
    `finishProgress()`, and `progressIsActive()` stays true. `cancelProgress()` is not the same: afterwards
    `progressIsCancelled()` is false and `progressIsActive()` true.
  - `connect()`, `processEvents()` and the progress functions work from a module loaded with `require()`.
- A job with `"scripts": "content"` makes `daz-run` leave the scripts variables unset, so the plugin and the menu items
  look in the content directories (the menu check and the release acceptance map their own temporary one).
- Those runs need the real content directories free of Ferry's scripts: an isolated instance lists the real ones and
  `findFile` returns the first copy, so a real install shadows the mapped one. Since 2026-12-07 Ferry is installed in
  the user's real setup (approved in chat; scripts in `ContentDir0`, record in `%LOCALAPPDATA%\Ferry\install.json`):
  0.1.0 at 07:33, upgraded to 0.2.0 at 20:12 by running `install.cmd --yes` over it outside the app package (the
  0.1.0 scripts were checked unchanged against the record first, since install overwrites them; the DLL was already
  the release's, so no UAC). `xtask/src/accept/transfer/real_daz.rs` looks in the `ContentDir<n>` registry values and the
  installer's record (`%USERPROFILE%\.ropeway\install.json` since root plan item 72); `accept menu`, `accept link
  --installed` and `accept install` (without `--no-daz`) exit 2 with that message before starting anything. Runs with `ROPEWAY_SCRIPTS` (`accept link` without
  `--installed`, `daz-run` by default) are not affected: the plugin takes the variable first.
- `App.getContentMgr().addContentDirectory(dir, false)` returned `false` in DS 6.26 (run 20261207-072034-MenuActions)
  although the folder was mapped: `findFile()` found the script in it and both menu items ran from there. Judge a
  mapping by `findFile()`, not by the return value.
- The elevated copy into `plugins` from Claude Code (`Start-Process ... -Verb RunAs`) was refused by the auto mode
  permission check on 2026-12-07, before any UAC prompt; when that happens the user runs the copy themselves.
- The one-click item (plan item 12.1) `DbbQuickSendToBlenderAction` runs `Send to Blender.dsa` with `{quick: true}`;
  `accept menu` does not trigger it (under `-noPrompt` it only logs, like the other two). Its quiet path is
  proven by `accept link --quick` (Daz did not exit, no `MessageBox::` line) and the detectors by
  `accept quick-dialog`; the item itself (text, menu, finding the script) by `tests/daz/quick_action.dsa`
  (run 20261207-200809-QuickAction). Passing `{quick: true}` from C++ (`DzScript::execute(QVariantList)`) is not
  covered: the same call with a map of strings is (the plugin hands each request to Load from Blender.dsa that way,
  `accept link --plugin`), the boolean is not; if Daz hands the script no `quick === true`, the item falls back
  to the options dialog.
- Content directories in packages (plan item 12.2): an isolated instance lists the user's real content directories,
  so every live test that exports passes `contentDirs` of its own (folders under `work/`), and
  `tests/blender/link_g9.py` stops before Send to Daz if a package lists anything outside `work/`.
  `tests/blender/_ext.py` refuses any export write outside `work/` and the temp folder in every Blender test.

### The release installed and removed (plan item 11; `accept install` since root plan item 72, `accept release` before)

- Everything is redirected into `work/install-runs/<run>/`: `ropeway install --home --content-dir --daz-plugins`
  (`install.cmd --data ...` up to 0.4.0) and `BLENDER_USER_RESOURCES=<run>\blender`, which the installer's test mode splits into one profile per version
  (`<run>\blender\5.2`, `...\5.3`). The installer refuses a step whose location is not redirected.
- `BLENDER_USER_RESOURCES` must name a folder that exists before Blender starts (measured 2026-12-08, Blender 5.2.5
  and 5.3.0): while it is missing, Blender loads the user's real preferences (their enabled add-ons, here the real
  profile's `dbb_bridge` and `dazblender_mcp`) although `user_resource()` and the `user_default` repository point
  into the missing folder; installing and enabling there then fails on 5.3 ("Repo module ... not a sub-module!").
  With an existing empty folder the preferences are the factory ones. The installer's test mode and
  `cargo xtask blender-run` create the folder first; `--factory-startup` also keeps the real preferences out.
- Blender with the installed extension: `cargo xtask blender-run` with `ROPEWAY_BLENDER_PROFILES=<run>\blender` uses that
  profile and starts without `--factory-startup` (the installer's preferences enable the extension), and sets
  `ROPEWAY_TEST_INSTALLED=1`: `tests/blender/_ext.py` then enables the installed copy instead of assembling the
  repository's, and every test refuses an extension loaded from anywhere but the profile.
- Daz with the installed scripts: `accept link --installed <content dir> --profiles <run>\blender` maps the
  content directory for the session (no `ROPEWAY_SCRIPTS`), so the plugin listens with the installed
  `Load from Blender.dsa`; the Daz instance still loads the DLL from Program Files, so that one must be the release's.
  That mapped folder is under `work/`, so `accept daz-check link-g9`'s "no content directory under work/" check exempts
  the job's `content` folder only (any other folder under `work/` still fails it).
- An upgrade (plan item 24, release run 20261211-124236, Blender 5.2.5 and 5.3.1): 0.4.0's `install.cmd` over 0.3.0
  (`blender --command extension install-file -r user_default -e` with the newer zip) replaces the extension in place:
  one copy per profile, enabled, its add-on preferences (a content directory set, "Listen for Daz Studio" off) kept.
  The scripts are copied over the old ones; a file only the older release had would stay, and the record would no
  longer list it (`install_scripts`; Ferry 22).

### Two extensions with the same operators, and an update while Blender runs (root plan item 71, `test_update_synth.py`)

Measured 2026-12-23 in Blender 5.2.6 and 5.3.1, with the extensions `dbb_bridge` and `ropeway`:

- Two enabled add-ons that register a class with the same operator id: the one enabled later silently replaces the
  other's class; disabling the first one afterwards raises "missing bl_rna", and a restart mends it. So `ropeway`
  looks for the two it replaced before it registers. The order at start-up is the preferences' order: an old extension
  enabled after `ropeway` takes the operators without an error until the next start, when `ropeway` finds it and is idle.
- An exception in `register()` at start-up makes `addon_utils.enable(default_set=True)` take the add-on and its
  preferences out: an extension that must wait for the user stays enabled and says so in a panel.
- Preferences belong to the extension id: a new id starts with the defaults, and an old add-on's values can only be read
  while its `AddonPreferences` class is registered. `extension_path_user` belongs to the id too.
- Installing a newer zip while Blender runs replaces the files although the `.pyd` is loaded (the old folder is moved
  into `.~stale~`), but importing the module again gives the one already loaded, without an error: its `BUILD` differs
  from the file beside it (`dbb_format.build`). After a restart the new one is loaded.
- One compiled module or two (measured before the merge, first import in Blender's Python): `mailbox.pyd` 698,368 bytes
  and about 1.5 ms, `dbb_format.pyd` 4,200,448 bytes and about 13.5 ms with the mailbox core already in it. Hence one.

## Daz: rendering with Iray from a script (DS 6.26, `tests/daz/probe_render.dsa`, `tests/daz/render_compare.dsa`)

- The user's Daz is localized: property labels and enum item texts are Chinese. Find properties by `getName()` and
  set enums by index.
- Render settings live in two render elements of the render manager: "General Render" (`DzRenderOptionsHelper`:
  Dimension Preset, Pixel Size (`DzInt2Property`), Aspect Ratio, Constrain Proportions, Render Type, Render Target,
  Auto Headlamp (0 Never, 1 When no lights), Render Style, ...) and "NVIDIA Iray Render Options"
  (`DzIrayPropertyHolder`: Render Mode, Min/Max Samples, Max Time, Rendering Quality Enable, Post Denoiser Enable,
  Pixel Filter, ...).
- Environment and tone mapping are scene nodes in DS6, not render options: `Scene.addNode(new DzEnvironmentNode())`
  and `new DzTonemapperNode()` (the UI actions are `DzNewEnvironmentNodeAction`, `DzNewTonemapperNodeAction`).
  Environment Mode items: 0 Dome and Scene, 1 Dome Only, 2 Sun-Sky Only, 3 Scene Only. Environment Map is a
  `DzFloatProperty`: `setMap(App.getImageMgr().getImage(path))`. A scene Daz has not rendered may have neither node
  yet (the AI tools, 2026-12-09: no environment and no tone mapper in its package; its `set_environment` then made
  only the environment node, and since its local commit c60bf08 makes the tone mapper node, Tonemapper Options, too):
  the exporter writes none, with no warning (a warning would end
  every one-click send from a new scene in a report dialog; `tests/daz/export_no_env.dsa`).
- Size: set `App.getRenderMgr().getRenderOptions().imageSize = new Size(w, h)` with General Render's "Constrain
  Proportions" false: a 1-sample Iray render through the manager's own options came out at that size, and General
  Render's "Pixel Size" followed (2026-12-10, `tests/daz/probe_camera_load.dsa` step render_size_2). Its own setters do
  not work: `setValue(new Point(w, h))` makes it 1 x 1 (rendered 1 x 1), `setInt2Value(new DzInt2(w, h))` changes
  nothing there. (Plan item 5 wrote the opposite, that imageSize alone was ignored; its renders passed because its
  `setImageSize` ends by setting imageSize.) `opts.aspect` and `aspectWidth` are read only. Set
  `opts.renderViewport = false`.
- Camera: `opts.camera` alone is ignored; also
  `MainWindow.getViewportMgr().getActiveViewport().get3DViewport().setCamera(cam)`.
- `App.getRenderMgr().doRender(opts)` with Render Target "Direct to File" returns when the file is written. Iray used
  the RTX 5070 (CUDA) plus CPU: 400 samples at 512x512 took 4 to 8 s per image.
- A linear tone mapper: Burn Highlights 1, Crush Blacks 0, Vignetting 0, Saturation 1, Gamma 2.2; the image is then
  linear. At Film ISO 0 the scale is about 2.0e4 x cm2 Factor whatever the shutter and f-stop: cm2 Factor 5e-5 maps
  dome radiance 0.75 to 0.7514 (8-bit 224); `render_compare.dsa` measures this with `"calibrate": true` in the job
  (64x64 renders of the dome). See "Lights and environment" for ISO above 0 and tone mapping off.
- Iray MDL sources (read only): `C:\Program Files\DAZ 3D\DAZStudio6\shaders\iray\daz_3d\`. What
  `crates/dbb-format/src/material.rs` takes from them: Uber's volume absorption is -ln(Transmitted Color) / distance
  and its scattering SSS Amount (chromatic mode: SSS Color) / distance, anisotropy SSS Direction; PBRSkin scatters
  -ln(SSS Color) / distance with its distances times 0.01 (cm to m); Uber's diffuse weight is 1 - translucency weight
  (Scatter Only) or (1 - weight) times the base intensity (Scatter & Transmit).
- `accept make-job render` cases: `g9-laura` (Genesis 9 + Laura G9 All MAT) and `g3f-genevieve7` (Genesis 3 Female +
  Genevieve 7 All Maps, in place of a Genesis 8 character: history.md "已答复" 6). Every case is rendered at base
  resolution, with a uniform dome (`uniform.hdr`, radiance 0.75) and no headlamp; shots: body (50 mm), face and eyes
  (85 mm), with Daz cameras that `render_compare.py` rebuilds in Blender.
- Blender side: Iray PNGs are decoded with gamma 2.2, Blender PNGs as sRGB (Standard view transform); each renderer's
  pixels are divided by its own dome brightness from the body shot (the close-ups show no background). Region masks
  come from a one-sample render with an emission ID per material (BOX filter, EXR). Cycles needs 64 transparent
  bounces for stacked eyelash cards. EEVEE has no ray-traced occlusion: occluded surfaces (lashes, eye sockets) come
  out up to ~2.2x brighter than in Iray with correct materials, and a refractive cornea glows in EEVEE (7 to 26x)
  rather than turning dark. (Plan item 5, EEVEE without ray tracing; with it, see the next section.)

## Iray materials in Blender (DS 6.26, Blender 5.2.5 and 5.3.1, plan item 18, `tests/blender/render_compare.py`)

- Swatches (`accept make-job render --set swatches`) separate what the recipe gets wrong: renders with every specular
  layer off (nospec) and with the volume made absorbing (notrans) next to the full one; each renderer's pixels over its
  own dome. Numbers are Blender over Iray, Cycles/EEVEE.
- Iray's bump scales with the map's pixel size: two stripe maps of 128 and 512 pixels over the same plate differed
  3.35x (pixel sizes 4x); Blender's Bump node does not. Value x 2 x pixel size as the Bump distance matched both
  (0.90/1.06 and 0.95/0.95; the old fixed distance 0.64 and 2.17).
- Iray layers a custom-curve specular layer (Uber glossy layer and top coat, PBRSkin dual lobe and top coat) darker
  over its base than Blender's Principled layering: about 0.05 x weight x F90 more per pass (Uber; against Blender's
  multiscatter GGX 0.054), PBRSkin's dual lobe 0.072 and top coat 0.055 (fitted on its four specular swatches
  together). Iray Uber's dual lobe, where the diffuse is the layer, showed none. `material.rs` LAYER_DARKENING.
- Iray Uber's dual lobe: the swatch (lobe 1 roughness 0.2, lobe 2 0.6, ratio 0.25) reflects like a mostly smooth
  layer at normal incidence (+0.0186 of the dome) and at grazing angles (+0.05, +0.10): lobe 1 holds 0.75, so the
  ratio is lobe 2's share, against the reading of `add_dual_lobe_specular` in the MDL. One Principled BSDF with the
  weighted roughness 0.5 reflected 0.80 of Iray's specular, 0.3 1.14; two lobes 1.03.
- PBRSkin's specular occlusion: Specular Occusion Facing and Specular Occlusion Grazing are blended from 1 by the
  Ambient Occlusion Weight's map; without a map the swatch is fully occluded (facing 0.6, grazing 0.1: Iray's
  specular stays near 0 even at grazing angles, -0.014 of the dome in the last bin).
- Principled BSDF: F90 is 1 whatever Specular IOR Level, so a layer with F90 below 1 is a second Principled BSDF
  mixed by weight x F90. Specular IOR Level's `default_value` is clamped to the socket's hard maximum 1; a linked
  value is not (the importer links a Value node above it). Boolean sockets (Thin Wall) have no `hard_max`.
- Material Output Thickness unlinked means "from the object's size"; linked to 0 (with `thickness_mode` SLAB) EEVEE
  treats the surface as one interface. G9's eyes in EEVEE 1.67 -> 1.22 with that and ray tracing on.
- Under a specular layer Cycles' random walk loses more of a subsurface base than of a diffuse one: a level 0.5
  layer took 4.2 % more off a subsurface base than off a diffuse one, as if the light crossed the layer twice (in and
  out); EEVEE treats subsurface like diffuse. One
  Base Color cannot match Iray in both engines for translucent skin under a specular layer: the recipe follows
  Cycles, and EEVEE's specular part of the translucent PBRSkin swatches is 1.16-1.52 of Iray's (their whole
  brightness 0.97-1.01).
- Thin SSS slabs: Cycles shows PBRSkin slabs of 3 mm and 10 mm at 0.80-0.82 of Iray even with the volume absorbing
  (notrans), where spheres of the same material are at 0.99. Not geometry: Cycles' random walk gives the same 82 % of
  a diffuse surface's brightness (base 0.2) on a sphere and on a box. Cause not found; the full slabs are 0.90
  (3 mm) and 0.86 (10 mm). Ears pass: their radius is tinted by the Translucency Color (`_mean_free_path`), without
  it Genevieve 7's ears were 1.43 and bluish.
- Iray's Translucency Color tints light entering and leaving the volume; Cycles' random walk takes the albedo from
  the Base Color whatever the radius, so scaling each channel's radius by the colour keeps thick parts and darkens
  thin ones per channel.
- EEVEE lashes with ray tracing on: G9 1.67, Genevieve 7 1.96 (Cycles 1.05, 1.22). With the lash specular layer off
  1.67 -> 0.95 (G9): EEVEE's reflection on thin cutout cards is not occluded. Ray tracing screen trace thickness 1.0
  (default 0.2) and `use_fast_gi` on changed nothing (same to 3 digits). An EEVEE-only output (Material Output
  target EEVEE) mixing the lash shader towards black by an Ambient Occlusion node (the black part cut out with the
  same alpha): AO^2 over 0.3 m G9 1.37, Genevieve 7 1.66, the same 1.66 over 0.1 m (EEVEE's AO is screen space and
  stops growing; a first try whose black part was not cut out gave G9 1.31 by darkening the lash cards' holes). In
  Cycles the lash's specular part is about a quarter of EEVEE's (Genevieve 7: about 0.27 against 1.0 of Iray):
  reflection rays from a lash mostly hit the other stacked lash cards, which EEVEE cannot trace. (An experiment
  around render_compare.py, 2026-12-09; the importer does not do this.)

## Cameras (DS 6.26, Blender 5.2.5 and 5.3.1, plan item 19.1, `tests/daz/probe_cameras.dsa`, `tests/daz/camera_compare.dsa`)

- Properties, found by name (`findProperty`; labels differ): `Perspective` (bool, keyable), `Frame Width` (mm, not
  keyable), `Focal Length` (mm, keyable), `DOF` (bool, labelled Depth of Field, not keyable), `Depth of Field` (the
  focal distance in cm, labelled Focal Distance, keyable), `Aperature` (sic; the F/Stop, keyable), `Lens Shift X/Y`
  (mm, not keyable), `Aperture Blades`, `Aperture Blade Rotation`, `Local Dimensions` (labelled Use Local
  Dimensions), `Pixel Size` (hidden). No clipping properties. `aimAt(DzVec3)` aims the camera and sets its focal
  distance to the target's. A new `DzBasicCamera` has Pixel Size 1800 x 1200.
- `DzInt2Property` (Pixel Size, the camera's and the render settings'): `getInt2Value()` reads both values;
  `getValue()` and `getValue(0)`/`getValue(1)` read their mean (the render settings read 811 for 770 x 852);
  `setValue(n)` sets both; `setInt2Value(...)` with a Point, a Size, two numbers or an array is refused ("Passing
  incompatible arguments to C++ functions"); `setValue(Point)` gave 1 x 1. A camera's own Pixel Size takes
  `setInt2Value(new DzInt2(w, h))` with its Constrain Proportions off (640 x 360; 19.3, `DzInt2` exists in DS 6.26).
  The render settings' size is `App.getRenderMgr().getRenderOptions().imageSize` (set it there: "Daz: rendering with
  Iray from a script").
- Iray renders a camera with Local Dimensions at its own Pixel Size, any other at the render settings' size.
- The view (Iray renders of 60 markers scattered at random; a regular grid let a shifted image match one spacing off):
  `getWSTransform()` places the camera, looking down -Z with +Y up; Frame Width is the image height for landscape,
  portrait and square images (median 0.03 px). Lens Shift moves the image right/up by
  `focal/20 − frame_width/2160` frame mm per mm (35/50/85 mm: 1.7333, 2.4833, 4.2333 with a 36 mm frame; 2.4889 at
  50 mm with 24 mm), the same in X and Y and for every aspect; it does not move an orthographic camera's image (0.06
  px). Orthographic: the view is `34 × focal_distance / focal_length` cm tall whatever the Frame Width and aspect.
- Depth of field: with the PNG's gamma 2.2 undone the markers' light adds up (sums 62.8, 63.2, 62.9 sharp and blurred);
  from the variance of a blurred marker less the sharp one's (a disk of diameter D: D²/8), the blur is a thin lens's
  at F/Stop / 9.43 if the image plane were at the focus distance's conjugate, F/Stop / 10.0 with Cycles' model (image
  plane at the focal length, factor (s − f) / s = 0.943 at 85 mm focused at 150 cm). Cycles with `aperture_fstop =
  F/Stop / 10` matches Iray's blur diameters within 1% (f/16, f/32; 100, 250, 400 cm).
- Iray vs Cycles through the imported cameras (`tests/blender/camera_compare.py`, 32 shots and frames): marker
  centroids within 0.78 px (median 0.01–0.11 px). Two markers that touch in one render and not the other (the
  renderers' anti-aliasing differs) make one blob against two: compare pairs of about the same size.
- Blender: shift is in units of the sensor-fit dimension (the image height with Vertical fit), positive moving the view
  (so the image) the other way from Daz's. Sensor fit Auto fits the longer side to `sensor_width`: with
  `sensor_width = frame_width` it is right on portrait images and wrong on landscape ones (329 px off in the synthetic
  test). `world_to_camera_view` and object matrices are single precision: the synthetic projection check agrees with
  Daz's model to 7e-4 px on 800 px images, not 1e-6.
- In this DAZ Script engine `rec.list = []; rec.list.push(x)` inside a `step()` closure failed with "Cannot call
  method 'push' of null" (tests/daz/link_camera.dsa); building a local array and assigning it works.

## Daz: shape (`/Actor`) controls (DS 6.26, Blender 5.2.5 and 5.3.1, plan item 21.0)

- The user's library gives Genesis 9 64 numeric properties under `/Actor` (`tests/daz/probe_shape_controls.dsa`, run
  20261210-232947-Shape; on the figure node, one on a morph; none hidden): 31 `/Actor/Head/Face`, 8
  `/Actor/Full Body/People`, 6 `/Actor/Head/People`, 5 each `/Actor/People/Feminine` and `Masculine`, 4 Hands, 3
  Feet, 1 Chest, 1 Head/Base. 30 move nothing on Genesis 9's own mesh or bones (the eyelash and toon-eye shapes: they
  act on fitted figures). Of the 34 that do, each dialled alone 0 -> 0.5 -> 1 at rest:
  - joint centres and end points move together (24 controls: the characters Ty, Matt, Laura, Kat, Fabrice, Amala, Base
    Feminine/Masculine, Base Anime M/F, their Head and Body parts; up to 138 bones, up to 16.4 cm);
  - `general_scale` of bones (28 controls, up to 112 bones; the 9 Proportion size controls (head, chest, palm, hands and feet, both or one side) only
    scale, 6-40 bones up to 1.5); no per-axis scale, no orientation change anywhere;
  - the figure's own scale (13 controls, -0.085 to +0.06) and one bone's Y translation (8 controls);
  - centres, end points and every channel are linear in the control (0 at 1e-3); vertices are not where a control both
    morphs and scales (up to 0.83 cm, Base Anime Feminine): the morph offsets scale with the bones, a product of two
    linear parts, which shape keys under scaled Blender bones give by themselves. Without scale, linear to 1e-4 cm.
- Blender bones inherit scale, Daz's do not (see "inherits_scale" above): posing each Blender bone with its own Daz
  scale divided by its parent's (all uniform) puts Genesis 9 within 0.0001 cm of Daz at rest for the five Proportion
  controls checked (head, chest, palm, hand and foot size), with dual-quaternion and with linear blend skinning alike, including the 670-3195 vertices that blend bones
  of different scales; each bone its own scale under Blender's inheritance is 37.2 cm off (Proportion Head Size)
  (`tests/daz/probe_shape_scale.dsa` run 20261210-233348-ShapeScale, `tests/blender/check_shape_scale.py`). Posed,
  bones of different scales hit the dual-quaternion difference above (0.51 cm with IK stretch).
- Cost on the bones: Genesis 9's 145 pose bones with location and scale driven by one animated property (870 simple
  expression drivers) play at 972 fps against 1105 without (5.2.5), 923 against 1228 (5.3.1).
- The probe above counted the figure node's properties only. The 21.1 exporter, which also walks the morphs' value
  properties, finds 117 visible shape controls on the same Genesis 9 with Base Shorts and Shirt (33 on the figure
  node, 84 morph values; run 20261211-050145-Shape211) in 17 groups; 35 of them move nothing of Genesis 9 itself and
  stay baked with a warning (the probe's 30 eyelash and toon-eye shapes among them).
- Float32 drift of the figure's scale on a helper (plan item 21.2b's synthetic test): while a Size other than the one
  sent comes from the helper bone at the root (21.1), Blender's single-precision evaluation loses about 2e-7 of it at
  each bone level down the chain: 0.0013 cm at a fingertip of the synthetic person with Size alone and no pose. After
  21.2a's apply the armature object holds the scale and the drift goes; the figure before and after applying differ by
  up to 1.8e-3 cm (8 seeds). 21.2a's test figure (`synth.shape_figure`, shorter chains than the person's hands) stays
  within its 2e-4 cm; on Genesis 9 the drift is inside 21.1's 0.02 cm.
- Bases read the bones at rest (plan item 21.2 live acceptance, run 20261211-113019-Shape212): Genesis 9's eyes turn
  3 degrees about Y at rest (constant offset channels), and the BaseAnime FACS eye morphs multiply the eye's look
  (`facs_bs_EyeLookOutRight` = the eye's Y rotation / 30) by `BaseAnime_head_bs_Head`, a shape control: at Base Anime
  Feminine 0.968 Daz measures `BaseAnime_facs_cbs_EyeLookOutLeft/Right` at 0.0968 in the rest shape. "Apply Shape to
  Rest Pose" that read the bones as 0 gave those bases 0: the rest mesh 0.0042 cm off around the eyes (25 of 1938
  fit samples over 0.001 cm), so Daz's pose update and the shirt's attach at that shape were refused as "another
  rest shape" while every posed check passed (the driver gave the value the base had lost). Reading the offset and
  driven channels at rest: 3.6e-5 cm (`shapes._rest_values`; the synthetic eye turn and LookTall in
  `synth.shape_figure` red without it, 0.043 cm).
- The same morphs in a package without the shape groups (the same run's `pkg-topup-v0`, a 14.3 slider update, which
  rule 26 sends without them): `BaseAnime_head_bs_Head` is a constant there, so the eye morphs are correctives, at 0
  in `update_of`'s samples, 0.0041 cm from the figure imported with the groups (25 samples over). 21.1 refused that
  top-up even without an apply. The fit check now also tries the import's rest shape with its bone-reading morphs
  moved from their `base` to 0 (`importer._corrective_shift`; `test_shape_sliders_synth.py` red without it).
- Pose presets from a shape applied in Blender carry single-precision noise in channels the user never moved:
  `lowerfacerig`/`upperfacerig` translation up to 2e-5 cm at four shapes, -5.0e-4/-6.7e-4 cm at one (back run
  20261211-122221-Shape212b, the same from Blender 5.2 and 5.3). Genesis 9 limits those translations to 0 to 0, so
  the loader warned "outside its limits". The channels are locked and hidden too (asset: `locked`, `visible` false),
  so a double click leaves them at 0, while the loader set the own value unlocked: the face 1.0e-3 cm (vertices)
  from the double click's (not warning alone left it so: run 20261211-122855-Shape212c). The loader now leaves a
  channel its limits keep at most 0.01 (cm or degrees) from the value as a double click does: no own value, no
  correction, no warning (`dbb_import.js` `LIMIT_SLACK`, `heldNear`).

## Blender: keeping Daz's clothing out of the body (root plan item 85, run 20261224-140734-Smooth85)

- A Shrinkwrap modifier (nearest surface point, "Outside", 0.05 cm) after the Armature takes the G9 Base Shirt and
  Shorts in a wide pose from 49 and 61 vertices more than 0.1 cm inside the body to 0, on 5.2.6 and 5.3.1 alike; Daz's
  own smoothing leaves 0 and 11. As subdivided for the viewport 30 and 51 are left of 197 and 109: the points between
  two pushed ones. Corrective Smooth beside it came no closer to Daz's smoothed shape (audit of 2026-12-24).
- **A modifier whose target has a Subdivision modifier makes Blender subdivide the target on the processor** (otherwise
  the graphics card does it while drawing): 60 frames of the dressed figure in a window took 2.3 to 3.5 times as long
  (Solid 1.7 -> 5.9 s, Material Preview 3.8 -> 9.1 s on 5.3.1), without subdivision about 6 ms more per frame. So the
  modifier is on in renders only: 0.3 to 3 % slower. `tests/blender/check_smooth_g9.py --play` measures it.
- What is inside depends on the target's face directions: against a mesh whose faces look inwards (as the generated cube
  figure's do) every point outside counts as inside.

## Daz: mesh smoothing (DS 6.26, plan item 20, `tests/daz/probe_smoothing.dsa`, run 20261210-225218-Smooth)

- G9 Base Shirt and G9 Base Shorts each carry one `DzMeshSmoothModifier` (after their morphs and skin binding):
  Enable Smoothing on, Smoothing Type item 0 (items "Base Shape Matching", "Generic"), Smoothing Iterations 2,
  Interactive Update off, Collision Item Genesis 9, Collision Iterations 3; hidden: Weight 0.5, Secondary Weight -0.5,
  Lock Distance 0.001 cm, Length Influence 0.5, Collision Smoothing Interval 1. A `new DzMeshSmoothModifier()` has the
  same values with no collision item. Property names are not translated (labels are); `getCollisionItem()`,
  `setCollisionItem(node)` and `DzTransferUtility.setAddSmoothModifier(bool)` exist.
- Interactive Update off: `getCachedGeom()` after `forceCacheUpdate` and `processEvents()` is exactly the unsmoothed
  shape (0 cm from Enable Smoothing off); turned on, the smoothed one (rest: up to 0.14 cm; tests/daz/export_graft.dsa's
  pose3: 1.08 cm shirt, 1.39 cm shorts). Iray renders the smoothing either way: renders with Interactive Update off and
  on are the same within the noise (mean 5.9e-7), both 358 channel values away from smoothing off. So anything reading
  the geometry from a script (Ferry's exporter, Diffeomorphic issue #98) misses Daz's smoothing unless it turns
  Interactive Update on.
- What it buys (body vertices more than 0.1 cm inside, as `check_clothing_g9.py` counts): pose3 G9 Base Shirt 49 of
  8038 unsmoothed, 0 smoothed; G9 Base Shorts 61 of 8256, 9; at rest 0/0 and 2/0. A "Daz to Blender" package holds
  the same shapes with Interactive Update on or off (rest shape and skinning; Blender poses it with no smoothing), so
  Daz clothing in Blender shows the unsmoothed counts.
- `DzNode.getPresentation()` gives a `DzPresentation` whose `type` is the content type (`Follower/Wardrobe/Shirt`,
  `Follower/Wardrobe/Pant`); it has no `setType`. The types Daz's own clothing uses (node_library `presentation` of the
  content library's `.dsf`, read only): `Follower/Wardrobe`, `.../Shirt`, `Pant`, `Skirt`, `Dress`, `Full-Body`,
  `Footwear` (and `/Left`, `/Right`), `Shoes`, `Socks`, `Gloves`, `Glove`, `Headwear`, `Outerwear/Top`,
  `Outerwear/Bottom`, `Underwear/Top`, `Underwear/Bottom`.
- The G9 Base Shirt's `.duf` holds the modifier instance (`"url": "#DzMeshSmoothModifier"`, extra
  `studio/modifier/smoothing`) with only the Collision Item channel, `name://@selection:`; the rest comes from its
  `.dsf`.
- Plan item 20's fit (`fit_clothing_g9.dsa`, run 20261210-231949-ClothFit, the 8.4 top and skirt, Daz's settings):
  - `DzTransferUtility.setAddSmoothModifier(true)` adds one modifier; the loader then sets it by property name and
    `setCollisionItem(figure)`; Daz saves it with the wearable and a reloaded asset collides with the new scene's
    Genesis 9. `node.getPresentation().type = "Follower/Wardrobe/Skirt"` sticks and is saved.
  - Vertices more than 0.1 cm inside, smoothed against not: top pose3 0 of 352 against 10, skirt pose3 1 of 544
    against 5 (rest, pose1, pose2: 0 both). The skirt's one is 3.75 cm inside a thigh at mid-thigh, where the leg
    sweeps through the loose skirt; 10 collision iterations (4.09 cm) and the other face group setting (4.04 cm)
    leave it in. The G9 Base Shirt smoothed: 0 in all four.
  - At rest smoothing pulls in the open edges: top 0.26 cm on its upper and lower edge rows, skirt 0.24 cm on its hem;
    rows away from the edges move under 0.002 cm.
  - `setTransferFaceGroups(false)` (keep the mesh's own face group) changes how Daz deforms an item fitted with the
    Dress Loose projection template: 1.09 cm in pose3, 0.16 cm in poses 1 and 2, 0 at rest from the same mesh with
    the figure's face groups. Fitted with the figure's own weights (no template) it changes nothing (under 1e-5 cm).
    With face groups transferred the list still holds the mesh's own group name next to the figure's.
  - The 0.16 cm the top is off where it was modelled (8.4, near the navel) is Genesis 9's `body_bs_Navel_HD3`, at 1
    in the default figure: with it at 0 the fit is 3e-5 cm off (skirt 0.058 -> 1.5e-5 cm). The other navel morphs in
    the default figure are at 0.

## Daz: cameras from Blender (DS 6.26, Blender 5.2.5 and 5.3.1, plan item 19.3, `tests/daz/probe_camera_load.dsa`, `tests/daz/camera_back.dsa`)

- Placing a camera: `setWSPos(new DzVec3(x, y, z))` and `setWSRot(q)` reach the world transform within 3.3e-7, free
  or under a turned, moved parent, animated or not (`getWSTransform(time)` reads any frame). `new DzQuat(a, b, c, d)`
  takes the conjugate of a column-vector rotation [w, x, y, z] as `(-x, -y, -z, w)` (the three other orders were off by
  1.0–1.8). `setWSTransform` with a `new DzMatrix3()` did not work. A camera's rotation order is XYZ.
- Daz keys every change: `setWSPos`/`setWSRot` key the six channels at the current time, also at frame 0 and on
  unkeyed channels; `setValue(v)` on an unkeyed Focal Length at frame 4 left one key (85 at every frame); with keys it
  keys the current time. Setting it at frame 0 after `Scene.setTime(0)`, or `setValue(0, v)` at frame 4, left two keys
  (the new value at 0, the old one at 4): a camera "set" this way moves between frames. `deleteAllKeys()` leaves no key
  and the property's default (Focal Length 65, a rotation 0). So a value meant to hold still is written to every key
  it ends with (`dbb_import.js` `flatten`; `camera_back.dsa` checks frame 0 against frame 4).
- `Scene.findCamera(name)` and `findNode(name)` find a camera by name; a new `DzBasicCamera` with `setName`/`setLabel`
  and `Scene.addNode` is removed by one undo when made in a hold. `get3DViewport().setCamera(cam)` switches the active
  viewport. `Scene.setTime(0)` while the animation range starts at frame 10 goes to 0 (not clamped).
- Measured end to end (`tests/blender/camera_back.py`): see history.md item 19.3 for the numbers.

## Lights and environment (DS 6.26, Blender 5.2.5 and 5.3.1, plan item 19.2, `tests/daz/light_compare.dsa`, `accept daz-check light-fit`, `tests/blender/light_units.py`)

Iray renders of a grey plane (Iray Uber, diffuse only) lit by one light, the dome, an emitting plate and the tone
mapper's settings (`work/daz-runs/20261209-051337-Light`, follow-up `-052318-Light`); constants in
`crates/dbb-format/src/lights.rs`.

- Properties, by name: lights `Illumination` (enum by index: Off, Diffuse Only, Specular Only, On), `Color`
  (`DzColorProperty`, 8-bit with gamma 2.2), `Intensity`, `Intensity Scale`, `Photometric Mode`, `Flux` (lm; a distant
  light: lux), `Temperature`, `Light Geometry` (Point, Rectangle, Disc, Sphere, Cylinder), `Width`, `Height` (cm), `Two
  Sided`, `Render Emitter`, `Light Portal`, `Spread Angle`, `Beam Exponent`, `Beam Distribution`, `Light Profile` (an IES
  file). The environment node: `Environment Mode`, `Environment Intensity`, `Environment Tint` (float colour),
  `Environment Map` (`getMapValue()`), `Dome Rotation`, `Dome Orientation X/Y/Z`, `Draw Dome`, `SS Latitude`, `SS
  Longitude`, `SS Day`, `SS Time`, `SS UTC Offset`, `SS Multiplier`, `SS Haze`, `SS Sun Direction` (a node). The tone
  mapper node: `Tone Mapping Enable`, `Film ISO`, `Exposure Value`, `Shutter Speed`, `Aperture`, `cm2 Factor`, `Burn
  Highlights`, `Crush Blacks`, `Saturation`, `Vignetting`, `Gamma`.
- The unit is the dome: Blender world strength 1 is Environment Intensity 1 with a white map; the plane's albedo under
  it is 0.4956. One lux of Iray is 5.06e-5 W/m² of Blender irradiance (distant 5.063e-5, area lights 5.03-5.09e-5).
- Photometric lights (Φ = Flux x Intensity; Intensity Scale is ignored): Light Geometry Point is a Blender point light
  of 4 x 5.06e-5 x Φ W (Iray gives every direction a disc's on-axis Φ/π); Sphere a point light of radius Height/2 and
  5.06e-5 x Φ, Blender's soft falloff off (it dims near the sphere by about 1/(1 + r²/d²)); Rectangle an area light
  Width along its X and Height along its Y, Disc a disc of diameter Height (Width unused: 40x10 and 10x40 discs), both
  5.06e-5 x Φ; Two Sided: each side emits Φ. Cylinder: an open tube along the light's local X, 2 x Width long and
  Height across, emitting Φ outward as a Lambertian surface (radiance 5.06e-5 x Φ / (π x its side's area)): 20x60,
  40x60 and 20x120 at 50-400 cm, lying and standing up, within 1% (the earlier "Width x Height rectangle at 0.40"
  was 15% off). Render Emitter shows the tube; Two Sided not measured.
- Not photometric: Intensity x Intensity Scale is the candela on the axis, no temperature. Point and sphere 4π x
  5.06e-5 x I x S W (0.63 and 0.6297 W per 1000 measured), area lights 1.05 π x 5.06e-5 x I x S (1.008-1.11 by size),
  distant 5.06e-5 x I x S W/m²; a cylinder shines as a point light of that candela whatever its size (10x30, 20x60).
- Spot: I(θ) = I0 ((cos θ - cos α) / (1 - cos α))^e, α = Spread Angle / 2, I0 = Φ (e + 1) / (2π (1 - cos α)) (the MDL
  spot normalised to its flux); Blender spot energy 2 x 5.06e-5 x Φ (e + 1) / (1 - cos α), spot_size = Spread Angle,
  blend 0, the falloff as a light shader (Cycles only). Beam Distribution 0 and 1 render the same. Checked at 30, 60
  and 120 degrees with exponents 1, 4 and 20 (within 2%). Not photometric, Iray ignores the Beam Exponent, the
  Intensity Scale and the Light Geometry: the spot is the photometric point spot of 1000 π lm per unit of Intensity
  with exponent 4 (30-120 degrees, exponents 1, 4 and 20 render alike; Intensity Scale 0.25, 1, 2 and 10 and a
  rectangle, disc and sphere spot render pixel for pixel as the point spot, run `20261209-075019-Light`; the earlier
  "90°/e 1 is 1.21 times as bright" was e 4's wider profile at Intensity Scale 2).
- Photometric spot with a Light Geometry: every point of a rectangle (Width x Height) or disc (diameter Height) shines the spot's
  intensity per direction. Blender: an area light of that size and a quarter of the spot's energy, its emission the
  spot's falloff by direction over cos t; the direction is Geometry > Incoming turned into the light's space (Vector
  Transform World to Object). A light's Normal texture coordinate is not the shining direction once the light has a
  size: Cycles gives the point on its surface's normal (a first try through it was 10 times dark). A sphere spot is
  about a Height x Height rectangle spot at 0.93 of its power, a cylinder spot a Width x Height one at 0.87 (fitted
  at 60 degrees, exponent 4, 100 cm: centre and profile within 4%).
- IES (Light Profile on a point light): Iray scales the profile to the flux of a physical source: a flat 100 cd
  profile on a 1500 lm light gives 0.2508 of the light without a profile (whose candela is Φ / π, 4 times a physical
  source's), the same at 6000 lm; not photometric, the profile is scaled to 4π x Intensity x Scale (a flat profile
  changes nothing). The profile's nadir is the light's -Z (the ring of a test profile lands where Cycles puts it).
  Cycles turns a file's candela into 4π / 177.83 W (`intern/cycles/util/ies.cpp`; measured 0.0708): the IES node's
  factor times 177.83 x 5.06e-5 x Φ / (Φ_file x the light's power) on the emission strength gives Iray's plane within
  0.3% (probe run `20261209-061852-Light`, acceptance `20261209-064506-Light`: ring and flat profiles, 1500 and 6000 lm,
  not photometric).
- Colour: linear Color times the temperature's black body (CIE fit, linear Rec.709), scaled back to luminance 1: a
  grey Color 0.5 lights as white does. Iray's and Blender's black bodies agree within 1% from 2700 to 9000 K.
- Emission (Iray Uber): 1 cd/m² is Blender emission strength 1.5955e-5; kcd/m² x 1000, cd/ft² x 10.7639, cd/cm² x
  10000; lm is value / area cd/m² (no π), W is Luminous Efficacy x lm (default 15). Emission Temperature (default
  6500 K) tints the colour as a light's temperature does (2700 K: chromaticity 1.925, 0.807, 0.193). In a package the
  material properties are keyed by label, and these labels carry their units: `Emission Temperature (K)`, `Luminous
  Efficacy (lm/W)`.
- Dome: the map direction seen along `view` (Daz axes) is M · view, M = Ry(-oy) Rx(-ox) Rz(-oz) Ry(rotation) (Dome
  Orientation X/Y/Z, Dome Rotation, degrees); Daz's and Blender's lat-long maps agree after the change of axes C, so
  Blender's Mapping node (Vector) takes the rotation of C M Cᵀ.
- Sun and sky: SS Day is a Julian day number (2457092 is 2015-03-10), SS Time local seconds; north is -Z, east +X. A
  NOAA-style almanac puts the sun within about 0.5° of Iray's at noon. The plane's irradiance at Daz's defaults is 4.18
  at noon and 1.53 at 9:00 (Blender units). Blender's sky texture (5.3, Multiple and Single Scattering): `sun_rotation`
  0 puts the sun towards +Y, 90° towards +X; `sun_direction` is used by the legacy models only. Strength 0.0424 lights
  the plane as Iray does at noon (sun at 40°); at 9:00 Blender's is 24% darker, and the colours differ too.
- Iray's sun and sky apart (runs `20261209-071125-Light`, `-072751-Light`, `-073438-Light`): SS Sun Disk Intensity 0
  leaves the sky alone, the sun is the rest. Each over Blender's sky texture at strength 0.0424 without its sun disc
  (the sky) and the disc alone (with minus without), per channel, depends on the sun's elevation alone (March and
  June, latitudes 40.8° and 26° agree within 2%): the sky 8.1/7.2/5.3 (R/G/B) at 2°, 2.6/2.4/2.4 at 40°, 2.2/2.0/2.1
  at 88°; the sun 0.25/0.37/0.69, 0.73/0.82/0.87, 0.77/0.85/0.90 (`lights.SKY_TABLE`). Under 2° Iray's plane clips
  at the exposure used (not measured). The sky's share of the plane's light: 99% at 2°, 30% at 40°, 20% at 88°.
- Daz keeps a render setting's value across the shots of one script run: a shot that does not set SS Day or SS Sun
  Disk Intensity gets the previous shot's (the first probe views did); set every property any shot changes.
- Blender (5.2, 5.3) does not save a world left without users: after `scene.world = new` the factory `World` is gone
  once the file is saved and opened again (Ctrl+Z within the session brings it back). `set_world` gives the
  scene's previous world a fake user when it has no other user (as `update.py` keeps replaced actions).
- A `DzLight` is a `DzCamera` too (`inherits("DzCamera")` is true for point, spot and distant lights): test for lights
  first.
- Tone mapper: pixel = S x radiance (Blender units), S = 2.688 x ISO/100 x (128 / shutter) x (8 / f-stop)² x cm2
  (Daz's defaults: 2.688, Blender exposure log2 S = 1.4265); Film ISO 0: 1.998e4 x cm2 whatever the shutter and
  f-stop (1 s at f/1 and 1/128 s at f/8 alike, acceptance run `20261209-060510-Light`; about 1 / 5.06e-5: the pixel is
  cd/m² x cm2); tone mapping off: the same scale, about 1.98e4, and the PNG is written without gamma (Gamma ignored:
  25/255 and 3/255 at 10x less light). An earlier 4.03e4 for ISO 0 divided the dome's own reading by the plane's
  albedo once too often. Blender's exposure is log2 S under the Standard view transform.
- Tone mapping, after S (Iray's manual, `mip_burn_highlights` and the others; 25 swatches under
  five settings within 2/255, run `20261229-041238-Tones`): burn highlights b per
  component, `c = x (1 + b x) / (1 + x)`; crush blacks k, `c i + c^(1 + 2k) (1 - i)` with i the square root of the
  luminance (0.2127, 0.7152, 0.0722), for i below 1; then `^(1 / Gamma)`, cut at white. Daz Studio 6 starts with b 1 and
  k 0: no curve at all. Scenes and render presets of Daz Studio 4 keep the 0.25 and 0.2 of its time.
- Blender reads the curves of its view settings at 256 even steps and goes straight between them; they come before the
  exposure. On the light itself a curve is laid out per channel (C, the combined one, goes through the channels' own
  curves, which end at 1 unless extended).
- Cycles (`tests/blender/light_units.py`, 5.2 and 5.3 alike): a point light of P W gives P / (4π d²) W/m², a spot the
  same on its axis, a sun its strength, an area light radiance P / (π A).

## DazScriptServer (plugin 2.18.0, `bluemoonfoundry/daz-script-server`, AGPL)

- Was installed in the user's Daz (`plugins\dsp_DazScriptServer-ds6.26-windows.dll`) and loaded in isolated instances
  too; it was removed with the user's approval on 2026-12-07 (`archive/machine.md`).
  The user's settings have "Start server when pane opens" on, so an isolated instance starts the server by itself, on
  the stored port and `127.0.0.1` only (checked 2026-12-04: `/health` and `/status` answer 200 without a token;
  `/execute` without a token answers 401 `AUTH_MISSING_TOKEN`; the probe scripts, `tests/daz/server_probe.dsa` and
  `server_check.py`, were deleted in plan item 13.2).
- Script access: `MainWindow.getPaneMgr().findPane("DzScriptServerPane")` has `isRunning()`, `startServer()`,
  `stopServer()`, `getPort()`, `setPort()` (never call `setPort`, see `live-testing.md` "Daz: side effects on the real profile"). Its log goes only to the pane's text
  box, not to Daz's `log.txt`.
- Port conflicts: every instance uses the one stored port. On Windows the server binds exclusively, so a second Daz
  that tries the same port does not serve (the pane logs "Failed to bind"). `daz-run` runs only while no other
  Daz is open, so a test never takes the port from the user's Daz; if the user starts Daz during a test run, its
  server fails to bind (plugin source; not tried) and starts only when they press Start Server after the test.
- `/execute` takes `{"script": ...}` or `{"scriptFile": ...}` with `args`, answers HTTP 200 even when the script fails
  (check `success`), and returns 503 when Daz's main thread is busy for 10 s or more; long jobs go through
  `/execute/async` (from the plugin's README, not tested here). Authenticated calls need the user's token; tests do
  not read the token file. Plan item 7 does not use the server (user's decision, 2026-12-05).

## Package reading and import speed (Blender 5.2.5 and 5.3.0, plan item 15, `tests/blender/check_perf_g9.py`)

Measured on the G9 package of `tests/daz/perf_g9.dsa` (G9 alone, 398 sliders, 80.3 MB; run `20261208-032913-Perf`),
the fastest of three imports into an empty scene:

- Before item 15 (25cf64e): reading 1.45 s of 2.41 s. Reading the JSON (`json` in Blender's Python 3.13) 0.54-0.57 s;
  validating 0.96 s, nearly all of it `schema.check_type`'s call per array item (1.19 million calls, 2.3 million
  `_is_number`). Building meshes and shape keys 0.43-0.47 s, drivers 0.39-0.42 s (1255 scripted drivers, 0.22 ms each
  in Blender's API), the rest under 0.05 s. Peak working set about 690 MB.
- `foreach_set` from a Python list converts item by item (617 shape keys: 0.145 s); from a float32 buffer it copies
  (0.014 s). Building that buffer with `array("f", list)` costs more than Blender's own conversion (the meshes phase
  went from 0.43 to 0.55 s); numpy float64 arithmetic and one `astype(np.float32)` give the same float32 bits as
  Blender's conversion of a list of the same doubles (C cast, round to nearest) and took the phase to 0.27-0.30 s.
- Buffer formats (plan item 36, `tests/blender/probe_buffer_formats.py`, 5.2.6 and 5.3.1, 2026-12-17; a 500 x 500
  grid: 250,000 faces, 1,000,000 corners): `foreach_get`/`foreach_set` copy a buffer whole only when the first letter
  of its format is the property's: 'f' for FLOAT, 'I' for INT of subtype UNSIGNED, 'i' for any other INT. Any other
  buffer is converted item by item, without an error. `MeshEdge.vertices` and `MeshPolygon.loop_start` take 0.016-0.16
  ms with 'I' against 2.6-24 ms with 'i', numpy's int32 ('l' on Windows) or int64; INT attribute values 0.016 ms with
  'i' against 2.8-6.4 ms; float attributes, UVs (`Float2AttributeValue.vector`) and shape key points 0.016-0.33 ms
  with 'f' against 1.6-28 ms with 'd'. `MeshLoop.vertex_index`, `MeshPolygon.loop_total` and `material_index` and
  `MeshLoopTriangle.vertices` go through a getter or setter even with the right letter, which still halves their
  time ('I' 15-19 ms against 34-52 ms a million corners or triangle corners); `MeshVertex.co` with 'f' takes 4 ms to
  read and 22-24 ms to write (a setter too), the computed `MeshPolygon.area` 17-18 ms ('d': 21 ms). Giving the
  importer's, bake's, HD's, hair's and the bump scale's buffers these letters left the G9 import as it was (package of
  `tests/daz/perf_g9.dsa`, run `20261217-160458-Perf`: 36 k faces, 144 k corners; before and after measured back to
  back on an idle machine, results equal part by part): meshes phase 0.259 -> 0.256 s (5.2.6) and 0.265 -> 0.251 s
  (5.3.1), the whole import 1.226 -> 1.256 s and 1.247 -> 1.231 s, inside the spread of the three runs (0.25-0.35 s).
  At the rates above that package's integer buffers cost 2-3 ms; not kept (plan item 36).
- Shape keys (5.2.6 and 5.3.1, 2026-12-23, 100,000 vertices): `ShapeKey.points` copies a float32 buffer whole (0.02-0.03
  ms to read or write), `ShapeKey.data` goes item by item with the same buffer (4.2-4.5 ms); same bits both ways. Both
  raise `RuntimeError` for an array of shape (N, 3).
- An integer beyond a float's range is valid JSON; `math.isfinite` raises `OverflowError` on it (fixed in 15.1).
- Array files (15.3, spec/FORMAT.md "Array files"): the same export's objects 51.4 -> 15.5 MB (0.30; the 28.9 MB of
  eye textures Daz composites are unchanged); reading 0.71-0.74 -> 0.45-0.47 s (the fastest of three; single imports
  0.45-0.52 s), the whole import 1.54-1.57 -> 1.18-1.28 s (2.41-2.42 s before item 15: -47 to -51%); first import's
  peak working set 688-695 -> 694-707 MB. Decoding into the record's lists takes 0.21-0.30 s with the cyclic garbage
  collector on, 0.09 s with it off (Python 3.15 outside Blender): most of it is the collector passing over the million
  new lists (morph deltas, weights); validation takes about 0.19 s.
- Turning the collector off while reading (tried in 15.3, not kept): reading 0.44-0.47 -> 0.37 s, the whole import
  1.22 -> 1.15 s, part of the work coming back in the next collections (Blender 5.3's Python 3.13 outside Blender, a
  300000-object heap standing in for Blender's: 0.49 -> 0.38 s, then 0.05 s more in the next 200000 allocations).
  It shifts when Python's later full collections fall: `tests/blender/test_ifacialmocap_synth.py` then dropped a
  frame slot in its first recording (`first_recording_steady`, gap 0.8 instead of 0.4) in 3 of 5 runs on 5.3, against
  0 of 6 runs of the code before 15.3 and 0 of 3 of 15.3 with the collector on. The live receiver places frames by
  arrival time (`ifacialmocap.slots`), so a main-thread pause of a full collection on top of the test's simulated
  stalls skips a slot. Any pause does when the newest frame waiting is over half a slot (8.3 ms) old by the time it is
  read: 55 ms did in 5 of 20 runs, 50 ms (three frame times) in 0 of 12 (2026-12-23).
- Reading in Rust (plan item 29.2, 2026-12-17, run `20261217-160458-Perf`, 5.2.6 and 5.3.1, the fastest of three on
  an idle machine): `read_package(folder, buffers=True)` (the arrays as `arrays.Buffer`, made into Blender's buffers
  by `dbb_format.arrays` without Python lists) 0.050 and 0.063 s against 0.446 and 0.441 s for the Python reader;
  with the default lists 0.24-0.25 s (5.3.1, a loaded machine), most of it making the Python objects. The meshes phase
  0.18-0.20 s (0.25-0.27), first import's peak working set 554-568 MB (704-711), the whole import 0.80-0.91 s
  (1.23-1.25). Other sessions' Daz and Blender running at the same time slowed every phase of the same code (drivers
  0.69 s and pose 0.046 s against 0.42-0.45 s and 0.026 s idle): compare timings only between idle runs.
- Daz Studio 6.26 writing the same G9 package (`timings.write_parts`, run `20261208-042648-Perf`): encoding the arrays
  and the JSON 0.15-0.19 s, writing the files 0.03 s (JSON text with the arrays: most of the 4.7 s write phase
  before). The write phase is now 3.1-3.4 s: skeleton and skin weights 2.0-2.3 s (nearly all of it the weights: the
  skeleton and pose take 0.05-0.12 s, measured in 15.4; `DzWeightMap.getFloatWeight` per
  vertex per bone binding; DAZ Script has no bulk read of a weight map: `getWeights()` is C++ only), the mesh 0.5-0.6 s,
  materials 0.05 s (0.72 s in the session's first export, which composites the eye textures).
- The same scene exported in two Daz sessions (runs `20261208-032913-Perf` and `20261208-042648-Perf`) lists some
  morphs (G9 Eyebrow Cards) and the ERC inputs of many controls in a different order; every value is the same. Blender
  then builds the same drivers with their terms in another order, so "the same result" is checked on one export
  (`work/perf-15.3-same-data`: run `20261208-032913-Perf`'s package rewritten with array files). Across sessions,
  compare the packages with controls, inputs and morphs sorted: those of `20261208-042648-Perf` (before 15.4) and
  `20261208-045422-Perf` (after) are then the same bytes.
- Priming (15.4, `tests/daz/probe_prime_batch.dsa`, run `20261208-044827-Prime`): a turn of the event loop
  (`processEvents()`) per primed morph took 12.6-13.3 s of the G9 export (343 morphs: the slider and corrective
  morphs), also when the followers already had every projected morph. Setting them all at once and turning the loop
  once projects the same: 1.4 s in the session's first export, 0.27-0.30 s after. One of the 343 is at 0 while the
  others are set (a subtracting link) and gets its own turn. Priming every one of Genesis 9's 1205 morphs one at a
  time afterwards added 120-154 projected morphs to each follower (shape morphs the export does not carry:
  `Clone*`, `FCF*`, `*Proportion*`, `head_bs_*`) and, through them, 74 controls to Genesis 9 Mouth (their links to
  the tongue centres, at 0); the exported morphs and every other value stayed the same.
- Method calls on Daz objects in DAZ Script (15.4, `tests/daz/probe_weights.dsa`, run `20261208-045310-Weights`):
  `map.getFloatWeight(k)` in a loop looks the method up on every call; `const get = map.getFloatWeight` once and
  `get.call(map, k)` read the same 2.34 million weights in 293 ms instead of 1252 ms. Skin weights in the G9 export
  2.0-2.3 -> 0.67-0.92 s. The mesh loop (`getFacet`, `getPnt2Vec`) gained nothing that way: its time is in reading
  the `DzFacet` fields; DAZ Script has no bulk read of facets either. `DzWeightMap.getNumAffected()` and
  `hasNonZeroWeight()` matched a full scan for all 212 bone bindings of Genesis 9 and its followers; stopping a scan
  after `getNumAffected()` non-zero weights would save a third more, not used: a stale count would drop weights
  without a sign.
- After 15.4 (run `20261208-045422-Perf`): the write phase 2.59 s in the session's first export (materials 0.71 s:
  Daz composites the eye textures; weights 0.92 s; mesh 0.61 s; encoding 0.20 s), 1.65 s in the second; the whole
  export 21.0 -> 8.4 s and 19.2 -> 6.2 s.
- Morph deltas (15.5, 2026-12-08): `DzMorphDeltas` has no scriptable bulk read either (SDK `dzmorphdeltas.h`: only
  `getDeltaIndex(i)`, `getDeltaVec(i)`, `getNumDeltas()`, `hasDeltas()`, `getVertexDeltaIndex()`). `readDeltas` now
  looks both methods up once (`.call(d, k)`), and the controls phase, which only asks whether a morph has a delta on
  a vertex of the mesh, stops at the first one (`hasDeltas` in `dbb_export.js`; not `DzMorphDeltas.hasDeltas()`,
  since the export keeps only deltas whose index is below the mesh's vertex count). Same-day runs of the G9 export
  (398 sliders), before (run `20261208-055617-PerfBase`, the commit before checked out in a `git worktree` under
  `work/`) and after (`20261208-055336-Perf`), first / second export of the session: controls 2.22 / 2.32 ->
  1.70 / 0.63 s, morphs 2.30 / 2.85 -> 1.26 / 1.16 s, whole export 10.4 / 7.7 -> 6.5 / 3.1 s (the 15.4 run:
  8.4 / 6.2 s). The first export's controls phase is still 1.1 s slower than the second's (not analysed). The write
  phase's mesh and weights parts were faster too (0.62-0.63 / 0.45 -> 0.23 / 0.21 s, 0.92-1.07 / 0.67-0.73 ->
  0.51 / 0.44 s) though their code did not change; fewer wrapper objects to collect is the likely reason, not
  measured. Packages identical: every field compared with lists keyed by name and ERC inputs sorted, deltas value by
  value, 0 differences against both earlier runs (a changed delta is reported).
- Blender's undo step after an import (15.4, `tests/blender/probe_import_undo.py`, 5.2.5 and 5.3.0): the step the
  import operator and the mailbox push (`link.py`) make adds 134-136 MB to the working set after the G9 import, whose
  shape keys are 109 MB as Blender stores them (12 bytes a vertex a key); a second step with nothing changed adds
  2-4 MB. The working set after the step (662-669 MB) stays below the import's own peak (696-700 MB: the package's
  lists while reading), so the step does not raise the peak. Nothing in the add-on lowers it short of making the
  import not undoable.

## Genesis 8, 8.1 and 3 beside Genesis 9 (root plan item 105, runs 20261225-093718-GenSend, 20261225-100341-GenBack)

- The base figures, female and male, in their Basic Wear go both ways as Genesis 9 does (`tests/daz/generations.dsa`,
  `tests/blender/check_generations.py`): to Blender within 0.0007 cm in a random pose with sliders, another shape and
  an animation, back in Daz within 0.0004 cm. Only the tongue is further off (0.07 cm): Genesis 8 and 3 scale its bones
  with the visemes (`eCTRLv*`).
- Genesis 3's knee corrective is a spline of 257 characters as a driver expression; Blender takes 255
  (`dbb_format::formula` shares a long spline out to two properties).
- Genesis 3 comes with two morphs at 1, `PHMMouthRealismHD` and `PBMNavel`: the Transfer Utility carries the second into
  fitted clothing (0.49 cm near the navel; 0.00005 cm with it at 0), as `body_bs_Navel_HD3` on Genesis 9 (0.16 cm).
- Daz's Transfer Utility fits to the figure as it stands. A pose made with pose controls (`/Pose Controls`, through ERC)
  stays when only the bones' own channels go to 0: a shirt fitted to raised arms was 31 cm off.

## ARKit names on Genesis 8 and 3 (root plan item 107, run 20261225-093718-GenSend)

- Genesis 8.1 has a slider for every ARKit shape under other names than Genesis 9's; 8 and 3 have none, and their names
  move pose controls (`crates/dbb-format/src/arkit.rs`). The table compares the moves of the vertices of Face and Lips
  with Genesis 8.1's own shape of the same sex (`tests/blender/check_arkit_generations.py`; 8 by vertex number, 3 by the
  nearest point): direction (1: all points move the same way) / size (1: as far). Right as Left. `mouthClose` with
  `jawOpen` at 1; 8.1 and 9 are Daz's own shapes.

| Name | 8 female | 8 male | 3 female | 3 male |
|---|---|---|---|---|
| `eyeBlinkLeft` | 0.89 / 0.67 | 0.88 / 0.69 | 0.90 / 0.73 | 0.89 / 0.75 |
| `eyeSquintLeft` | 0.69 / 0.69 | 0.69 / 0.70 | 0.68 / 0.67 | 0.68 / 0.68 |
| `eyeWideLeft` | 0.88 / 0.38 | 0.90 / 0.37 | 0.88 / 0.38 | 0.90 / 0.37 |
| `jawForward` | 0.98 / 0.99 | 0.98 / 0.99 | 0.98 / 0.99 | 0.98 / 0.98 |
| `jawLeft` | 0.92 / 0.94 | 0.93 / 0.93 | 0.99 / 0.98 | 0.99 / 0.97 |
| `jawOpen` | 0.97 / 0.71 | 0.97 / 0.71 | 0.98 / 0.98 | 0.98 / 0.97 |
| `mouthClose` | 0.90 / 0.71 | 0.90 / 0.71 | none | none |
| `mouthFunnel` | 0.89 / 0.89 | 0.89 / 0.88 | 0.88 / 0.89 | 0.89 / 0.88 |
| `mouthPucker` | 0.92 / 0.83 | 0.92 / 0.81 | 0.94 / 0.90 | 0.94 / 0.88 |
| `mouthLeft` | 0.92 / 0.74 | 0.92 / 0.74 | 0.93 / 0.76 | 0.93 / 0.76 |
| `mouthSmileLeft` | 0.86 / 0.74 | 0.86 / 0.72 | 0.83 / 0.72 | 0.83 / 0.70 |
| `mouthFrownLeft` | 0.77 / 0.77 | 0.77 / 0.77 | 0.64 / 0.68 | 0.65 / 0.68 |
| `mouthDimpleLeft` | 0.85 / 0.58 | 0.85 / 0.58 | 0.85 / 0.58 | 0.85 / 0.58 |
| `mouthStretchLeft` | 0.95 / 0.95 | 0.95 / 0.95 | 0.72 / 0.61 | 0.71 / 0.61 |
| `mouthRollLower` | 0.82 / 0.81 | 0.82 / 0.85 | 0.83 / 0.84 | 0.83 / 0.87 |
| `mouthRollUpper` | 0.88 / 0.89 | 0.89 / 0.92 | 0.89 / 0.92 | 0.91 / 0.92 |
| `mouthShrugLower` | 0.79 / 0.78 | 0.79 / 0.78 | 0.79 / 0.78 | 0.79 / 0.78 |
| `mouthShrugUpper` | 0.73 / 0.74 | 0.74 / 0.74 | 0.73 / 0.74 | 0.74 / 0.74 |
| `mouthPressLeft` | 0.84 / 0.78 | 0.83 / 0.78 | 0.71 / 0.70 | 0.70 / 0.70 |
| `mouthLowerDownLeft` | 0.90 / 0.73 | 0.90 / 0.74 | 0.90 / 0.73 | 0.90 / 0.74 |
| `mouthUpperUpLeft` | 0.86 / 0.73 | 0.86 / 0.73 | 0.84 / 0.72 | 0.85 / 0.72 |
| `browDownLeft` | 0.90 / 0.90 | 0.90 / 0.90 | 0.82 / 0.84 | 0.82 / 0.84 |
| `browInnerUp` | 0.93 / 0.95 | 0.93 / 0.95 | 0.93 / 0.95 | 0.93 / 0.95 |
| `browOuterUpLeft` | 0.86 / 0.85 | 0.86 / 0.85 | 0.86 / 0.85 | 0.86 / 0.85 |
| `cheekPuff` | 0.92 / 0.92 | 0.91 / 0.90 | 0.92 / 0.92 | 0.91 / 0.91 |
| `cheekSquintLeft` | 0.83 / 0.81 | 0.82 / 0.83 | 0.83 / 0.81 | 0.82 / 0.82 |
| `noseSneerLeft` | 0.83 / 0.84 | 0.83 / 0.85 | 0.81 / 0.83 | 0.81 / 0.85 |

- `eCTRLTongueIn-Out` of Genesis 8 and 3 scales the tongue bones along z (up to 1.35) and x: a package has no slider for a
  scale along one axis, so in Blender it moves nothing and `tongueOut` is left out. 8.1's `facs_bs_TongueOut` moves the
  tongue's bones.
- Eyes: `eCTRLEyesSideSide` turns both by 20 degrees, `eCTRLEyesCrossed` each by 25 the other way round, `eCTRLEyesUpDown`
  both by 16; 8.1's own controls turn each eye by itself, 30 degrees sideways and 20 up and down.

## Blender: a figure changed in place (Blender 5.2.6 and 5.3.1, root plan item 83, `tests/blender/test_resend*_synth.py`)

- A bytes custom property that is there already is cut at its first zero byte when it is assigned again (`me["x"] =
  b"..."`): a new one is whole, saved and opened again too. Delete it first, then assign (`sent.put_rest`).
- Generating a Rigify rig again leaves one armature data-block without users each time (Rigify's own copy of the human
  metarig); a file loses it when it is saved.
- Rigify's neck bends between its neck and head controls: when Daz scales a neck bone while the neck is bent, the updated
  rig turns it by up to 2 degrees from where it was (a rotation matrix element 0.03 apart); scaled bones of limbs, head
  and hands at FK stay within 1e-4. With every control at rest it is exact.
- `bpy.ops` operators and Rigify's generate need the armature selectable and in the view layer; a data-block's
  `user_remap` also turns constraints and drivers of a copy that point at itself back to the original.

## Blender: rotation modes, empty curves, muted strips, failing drivers (Blender 5.2.6 and 5.3.1, root plan item 144)

Measured by the step `facts` of `tests/blender/test_ai_rollback_synth.py`, the last two also with a probe of their own:

- Setting `rotation_mode` works the new mode's rotation out from the one in use: an Euler angle of 370 degrees that goes to
  QUATERNION and back is 10 degrees. To put a rotation back, set the mode first, then all three representations.
- An F-curve without keys leaves its property alone, although `evaluate()` gives 0.0.
- A muted NLA strip on a track that plays writes the property's default at each change of frame: neither what was set
  nor the strip's value stays. A strip that has one item of a quaternion writes all four.
- A driver whose variable's path does not exist writes 0.0 once; then `driver.is_valid` is False, and a value set beside
  it stays (4.0 through a change of frame) until the file is loaded again, which tries the driver anew: 0.0.
- `keyframe_insert` on a locked F-curve returns False and makes no key.

## Zip files: what checks a CRC (Blender 5.2.6 and 5.3.1, Python 3.15, plan item 25.1)

- `blender --command extension validate <zip>` reads only `blender_manifest.toml` from a zip: a wrong CRC-32 there
  fails it (exit 1, `zipfile.BadZipFile: Bad CRC-32 for file 'blender_manifest.toml'`), a wrong CRC-32 on any other
  entry passes (exit 0), in both versions (`xtask/src/blender_ext.rs` `samples_for_blender`, the assembled extension zipped by
  `xtask`'s writer: `good.zip`, `bad-crc-manifest.zip`, `bad-crc-module.zip`; 2026-12-16). Python's
  `zipfile.ZipFile.testzip()` reports either (`python_reads_it_and_catches_a_wrong_crc`). So a zip this repository
  writes is checked with `testzip()` or by reading every entry, not with `extension validate`; whether Blender's
  `extension install-file` notices a wrong CRC on another entry was not measured.
- The release zip `cargo xtask build-release` writes holds the same files with the same contents as the one the Python
  script it replaced wrote (0.4.0, 18 entries, both `testzip()` clean, 2026-12-16); only the entries' times
  differ (fixed at 1980-01-01 now, so two builds of the same files give the same bytes).
