# SPDX-License-Identifier: Apache-2.0
$(call inherit-product, device/generic/common/gsi_arm64.mk)
$(call inherit-product, vendor/cloyuri/config/common.mk)

PRODUCT_NAME := cloyuri_gsi_arm64
PRODUCT_BRAND := Cloyuri
PRODUCT_MANUFACTURER := Cloyuri
PRODUCT_MODEL := Cloyuri GSI on ARM64

# GSI builds use the generic platform HALs. Device hardware layers are selected
# by their own product definitions in device builds.
PRODUCT_SOURCE_ROOT_DIRS += \
    -device/qcom \
    -device/xiaomi \
    -hardware/cloyuri \
    -hardware/lineage \
    -hardware/qcom \
    -hardware/xiaomi \
    -kernel/qcom-headers \
    -shortcut-fe \
    -vendor/codeaurora \
    -vendor/nxp \
    -vendor/qcom \
    -vendor/qcom/opensource/core-utils-vendor \
    -vendor/st \
    -vendor/xiaomi

# CLO platform defaults are also used by generic framework builds.
PRODUCT_SOURCE_ROOT_DIRS += \
    vendor/qcom/opensource/core-utils \
    vendor/qcom/opensource/interfaces \
    vendor/qcom/opensource/commonsys-intf \
    vendor/qcom/opensource/commonsys/android-feature-config \
    vendor/codeaurora/commonsys/telephony

# Generic images expose the standard platform interfaces.
$(call soong_config_set_bool,cloyuri_gallery,disable_c2pa,true)

# GSI supplies userspace and uses the device kernel module partitions.
TARGET_KERNEL_DLKM_DISABLE := true
