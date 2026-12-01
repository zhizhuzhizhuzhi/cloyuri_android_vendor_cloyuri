Cloyuri OS — shared product configuration

This repository belongs at vendor/cloyuri in an Android repo workspace.
It contains shared branding, overlays, build tools, product configuration and
an experimental GSI product. Device-specific configuration belongs in separate
device repositories. This is not a standalone Android source checkout.

Build entry (run from the Android source root):
  ./build-cloyuri.sh --lunch PRODUCT-RELEASE-VARIANT --jobs JOBS --out OUTPUT_DIR

Select a product actually supplied by your device tree. Run the script with
--help for configuration-only mode and backend options. No release keys are
included; release signing requires an explicit external signing configuration.

Publication status:
The public source manifest and repository list are available at:
  https://github.com/zhizhuzhizhuzhi/cloyuri_manifest
The manifest documents required external prebuilts and validation limits.
This repository alone is not a standalone Android build. The imported base is
a content snapshot without complete upstream ancestry; subsequent Cloyuri
commits are preserved.

Licensing:
Cloyuri-authored configuration, tools and brand assets: Apache License 2.0.
Existing third-party copyright and license notices remain applicable.
The Google Sans Flex font uses the SIL Open Font License 1.1; see
fonts/expressive/NOTICE. The font is not relicensed under Apache 2.0.
LineageOS-derived build helpers retain their original copyright headers.
Status bar integration provenance is recorded in
branding/lineage-statusbar-provenance.json; those system sources live elsewhere.
