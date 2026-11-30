# SPDX-License-Identifier: Apache-2.0
PRODUCT_SYSTEM_EXT_PROPERTIES += \
    ro.cloyuri.version=17.0 \
    ro.cloyuri.clo_release=LA.QSSI.17.0.r1-12500-qssi.0

TARGET_SYSTEM_PROP += vendor/cloyuri/config/system.prop

# Runtime library required by CLO SystemUI, Settings and the QTI phone service.
PRODUCT_PACKAGES += \
    extphonelib \
    extphonelib.xml \
    qti-telephony-utils \
    qti_telephony_utils.xml \
    qti-telephony-hidl-wrapper \
    qti_telephony_hidl_wrapper.xml \
    qti-telephony-utils-prd \
    qti_telephony_utils_prd.xml \
    qti-telephony-hidl-wrapper-prd \
    qti_telephony_hidl_wrapper_prd.xml \
    ims-ext-common \
    ims_ext_common.xml

# Shared Cloyuri identity and interface; device trees only select hardware.
CLOYURI_EDITION ?= Vanilla
PRODUCT_SYSTEM_EXT_PROPERTIES += \
    ro.cloyuri.edition=$(CLOYURI_EDITION) \
    ro.cloyuri.build=$(BUILD_NUMBER) \
    ro.cloyuri.statusbar=Android17
PRODUCT_RELEASE_CONFIG_MAPS += vendor/cloyuri/build/android/release/release_config_map.textproto
PRODUCT_PACKAGES += CloyuriSystemUIOverlay CloyuriSettingsOverlay
CLOYURI_BOOTANIMATION ?= vendor/cloyuri/branding/bootanimation.zip
PRODUCT_COPY_FILES += $(CLOYURI_BOOTANIMATION):$(TARGET_COPY_OUT_PRODUCT)/media/bootanimation.zip

# LineageOS-based Cloyuri Launcher is the sole preinstalled home and Quickstep app.
PRODUCT_SOURCE_ROOT_DIRS += -packages/apps/Launcher3
PRODUCT_PACKAGES += Launcher3QuickStep CloyuriFrameworkOverlay cloyuri-launcher-preinstalled

PRODUCT_PACKAGES += ThemePicker
