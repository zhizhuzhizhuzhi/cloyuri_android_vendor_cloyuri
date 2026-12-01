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
This is the first independently published component of Cloyuri OS. A complete
public manifest and the remaining source repositories are still being prepared.
Do not assume this repository alone can reproduce a released ROM. Full builds,
release signing and support for other devices have not been validated for this
publication. The imported base is a content snapshot; it does not include all
upstream commit ancestry. Existing subsequent Cloyuri commits are preserved.

Licensing:
Cloyuri-authored configuration, tools and brand assets: Apache License 2.0.
Existing third-party copyright and license notices remain applicable.
The Google Sans Flex font uses the SIL Open Font License 1.1; see
fonts/expressive/NOTICE. The font is not relicensed under Apache 2.0.
LineageOS-derived build helpers retain their original copyright headers.
Status bar integration provenance is recorded in
branding/lineage-statusbar-provenance.json; those system sources live elsewhere.
