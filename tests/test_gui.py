# Copyright (C) 2026, Matteo Lupi
# This file is part of airnef and is licensed under GPL v3: http://www.gnu.org/licenses/gpl-3.0.html

#
# Checks of the GUI front end, airnef.pyw, that need no display.
#

import importlib.machinery
import importlib.util
import os

import pytest

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def gui():
    # the .pyw extension keeps a plain import statement from finding the module
    loader = importlib.machinery.SourceFileLoader(
        "airnef_gui", os.path.join(REPO_DIR, "airnef.pyw")
    )
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "argStr, expected",
    [
        ("", []),
        ("--action getfiles", ["--action", "getfiles"]),
        (
            '--action getfiles --outputdir "/tmp/a b" --slot first',
            ["--action", "getfiles", "--outputdir", "/tmp/a b", "--slot", "first"],
        ),
        (
            '--outputdir "C:\\My Pictures\\airnef"',
            ["--outputdir", "C:\\My Pictures\\airnef"],
        ),
    ],
    ids=["empty", "plain", "quoted-posix-path", "quoted-windows-path"],
)
def test_arg_string_is_split_into_arg_list(gui, argStr, expected):
    assert gui.createArgListFromArgStr(argStr) == expected
