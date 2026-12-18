# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""synth's samples for crates/dbb-format/tests/package.rs (was tests/test_package.py; plan item 29.2): packages as
{"manifest", "objects"} roots, built as the Python test built them. tests/synth_fixtures.py writes them to
target/synth-fixtures/package.json in the Cargo workspace (the repository root above bridge)."""

from dbb_format import synth


def _root(manifest, objects):
    return {"manifest": manifest, "objects": objects}


def samples():
    fam = synth.cube_slider_family()
    groups = ([synth.FACE], [synth.EXPRESSIONS], [synth.FACE, synth.EXPRESSIONS])
    counts, materials, points = synth.cube_hair_strands()
    return {
        # PackageTest.write_sample and the tests that change synth.cube_figure_package() before writing it
        "cube": _root(*synth.cube_figure_package()),
        # test_objects_not_in_manifest_are_refused, test_new_manifest_entries
        "box_prop": synth.box_prop(),
        # test_stick_person_packages
        "persons": [_root(*p) for p in (synth.person_package(), synth.person_package(shirt=True),
                                        synth.person_shirt_alone_package())],
        "person_figure_skeleton": synth.person_figure()["skeleton"],
        "person_shirt_skeleton": synth.person_shirt()["skeleton"],
        # test_pose_update_packages
        "pose_updates": [_root(*synth.pose_update_package(*synth.cube_posed_package(12))),
                         _root(*synth.pose_update_package(*synth.cube_figure_package(sliders=True, animated=True,
                                                                                     shirt=True))),
                         _root(*synth.pose_update_package(*synth.person_package(
                             shirt=True, rotations={"l_forearm": [0, 0, 40]})))],
        # test_slider_update_packages: the family, synth.FACE, then for each choice of groups its update package
        "slider_family": fam,
        "slider_face": synth.FACE,
        "slider_updates": [dict(_root(*synth.slider_update_package(fam, g)), groups=g) for g in groups],
        # StrandsPackageTest: the package written in setUp, and what synth.write_cube_hair writes into its strand file
        "hair": _root(*synth.cube_figure_package(hair=True)),
        "hair_strands": {"counts": counts, "materials": materials, "points": points},
    }
