# Contributing to airnef

This page describes how to set up a development environment, which checks a change must pass, and how to run the tests.
For using the program, see [README.md](README.md).

## Development setup

You need Python 3.11 and git.
Create a virtual environment in the repository, install the pinned development tools and activate the git hook:

```bash
python3.11 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
pip install -r requirements-dev.txt
```

```bash
pre-commit install
```

The program itself has no third-party dependencies.
`requirements-dev.txt` only contains pytest, pre-commit and what they depend on, with exact versions.
`colorama` is listed for Windows only, where pytest depends on it.

## Checks

Every `git commit` runs the hooks defined in [.pre-commit-config.yaml](.pre-commit-config.yaml), and the commit is refused if one of them fails.
To run them on the whole repository without committing:

```bash
pre-commit run --all-files
```

| Hook | What it does |
|---|---|
| trailing-whitespace, end-of-file-fixer, remove-tabs, remove-crlf | Fix whitespace and line endings in place |
| black | Formats Python code in place |
| check-yaml, check-case-conflict, shebang checks | Reject malformed YAML, clashing file names and scripts whose shebang and executable bit disagree |
| codespell | Rejects common spelling mistakes |
| insert-license | Adds the copyright and GPL v3 license header from `.license_header.txt` to Python files under `tests/` that lack it |
| upstream-copyright | Rejects a change that removes the original copyright notice from one of the upstream source files |
| pylint | Rejects errors only (undefined names and similar), not style |
| pytest | Runs the offline test suite |

When a hook fixes a file in place, the commit stops.
Review the change, stage it and commit again.

`six.py`, `docs/` and `appresource/` are third-party or binary content and are excluded from all hooks.

`.gitattributes` makes git check out text files with LF line endings on every system, Windows included.

The same hooks and tests run on GitHub Actions for every pull request, see [.github/workflows/ci.yml](.github/workflows/ci.yml).
The hooks run on Linux, and the offline test suite runs on Linux, macOS (Apple Silicon and Intel) and Windows.

## Tests

### Offline suite

```bash
pytest
```

This needs no camera and no network, and takes less than a second.
It checks that every source file compiles without warnings on Python 3, and that the camera test's read-only guard refuses every MTP operation that is not on its allowlist.
It also checks how the graphical front end splits its option string into the argument list for `airnefcmd.py`.
It checks as well that no source file refers to a global name that is not defined, which pylint cannot see behind the tkinter star imports.

### Camera test

The camera test runs `airnefcmd.py` against a real camera and is skipped unless you ask for it.
Connect the computer to the camera's WiFi network first, then:

```bash
pytest --camera
```

Options for the test are passed through `--camera-args`, for example:

```bash
pytest --camera --camera-args="--ipaddress 192.168.1.1 --skipdownload"
```

The test can also be run without pytest, and `--help` lists its options:

```bash
python tests/camera_readonly_test.py --help
```

What the test does:

- It lists the files, fetches thumbnails and downloads the newest file from each populated card slot, then verifies the size of the download.
- It processes one file per card by default, so its duration does not depend on how many photos are on the card.
  A run on a Nikon D750 with two cards takes about two minutes, most of it the two downloads.
- It writes a `SUMMARY.txt` and the full output of every step to `tests/results/<timestamp>/`, which git ignores.

The test is read-only on the camera side.
It disables clock synchronisation and transfer-list updates, and it runs `airnefcmd.py` behind a guard that only lets through MTP operations that read from the camera.
Any other operation is refused before it is sent and the test fails.

## Rules for changes

- Tests must never write to the camera.
  If a test needs a new MTP operation, add it to the allowlist in `tests/camera_readonly_test.py` only if it cannot change anything on the camera.
- Keep one logical change per commit, and keep formatting-only changes separate from changes in behaviour.
- Do not edit `six.py` in place.
  It is a bundled third-party file.
- In Markdown files, break lines only at the end of a sentence.
  This keeps diffs small.

## Known gaps

These are good places to start:

- Python 3.12 and later fail at start-up, because the bundled `six` 1.9.0 does not support their import system.
- The graphical front end is only tested for how it splits its option string, and none of its windows are exercised.
- The offline suite does not exercise `airnefcmd.py` beyond argument parsing and a failed connection, so most of its logic is only covered by the camera test.
- Canon and Sony cameras, Windows and Linux have not been tested in this fork.
