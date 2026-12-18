# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""synth's samples for crates/dbb-format/tests/schema.rs (was tests/test_schema.py; plan item 29.2): the roots the
validator tests walk and the records they copy fields from, built as test_schema.py built them."""

import _support
from dbb_format import mailbox, schema, synth

SENDER = {"app": "Blender", "app_version": "5.2.3", "plugin_version": "0.1.0"}


def _mailbox_samples():
    """One message of each mailbox record, every optional part filled in."""
    now = mailbox.utc(1796476530.592)
    request = mailbox.new_request("C:/pkg/manifest.json", SENDER, {"apply_daz_pose": True})
    presence = {"format": schema.MAILBOX_FORMAT, "format_version": schema.MAILBOX_VERSION, "program": SENDER,
                "pid": 1234, "started": now, "updated": now, "actions": ["import_package"]}
    reply = {"format": schema.MAILBOX_FORMAT, "format_version": schema.MAILBOX_VERSION, "id": request["id"],
             "created": now, "sender": SENDER, "ok": True, "message": "Blender imported 2 objects",
             "warnings": ["a warning"], "seconds": 1.5}
    return {"MailboxPresence": presence, "MailboxRequest": request, "MailboxReply": reply}


def _root(manifest, objects):
    return {"manifest": manifest, "objects": objects}


def samples():
    out = {
        # _support.sample_d2b()
        "d2b": _support.sample_d2b(),
        # _update_sample(): a pose update (plan item 14.2, rule 26), the animated cube figure and its shirt
        "pose_update": _root(*synth.pose_update_package(*synth.cube_figure_package(sliders=True, animated=True,
                                                                                   shirt=True))),
        # _slider_update_sample(): a slider update (plan item 14.3, rule 26), the Face sliders and the shirt's Grin
        "slider_update": _root(*synth.slider_update_package(synth.cube_slider_family(), [synth.FACE])),
        # _shape_sample(): shape sliders (plan item 21.1), the shape figure and its sleeve
        "shape_sliders": _root(*synth.shape_figure_package()),
        # _roots()' blender_to_daz manifests: with the displacement map, with the clothing
        "b2d_displacement": {"manifest": synth.blender_to_daz_manifest(displacement=True)},
        "b2d_clothing": {"manifest": synth.blender_to_daz_manifest(clothing=True)},
        # test_2_direction
        "b2d": synth.blender_to_daz_manifest(),
        # FieldTest (a figure's values for props) and test_17_shells
        "cube_figure": synth.cube_figure(),
        "box_prop": synth.box_prop(),
    }
    out.update(_mailbox_samples())
    return out
