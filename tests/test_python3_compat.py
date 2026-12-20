# Copyright (C) 2026, Matteo Lupi
# This file is part of airnef and is licensed under GPL v3: http://www.gnu.org/licenses/gpl-3.0.html

#
# Regression checks for running the airnef sources on a current Python 3.
#

import glob
import io
import os
import warnings

import pytest

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE_FILES = sorted(
    glob.glob(os.path.join(REPO_DIR, "*.py"))
    + glob.glob(os.path.join(REPO_DIR, "*.pyw"))
)


def test_source_files_found():
    assert len(SOURCE_FILES) >= 10


@pytest.mark.parametrize("sourceFile", SOURCE_FILES, ids=os.path.basename)
def test_source_compiles_without_warnings(sourceFile):
    with io.open(sourceFile, encoding="utf-8") as f:
        source = f.read()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        compile(source, sourceFile, "exec")


def test_single_key_prompt_reads_stdin(monkeypatch):
    import airnefcmd

    monkeypatch.setattr("sys.stdin", io.StringIO("x\ny\n"))
    assert airnefcmd.promptWithSingleKeyResponse("pick [yn]: ", "yn") == "Y"
