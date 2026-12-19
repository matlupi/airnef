#!/usr/bin/env python3

#
#############################################################################
#
# camera_readonly_test.py - Offline, read-only smoke test of airnefcmd
# against a real camera.
#
# Runs airnefcmd.py as a child process with every camera-modifying option
# disabled and with mtpwifi.execMtpOp() wrapped so that any MTP operation
# not on a read-only allowlist is refused before a single byte of it is
# sent to the camera.
#
# Usage (computer already joined to the camera's Wifi network):
#
#	python3 tests/camera_readonly_test.py
#	python3 tests/camera_readonly_test.py --ipaddress 192.168.1.1
#	python3 tests/camera_readonly_test.py --selftest      (no camera needed)
#
# Results are written to tests/results/<timestamp>/ - see SUMMARY.txt there.
#
#############################################################################
#

import argparse
import os
import platform
import re
import runpy
import shutil
import subprocess
import sys
import threading
import time

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AIRNEFCMD = os.path.join(REPO_DIR, 'airnefcmd.py')

#
# the only MTP operations the guard lets through. all of them only read
# from the camera, apart from opening/closing the session itself
#
READ_ONLY_MTP_OP_NAMES = [
	'MTP_OP_GetDeviceInfo',
	'MTP_OP_OpenSession',
	'MTP_OP_CloseSession',
	'MTP_OP_GetStorageIDs',
	'MTP_OP_GetStorageInfo',
	'MTP_OP_GetNumObjects',
	'MTP_OP_GetObjectHandles',
	'MTP_OP_GetObjectInfo',
	'MTP_OP_GetObject',
	'MTP_OP_GetThumb',
	'MTP_OP_GetLargeThumb',
	'MTP_OP_GetPartialObject',
	'MTP_OP_GetDevicePropValue',
]

#
# airnefcmd options that switch off everything it would otherwise change on
# the camera: clock sync, removal of images from the in-camera transfer list,
# Sony LCD messages and Sony sleep. the remaining options keep the run
# deterministic and make it exit instead of retrying forever
#
SAFE_ARGS = [
	'--maxclockdeltabeforesync', 'disablesync',
	'--cameratransferlist', 'ignore',
	'--sonyuniquecmdsenable', '0',
	'--camerasleepwhendone', 'no',
	'--realtimedownload', 'disabled',
	'--downloadhistory', 'ignore',
	'--mtpobjcache', 'disabled',
	'--ifexists', 'uniquename',
	'--retrycount', '0',
	'--logginglevel', 'debug',
	'--printstackframes', 'yes',
]

MAX_AUTO_DOWNLOAD_FILES = 20
MAX_AUTO_DOWNLOAD_BYTES = 1024 * 1024 * 1024

LISTING_LINE_RE = re.compile(r'^(\d\d/\d\d/\d\d \d\d:\d\d:\d\d [AP]M)\s+([\d,]+) (\S.*)$')
BLOCKED_MARKER = 'BLOCKED'

# airnefcmd prints this only for exceptions it does not handle itself, which is
# how a Python-version incompatibility shows up. handled errors such as a
# failed connection also print a traceback because of --printstackframes
UNHANDLED_EXCEPTION_MARKER = 'An exception occurred. Here is the stack trace information'


class BlockedMtpOpError(Exception):
	pass


#
#############################################################################
# child mode: run airnefcmd in-process behind the read-only guard
#############################################################################
#

def installGuard(traceFilename):
	sys.path.insert(0, REPO_DIR)
	import mtpdef
	import mtpwifi

	allowedOps = set(getattr(mtpdef, name) for name in READ_ONLY_MTP_OP_NAMES)
	realExecMtpOp = mtpwifi.execMtpOp
	traceFile = open(traceFilename, 'a')

	def trace(msg):
		traceFile.write("{:s} {:s}\n".format(time.strftime("%H:%M:%S"), msg))
		traceFile.flush()

	def guardedExecMtpOp(s, mtpOp, *args, **kwargs):
		opDesc = mtpdef.getMtpOpDesc(mtpOp)
		if mtpOp not in allowedOps:
			trace("{:s} {:s} - not sent to camera".format(BLOCKED_MARKER, opDesc))
			raise BlockedMtpOpError("read-only guard refused {:s}".format(opDesc))
		try:
			result = realExecMtpOp(s, mtpOp, *args, **kwargs)
		except BaseException as e:
			trace("FAILED  {:s} - {:s}: {:s}".format(opDesc, type(e).__name__, str(e)))
			raise
		trace("OK      {:s} - {:d} data bytes".format(opDesc, len(result.dataReceived)))
		return result

	mtpwifi.execMtpOp = guardedExecMtpOp
	return guardedExecMtpOp


def runGuardedChild(traceFilename, airnefArgs):
	installGuard(traceFilename)
	sys.argv = [AIRNEFCMD] + airnefArgs
	runpy.run_path(AIRNEFCMD, run_name='__main__')


#
#############################################################################
# orchestrator
#############################################################################
#

class Report(object):
	def __init__(self, resultsDir):
		self.resultsDir = resultsDir
		self.lines = []
		self.failures = 0

	def say(self, msg=""):
		print(msg)
		sys.stdout.flush()
		self.lines.append(msg)

	def check(self, passed, desc):
		self.say("  [{:s}] {:s}".format("PASS" if passed else "FAIL", desc))
		if not passed:
			self.failures += 1
		return passed

	def write(self):
		with open(os.path.join(self.resultsDir, 'SUMMARY.txt'), 'w') as f:
			f.write("\n".join(self.lines) + "\n")


def appDataLogFilename():
	if platform.system() == 'Darwin':
		appDataDir = os.path.expanduser('~/Library/Application Support/airnef/appdata')
	elif platform.system() == 'Windows':
		appDataDir = os.path.join(os.getenv('LOCALAPPDATA', ''), 'airnef', 'appdata')
	else:
		appDataDir = os.path.join(REPO_DIR, 'appdata')
	return os.path.join(appDataDir, 'airnefcmd-log-last.txt')


#
# runs one guarded airnefcmd session. returns (exitCode, outputText, traceText)
#
def runStep(report, stepName, airnefArgs, timeoutSecs, fCheckResult=True):
	outputFilename = os.path.join(report.resultsDir, stepName + '.output.txt')
	traceFilename = os.path.join(report.resultsDir, stepName + '.mtp-trace.txt')
	cmd = [sys.executable, os.path.abspath(__file__), '--guarded-child', traceFilename, '--'] + airnefArgs
	report.say("")
	report.say("=== {:s}".format(stepName))
	report.say("  airnefcmd args: {:s}".format(" ".join(airnefArgs)))

	env = dict(os.environ)
	env['PYTHONUNBUFFERED'] = '1'
	env['PYTHONIOENCODING'] = 'utf-8'
	process = subprocess.Popen(cmd, cwd=REPO_DIR, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
	timedOut = []
	def onTimeout():
		timedOut.append(True)
		process.kill()
	watchdog = threading.Timer(timeoutSecs, onTimeout)
	watchdog.start()
	chunks = []
	try:
		with open(outputFilename, 'wb') as outputFile:
			while True:
				chunk = process.stdout.read1(4096)
				if not chunk:
					break
				chunks.append(chunk)
				outputFile.write(chunk)
				sys.stdout.buffer.write(chunk)
				sys.stdout.buffer.flush()
		exitCode = process.wait()
	finally:
		watchdog.cancel()
	print("")

	if os.path.exists(appDataLogFilename()):
		shutil.copyfile(appDataLogFilename(), os.path.join(report.resultsDir, stepName + '.airnefcmd-log.txt'))
	traceText = ""
	if os.path.exists(traceFilename):
		with open(traceFilename) as f:
			traceText = f.read()
	outputText = b"".join(chunks).decode('utf-8', errors='replace')

	if fCheckResult:
		report.check(not timedOut, "{:s}: finished within {:d} seconds".format(stepName, timeoutSecs))
		report.check(exitCode == 0, "{:s}: exit code is 0 (got {:d})".format(stepName, exitCode))
		report.check(UNHANDLED_EXCEPTION_MARKER not in outputText, "{:s}: no unhandled Python exception in output".format(stepName))
		report.check(BLOCKED_MARKER not in traceText, "{:s}: no camera-modifying MTP operation was attempted".format(stepName))
	report.say("  MTP operations sent: {:d}".format(len([l for l in traceText.splitlines() if ' OK ' in l or ' FAILED ' in l])))
	return (exitCode, outputText, traceText)


#
# extracts (captureEpoch, sizeBytes, cameraPath) for every file line of an
# airnefcmd 'listfiles' output
#
def parseListing(outputText):
	entries = []
	for line in re.split(r'[\r\n]+', outputText):
		match = LISTING_LINE_RE.match(line)
		if not match:
			continue
		try:
			captureEpoch = time.mktime(time.strptime(match.group(1), "%m/%d/%y %I:%M:%S %p"))
		except ValueError:
			continue
		entries.append((captureEpoch, int(match.group(2).replace(',', '')), match.group(3).strip()))
	return entries


def cameraPathBasename(cameraPath):
	return re.split(r'[\\/]', cameraPath)[-1]


def findLocalFiles(rootDir):
	found = {}
	for dirPath, dirNames, fileNames in os.walk(rootDir):
		for fileName in fileNames:
			found.setdefault(fileName.lower(), []).append(os.path.join(dirPath, fileName))
	return found


def runCameraTest(args):
	resultsDir = os.path.join(REPO_DIR, 'tests', 'results', time.strftime("%Y%m%d-%H%M%S"))
	os.makedirs(resultsDir)
	report = Report(resultsDir)
	report.say("airnef read-only camera test")
	report.say("  python:  {:s}".format(sys.version.replace("\n", " ")))
	report.say("  system:  {:s}".format(platform.platform()))
	report.say("  results: {:s}".format(resultsDir))
	try:
		gitRev = subprocess.check_output(['git', 'describe', '--always', '--dirty'], cwd=REPO_DIR, stderr=subprocess.DEVNULL).decode().strip()
	except Exception:
		gitRev = "unknown"
	report.say("  git rev: {:s}".format(gitRev))

	commonArgs = list(SAFE_ARGS)
	commonArgs += ['--connecttimeout', str(args.connecttimeout)]
	if args.ipaddress:
		commonArgs += ['--ipaddress', args.ipaddress]

	def finish():
		report.say("")
		report.say("RESULT: {:s}".format("ALL CHECKS PASSED" if report.failures == 0 else "{:d} CHECK(S) FAILED".format(report.failures)))
		report.say("Send back the whole directory: {:s}".format(resultsDir))
		report.write()
		return 0 if report.failures == 0 else 1

	#
	# step 1: full listing of the card
	#
	(exitCode, outputText, traceText) = runStep(report, '1-listfiles-all', commonArgs + ['--action', 'listfiles'], args.listtimeout)
	if exitCode != 0:
		report.say("  Could not list the camera - skipping the remaining steps.")
		return finish()
	allEntries = parseListing(outputText)
	if not report.check(len(allEntries) > 0, "1-listfiles-all: listing contains at least one file (found {:d})".format(len(allEntries))):
		report.say("  Nothing on the card to test with - skipping the remaining steps.")
		return finish()

	#
	# pick the subset used for the transfer steps: the newest capture, unless
	# the user gave a start date
	#
	if args.startdate:
		startDateStr = args.startdate
	else:
		newestEpoch = max(entry[0] for entry in allEntries)
		startDateStr = time.strftime("%m/%d/%y %H:%M:%S", time.localtime(newestEpoch))
	filterArgs = ['--startdate', startDateStr]
	report.say("  transfer steps limited to captures on/after {:s}".format(startDateStr))
	time.sleep(args.pausesecs)

	#
	# step 2: listing again with the date filter
	#
	(exitCode, outputText, traceText) = runStep(report, '2-listfiles-filtered', commonArgs + ['--action', 'listfiles'] + filterArgs, args.listtimeout)
	subsetEntries = parseListing(outputText) if exitCode == 0 else []
	subsetBytes = sum(entry[1] for entry in subsetEntries)
	report.check(len(subsetEntries) > 0, "2-listfiles-filtered: date filter selects at least one file (found {:d}, {:,} bytes)".format(len(subsetEntries), subsetBytes))
	if not args.startdate:
		allPaths = set(entry[2] for entry in allEntries)
		report.check(all(entry[2] in allPaths for entry in subsetEntries), "2-listfiles-filtered: every filtered file is also in the full listing")
	if not subsetEntries:
		return finish()
	for entry in subsetEntries:
		report.say("    {:13,}  {:s}".format(entry[1], entry[2]))
	time.sleep(args.pausesecs)

	#
	# steps 3 and 4: thumbnails of the subset
	#
	for (stepName, action) in (('3-getsmallthumbs', 'getsmallthumbs'), ('4-getlargethumbs', 'getlargethumbs')):
		outputDir = os.path.join(resultsDir, stepName)
		os.makedirs(outputDir)
		(exitCode, outputText, traceText) = runStep(report, stepName, commonArgs + ['--action', action, '--outputdir', outputDir] + filterArgs, args.transfertimeout)
		localFiles = findLocalFiles(outputDir)
		countLocalFiles = sum(len(paths) for paths in localFiles.values())
		emptyFiles = [path for paths in localFiles.values() for path in paths if os.path.getsize(path) == 0]
		report.say("  files written: {:d}".format(countLocalFiles))
		if exitCode == 0:
			report.check(countLocalFiles > 0, "{:s}: at least one thumbnail was written".format(stepName))
		report.check(not emptyFiles, "{:s}: no zero-length files".format(stepName))
		time.sleep(args.pausesecs)

	#
	# step 5: full download of the subset, verified against the listed sizes
	#
	if args.skipdownload:
		report.say("")
		report.say("=== 5-getfiles skipped (--skipdownload)")
		return finish()
	if not args.startdate and (len(subsetEntries) > MAX_AUTO_DOWNLOAD_FILES or subsetBytes > MAX_AUTO_DOWNLOAD_BYTES):
		report.say("")
		report.say("=== 5-getfiles skipped: subset is {:d} files / {:,} bytes, above the automatic limit.".format(len(subsetEntries), subsetBytes))
		report.say("    Re-run with an explicit --startdate to download anyway.")
		return finish()
	stepName = '5-getfiles'
	outputDir = os.path.join(resultsDir, stepName)
	os.makedirs(outputDir)
	(exitCode, outputText, traceText) = runStep(report, stepName, commonArgs + ['--action', 'getfiles', '--outputdir', outputDir] + filterArgs, args.transfertimeout)
	localFiles = findLocalFiles(outputDir)
	for (captureEpoch, sizeBytes, cameraPath) in subsetEntries:
		baseName = cameraPathBasename(cameraPath)
		localSizes = [os.path.getsize(path) for path in localFiles.get(baseName.lower(), [])]
		report.check(sizeBytes in localSizes, "{:s}: {:s} downloaded with listed size {:,} (local sizes: {:s})".format(stepName, baseName, sizeBytes, str(localSizes)))
	leftovers = [path for paths in localFiles.values() for path in paths if path.lower().endswith(('.part', '.tmp'))]
	report.check(not leftovers, "{:s}: no partial/temporary files left behind".format(stepName))
	if not args.keepdownloads:
		shutil.rmtree(outputDir, ignore_errors=True)
		report.say("  downloaded files deleted from this computer after verification (use --keepdownloads to keep them)")
	return finish()


#
#############################################################################
# self test: exercises the guard and the parser without a camera
#############################################################################
#

class UntouchableSocket(object):
	def __getattr__(self, name):
		raise AssertionError("guard let an operation reach the socket ({:s})".format(name))


def runSelfTest():
	failures = []
	def check(passed, desc):
		print("  [{:s}] {:s}".format("PASS" if passed else "FAIL", desc))
		if not passed:
			failures.append(desc)

	import tempfile
	tempDir = tempfile.mkdtemp(prefix='airnef-selftest-')
	traceFilename = os.path.join(tempDir, 'trace.txt')
	sys.path.insert(0, REPO_DIR)
	import mtpdef
	import mtpwifi

	passedThrough = []
	def fakeRealExecMtpOp(s, mtpOp, *args, **kwargs):
		passedThrough.append(mtpOp)
		return mtpwifi.MtpTcpCmdResult(0x2001, 0, b'')
	mtpwifi.execMtpOp = fakeRealExecMtpOp
	guarded = installGuard(traceFilename)

	print("guard: operations that must be refused")
	allowedOps = set(getattr(mtpdef, name) for name in READ_ONLY_MTP_OP_NAMES)
	allOps = sorted((value, name) for (name, value) in vars(mtpdef).items() if name.startswith('MTP_OP_') and isinstance(value, int))
	refusedCount = 0
	for (value, name) in allOps:
		if value in allowedOps:
			continue
		try:
			guarded(UntouchableSocket(), value, b'', b'')
			refused = False
		except BlockedMtpOpError:
			refused = True
		if not refused:
			check(False, "{:s} refused".format(name))
		refusedCount += 1
	check(not passedThrough, "all {:d} non-allowlisted operations defined in mtpdef.py were refused".format(refusedCount))
	for name in ('MTP_OP_DeleteObject', 'MTP_OP_FormatStore', 'MTP_OP_SendObject', 'MTP_OP_SetDevicePropValue', 'MTP_OP_Canon_SetDevicePropValue',
			'MTP_OP_Sony_Set_Request', 'MTP_OP_NotifyFileAcquisitionEnd', 'MTP_OP_InitiateCapture'):
		check(getattr(mtpdef, name) not in allowedOps, "{:s} is not on the allowlist".format(name))
	try:
		guarded(UntouchableSocket(), 0xffff)
		check(False, "unknown opcode refused")
	except BlockedMtpOpError:
		check(True, "unknown opcode refused")

	print("guard: operations that must pass")
	for name in READ_ONLY_MTP_OP_NAMES:
		guarded(None, getattr(mtpdef, name))
	check(len(passedThrough) == len(READ_ONLY_MTP_OP_NAMES), "all {:d} allowlisted operations passed through".format(len(READ_ONLY_MTP_OP_NAMES)))
	with open(traceFilename) as f:
		traceText = f.read()
	check(traceText.count(BLOCKED_MARKER) == refusedCount + 1, "every refusal was written to the trace file")

	print("listing parser")
	sample = "\rprogress...\r12/19/26 03:04:05 PM     24,123,456 DCIM\\100NIKON\\DSC_0001.NEF\n" \
		"12/19/26 03:04:07 PM      1,234,567 CARD2\\DCIM\\100NIKON\\DSC_0002.JPG\n" \
		"           2 File(s)     25,358,023 bytes\n"
	entries = parseListing(sample)
	check(len(entries) == 2, "two file lines parsed (got {:d})".format(len(entries)))
	if len(entries) == 2:
		check(entries[0][1] == 24123456 and entries[1][1] == 1234567, "sizes parsed")
		check(cameraPathBasename(entries[0][2]) == 'DSC_0001.NEF', "basename extracted from camera path")
		check(entries[1][0] - entries[0][0] == 2, "capture times parsed")

	print("guarded airnefcmd run against 127.0.0.1 (expects a refused connection, not an argument error)")
	resultsDir = os.path.join(tempDir, 'results')
	os.makedirs(resultsDir)
	report = Report(resultsDir)
	(exitCode, outputText, traceText) = runStep(report, 'selftest-listfiles', SAFE_ARGS + ['--connecttimeout', '3', '--ipaddress', '127.0.0.1', '--action', 'listfiles'], 60, fCheckResult=False)
	check('Connection Failed' in outputText, "airnefcmd accepted the safe options and reached the connection attempt")
	check(UNHANDLED_EXCEPTION_MARKER not in outputText, "no unhandled Python exception")
	check(exitCode != 0, "non-zero exit code without a camera (got {:d})".format(exitCode))
	shutil.rmtree(tempDir, ignore_errors=True)

	print("")
	print("SELFTEST RESULT: {:s}".format("ALL CHECKS PASSED" if not failures else "{:d} CHECK(S) FAILED".format(len(failures))))
	return 0 if not failures else 1


def main():
	if len(sys.argv) >= 4 and sys.argv[1] == '--guarded-child' and sys.argv[3] == '--':
		runGuardedChild(sys.argv[2], sys.argv[4:])
		return 0

	parser = argparse.ArgumentParser(description='Offline, read-only smoke test of airnefcmd against a real camera.')
	parser.add_argument('--ipaddress', help='IP address of camera. Default is airnefcmd\'s own default (192.168.1.1)', default=None)
	parser.add_argument('--startdate', help='Limit the thumbnail/download steps to captures on or after this date, "mm/dd/yy" or "mm/dd/yy hh:mm:ss". Default is the newest capture on the card', default=None)
	parser.add_argument('--skipdownload', help='Skip the full-size download step', action='store_true')
	parser.add_argument('--keepdownloads', help='Keep the full-size files downloaded in step 5 instead of deleting them after verification', action='store_true')
	parser.add_argument('--connecttimeout', help='Seconds to wait for the camera connection. Default is %(default)s', type=int, default=10)
	parser.add_argument('--listtimeout', help='Seconds allowed for each listing step. Default is %(default)s', type=int, default=1800)
	parser.add_argument('--transfertimeout', help='Seconds allowed for each thumbnail/download step. Default is %(default)s', type=int, default=1800)
	parser.add_argument('--pausesecs', help='Seconds to wait between camera sessions. Default is %(default)s', type=int, default=3)
	parser.add_argument('--selftest', help='Check the read-only guard and the parser without a camera, then exit', action='store_true')
	args = parser.parse_args()

	if args.selftest:
		return runSelfTest()
	return runCameraTest(args)


if __name__ == "__main__":
	sys.exit(main())
