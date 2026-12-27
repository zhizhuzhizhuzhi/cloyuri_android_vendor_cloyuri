# SPDX-License-Identifier: Apache-2.0
# Keep v3 signatures intact. PackageManager does not extract compressed JNI libraries
# from read-only system apps. Install the exact signed payloads alongside the APK.
LOCAL_PATH := $(call my-dir)

# The APK bytes are presigned. Pin the extracted JNI libraries to the same release too.
cloyuri_mipush_stamp := $(call intermediates-dir-for,PACKAGING,cloyuri-mipush)/verified
$(cloyuri_mipush_stamp): PRIVATE_DIR := $(LOCAL_PATH)
$(cloyuri_mipush_stamp): $(LOCAL_PATH)/SHA256SUMS $(LOCAL_PATH)/sources.json $(LOCAL_PATH)/NOTICE \
        $(LOCAL_PATH)/MiPushManager.apk $(LOCAL_PATH)/Xmsf.apk $(wildcard $(LOCAL_PATH)/lib/*/*.so)
	@echo "Checking MiPush APKs and native libraries"
	$(hide) mkdir -p $(dir $@)
	$(hide) (cd $(PRIVATE_DIR) && sha256sum -c SHA256SUMS >/dev/null)
	$(hide) touch $@

include $(CLEAR_VARS)
LOCAL_MODULE := CloyuriMiPush
LOCAL_MODULE_CLASS := APPS
LOCAL_MODULE_SUFFIX := $(COMMON_ANDROID_PACKAGE_SUFFIX)
LOCAL_SRC_FILES := MiPushManager.apk
LOCAL_PRODUCT_MODULE := true
LOCAL_ADDITIONAL_DEPENDENCIES := $(cloyuri_mipush_stamp)
LOCAL_CERTIFICATE := PRESIGNED
LOCAL_LICENSE_KINDS := SPDX-license-identifier-GPL-3.0
LOCAL_LICENSE_CONDITIONS := restricted
LOCAL_NOTICE_FILE := $(LOCAL_PATH)/NOTICE
LOCAL_REPLACE_PREBUILT_APK_INSTALLED := $(LOCAL_PATH)/MiPushManager.apk
LOCAL_DEX_PREOPT := false
LOCAL_MULTILIB := first
LOCAL_PREBUILT_JNI_LIBS_arm64 := lib/arm64-v8a/libandroidx.graphics.path.so \
    lib/arm64-v8a/libdatastore_shared_counter.so
LOCAL_PREBUILT_JNI_LIBS_x86_64 := lib/x86_64/libandroidx.graphics.path.so \
    lib/x86_64/libdatastore_shared_counter.so
LOCAL_PREBUILT_JNI_LIBS_arm := lib/armeabi-v7a/libandroidx.graphics.path.so \
    lib/armeabi-v7a/libdatastore_shared_counter.so
LOCAL_PREBUILT_JNI_LIBS_x86 := lib/x86/libandroidx.graphics.path.so \
    lib/x86/libdatastore_shared_counter.so
LOCAL_REQUIRED_MODULES := CloyuriXmsf
include $(BUILD_PREBUILT)

include $(CLEAR_VARS)
LOCAL_MODULE := CloyuriXmsf
LOCAL_MODULE_CLASS := APPS
LOCAL_MODULE_SUFFIX := $(COMMON_ANDROID_PACKAGE_SUFFIX)
LOCAL_SRC_FILES := Xmsf.apk
LOCAL_PRODUCT_MODULE := true
LOCAL_ADDITIONAL_DEPENDENCIES := $(cloyuri_mipush_stamp)
LOCAL_CERTIFICATE := PRESIGNED
LOCAL_LICENSE_KINDS := SPDX-license-identifier-GPL-3.0
LOCAL_LICENSE_CONDITIONS := restricted
LOCAL_NOTICE_FILE := $(LOCAL_PATH)/NOTICE
LOCAL_REPLACE_PREBUILT_APK_INSTALLED := $(LOCAL_PATH)/Xmsf.apk
LOCAL_DEX_PREOPT := false
LOCAL_MULTILIB := first
LOCAL_PREBUILT_JNI_LIBS_arm64 := lib/arm64-v8a/libandroidx.graphics.path.so \
    lib/arm64-v8a/libdatastore_shared_counter.so \
    lib/arm64-v8a/libsqliteJni.so
LOCAL_PREBUILT_JNI_LIBS_x86_64 := lib/x86_64/libandroidx.graphics.path.so \
    lib/x86_64/libdatastore_shared_counter.so \
    lib/x86_64/libsqliteJni.so
LOCAL_PREBUILT_JNI_LIBS_arm := lib/armeabi-v7a/libandroidx.graphics.path.so \
    lib/armeabi-v7a/libdatastore_shared_counter.so \
    lib/armeabi-v7a/libsqliteJni.so
LOCAL_PREBUILT_JNI_LIBS_x86 := lib/x86/libandroidx.graphics.path.so \
    lib/x86/libdatastore_shared_counter.so \
    lib/x86/libsqliteJni.so
include $(BUILD_PREBUILT)

cloyuri_mipush_stamp :=
