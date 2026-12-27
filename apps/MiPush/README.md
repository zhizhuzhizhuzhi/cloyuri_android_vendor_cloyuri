# MiPush

The manager and the bindService runtime are the unmodified universal release pair
from [MiPushFramework v1.1.5](https://github.com/magisk317/MiPushFramework/releases/tag/v1.1.5).
The project is a third-party implementation. See the [source and license](https://github.com/magisk317/MiPushFramework/tree/v1.1.5).
Before redistributing, review the upstream notices and provide corresponding source.

These are product apps. There is no platform re-signing, privileged permission grant,
device identity change or injection module. Permission Center verifies that the packages
belong to the system image and match the release signing certificate. It can open
notification controls and battery management directly. Some manager operations require
root and are unavailable on a standard user build. Clients must select this transport.
Installation alone cannot establish message delivery.

Run verify.py with the host bin directory and optional product output after building.
The verifier checks the APK signatures, exact release hashes, alignment, and JNI payloads.

Android.mk checks SHA256SUMS before installing either package. When updating the
pair, update sources.json, the matching ABI libraries, the original license
and SHA256SUMS together. Validate the signing lineage against the release
certificate in the Settings MiPush page before shipping an update.
