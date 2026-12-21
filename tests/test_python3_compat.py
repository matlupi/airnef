# Copyright (C) 2026, Matteo Lupi
# This file is part of airnef and is licensed under GPL v3: http://www.gnu.org/licenses/gpl-3.0.html

#
# Regression checks for running the airnef sources on a current Python 3.
#

import builtins
import dis
import glob
import importlib
import importlib.machinery
import importlib.util
import io
import os
import types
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


def loadSourceModule(sourceFile):
    name, extension = os.path.splitext(os.path.basename(sourceFile))
    if extension == ".py":
        return importlib.import_module(name)
    # the .pyw extension keeps a plain import statement from finding the module
    loader = importlib.machinery.SourceFileLoader(name + "_pyw", sourceFile)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def iterCodeObjects(code):
    yield code
    for const in code.co_consts:
        if isinstance(const, types.CodeType):
            yield from iterCodeObjects(const)


# six.py is third-party and names Python 2 builtins on the branches it takes there
OWN_SOURCE_FILES = [f for f in SOURCE_FILES if os.path.basename(f) != "six.py"]


# pylint cannot do this check: it takes every public name of a star-imported module
# as defined, including the modules that tkinter imports for itself but does not export
@pytest.mark.parametrize("sourceFile", OWN_SOURCE_FILES, ids=os.path.basename)
def test_source_has_no_undefined_global_names(sourceFile):
    with io.open(sourceFile, encoding="utf-8") as f:
        moduleCode = compile(f.read(), sourceFile, "exec")
    module = loadSourceModule(sourceFile)
    loaded = set()
    stored = set()
    for code in iterCodeObjects(moduleCode):
        for instruction in dis.get_instructions(code):
            if instruction.opname in ("STORE_GLOBAL", "STORE_NAME"):
                stored.add(instruction.argval)
            elif instruction.opname == "LOAD_GLOBAL" or (
                instruction.opname == "LOAD_NAME" and code is not moduleCode
            ):
                loaded.add(instruction.argval)
    undefined = sorted(
        name
        for name in loaded - stored
        if not hasattr(module, name) and not hasattr(builtins, name)
    )
    assert undefined == []


def test_single_key_prompt_reads_stdin(monkeypatch):
    import airnefcmd

    monkeypatch.setattr("sys.stdin", io.StringIO("x\ny\n"))
    assert airnefcmd.promptWithSingleKeyResponse("pick [yn]: ", "yn") == "Y"
