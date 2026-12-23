#!/usr/bin/env python3
"""Measure Linux memory for a Cali login or a launched compositor process tree."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
import platform
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path

COMPONENTS = {"cali-compositor", "cali-settingsd", "cali-statusd", "cali-notifyd", "cali-extd", "sookie", "Xwayland",
              "xdg-desktop-portal", "xdg-desktop-portal-gnome", "xdg-desktop-portal-gtk"}
COMPOSITORS = {"cali-compositor", "sookie"}


def fields(text):
    """Parse numeric Linux proc fields; memory fields are in KiB."""
    result = {}
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        words = value.split()
        if sep and words and words[0].isdigit():
            result[key] = int(words[0])
    return result


def process_name(cmdline):
    name = os.fsdecode(cmdline.split(b"\0")[0]).rsplit("/", 1)[-1]
    # Nix/makeWrapper launches binaries under these names.
    if name.startswith(".") and name.endswith("-wrapped"):
        name = name[1:-len("-wrapped")]
    return name


def descendants(parents, roots):
    selected = set(roots)
    while True:
        expanded = selected | {pid for pid, parent in parents.items() if parent in selected}
        if expanded == selected:
            return selected
        selected = expanded


def sample(proc=Path("/proc"), uid=None, roots=None):
    uid = os.getuid() if uid is None else uid
    memory = fields((proc / "meminfo").read_text())
    processes = {}
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if entry.stat().st_uid != uid:
                continue
            status = fields((entry / "status").read_text())
            name = process_name((entry / "cmdline").read_bytes())
            processes[int(entry.name)] = (entry, status, name)
        except (OSError, ValueError):
            continue  # The process may have exited during the scan.
    selected = descendants({pid: data[1].get("PPid") for pid, data in processes.items()}, roots) if roots else None
    rows = []
    for pid, (entry, status, name) in processes.items():
        if (selected is not None and pid not in selected) or (selected is None and name not in COMPONENTS):
            continue
        row = {"pid": pid, "name": name, "rss_kib": status.get("VmRSS"), "peak_rss_kib": status.get("VmHWM"),
               "pss_kib": None, "uss_kib": None, "swap_pss_kib": None}
        try:
            rollup = fields((entry / "smaps_rollup").read_text())
            row["pss_kib"] = rollup.get("Pss")
            if "Private_Clean" in rollup and "Private_Dirty" in rollup:
                row["uss_kib"] = rollup["Private_Clean"] + rollup["Private_Dirty"] + rollup.get("Private_Hugetlb", 0)
            row["swap_pss_kib"] = rollup.get("SwapPss")
        except OSError:
            pass  # Unavailable measurements must not become zero.
        rows.append(row)
    rows.sort(key=lambda row: (row["name"], row["pid"]))
    return {
        "system_used_kib": memory["MemTotal"] - memory["MemAvailable"],
        "system_total_kib": memory["MemTotal"],
        "system_swap_used_kib": memory.get("SwapTotal", 0) - memory.get("SwapFree", 0),
        "component_pss_kib": sum(row["pss_kib"] or 0 for row in rows),
        "component_pss_complete": bool(rows) and all(row["pss_kib"] is not None for row in rows),
        "compositor_present": any(row["name"] in COMPOSITORS for row in rows),
        "roots_present": all(pid in processes for pid in roots) if roots else None,
        "visible_process_count": len(processes),
        "processes": rows,
    }


def summarize(samples):
    complete = bool(samples) and all(s["component_pss_complete"] for s in samples)
    totals = [s["component_pss_kib"] for s in samples]
    return {
        "median_system_used_kib": statistics.median(s["system_used_kib"] for s in samples),
        "median_component_pss_kib": statistics.median(totals) if complete else None,
        "max_sampled_component_pss_kib": max(totals) if complete else None,
        "component_pss_change_kib": totals[-1] - totals[0] if complete else None,
        "component_pss_complete": complete,
        "compositor_present_all_samples": all(s["compositor_present"] for s in samples),
    }


def environment(proc=Path("/proc")):
    try:
        pid1 = (proc / "1/comm").read_text().strip()
    except OSError:
        pid1 = None
    return {"kernel": platform.release(), "architecture": platform.machine(), "pid1_comm": pid1}


def stop_child(child):
    # Own process group only; never signal an existing --pid target.
    if child is None:
        return
    try:
        os.killpg(child.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        child.wait(timeout=3)
    except subprocess.TimeoutExpired:
        pass
    # Clean up surviving descendants even if the launcher has already exited.
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    child.wait()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--interval", type=float, default=2)
    parser.add_argument("--settle", type=float, default=0, help="warm-up seconds before sampling")
    parser.add_argument("--pid", type=int, action="append", help="measure this existing process and its descendants")
    parser.add_argument("--require-compositor", action="store_true", help="fail if Cali/Sookie is absent from any sample")
    parser.add_argument("--label", default="unspecified", choices=("unspecified", "clean-login", "nested", "headless", "calibration"))
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--output", type=Path, help="also save the full JSON report")
    parser.add_argument("--command", nargs=argparse.REMAINDER, help="launch and measure a disposable command tree; logs go to stderr")
    args = parser.parse_args(argv)
    if not 1 <= args.samples <= 300 or not math.isfinite(args.interval) or not 0 <= args.interval <= 60:
        parser.error("samples must be 1..300 and interval 0..60 seconds")
    if not math.isfinite(args.settle) or not 0 <= args.settle <= 600:
        parser.error("settle must be 0..600 seconds")
    if args.pid and (args.command is not None or any(pid <= 0 for pid in args.pid)):
        parser.error("--pid must be positive and cannot be combined with --command")
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if command == []:
        parser.error("--command requires an executable")
    child = None
    samples = []
    failure = None
    roots = args.pid
    try:
        if command:
            child = subprocess.Popen(command, start_new_session=True, stdout=sys.stderr, stderr=sys.stderr)
            roots = [child.pid]
        # Check liveness throughout warm-up rather than waiting on a failed compositor.
        until = time.monotonic() + args.settle
        while time.monotonic() < until:
            if child and child.poll() is not None:
                raise RuntimeError(f"command exited during warm-up (status {child.returncode})")
            time.sleep(min(0.1, max(0, until - time.monotonic())))
        started = time.monotonic()
        for i in range(args.samples):
            if i:
                time.sleep(args.interval)
            if child and child.poll() is not None:
                raise RuntimeError(f"command exited before sampling finished (status {child.returncode})")
            current = sample(roots=roots)
            current["elapsed_seconds"] = round(time.monotonic() - started, 3)
            samples.append(current)
            if roots and not current["roots_present"]:
                raise RuntimeError("a requested process is not visible or exited")
    except (OSError, RuntimeError, KeyboardInterrupt) as error:
        failure = str(error) or "interrupted"
    finally:
        stop_child(child)
    context = environment()
    warnings = []
    if context["pid1_comm"] not in ("systemd", "init"):
        warnings.append(f"PID 1 is {context['pid1_comm']!r}; this may be a sandbox/container with no view of host desktop processes.")
    if args.label != "clean-login":
        warnings.append("Whole-system usage is not a clean-login desktop result; it includes other workloads visible in /proc/meminfo.")
    if not samples:
        failure = failure or "no samples collected"
    summary = summarize(samples) if samples else {}
    if samples and not summary["component_pss_complete"]:
        failure = failure or "component PSS is incomplete or no matching processes were found"
    if (args.require_compositor or not roots) and samples and not summary["compositor_present_all_samples"]:
        failure = failure or "Cali/Sookie was not present in every sample"
    report = {"schema_version": 2, "units": "KiB", "timestamp_utc": datetime.now(timezone.utc).isoformat(),
              "label": args.label, "selection": "process-tree" if roots else "named-components", "environment": context,
              "samples": samples, "warnings": warnings, "measurement_valid": failure is None, "error": failure, **summary}
    serialized = json.dumps(report, indent=2) + "\n"
    if args.output:
        try:
            args.output.write_text(serialized)
        except OSError as error:
            print(f"cannot save report: {error}", file=sys.stderr)
            return 2
    if args.json:
        print(serialized, end="")
    else:
        if summary:
            print(f"Whole system used (MemTotal - MemAvailable): {summary['median_system_used_kib'] / 1024:.1f} MiB median")
            pss = summary["median_component_pss_kib"]
            print("Selected processes PSS: unavailable/incomplete" if pss is None else f"Selected processes PSS: {pss / 1024:.1f} MiB median; {summary['max_sampled_component_pss_kib'] / 1024:.1f} MiB sampled maximum")
            for row in samples[-1]["processes"]:
                amount = "unavailable" if row["pss_kib"] is None else f"{row['pss_kib'] / 1024:.1f} MiB"
                print(f"  {row['pid']:>7}  {row['name']:<28} PSS {amount}")
        for warning in warnings:
            print(f"Note: {warning}")
        if failure:
            print(f"Measurement failed: {failure}", file=sys.stderr)
        print("PSS shares mapped pages fairly; it does not include all GPU/kernel allocations.")
    return 2 if failure else 0


if __name__ == "__main__":
    raise SystemExit(main())
