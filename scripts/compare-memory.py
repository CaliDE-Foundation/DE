#!/usr/bin/env python3
"""Compare two complete memory-report JSON files without confusing session and process memory."""
import argparse
import json
import math
from pathlib import Path


def compare(before, after):
    for name, report in (("before", before), ("after", after)):
        if report.get("schema_version") != 2 or report.get("units") != "KiB":
            raise ValueError(f"{name}: unsupported report version/units")
        if not report.get("measurement_valid") or not report.get("component_pss_complete"):
            raise ValueError(f"{name}: incomplete or failed measurement")
        for key in ("median_component_pss_kib", "median_system_used_kib"):
            if not isinstance(report.get(key), (float, int)) or not math.isfinite(report[key]):
                raise ValueError(f"{name}: invalid {key}")
    for key in ("label", "selection"):
        if before.get(key) != after.get(key):
            raise ValueError(f"reports have different {key} values")
    for key in ("kernel", "architecture", "pid1_comm"):
        if before.get("environment", {}).get(key) != after.get("environment", {}).get(key):
            raise ValueError(f"reports have different environment.{key} values")
    before_ram = {sample["system_total_kib"] for sample in before.get("samples", [])}
    after_ram = {sample["system_total_kib"] for sample in after.get("samples", [])}
    if not before_ram or before_ram != after_ram:
        raise ValueError("reports have different or missing system RAM totals")
    if after.get("label") == "clean-login":
        if not all(report.get("compositor_present_all_samples") for report in (before, after)):
            raise ValueError("clean-login reports require a compositor in every sample")
        if after.get("environment", {}).get("pid1_comm") not in ("init", "systemd"):
            raise ValueError("cannot compare whole-system login memory from this sandbox/container")
    return {
        "component_pss_change_kib": after["median_component_pss_kib"] - before["median_component_pss_kib"],
        "system_used_change_kib": after["median_system_used_kib"] - before["median_system_used_kib"],
        "component_before_kib": before["median_component_pss_kib"],
        "component_after_kib": after["median_component_pss_kib"],
        "label": after["label"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        result = compare(json.loads(args.before.read_text()), json.loads(args.after.read_text()))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(f"Label: {result['label']}")
    print(f"Selected process PSS: {result['component_before_kib'] / 1024:.2f} -> {result['component_after_kib'] / 1024:.2f} MiB")
    print(f"Change in process PSS: {result['component_pss_change_kib'] / 1024:+.2f} MiB")
    if result["label"] == "clean-login":
        print(f"Change in whole-system usage: {result['system_used_change_kib'] / 1024:+.2f} MiB")
    else:
        print("Whole-system changes are excluded from the comparison: this is not a clean-login run.")
    print("Matching metadata does not establish identical hardware, workloads or enabled services.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
