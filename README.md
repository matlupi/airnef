# airnef - Wireless download from your camera

Airnef is an open-source utility for downloading images and movies from a WiFi-equipped camera.
It was written by Horshack for Nikon cameras with built-in WiFi or a WU-1a/WU-1b adapter, and also supports Canon and Sony cameras.
It has a graphical front end (`airnef.pyw`) and a command line tool (`airnefcmd.py`), and is licensed under GPL v3.

This repository is a fork of [horshack-dpreview/airnef](https://github.com/horshack-dpreview/airnef), version 1.1, updated to run from source on Python 3.11.

## Requirements

- Python 3.11.
  Python 3.12 and later do not work yet, because of the bundled copy of `six`.
- Tk support in that Python, for the graphical front end only.
- No third-party packages are needed to run the program.

## Quick start

```bash
git clone https://github.com/matlupi/airnef.git
cd airnef
```

Connect the computer to the camera's WiFi network, then list what is on the card without downloading anything:

```bash
python airnefcmd.py --action listfiles
```

Download everything that has not been downloaded before into a directory:

```bash
python airnefcmd.py --outputdir ~/Pictures/airnef
```

Or start the graphical front end:

```bash
python airnef.pyw
```

`python airnefcmd.py --help` lists every option.

## Connecting to the camera

Airnef talks to the camera at `192.168.1.1` by default, which is the address a Nikon camera uses when the computer joins the camera's own WiFi network.
If the camera is on another address, pass it with `--ipaddress`.

How to enable WiFi on each camera brand is described in the [online manual](https://horshack-dpreview.github.io/airnef/).

## Useful options

| Option | Effect |
|---|---|
| `--action listfiles` | List files instead of downloading them |
| `--extlist NEF JPG` | Only these file types |
| `--startdate 12/05/14` | Only files captured on or after this date (`mm/dd/yy`) |
| `--slot first`, `second` or `both` | Which card slot to read |
| `--ifexists skip` | What to do when the local file already exists |
| `--downloadhistory ignore` | Download files again even if a previous run fetched them |

By default Airnef may set the camera's clock from the computer and, on Nikon cameras, updates the list of images selected for transfer on the camera.
To leave the camera untouched, add:

```bash
--maxclockdeltabeforesync disablesync --cameratransferlist ignore
```

Airnef never deletes or formats anything on the camera.

## Status of this fork

| Area | State |
|---|---|
| Nikon D750, both card slots: listing, thumbnails, downloads | Tested on a real camera |
| Graphical front end | Starts; not tested further |
| Canon and Sony cameras | Not tested in this fork |
| Windows and Linux | Not tested in this fork |

## Documentation

The [online manual](https://horshack-dpreview.github.io/airnef/) of the original project is the full reference for the front end, the command line options and the renaming engine.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup, the checks and the tests.

## License and disclaimer

Airnef is licensed under GPL v3, see [LICENSE](LICENSE).
It comes with no warranty and you use it at your own risk, as set out in sections 15 and 16 of the license.

Nikon, Canon and Sony are trademarks of their respective owners.
They are named here only to say which cameras the software works with.
This project is not affiliated with, endorsed by or supported by any camera manufacturer.
