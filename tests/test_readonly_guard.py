#
# Checks, without a camera, that the read-only guard used by the camera test
# refuses every MTP operation that could change the camera.
#

import pytest

import camera_readonly_test as crt
import mtpdef
import mtpwifi

ALLOWED_OPS = set(getattr(mtpdef, name) for name in crt.READ_ONLY_MTP_OP_NAMES)
ALL_OPS = sorted((name, value) for (name, value) in vars(mtpdef).items() if name.startswith('MTP_OP_') and isinstance(value, int))
NON_ALLOWED_OP_NAMES = [name for (name, value) in ALL_OPS if value not in ALLOWED_OPS]


class UntouchableSocket(object):
	def __getattr__(self, name):
		raise AssertionError("guard let an operation reach the socket ({:s})".format(name))


@pytest.fixture
def guard(monkeypatch, tmp_path):
	passedThrough = []
	def fakeRealExecMtpOp(s, mtpOp, *args, **kwargs):
		passedThrough.append(mtpOp)
		return mtpwifi.MtpTcpCmdResult(0x2001, 0, b'')
	monkeypatch.setattr(mtpwifi, 'execMtpOp', fakeRealExecMtpOp)
	traceFilename = tmp_path / 'trace.txt'
	guarded = crt.installGuard(str(traceFilename))
	return (guarded, passedThrough, traceFilename)


def test_mtpdef_defines_operations_outside_the_allowlist():
	assert len(NON_ALLOWED_OP_NAMES) > 40


@pytest.mark.parametrize('opName', NON_ALLOWED_OP_NAMES)
def test_non_allowlisted_operation_is_refused(guard, opName):
	(guarded, passedThrough, traceFilename) = guard
	with pytest.raises(crt.BlockedMtpOpError):
		guarded(UntouchableSocket(), getattr(mtpdef, opName), b'', b'')
	assert passedThrough == []
	assert crt.BLOCKED_MARKER in traceFilename.read_text()


@pytest.mark.parametrize('opName', [
	'MTP_OP_DeleteObject',
	'MTP_OP_FormatStore',
	'MTP_OP_SendObjectInfo',
	'MTP_OP_SendObject',
	'MTP_OP_InitiateCapture',
	'MTP_OP_SetDevicePropValue',
	'MTP_OP_Canon_SetDevicePropValue',
	'MTP_OP_Sony_Set_Request',
	'MTP_OP_NotifyFileAcquisitionStart',
	'MTP_OP_NotifyFileAcquisitionEnd',
	'MTP_OP_SetTransferListLock',
])
def test_camera_modifying_operation_is_not_on_the_allowlist(opName):
	assert getattr(mtpdef, opName) not in ALLOWED_OPS


def test_unknown_opcode_is_refused(guard):
	(guarded, passedThrough, traceFilename) = guard
	with pytest.raises(crt.BlockedMtpOpError):
		guarded(UntouchableSocket(), 0xffff)
	assert passedThrough == []


@pytest.mark.parametrize('opName', crt.READ_ONLY_MTP_OP_NAMES)
def test_allowlisted_operation_passes_through(guard, opName):
	(guarded, passedThrough, traceFilename) = guard
	guarded(None, getattr(mtpdef, opName))
	assert passedThrough == [getattr(mtpdef, opName)]
	assert crt.BLOCKED_MARKER not in traceFilename.read_text()


def test_listing_parser():
	sample = "\rprogress...\r12/19/26 03:04:05 PM     24,123,456 DCIM\\100NIKON\\DSC_0001.NEF\n" \
		"12/19/26 03:04:07 PM      1,234,567 CARD2\\DCIM\\100NIKON\\DSC_0002.JPG\n" \
		"           2 File(s)     25,358,023 bytes\n"
	entries = crt.parseListing(sample)
	assert [entry[1] for entry in entries] == [24123456, 1234567]
	assert crt.cameraPathBasename(entries[0][2]) == 'DSC_0001.NEF'
	assert crt.cameraPathBasename(entries[1][2]) == 'DSC_0002.JPG'
	assert entries[1][0] - entries[0][0] == 2


def test_safe_options_are_accepted_by_airnefcmd(tmp_path):
	report = crt.Report(str(tmp_path))
	airnefArgs = crt.SAFE_ARGS + ['--connecttimeout', '3', '--ipaddress', '127.0.0.1', '--action', 'listfiles']
	(exitCode, outputText, traceText) = crt.runStep(report, 'no-camera', airnefArgs, 60, fCheckResult=False)
	assert 'Connection Failed' in outputText
	assert crt.UNHANDLED_EXCEPTION_MARKER not in outputText
	assert exitCode != 0
	assert traceText == ''
