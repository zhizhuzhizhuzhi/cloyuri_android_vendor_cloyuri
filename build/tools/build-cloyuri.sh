#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -eo pipefail
usage() {
    cat <<'HELP'
Usage: build-cloyuri.sh --lunch PRODUCT-RELEASE-VARIANT [options] [--] [targets...]
  --lunch VALUE  Full lunch selection (or CLOYURI_LUNCH environment variable)
  -j, --jobs N   Parallel jobs (or CLOYURI_JOBS; otherwise available CPU count)
  --backend NAME  Soong Ninja backend (or SOONG_NINJA; default ninja)
  --out DIR     Output directory (or OUT_DIR; otherwise tree-external per lunch)
  --configure-only  Run lunch without compiling
  -h, --help    Show help
Device, edition, release and build variant are selected by the caller.
HELP
}
lunch_target=${CLOYURI_LUNCH:-}
jobs=${CLOYURI_JOBS:-}
output=${OUT_DIR:-}
backend=${SOONG_NINJA:-ninja}
configure_only=false
while (($#)); do
    case "$1" in
        --lunch|--jobs|-j|--out|--backend)
            if (($# < 2)) || [[ -z "$2" ]]; then echo "Missing value for $1" >&2; exit 2; fi
            case "$1" in
                --lunch) lunch_target=$2;;
                --jobs|-j) jobs=$2;;
                --out) output=$2;;
                --backend) backend=$2;;
            esac
            shift 2;;
        --configure-only) configure_only=true; shift;;
        -h|--help) usage; exit 0;;
        --) shift; break;;
        -*) echo "Unknown option: $1 (use -- before build arguments)" >&2; exit 2;;
        *) break;;
    esac
done
if [[ ! "$lunch_target" =~ ^[A-Za-z0-9_.]+-[A-Za-z0-9_.]+-(user|userdebug|eng)$ ]]; then
    echo "Specify --lunch PRODUCT-RELEASE-VARIANT or CLOYURI_LUNCH; no device is selected by default." >&2
    exit 2
fi
jobs=${jobs:-$(getconf _NPROCESSORS_ONLN)}
if [[ ! "$jobs" =~ ^[1-9][0-9]*$ ]]; then echo "Jobs must be a positive integer" >&2; exit 2; fi
script_path=$(readlink -f -- "${BASH_SOURCE[0]}")
root=$(cd -- "$(dirname -- "$script_path")/../../../.." && pwd)
cd -- "$root"
export OUT_DIR="${output:-$root/../cloyuri-out/$lunch_target}"
export SOONG_NINJA="$backend"
source build/envsetup.sh
lunch "$lunch_target"
if "$configure_only"; then exit 0; fi
m -j"$jobs" "$@"
