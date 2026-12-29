---
name: dress-and-pose
description: Dress a Daz Studio figure and pose it with what the user has in the content library, put things in its hands, adjust pose and expression and save the pose. Use when the user asks for clothes, hair, a prop to hold, a pose or an expression on a Daz figure.
---

# Dress and pose a figure from the content library

## 1. Look first

`get_scene_summary` for the figure and what it wears. Its generation (Genesis 9, Genesis 8 Female ...) decides what fits.
No figure yet: `search_content` with `kind` `character`, then `load_content`.

## 2. Clothes and hair

1. `search_content` with `kind` `wearable` and few words, the generation among them: "genesis 9 jacket". It searches file
   and folder names only, so try a product's name or another word when nothing comes.
2. Check in the path that the item is made for this generation. An item for another one makes Daz Studio ask the user
   about Auto-Fit, and the call waits for that answer: tell the user before.
3. `load_content` with `target`: the figure. The result lists what was added.
4. Take off what the new item replaces: `set_properties` can hide it (`Visible` false); `delete_nodes` removes it, after a
   preview and the user's yes.
5. Colours and materials of the item: `search_content` with `kind` `material`, then `load_content` with the item, not the
   figure, as `target`.

## 3. Pose

1. `search_content` with `kind` `pose` and `load_content` with the figure as `target`. A pose for another generation
   does not fit. Pose names say little: `previews` 6 to 12 shows the pictures of the first ones, to choose by look. So it
   does for clothes and hair.
2. Then correct it: `find_properties` finds pose controls by words of `query` ("arm raise", "head turn"), `set_properties`
   sets them. For one joint set the bone's rotation in degrees, such as `Genesis9/l_upperarm`.
3. Expression: `find_properties` with "smile", "eyes closed" and so on. Values of 0.3 to 0.7 mostly look more natural
   than 1.
4. Keep it: `save_pose` with a name saves the pose as a preset in the user's library, without the face when `expression`
   is false. It holds no props: to keep the figure's pose with what it holds, the user saves a Wearable(s) Preset in Daz
   Studio (File > Save As), which `load_content` puts on with `target`; or give `set_parent` the `position` and
   `rotation` it answered again.

## 4. Something in the hand

1. `load_content` the prop (`search_content` with `kind` `prop`), then `set_parent` with `parent` the hand and `position`
   [0, 0, 0]: the prop's own centre goes there. On Genesis 9 give the palm, such as
   `Genesis9/r_hand_anchor`; Genesis 8 and 3 have only the wrist, `rHand` or `lHand`: start about 7 cm from it towards the
   fingers.
2. Where the centre lies in the prop differs: `capture_viewport`, then again with a better `position` and `rotation`.
3. The fingers stay as they are: `find_properties` with "fist" or "grasp" and the figure as `node`, or a hand pose from
   the library.

## 5. Check

- `capture_viewport` after each step: clothes that poke through the skin, hands in the body, feet above the floor.
- Clothes poke through: the item often has morphs of its own for that. `find_properties` with the item as `node` and a
  word such as "adjust", "expand" or "loosen" as `query` finds them.
- Every step is one undo step of its own, so the user can take back the last one alone.
