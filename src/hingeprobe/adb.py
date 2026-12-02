"""Thin adb wrapper. Every command that is run is recorded, so the report
can show exactly what was sent to the device."""

import os
import shutil
import subprocess
import time
from typing import List, Optional


class AdbError(RuntimeError):
    pass


def find_sdk() -> Optional[str]:
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        p = os.environ.get(var)
        if p and os.path.isdir(p):
            return p
    for p in ("~/Library/Android/sdk", "~/Android/Sdk"):
        p = os.path.expanduser(p)
        if os.path.isdir(p):
            return p
    return None


def find_adb(explicit: Optional[str] = None) -> str:
    if explicit:
        return explicit
    sdk = find_sdk()
    if sdk:
        cand = os.path.join(sdk, "platform-tools", "adb")
        if os.path.exists(cand):
            return cand
    found = shutil.which("adb")
    if found:
        return found
    raise AdbError("adb not found. Set ANDROID_HOME or pass --adb.")


def find_build_tool(name: str) -> Optional[str]:
    """Newest copy of a build-tools binary such as aapt2, or None."""
    sdk = find_sdk()
    if sdk:
        root = os.path.join(sdk, "build-tools")
        if os.path.isdir(root):
            def key(v):
                return [int(x) if x.isdigit() else 0 for x in v.replace("-", ".").split(".")]
            for ver in sorted(os.listdir(root), key=key, reverse=True):
                cand = os.path.join(root, ver, name)
                if os.path.exists(cand):
                    return cand
    return shutil.which(name)


class Result:
    def __init__(self, argv: List[str], rc: int, out: bytes, err: bytes, seconds: float):
        self.argv = argv
        self.rc = rc
        self.raw = out
        self.err = err.decode("utf-8", "replace")
        self.seconds = seconds

    @property
    def out(self) -> str:
        return self.raw.decode("utf-8", "replace").replace("\r\n", "\n")


class Adb:
    def __init__(self, serial: str, adb_path: Optional[str] = None):
        self.serial = serial
        self.adb_path = find_adb(adb_path)
        self.log = []  # list of dicts, in order

    def run(self, *args: str, timeout: float = 60, record: bool = True) -> Result:
        argv = [self.adb_path, "-s", self.serial] + list(args)
        t0 = time.time()
        try:
            p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
            res = Result(argv, p.returncode, p.stdout, p.stderr, time.time() - t0)
        except subprocess.TimeoutExpired as e:
            res = Result(argv, 124, e.stdout or b"", (e.stderr or b"") + b"\n[timeout]", time.time() - t0)
        if record:
            self.log.append({
                "command": "adb -s %s %s" % (self.serial, " ".join(args)),
                "exit_code": res.rc,
                "seconds": round(res.seconds, 3),
            })
        return res

    def shell(self, command: str, timeout: float = 60, record: bool = True) -> Result:
        return self.run("shell", command, timeout=timeout, record=record)

    def emu(self, *args: str) -> Result:
        return self.run("emu", *args, timeout=20)

    def exec_out(self, command: str, timeout: float = 60) -> Result:
        return self.run("exec-out", command, timeout=timeout)

    def getprop(self, name: str) -> str:
        return self.shell("getprop " + name, record=False).out.strip()
