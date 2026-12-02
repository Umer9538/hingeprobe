"""Command line entry point."""

import argparse
import datetime
import json
import os
import signal
import subprocess
import sys
import time

from . import __version__, manifest as manifest_mod, oracles, report
from .adb import Adb, AdbError, find_adb
from .runner import Runner, RunError

EXIT_OK, EXIT_FAIL, EXIT_ERROR = 0, 1, 2


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def pick_serial(adb_path: str, wanted):
    """Return (serial, error). Never picks a physical device by itself."""
    out = subprocess.run([adb_path, "devices"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         timeout=30).stdout.decode("utf-8", "replace")
    devices = {}
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            devices[parts[0]] = parts[1]
    if wanted:
        if wanted not in devices:
            return None, "device %s is not listed by adb devices" % wanted
        if devices[wanted] != "device":
            return None, "device %s is %s" % (wanted, devices[wanted])
        return wanted, None
    emus = [s for s, st in devices.items() if s.startswith("emulator-") and st == "device"]
    if len(emus) == 1:
        return emus[0], None
    if not emus:
        return None, "no running emulator found; start one or pass --serial"
    return None, "several emulators are running (%s); pass --serial" % ", ".join(emus)


def _warn_leftovers(leftovers, serial) -> None:
    if leftovers:
        print("warning: after restoring, %s still differs from how it was found: %s"
              % (serial, "; ".join(leftovers)), file=sys.stderr)


def cmd_run(args) -> int:
    def progress(msg):
        if not args.quiet:
            print("[hingeprobe] " + msg, file=sys.stderr, flush=True)

    try:
        adb_path = find_adb(args.adb)
    except AdbError as e:
        print("error: %s" % e, file=sys.stderr)
        return EXIT_ERROR
    serial, err = pick_serial(adb_path, args.serial)
    if err:
        print("error: %s" % err, file=sys.stderr)
        return EXIT_ERROR
    target = args.target
    apk = package = None
    if os.path.isfile(target):
        apk = os.path.abspath(target)
    elif target.endswith(".apk"):
        print("error: APK not found: %s" % target, file=sys.stderr)
        return EXIT_ERROR
    else:
        package = target
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    adb = Adb(serial, adb_path)
    runner = Runner(adb, out_dir, apk=apk, package=package, activity=args.activity, settle=args.settle,
                    keep_raw=args.keep_raw, strict=args.strict, skip=args.skip, progress=progress,
                    compat_enable=args.compat_enable, compat_disable=args.compat_disable,
                    keep_installed=args.keep_installed, grant_permissions=not args.no_grant)
    device = runner.device_info()
    if not device["is_emulator"] and not args.allow_physical:
        print("error: %s is a physical device (%s). hingeprobe changes rotation, fold state, density and "
              "window settings, so it only runs on emulators unless you pass --allow-physical."
              % (serial, device["model"]), file=sys.stderr)
        return EXIT_ERROR
    def _terminate(signum, frame):
        raise KeyboardInterrupt

    # so `kill` and a closed terminal also restore the device settings
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _terminate)
    started, t0 = _now(), time.time()
    host = runner.host_info()
    leftovers = []

    def _cleanup():
        # A second Ctrl-C or kill must not cut the restore short. Ignored
        # signals are also ignored by the adb commands started from here.
        for name in ("SIGINT", "SIGTERM", "SIGHUP"):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), signal.SIG_IGN)
        leftovers.extend(runner.cleanup())

    try:
        app = runner.install_and_resolve()
        try:
            # prepare_device already changes settings (compat overrides,
            # stay-awake), so it is inside the part that is always undone
            runner.prepare_device()
            runner.run_plan()
        finally:
            _cleanup()
    except (RunError, AdbError) as e:
        print("error: %s" % e, file=sys.stderr)
        _warn_leftovers(leftovers, serial)
        return EXIT_ERROR
    except KeyboardInterrupt:
        print("interrupted: %s, no report written" % (
            "device settings were put back" if not leftovers else "see the warning below"), file=sys.stderr)
        _warn_leftovers(leftovers, serial)
        return EXIT_ERROR
    _warn_leftovers(leftovers, serial)
    static = oracles.static_oracle(runner.manifest, runner.runtime_orientations, runner.runtime_in_code)
    rep = report.build(host, device, app, runner.steps, static, started, _now(), time.time() - t0,
                       adb.log, runner.focus_observation,
                       {"settle_seconds": args.settle, "strict": args.strict, "skip": args.skip or [],
                        "allow_physical": args.allow_physical, "compat_overrides": runner.compat_applied,
                        "keep_installed": args.keep_installed, "grant_permissions": not args.no_grant, "uninstalled_after_run": bool(runner.uninstalled)})
    paths = report.write(rep, out_dir)
    s = rep["summary"]
    o = s["oracle_results"]
    print("hingeprobe %s: %s" % (__version__, app["package"]))
    for tid, t in rep["tests"].items():
        detail = ", ".join("%s %s" % (n.replace("_", " "), v["status"]) for n, v in t["by_oracle"].items())
        print("  %-30s %-13s (%s)%s" % (tid, t["status"], detail, (
            "; %d step(s) not exercised" % len(t["steps_not_exercised"])) if t["steps_not_exercised"] else ""))
    print("  static cross-check               %s" % static["status"])
    print("  total: %d fail, %d pass, %d cannot-judge; steps %d exercised, %d blocked by app, %d not exercised"
          % (o["fail"], o["pass"], o["cannot_judge"], s["steps_exercised"], s["steps_blocked_by_app"],
             s["steps_not_exercised"]))
    for line in rep["observations"]:
        print("  note: " + line)
    print("  report: %s" % paths["markdown"])
    print("  json:   %s" % paths["json"])
    print("  This is evidence, not a verdict: Google has not published how it judges Tier 3.")
    return EXIT_FAIL if s["exit_code"] else EXIT_OK


def cmd_manifest(args) -> int:
    if not os.path.isfile(args.apk):
        print("error: APK not found: %s" % args.apk, file=sys.stderr)
        return EXIT_ERROR
    try:
        man = manifest_mod.read_manifest(args.apk, aapt2=None if args.no_aapt2 else "auto")
    except Exception as e:  # not a zip, no AndroidManifest.xml, or a manifest the reader cannot parse
        print("error: could not read a manifest from %s (%s: %s)" % (args.apk, type(e).__name__, e), file=sys.stderr)
        return EXIT_ERROR
    res = oracles.static_oracle(man)
    print(json.dumps({"manifest": man, "static_cross_check": res}, indent=1))
    return EXIT_OK


def cmd_render(args) -> int:
    try:
        with open(args.report, encoding="utf-8") as f:
            rep = json.load(f)
        text = report.render_markdown(rep)
    except OSError as e:
        print("error: cannot read %s: %s" % (args.report, e.strerror or e), file=sys.stderr)
        return EXIT_ERROR
    except (ValueError, KeyError, TypeError) as e:
        print("error: %s is not a hingeprobe report.json (%s: %s)" % (args.report, type(e).__name__, e),
              file=sys.stderr)
        return EXIT_ERROR
    sys.stdout.write(text)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="hingeprobe",
        description="Black-box adaptive-readiness runner for Android apps: folds, rotates and resizes an "
                    "emulator with adb and reports what the app did. Evidence, not a verdict.")
    p.add_argument("--version", action="version", version="hingeprobe " + __version__)
    sub = p.add_subparsers(dest="command")
    r = sub.add_parser("run", help="install, launch and drive the transition matrix")
    r.add_argument("target", help="path to an APK, or the package name of an installed app")
    r.add_argument("-s", "--serial", help="adb serial, e.g. emulator-5554 (default: the only running emulator)")
    r.add_argument("-o", "--out", default="hingeprobe-out", help="output directory (default: hingeprobe-out)")
    r.add_argument("--activity", help="activity to launch (default: the launcher activity)")
    r.add_argument("--allow-physical", action="store_true", help="allow running on a physical device")
    r.add_argument("--strict", action="store_true",
                   help="also count a letterbox or orientation lock that only shows on a display below "
                        "600dp (a folded cover screen) as a fail")
    r.add_argument("--settle", type=float, default=1.5, help="seconds to wait after each transition (default 1.5)")
    r.add_argument("--skip", action="append", metavar="KIND",
                   help="skip steps by kind or id fragment: rotate, fold, posture, density, split, "
                        "freeform-launch, resize, second-app (repeatable)")
    r.add_argument("--compat-disable", action="append", metavar="CHANGE",
                   help="run with an app-compat change disabled for this app (`am compat disable`), e.g. "
                        "UNIVERSAL_RESIZABLE_BY_DEFAULT to see the behaviour of Android 15 and earlier, where "
                        "orientation locks are honoured on large screens (repeatable; reset afterwards)")
    r.add_argument("--compat-enable", action="append", metavar="CHANGE",
                   help="run with an app-compat change enabled for this app (`am compat enable`) (repeatable)")
    r.add_argument("--keep-installed", action="store_true",
                   help="leave the app on the device. By default an APK that was not installed before the "
                        "run is uninstalled at the end; an app that was already there is never removed")
    r.add_argument("--no-grant", action="store_true",
                   help="install without -g. By default the APK is installed with `adb install -g`, which grants "
                        "the runtime permissions it declares so that no permission dialog covers the app")
    r.add_argument("--keep-raw", action="store_true", help="also save full dumpsys and logcat output per step")
    r.add_argument("--adb", help="path to adb (default: from ANDROID_HOME or PATH)")
    r.add_argument("-q", "--quiet", action="store_true", help="no progress lines on stderr")
    r.set_defaults(func=cmd_run)
    m = sub.add_parser("manifest", help="static cross-check only: print what the APK manifest declares")
    m.add_argument("apk")
    m.add_argument("--no-aapt2", action="store_true", help="use the built-in binary XML parser")
    m.set_defaults(func=cmd_manifest)
    d = sub.add_parser("render", help="render a report.json as Markdown on stdout")
    d.add_argument("report")
    d.set_defaults(func=cmd_render)
    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return EXIT_ERROR
    return args.func(args)
