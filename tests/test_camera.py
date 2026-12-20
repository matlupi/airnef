# Copyright (C) 2026, Matteo Lupi
# This file is part of airnef and is licensed under GPL v3: http://www.gnu.org/licenses/gpl-3.0.html

#
# Read-only smoke test against a real camera. Skipped unless pytest is run
# with --camera. See camera_readonly_test.py for what it does and why it
# cannot modify the camera.
#

import shlex

import pytest

import camera_readonly_test as crt


@pytest.mark.camera
def test_camera_readonly_session(request, capsys):
    args = crt.buildArgParser().parse_args(
        shlex.split(request.config.getoption("--camera-args"))
    )
    with capsys.disabled():
        exitCode = crt.runCameraTest(args)
    assert (
        exitCode == 0
    ), "camera checks failed - see SUMMARY.txt in the results directory printed above"
