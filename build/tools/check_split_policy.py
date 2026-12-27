#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Compile the split SELinux policy with the actual stock vendor inputs, offline."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def policy_inputs(base, stock, target_files):
    def public(part):
        return base / (part.upper() if target_files else part) / "etc/selinux"

    def board(part):
        return stock / part if stock is not None else public(part)

    vendor = board("vendor")
    version = (vendor / "plat_sepolicy_vers.txt").read_text().strip()
    genfs = (vendor / "genfs_labels_version.txt").read_text().strip()
    if not re.fullmatch(r"\d+(?:\.\d+)?", version) or not genfs.isdecimal():
        raise ValueError("Invalid vendor policy or genfs version")
    plat = public("system")
    files = [plat / "plat_sepolicy.cil", plat / f"mapping/{version}.cil"]
    optional = [plat / f"mapping/{version}.compat.cil"]
    for part in ("system_ext", "product"):
        root = public(part)
        optional.extend((root / f"{part}_sepolicy.cil", root / f"mapping/{version}.cil"))
        if part == "system_ext":
            optional.append(root / f"mapping/{version}.compat.cil")
    files.extend(path for path in optional if path.is_file())
    files.extend((vendor / "plat_pub_versioned.cil", vendor / "vendor_sepolicy.cil"))
    odm = board("odm") / "odm_sepolicy.cil"
    if odm.is_file():
        files.append(odm)
    labels = plat / f"plat_sepolicy_genfs_{genfs}.cil"
    if labels.is_file() or int(genfs) >= 202504:
        files.append(labels)
    for path in files:
        if not path.is_file():
            raise FileNotFoundError(f"Missing policy input {path}")
    return version, genfs, files


def check(out, product, stock_policy, output, *, target_files=False, check_assertions=False):
    """Check boot-time policy assembly, including a board's optional ODM policy."""
    output.mkdir(parents=True, exist_ok=True)
    host = out / "host/linux-x86/bin"
    version, genfs, files = policy_inputs(product, stock_policy, target_files)
    policy = output / "sepolicy"
    command = [str(host / "secilc"), str(files[0]), "-m", "-M", "true", "-G"]
    # init supplies -N when compiling the split policy during boot.
    if not check_assertions:
        command.append("-N")
    else:
        command.append("-v")
    # system/sepolicy/Android.bp supplies SEPOLICY_VERSION=30 to libinit.
    command.extend(["-c", "30", *map(str, files[1:]), "-o", str(policy), "-f", "/dev/null"])
    result = subprocess.run(command, capture_output=True, text=True)
    log = result.stdout + result.stderr
    (output / "secilc.log").write_text(log)
    report = {
        "vendor_policy_version": version,
        "vendor_genfs_version": genfs,
        "kernel_policy_version": 30,
        "command": command,
        "exit_code": result.returncode,
        "split_policy_compiled": result.returncode == 0,
        "checked_assertions": check_assertions,
        "input_sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    }
    if not result.returncode:
        domains = subprocess.check_output([host / "sepolicy-analyze", policy, "permissive"], text=True)
        report["permissive_domains"] = domains.split()
        report["compiled_sha256"] = hashlib.sha256(policy.read_bytes()).hexdigest()
    (output / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k not in {"command", "input_sha256"}}))
    if result.returncode:
        print(log[-4000:], file=sys.stderr)
    return result.returncode or int(bool(report.get("permissive_domains")))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="OUT_DIR containing host tools")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--product-out", type=Path, help="Installed product directory")
    source.add_argument("--target-files", type=Path, help="Extracted target files directory")
    parser.add_argument("--stock-policy", type=Path, help="Optional vendor/ and odm/ policy override")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--check-assertions", action="store_true", help="Check neverallow assertions, too")
    args = parser.parse_args()
    return check(args.out, args.target_files or args.product_out, args.stock_policy, args.output,
                 target_files=bool(args.target_files), check_assertions=args.check_assertions)


if __name__ == "__main__":
    sys.exit(main())
