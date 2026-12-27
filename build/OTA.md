# Phone builds and A/B updates

## Build inputs

Use the pinned Cloyuri manifest with the required product groups. Supply the
authorized external inputs in the manifest inventory, including the device
kernel and vendor files. Run the checkout and device verifiers before building.
Keep signing material outside the checkout.

The build wrapper preflights all platform patches before applying any of them.
A second pass leaves an already prepared checkout unchanged. If a local change
conflicts, the wrapper stops so the changes can be reconciled. The prerequisite
upstreams are pinned in the manifest. An optional local sync helper runs before
patch preparation. On a plain public checkout run `repo sync -c` first.

| Device | GApps | Vanilla |
| --- | --- | --- |
| Xiaomi 13 | `cloyuri_fuxi_gapps-cp2a-user` | `cloyuri_fuxi-cp2a-user` |
| Xiaomi 17 | `cloyuri_pudding_gapps-cp2a-user` | `cloyuri_pudding-cp2a-user` |
| HONOR WIN | `cloyuri_HNAAP-cp2a-user` | Unavailable |

SystemUI and Settings are shared. The GApps product selects Google WebView,
Gboard, Google Sounds, the audio defaults and the clock plugins. Vanilla uses
the platform WebView and keyboard. Both editions exclude the developer browser.
Existing keyboard and sound preferences belong to each user.

```sh
repo sync -c
python3 .repo/manifests/verify.py --checkout .
bash build-cloyuri.sh --lunch cloyuri_pudding_gapps-cp2a-user -- target-files-package otatools
```

Use a unique numeric BUILD_NUMBER for every release. The wrapper defaults to
the build start time at second resolution. Explicitly allocate numbers when
building multiple releases for one channel concurrently. Keep target-files,
the manifest revision, tool versions, digests and public certificate fingerprints
together. A user build still needs signing.

## Release checks

Use `sign_target_files_apks` from the matching host tools. Supply the complete
APK, APEX container, APEX payload and applicable AVB key mappings. Preserve the
OEM and Google presigned inputs. Use `-o` to replace the OTA trust store.
Verify each signing identity against the installed base before an upgrade.
Changing to a different signing key or changing the build type requires a
separate migration plan. Avoid advertising such packages to the old channel.

For Xiaomi the optional `build/tools/release-fastboot.py` takes an external
JSON configuration with `signing_args`, `avb_verification_key`, `ota_certificate`
and `platform_certificate`. Use absolute paths for key and certificate files.
For each installed APEX that needs signing, pass both
`-e <module>.apex=<container-key-prefix>` and
`--extra_apex_payload_key <module>.apex=<payload-private-key>`.
Use the .apex name for compressed modules too. The wrapper checks the outer
container and the inner APEX signature inside compressed packages, compares
the embedded payload public key and runs AVB verification on the payload.
For a presigned APEX keep the original archive byte for byte.

Use the
device packager for HNAAP. Keep its factory boot chain and the matched set
documented in `device/honor/HNAAP/VIRTUAL_AB.md`.

Run the following with independent public X.509 certificates and the matching
Android host tools in PATH. Also verify all APEX keys and app certificates, run
VINTF and file system checks, and verify the AVB chain on the extracted images.
The release checker covers identity, selected components and the trust store.

```sh
tools=vendor/cloyuri/build/tools
python3 "$tools/verify-release.py" --target-files "$SIGNED_TARGET_FILES" \
  --device pudding --edition gapps --ota-cert "$OTA_CERT" --platform-cert "$PLATFORM_CERT"
```

Prepare the A/B ZIP with `ota_from_target_files` for the exact product and
partition set. For an incremental package use the exact signed source target-files
matching all installed partition hashes. Verify both ZIP and payload signatures.
Replay the payload offline and compare output partition sizes and hashes to the
signed target. Test on the intended hardware, check snapshot merge completion
and confirm the build identity after reboot before promotion.

## HTTPS channel

Settings offers a local A/B ZIP picker and a configurable update server. The
default base is `https://zhuwangwang.shop/rom/ota`. The owner can edit the base
or reset it in System update. A check reads
`v1/<device>/<edition>/<variant>.json`. Use case-sensitive device names,
`gapps` or `vanilla`, and `user` or `userdebug`. Only the owner can stage
updates. Download, install and reboot are separate user actions. The client
never receives a signing key from the update server.

```json
{"schema":1,"device":"pudding","edition":"gapps","variant":"user","updates":[]}
```

Serve JSON with a short cache lifetime. Keep the index under 128 KiB and at
most 64 entries. A package URL may point at separate HTTPS storage and must
return the exact ZIP bytes with at most four HTTPS redirects. Keep package
URLs immutable. Provide enough space for the entire ZIP plus snapshot storage.
A valid package must have a newer timestamp and a different incremental version.
A full update has `from` set to `*`. An incremental update names the exact source
fingerprint. The client checks the advertised size, digest, channel and signed
metadata. Both installation paths verify the entire ZIP against the device OTA
certificates before passing the payload to update_engine. Wipes and downgrades
are rejected.

Initialize a staging directory with an empty channel or add a previously
validated update. The helper locks the destination and atomically replaces the
index. It rejects collisions and checks the trusted ZIP signature, payload hash
and metadata. It does not upload or flash anything.

```sh
index=vendor/cloyuri/build/tools/ota-index.py
python3 "$index" --root "$STAGING" --device pudding --edition gapps
python3 "$index" --root "$STAGING" --device pudding --edition gapps \
  --trusted-cert "$OTA_CERT" --package "$OTA_ZIP" --url "$ARTIFACT_HTTPS_URL" \
  --notes "Release notes"
```

For promotion verify the URL and digest independently. Copy the new index to a
temporary file in the destination directory and rename it atomically. Retain the
previous index for rollback. Withdraw entries that no longer have a working
artifact URL. Never publish a test index from a development tree.

## Offline regression tests

Run from the source root after platform patch preparation. The Java harness
compiles the updater and checkout DocumentsUI methods with host shims. It uses
synthetic fixtures and accepts optional A/B archives. These tests require no
phone, user storage access or installer privileges.

```sh
bash vendor/cloyuri/build/tools/prepare-platform.sh
python3 vendor/cloyuri/build/tests/run-host-tests.py --root .
python3 vendor/cloyuri/build/tests/test_ota_index.py
python3 vendor/cloyuri/build/tests/test_release.py
python3 vendor/cloyuri/build/tools/test_fastboot_package.py
```
