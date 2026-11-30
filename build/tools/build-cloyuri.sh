#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
set -eo pipefail
script_path=$(readlink -f -- "${BASH_SOURCE[0]}")
root=$(cd -- "$(dirname -- "$script_path")/../../../.." && pwd)
cd -- "$root"
product="${CLOYURI_PRODUCT:-cloyuri_fuxi_gapps}"
export OUT_DIR="${OUT_DIR:-$root/../cloyuri-out/$product}"
export SOONG_NINJA=ninja NINJA_HIGHMEM_NUM_JOBS=2 LC_ALL=C
source build/envsetup.sh
lunch "${product}-cp2a-userdebug"
m -j32 "$@"
