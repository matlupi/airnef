This file contains the updates of each version.
It follows these [rules](https://keepachangelog.com/en/1.0.0/).

The latest version (highest in this file) is the running version.
A [template](#template) is available at the end with the different sections.

## [1.2.0]
### Added
- tests: offline pytest suite checking that every source compiles without warnings on Python 3
- tests: opt-in read-only camera test (`pytest --camera`) covering listing, thumbnails and downloads on both card slots
- tests: MTP operation guard that refuses every operation not on a read-only allowlist
- tests: regression test for how the GUI splits its option string into the `airnefcmd` argument list
- tests: check that no source file refers to an undefined global name
- dev: `requirements-dev.txt` with pinned versions, `pytest.ini` and `.gitignore` for a reproducible venv
- dev: `colorama` pinned in `requirements-dev.txt` for Windows, where pytest depends on it
- dev: pre-commit hooks for whitespace, black, codespell, pylint (errors only) and the offline test suite
- dev: pre-commit check that the upstream copyright notice is kept in the original source files
- dev: `.gitattributes` so that git checks out text files with LF line endings on every system
- dev: copyright and GPL v3 license header on the files under `tests/`, inserted by the pre-commit `insert-license` hook
- CI: GitHub Actions workflow running the pre-commit hooks and the offline test suite
- CI: offline test suite also run on macOS (Apple Silicon and Intel) and Windows
- docs: `CONTRIBUTING.md` with development setup, checks and tests
- docs: this changelog
- docs: trademark, non-affiliation and no-warranty notices in `README.md`

### Changed
- Python 3.11 is the supported version for running from source
- All sources reformatted with black, with tabs replaced by spaces
- `airnef.pyw`, `airnefcmd.py` and `airnefcmd_OSX_Frozen_Wrapper.py` are marked executable
- Library modules no longer start with a shebang line
- Spelling corrected in comments, in the `--downloadexec_extlist` help text and in three messages
- docs: `README.md` rewritten with requirements, quick start and the status of this fork

### Removed
- dlinkedlist: unreachable branch in `LinkedList.insert()`

### Fixed
- airnef: `NameError` on Python 3 when starting a download from the GUI, because `re` was not imported
- airnefcmd: `NameError` on Python 3 in the `--ifexists prompt` question
- airnefcmd: `NameError` in the debug message of `genFullPathStr()` when a parent folder is missing
- airnefcmd, rename: invalid escape sequences in string literals, reported as warnings by Python 3
- dlinkedlist: `LinkedList.dump()` called two methods that do not exist

## [1.1]
Last release of the original project, [horshack-dpreview/airnef](https://github.com/horshack-dpreview/airnef), and the starting point of this fork.
Versions before this one are described in the [online manual](https://horshack-dpreview.github.io/airnef/).

## [Template]
### Added
- new features
### Changed
- changes in existing functionality
### Deprecated
- soon-to-be removed features
### Removed
- now removed features
### Fixed
- any bug fixes
