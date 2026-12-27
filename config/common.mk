# SPDX-License-Identifier: Apache-2.0
include vendor/cloyuri/config/version.mk

PRODUCT_SYSTEM_EXT_PROPERTIES += \
    ro.cloyuri.version=$(CLOYURI_VERSION) \
    ro.cloyuri.clo_release=$(CLOYURI_PLATFORM_RELEASE)

TARGET_SYSTEM_PROP += vendor/cloyuri/config/system.prop

# The shared Gallery build omits the optional C2PA integration.
$(call soong_config_set_bool,cloyuri_gallery,disable_c2pa,true)

# Shared Cloyuri identity and interface; device trees only select hardware.
CLOYURI_EDITION ?= Vanilla
PRODUCT_SYSTEM_EXT_PROPERTIES += \
    ro.cloyuri.edition=$(CLOYURI_EDITION) \
    ro.cloyuri.build=$(BUILD_NUMBER) \
    ro.cloyuri.statusbar=$(CLOYURI_STATUSBAR_STYLE)
PRODUCT_RELEASE_CONFIG_MAPS += vendor/cloyuri/build/android/release/release_config_map.textproto
PRODUCT_PACKAGES += CloyuriSystemUIOverlay CloyuriSettingsOverlay CloyuriHideNavigationHint
CLOYURI_BOOTANIMATION ?= vendor/cloyuri/branding/bootanimation.zip
PRODUCT_COPY_FILES += $(CLOYURI_BOOTANIMATION):$(TARGET_COPY_OUT_PRODUCT)/media/bootanimation.zip

ifeq ($(filter cloyuri_gsi_%,$(TARGET_PRODUCT)),)
PRODUCT_PACKAGES += CloyuriNetworkStackOverlay CloyuriTelecomOverlay

# Shared settings defaults. Keep the normal carrier policy for tethering.
# The platform defines the fallback frame rate and the game setting controls it.
PRODUCT_SYSTEM_PROPERTIES += \
    debug.graphics.game_default_frame_rate.disabled=1 \
    persist.sys.fflag.override.settings_bluetooth_hearing_aid=true \
    persist.backup.ntpServer=0.pool.ntp.org

# Let CarrierConfig set the initial roaming default. Use product for phones
# with a prebuilt vendor, and replace full_base_telephony's optional vendor
# default on phones whose vendor partition is built here.
cloyuri_phone_roaming := ro.com.android.dataroaming=false
PRODUCT_PRODUCT_PROPERTIES += $(cloyuri_phone_roaming)
PRODUCT_VENDOR_PROPERTIES += $(cloyuri_phone_roaming)

# Ship the full density set in shared phone APKs. Runtime panel density remains
# a board property. Keep hardware resources outside the framework resource APK.
PRODUCT_ENFORCE_RRO_TARGETS += framework-res

# Use AAPT's --product path for the shared phone resource selection. There
# are no nosdcard-only resources to put in a separate overlay on this branch.
$(call soong_config_set,android_resources,inline_product_characteristics,nosdcard)

# Use a stable compiler-visible path for generated sources and headers. Each
# phone keeps its independent output tree and full debug information.
$(call soong_config_set_bool,reproducible_build,map_output_paths,true)

# Build services.jar with one policy. Android's system_server_trace_refs tracks
# references from product jars after services on the system server class path.
SYSTEM_OPTIMIZE_JAVA := true

# Phones support removable eUICCs on either physical SIM slot. Built-in slot
# indices and MEP availability remain device-specific.
PRODUCT_COPY_FILES += \
    frameworks/native/data/etc/android.hardware.telephony.euicc.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/permissions/android.hardware.telephony.euicc.xml
ifeq ($(CLOYURI_EDITION),Vanilla)
PRODUCT_PACKAGES += OpenEUICC
endif
endif

# LineageOS-based Cloyuri Launcher is the sole preinstalled home and Quickstep app.
PRODUCT_SOURCE_ROOT_DIRS += -packages/apps/Launcher3
PRODUCT_PACKAGES += Launcher3QuickStep CloyuriFrameworkOverlay cloyuri-launcher-preinstalled
PRODUCT_DEXPREOPT_SPEED_APPS += Launcher3QuickStep

PRODUCT_PACKAGES += ThemePicker

# Restore Android 17 expressive typography roles without changing the global font.
PRODUCT_PACKAGES += CloyuriExpressiveSansFlexFont CloyuriExpressiveFontsConfig
PRODUCT_COPY_FILES += \
    vendor/cloyuri/fonts/expressive/GoogleSansClock-Regular.ttf:$(TARGET_COPY_OUT_PRODUCT)/fonts/GoogleSansClock-Regular.ttf \
    vendor/cloyuri/fonts/expressive/GoogleSansFlexClock-Regular.ttf:$(TARGET_COPY_OUT_PRODUCT)/fonts/GoogleSansFlexClock-Regular.ttf

# Required by the shared framework app-jump confirmation flow.
PRODUCT_PACKAGES += CloyuriSecurityCenter

# Use the same signed, unprivileged push pair on every phone.
PRODUCT_PACKAGES += CloyuriMiPush CloyuriXmsf
