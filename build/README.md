# Shared phone builds

The phone products inherit `vendor/cloyuri/config/common.mk`. Shared UI, gesture
behavior, update handling and defaults live in the ROM modules. Use
`vendor/cloyuri/overlay` for common Android resources. Edition-specific apps
and resources belong to `vendor/cloyuri-gapps`. Register the supported product
names and packaging options in each board's `cloyuri-release.json`.

## Adding a hardware capability

* Keep calibration, vendor permissions, HAL metadata and OEM binaries with the
  board. Assign each destination file to one build rule. Keep the extraction
  list consistent with the generated vendor files.
* Define a neutral Android default and enable a hardware capability from the
  board overlay. Keep user-facing controls and preference state in the shared
  app. For example, a board can supply the touch polling service or provider
  while Settings owns the screen.
* When a nonstandard HAL needs a system server adapter, use the typed
  `DeviceHardware` API. Put the implementation in a board JAR, register it on
  the system server class path and select it with the read-only
  `ro.cloyuri.hardware.class` property. The default path uses Android's normal
  behavior. Check the optimized DEX and system server references in user builds.
* Scope any extra boot class path packages to their JARs with the Soong
  `boot_jar_check` namespace and `device_packages` file. Each row contains a
  JAR basename and one exact Java package, separated by a space. The
  `check-boot-jars` target checks these declarations with the platform rules.

## Checking a release set

Run the fast source checks from the Android root.

```sh
python3 -B vendor/cloyuri/build/tests/test_shared_features.py
python3 -B vendor/cloyuri/build/tests/test_release.py
python3 -B build/soong/scripts/check_boot_jars/check_boot_jars_test.py
```

Use the same resolved manifest, working changes, dependency pins, release
configuration, edition, build number and build time for all devices. Sync before
each build and compare the resulting revisions and local inputs. Rebuild a
device if its source set differs. Keep separate output directories. The
phone product maps compiler references to each output directory to the same
relative path, `out/`. Use a debugger source-path substitution from `out/`
to the appropriate build directory when debugging generated native code.

After signing, pass the first target-files ZIP and its device codename, then
add one `--compare-with` per additional device. Supply the trusted public
certificates independently and put the build's `apksigner` on PATH.

```sh
python3 -B vendor/cloyuri/build/tools/verify-release.py \
    --device "$FIRST_DEVICE" --edition gapps \
    --target-files "$FIRST_ZIP" \
    --compare-with "$SECOND_ZIP" --compare-with "$THIRD_ZIP" \
    --ota-cert "$OTA_CERT_PEM" --platform-cert "$PLATFORM_CERT_PEM"
```

The verifier checks release identities, ZIP integrity, OTA trust, the platform
signatures on framework resources and SystemUI, and AVB metadata. It compares
the paths, modes and SHA-256 digests of shared components and the selected
build properties. It reads installed ownership, permissions and capabilities
from each partition's filesystem configuration. A ZIP mode alone cannot
establish the permissions in the image. The target-files ZIP is the input to this check. Fastboot
and OTA archives contain a different file layout.

Review remaining partition differences by hardware ownership. Verify the
signed images, effective overlay mappings, VINTF and split SELinux policy,
and test the OTA payload separately. Boot, input, radio, charging and display
behavior still need device testing.

## Board resources

The phone family uses AAPT's product selection for the nosdcard resource
configuration. A separate characteristics overlay would contain no entries on
this branch. Other product configurations retain the platform default. Keep
the AOSP and Google connectivity overlay targets paired with their installed
modules. Products that ship the AOSP modules and AOSP CarrierConfig set
`TARGET_USES_AOSP_OVERLAY_TARGETS` before inheriting hardware overlays.

Use the actual target APK to check every static overlay. For a compressed
APEX, extract the target from its original APEX. Pass the installed partition
policy and verified signing relationship to `idmap2 create`. Inspect the
mapping with `idmap2 dump` and check active scalar values with `idmap2 lookup`.
A private resource referenced by a mapped array or drawable can legitimately
lack its own target ID. Treat unreferenced entries, missing targets and empty
mappings as errors.

Keep the fan control protocol shared by the Settings preference and Quick
Settings tile. The device supplies the service and any legacy preference
names. Enable exclusive face camera ownership only for HALs which open their
own camera. A panel may provide a notification brightness floor between zero
and one. It applies only during notification pulses and respects the user's
manual brightness limit.
