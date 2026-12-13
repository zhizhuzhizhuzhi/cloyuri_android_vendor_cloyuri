# SPDX-License-Identifier: Apache-2.0
include vendor/cloyuri/config/version.mk

PRODUCT_SYSTEM_EXT_PROPERTIES += \
    ro.cloyuri.version=$(CLOYURI_VERSION) \
    ro.cloyuri.clo_release=$(CLOYURI_PLATFORM_RELEASE)

TARGET_SYSTEM_PROP += vendor/cloyuri/config/system.prop

# Shared Cloyuri identity and interface; device trees only select hardware.
CLOYURI_EDITION ?= Vanilla
PRODUCT_SYSTEM_EXT_PROPERTIES += \
    ro.cloyuri.edition=$(CLOYURI_EDITION) \
    ro.cloyuri.build=$(BUILD_NUMBER) \
    ro.cloyuri.statusbar=$(CLOYURI_STATUSBAR_STYLE)
PRODUCT_RELEASE_CONFIG_MAPS += vendor/cloyuri/build/android/release/release_config_map.textproto
PRODUCT_PACKAGES += CloyuriSystemUIOverlay CloyuriSettingsOverlay
CLOYURI_BOOTANIMATION ?= vendor/cloyuri/branding/bootanimation.zip
PRODUCT_COPY_FILES += $(CLOYURI_BOOTANIMATION):$(TARGET_COPY_OUT_PRODUCT)/media/bootanimation.zip

# LineageOS-based Cloyuri Launcher is the sole preinstalled home and Quickstep app.
PRODUCT_SOURCE_ROOT_DIRS += -packages/apps/Launcher3
PRODUCT_PACKAGES += Launcher3QuickStep CloyuriFrameworkOverlay cloyuri-launcher-preinstalled

PRODUCT_PACKAGES += ThemePicker

# Restore Android 17 expressive typography roles without changing the global font.
PRODUCT_PACKAGES += CloyuriExpressiveSansFlexFont CloyuriExpressiveFontsConfig
PRODUCT_COPY_FILES += \
    vendor/cloyuri/fonts/expressive/GoogleSansClock-Regular.ttf:$(TARGET_COPY_OUT_PRODUCT)/fonts/GoogleSansClock-Regular.ttf \
    vendor/cloyuri/fonts/expressive/GoogleSansFlexClock-Regular.ttf:$(TARGET_COPY_OUT_PRODUCT)/fonts/GoogleSansFlexClock-Regular.ttf

# Required by the shared framework app-jump confirmation flow.
PRODUCT_PACKAGES += CloyuriSecurityCenter
