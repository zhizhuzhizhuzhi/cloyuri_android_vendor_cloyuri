#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# These upstream projects are pinned in the manifest. Check every delta before
# writing any of them, preserving unrelated files in each working directory.
set -euo pipefail
root=$(cd -- "$(dirname -- "$(readlink -f -- "$0")")/../../../.." && pwd)
patches="$root/vendor/cloyuri/build/patches"
pending=()
check_delta() {
    local project=$1 patch="$patches/$2.patch"
    if [[ ! -d $root/$project || ! -s $patch ]]; then
        echo "Missing project or patch for $project. Check the Cloyuri manifest." >&2
        exit 1
    fi
    if git -C "$root/$project" apply --reverse --check "$patch" 2>/dev/null; then
        return
    fi
    if ! git -C "$root/$project" apply --check --whitespace=error "$patch"; then
        echo "Reconcile local changes in $project before building." >&2
        exit 1
    fi
    pending+=("$project" "$patch")
}
check_delta build/make PrebuiltInitBoot
check_delta build/make PresignedImages
check_delta packages/apps/DocumentsUI DocumentsUI-local-apks
check_delta frameworks/libs/systemui LegacyIcons
check_delta frameworks/opt/telephony RemovableEuicc
check_delta packages/apps/OpenEUICC OpenEUICC
check_delta packages/apps/Launcher3 Launcher3
check_delta packages/modules/Virtualization LegacyCrosvmIrqchip
check_delta packages/modules/WebApp WebAppTemplate
check_delta vendor/qcom/opensource/commonsys/audio QcomAudioProduct
check_delta vendor/qcom/opensource/commonsys/bluetooth QcomBluetoothProduct
check_delta vendor/qcom/opensource/core-utils QcomCoreUtils

for ((i=0; i < ${#pending[@]}; i+=2)); do
    git -C "$root/${pending[i]}" apply --whitespace=error "${pending[i+1]}"
done
