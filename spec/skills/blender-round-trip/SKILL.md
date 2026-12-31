---
name: blender-round-trip
description: Send a Daz Studio figure to Blender, change it there and bring the changes back to the same figure. Use when the user wants to sculpt, pose, animate or make clothing in Blender for a Daz figure.
---

# From Daz Studio to Blender and back

Both programs must run with Ropeway. `send_to_blender` is a tool of the Daz server, `send_to_daz` and the other Blender
tools belong to the Blender server; without that server, ask the user to connect it.

## 1. Look first

1. `get_scene_summary`: which figure, what it wears, which cameras and lights there are.
2. Ask only what changes the result: is the figure going over for the first time, or is it already in Blender?
   Does the animation go along? Which morphs shall stay adjustable?

## 2. Send

- First time: `send_to_blender` with `export` `{"nodes": ["<figure>"]}`. Fitted clothing and hair go along.
  - `sliders` `["all"]` keeps the pose controls and expressions adjustable; `active_morphs` makes shape keys of the
    morphs in use; `animation` sends the play range. `hd` is large: only when the user wants the HD shape.
- Again: `export` with `update` `"pose"` changes the figure that is in Blender already, instead of adding a second one.
  Give it the same `sliders` and morphs as the whole figure was sent with, else Blender does not find the figure: the
  first result has them under "pose_update". When the user sent the figure with Daz Studio's menu it is usually `sliders` `["all"]`.
- The figure changed its shape or its materials in Daz Studio: send it whole again with `import` `{"update_figure": true}`
  or `{"update_materials": true}`; both are refused rather than lose what the user sculpted. For the shape give `export`
  the same `sliders` and morphs as the first time, else it is refused too. The pose and animation in Blender stay: send
  those with `update` `"pose"`.
- An answer `running` with a job is normal: call `wait_for_job` until it gives the result.
- Read the result's warnings and tell the user those that matter.

## 3. Work in Blender

- Check with the Blender server's `get_scene_summary` and `capture_viewport`.
- Expressions, pose controls and shape: `get_object_details` with `sliders` "smile" finds the figure's sliders by name,
  `set_properties` sets them, `set_keyframes` animates them.
- What comes back to Daz Studio: shape keys (as morphs), the shape sliders, the pose, Multires sculpting (as displacement
  maps), animation, cameras, clothing modelled for the figure, and other meshes made in Blender as props.
- What does not: an edited base mesh. Keep the figure's vertex count and order; sculpt into a new shape key.

## 4. Bring it back

`send_to_daz` without `export` sends what the user changed on the active figure, as the sidebar's Send to Daz does; for
another figure give `export` its name as `object`. Tell the user what went and what did not: the result's "sent" and "not_sent".

Name what to send for only a part of it, for what "not_sent" lists, and for meshes made in Blender:

| Changed | `export` |
|---|---|
| Shape keys | `shape_keys`: their names |
| Pose, expressions, shape sliders | `pose`: true |
| Animation | `pose` and `animation`: true |
| Multires sculpting | `bake_detail`: true |
| A garment mesh | `object`: the garment, `figure`: the imported figure |
| Cameras alone | `cameras`: their names, and `folder`: a new folder for the package |
| Other new meshes | `props`: their names, and `folder`: a new folder for the package |

- Several of the first four go in one call. Changed shape sliders go along with any of them, cameras too (then without
  `folder`).
- Morphs, poses, maps and clothing are saved in the folder that the sidebar uses; the result's `content_dir` names it. For
  another one give `content_dir`: one of the folders the Daz server's `get_app_info` lists, the user's main library only
  when they ask for it.
- A prop sent again takes the place of the older one in Daz Studio, with Blender's shape and materials. Where the user moved
  it there, it stays there. With copies of it in the scene, it is added and a warning says so.
- A call that names something needs `replace` to overwrite what an earlier round saved: ask before you use it. In
  `send_to_daz` it goes into `export` and counts for both programs.

## 5. Check

The Daz server's `capture_viewport`; for a morph also `find_properties` with its name as `query`, to see that it is there and at
the value it had in Blender. Undo in Daz Studio takes the pose back; loaded morphs stay, at 0, and so do fitted clothes.
