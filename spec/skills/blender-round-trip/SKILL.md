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
- An answer `running` with a job is normal: call `wait_for_job` until it gives the result.
- Read the result's warnings and tell the user those that matter.

## 3. Work in Blender

- Check with the Blender server's `get_scene_summary` and `capture_viewport`.
- What comes back to Daz Studio: shape keys (as morphs), the shape sliders, the pose, Multires sculpting (as displacement
  maps), animation, cameras, and clothing modelled for the figure.
- What does not: an edited base mesh. Keep the figure's vertex count and order; sculpt into a new shape key.

## 4. Bring it back

`send_to_daz` with `export` naming only what changed:

| Changed | `export` |
|---|---|
| Shape keys | `shape_keys`: their names, and `content_dir` |
| Pose, expressions | `pose`: true |
| Animation | `pose` and `animation`: true |
| Multires sculpting | `bake_detail`: true, and `content_dir` |
| A garment mesh | `object`: the garment, `figure`: the imported figure, and `content_dir` |
| Cameras | `cameras`: their names |

- `content_dir` is where the morphs and maps are saved: one of the folders the Daz server's `get_app_info` lists. Do not
  choose the user's main library without asking.
- `replace` overwrites what an earlier round saved: ask before you use it.

## 5. Check

The Daz server's `capture_viewport`; for a morph also `find_properties` with its name, to see that it is there and at
the value it had in Blender. Undo in Daz Studio takes the pose back; loaded morphs stay, at 0, and so do fitted clothes.
