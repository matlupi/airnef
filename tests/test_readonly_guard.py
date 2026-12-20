# Copyright (C) 2026, Matteo Lupi
# This file is part of airnef and is licensed under GPL v3: http://www.gnu.org/licenses/gpl-3.0.html

#
# Checks, without a camera, that the read-only guard used by the camera test
# refuses every MTP operation that could change the camera.
#

import struct

import pytest

import camera_readonly_test as crt
import mtpdef
import mtpwifi

ALLOWED_OPS = set(getattr(mtpdef, name) for name in crt.READ_ONLY_MTP_OP_NAMES)
ALL_OPS = sorted(
    (name, value)
    for (name, value) in vars(mtpdef).items()
    if name.startswith("MTP_OP_") and isinstance(value, int)
)
NON_ALLOWED_OP_NAMES = [name for (name, value) in ALL_OPS if value not in ALLOWED_OPS]


class UntouchableSocket(object):
    def __getattr__(self, name):
        raise AssertionError(
            "guard let an operation reach the socket ({:s})".format(name)
        )


@pytest.fixture
def guard(monkeypatch, tmp_path):
    passedThrough = []

    def fakeRealExecMtpOp(s, mtpOp, *args, **kwargs):
        passedThrough.append(mtpOp)
        return mtpwifi.MtpTcpCmdResult(0x2001, 0, b"")

    monkeypatch.setattr(mtpwifi, "execMtpOp", fakeRealExecMtpOp)
    traceFilename = tmp_path / "trace.txt"
    guarded = crt.installGuard(str(traceFilename))
    return (guarded, passedThrough, traceFilename)


def test_mtpdef_defines_operations_outside_the_allowlist():
    assert len(NON_ALLOWED_OP_NAMES) > 40


@pytest.mark.parametrize("opName", NON_ALLOWED_OP_NAMES)
def test_non_allowlisted_operation_is_refused(guard, opName):
    guarded, passedThrough, traceFilename = guard
    with pytest.raises(crt.BlockedMtpOpError):
        guarded(UntouchableSocket(), getattr(mtpdef, opName), b"", b"")
    assert passedThrough == []
    assert crt.BLOCKED_MARKER in traceFilename.read_text()


@pytest.mark.parametrize(
    "opName",
    [
        "MTP_OP_DeleteObject",
        "MTP_OP_FormatStore",
        "MTP_OP_SendObjectInfo",
        "MTP_OP_SendObject",
        "MTP_OP_InitiateCapture",
        "MTP_OP_SetDevicePropValue",
        "MTP_OP_Canon_SetDevicePropValue",
        "MTP_OP_Sony_Set_Request",
        "MTP_OP_NotifyFileAcquisitionStart",
        "MTP_OP_NotifyFileAcquisitionEnd",
        "MTP_OP_SetTransferListLock",
    ],
)
def test_camera_modifying_operation_is_not_on_the_allowlist(opName):
    assert getattr(mtpdef, opName) not in ALLOWED_OPS


def test_unknown_opcode_is_refused(guard):
    guarded, passedThrough, traceFilename = guard
    with pytest.raises(crt.BlockedMtpOpError):
        guarded(UntouchableSocket(), 0xFFFF)
    assert passedThrough == []


@pytest.mark.parametrize("opName", crt.READ_ONLY_MTP_OP_NAMES)
def test_allowlisted_operation_passes_through(guard, opName):
    guarded, passedThrough, traceFilename = guard
    guarded(None, getattr(mtpdef, opName))
    assert passedThrough == [getattr(mtpdef, opName)]
    assert crt.BLOCKED_MARKER not in traceFilename.read_text()


def test_listing_parser():
    sample = (
        "\rprogress...\r12/19/26 03:04:05 PM     24,123,456 DCIM\\100NIKON\\DSC_0001.NEF\n"
        "12/19/26 03:04:07 PM      1,234,567 CARD2\\DCIM\\100NIKON\\DSC_0002.JPG\n"
        "           2 File(s)     25,358,023 bytes\n"
    )
    entries = crt.parseListing(sample)
    assert [entry[1] for entry in entries] == [24123456, 1234567]
    assert crt.cameraPathBasename(entries[0][2]) == "DSC_0001.NEF"
    assert crt.cameraPathBasename(entries[1][2]) == "DSC_0002.JPG"
    assert entries[1][0] - entries[0][0] == 2


def test_safe_options_are_accepted_by_airnefcmd(tmp_path):
    report = crt.Report(str(tmp_path))
    airnefArgs = crt.SAFE_ARGS + [
        "--connecttimeout",
        "3",
        "--ipaddress",
        "127.0.0.1",
        "--action",
        "listfiles",
    ]
    exitCode, outputText, traceText = crt.runStep(
        report, "no-camera", airnefArgs, 60, fCheckResult=False
    )
    assert "Connection Failed" in outputText
    assert crt.UNHANDLED_EXCEPTION_MARKER not in outputText
    assert exitCode != 0
    assert traceText == ""


#
# object handle trimming (one file per card)
#

FOLDER_HANDLES = (0x11004000, 0x1119C000)


def packHandles(handles):
    return struct.pack("<I" + "I" * len(handles), len(handles), *handles)


def unpackHandles(data):
    (count,) = struct.unpack("<I", data[0:4])
    return list(struct.unpack("<" + "I" * count, data[4 : 4 + count * 4]))


def packObjectInfo(handle):
    objectFormat = (
        mtpdef.MTP_OBJFORMAT_Assocation if handle in FOLDER_HANDLES else 0x3801
    )
    return struct.pack("<IH", 0x00010001, objectFormat) + b"\x00" * 46


def makeTrimmingGuard(monkeypatch, tmp_path, cameraHandles, maxFilesPerCard):
    opsSent = []

    def fakeRealExecMtpOp(s, mtpOp, cmdArgsPacked=b"", *args, **kwargs):
        opsSent.append(mtpOp)
        if mtpOp == mtpdef.MTP_OP_GetObjectHandles:
            return mtpwifi.MtpTcpCmdResult(0x2001, 0, packHandles(cameraHandles))
        if mtpOp == mtpdef.MTP_OP_GetObjectInfo:
            (handle,) = struct.unpack("<I", cmdArgsPacked)
            return mtpwifi.MtpTcpCmdResult(0x2001, 0, packObjectInfo(handle))
        return mtpwifi.MtpTcpCmdResult(0x2001, 0, b"")

    monkeypatch.setattr(mtpwifi, "execMtpOp", fakeRealExecMtpOp)
    guarded = crt.installGuard(str(tmp_path / "trace.txt"), maxFilesPerCard)
    return (guarded, opsSent)


def getHandlesThroughGuard(guarded):
    result = guarded(
        None, mtpdef.MTP_OP_GetObjectHandles, struct.pack("<III", 0x00010001, 0, 0)
    )
    return unpackHandles(result.dataReceived)


def test_handle_list_is_trimmed_to_last_file(monkeypatch, tmp_path):
    cameraHandles = list(FOLDER_HANDLES) + list(range(0x20000001, 0x20000001 + 540))
    guarded, opsSent = makeTrimmingGuard(monkeypatch, tmp_path, cameraHandles, 1)
    assert getHandlesThroughGuard(guarded) == [cameraHandles[-1]]
    assert opsSent.count(mtpdef.MTP_OP_GetObjectInfo) == 1


def test_trimming_skips_folders_at_the_end_of_the_list(monkeypatch, tmp_path):
    cameraHandles = [0x20000001, 0x20000002] + list(FOLDER_HANDLES)
    guarded, opsSent = makeTrimmingGuard(monkeypatch, tmp_path, cameraHandles, 1)
    assert getHandlesThroughGuard(guarded) == [0x20000002]


def test_trimming_keeps_camera_order_for_more_than_one_file(monkeypatch, tmp_path):
    cameraHandles = list(FOLDER_HANDLES) + [0x20000001, 0x20000002, 0x20000003]
    guarded, opsSent = makeTrimmingGuard(monkeypatch, tmp_path, cameraHandles, 2)
    assert getHandlesThroughGuard(guarded) == [0x20000002, 0x20000003]


@pytest.mark.parametrize(
    "cameraHandles", [[], list(FOLDER_HANDLES)], ids=["empty card", "folders only"]
)
def test_trimming_a_card_without_files_gives_an_empty_list(
    monkeypatch, tmp_path, cameraHandles
):
    guarded, opsSent = makeTrimmingGuard(monkeypatch, tmp_path, cameraHandles, 1)
    assert getHandlesThroughGuard(guarded) == []


def test_handle_list_is_untouched_without_trimming(monkeypatch, tmp_path):
    cameraHandles = list(FOLDER_HANDLES) + [0x20000001, 0x20000002]
    guarded, opsSent = makeTrimmingGuard(monkeypatch, tmp_path, cameraHandles, 0)
    assert getHandlesThroughGuard(guarded) == cameraHandles
    assert opsSent == [mtpdef.MTP_OP_GetObjectHandles]


@pytest.mark.parametrize(
    "bitmapText, expectedSlots",
    [
        ("[cardsPresentBitmap=0x0001]", ["first"]),
        ("[cardsPresentBitmap=0x0002]", ["second"]),
        ("[cardsPresentBitmap=0x0003]", ["first", "second"]),
        ("no storage line at all", []),
    ],
)
def test_card_slots_are_read_from_airnefcmd_output(bitmapText, expectedSlots):
    assert (
        crt.parseCardSlots(
            "storageId to be used for this invocation: 00010001 " + bitmapText
        )
        == expectedSlots
    )
