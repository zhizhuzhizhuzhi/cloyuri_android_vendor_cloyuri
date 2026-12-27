# SPDX-License-Identifier: Apache-2.0
# Arm64 system binaries use a portable baseline with branch protection.
# Boards select TARGET_CPU_VARIANT_RUNTIME for on-device dispatch and ART.
TARGET_ARCH_VARIANT := armv8-a-branchprot
TARGET_CPU_VARIANT := generic
