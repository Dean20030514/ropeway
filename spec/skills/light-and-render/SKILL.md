---
name: light-and-render
description: Light a Daz Studio scene, set up a camera and check it with short Iray renders before a long one. Use when the user wants a render, better lighting or a finished picture from Daz Studio.
---

# Light, frame and render in Daz Studio

## 1. Look first

`get_scene_summary` for cameras, lights and an Environment node; `capture_viewport` for what the user sees. The viewport
is not an Iray render: judge light only from `render_image`.

## 2. Camera

- Use the user's camera when there is one. Else `create_node` with `kind` `camera`, then `frame_camera` with that camera
  and the figure as `nodes`. The Perspective View itself cannot be moved.
- For a portrait frame the head, not the whole figure: give `nodes` the head bone, such as `Genesis9/head`.

## 3. Light

Start with one source and add only what a render shows to be missing.

- The quickest even light: `set_environment` with `mode` `dome_and_scene` and an `hdri` from the user's library or disk;
  `rotation_degrees` moves its brightest side, `intensity` its strength.
- Lights of the scene: `create_node` with `spot_light` and `aim_at` the figure. The key light stands to one side of the
  camera and above the head, a weaker one on the other side fills the shadows, one behind the figure separates it from
  the background. Sizes and strengths are the lights' own properties: `get_node_details` names them, `set_properties`
  sets them.
- Only the scene's lights: `mode` `scene_only`. The dome no longer lights anything then.
- Too dark or too bright everywhere: change the exposure of the Tonemapper node, not every light.

## 4. Short renders until it is right

1. `render_image` at half the size with `max_seconds` 20 to 30. Look at the picture that comes back.
2. Change one thing, render again. Compare with the picture before.
3. Grain is only the short time; black areas, burnt highlights and a wrong frame are not.

## 5. The finished picture

- Ask for the size and how long it may take, then `render_image` with `width`, `height` and `max_seconds`. The user's own
  render settings are put back afterwards.
- It answers `running` with a job after about 50 s: `wait_for_job` until the result. Daz Studio answers nothing else
  meanwhile; `cancel` stops it and keeps what is rendered so far.
- Tell the user where the file is. A new render never overwrites an old one.
