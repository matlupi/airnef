# Copyright (C) 2026, Matteo Lupi
# This file is part of airnef and is licensed under GPL v3: http://www.gnu.org/licenses/gpl-3.0.html

import pytest


def pytest_addoption(parser):
    group = parser.getgroup("camera")
    group.addoption(
        "--camera",
        action="store_true",
        help="Run the tests that need a real camera on the network",
    )
    group.addoption(
        "--camera-args",
        default="",
        help='Options passed to tests/camera_readonly_test.py, ex: --camera-args="--ipaddress 192.168.1.1 --skipdownload"',
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--camera"):
        return
    skipCamera = pytest.mark.skip(reason="needs a real camera; run with --camera")
    for item in items:
        if "camera" in item.keywords:
            item.add_marker(skipCamera)
