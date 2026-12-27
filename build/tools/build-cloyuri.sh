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
Builds refresh the manifest and selected upstream branches when the local sync
helper is installed. For a deliberately pinned build use CLOYURI_SKIP_SYNC=1.
  -h, --help    Show help
With no targets, or with the single target fastbootpackage, build a Fastboot ZIP.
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
if ! "$configure_only" && [[ ${CLOYURI_DEVICE_BUILD_ACTIVE:-0} != 1 &&
        ${CLOYURI_SKIP_SYNC:-0} != 1 && -f .repo/cloyuri-sync.py ]]; then
    python3 -u .repo/cloyuri-sync.py
fi
if ! "$configure_only" && [[ ${CLOYURI_DEVICE_BUILD_ACTIVE:-0} != 1 ]]; then
    bash vendor/cloyuri/build/tools/prepare-platform.sh
fi
export OUT_DIR="${output:-$root/../cloyuri-out/$lunch_target}"
export SOONG_NINJA="$backend"
# Use a unique incremental ID across the entire phone family.
if [[ $lunch_target == cloyuri_* && ( -z ${BUILD_NUMBER:-} || $BUILD_NUMBER == eng.* ) ]]; then
    BUILD_NUMBER=$(TZ=Asia/Shanghai date +%Y%m%d%H%M%S)
    export BUILD_NUMBER
fi
if [[ $lunch_target == cloyuri_*-user ]]; then
    export BUILD_USERNAME="${BUILD_USERNAME:-cloyuri}"
    export BUILD_HOSTNAME="${BUILD_HOSTNAME:-release}"
fi
source build/envsetup.sh
lunch "$lunch_target"
if "$configure_only"; then exit 0; fi

device_dir=$(get_build_var TARGET_DEVICE_DIR)
device_wrapper="$root/$device_dir/tools/cloyuri-build-wrapper.sh"
if [[ ${CLOYURI_DEVICE_BUILD_ACTIVE:-0} != 1 && -n "$device_dir" && -f "$device_wrapper" ]]; then
    exec bash "$device_wrapper" "$script_path" --lunch "$lunch_target" --jobs "$jobs" \
        --out "$OUT_DIR" --backend "$backend" -- "$@"
fi
if (( $# > 0 )) && [[ $# != 1 || $1 != fastbootpackage ]]; then
    m -j"$jobs" "$@"
    exit
fi

product_out=$(get_build_var PRODUCT_OUT)
archive="$product_out/Cloyuri-$lunch_target-fastboot.zip"
package_tools="$root/$device_dir/tools"
if [[ -n "$device_dir" && -f "$package_tools/fastboot-build-targets.txt" ]]; then
    read -r -a build_targets < "$package_tools/fastboot-build-targets.txt"
    m -j"$jobs" "${build_targets[@]}"
    python3 "$package_tools/package-fastboot.py" --root "$root" --product-out "$product_out" \
        --soong-out "$OUT_DIR/soong" --output "$archive"
else
    m -j"$jobs" updatepackage
    image_name="$TARGET_PRODUCT"
    if [[ $(get_build_var TARGET_BUILD_TYPE) == debug ]]; then
        image_name+="_debug"
    fi
    python3 "$(dirname -- "$script_path")/package-fastboot.py" \
        --source "$product_out/$image_name-img.zip" --output "$archive" \
        --device "$(get_build_var TARGET_DEVICE)"
fi
