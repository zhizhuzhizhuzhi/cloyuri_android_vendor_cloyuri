#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Run the production channel selector and ZIP parser using this checkout's libcore JSON."""
import argparse
import pathlib
import subprocess
import tempfile
import warnings
import zipfile

Path = pathlib.Path
HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root", type=Path, default=Path.cwd())
parser.add_argument("--source", type=Path, help="Settings system package directory")
parser.add_argument("--empty-index", type=Path)
parser.add_argument("--release", type=Path, nargs=2, metavar=("INDEX", "OTA_ZIP"),
                    help="check selection, staging and metadata for one verified release")
parser.add_argument("packages", nargs="*", type=Path)
args = parser.parse_args()
root = args.root.resolve()
java = root / "prebuilts/jdk/jdk21/linux-x86/bin"
src = args.source or root / "packages/apps/Settings/src/com/android/settings/system"
android_json = root / "libcore/json/src/main/java/org/json"


def fixture(path, kind):
    payload = (b"oops" if kind == "magic" else b"CrAU") + bytes(60)
    size = len(payload) + int(kind == "size")
    props = f"FILE_SIZE={size}\nFILE_HASH=h\nMETADATA_SIZE=24\nMETADATA_HASH=m\n"
    meta = "ota-type=AB\npre-device=pudding\npost-build-incremental=12\n"
    if kind == "repeat":
        meta += "ota-type=AB\n"
    if kind == "large":
        meta += "a" * (129 * 1024)
    method = zipfile.ZIP_DEFLATED if kind == "compressed" else zipfile.ZIP_STORED
    with zipfile.ZipFile(path, "x") as archive:
        archive.writestr("META-INF/com/android/metadata", meta)
        archive.writestr("payload_properties.txt", props)
        archive.writestr("payload.bin", payload, compress_type=method)
        if kind == "duplicate":
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                archive.writestr("payload.bin", payload)
    if kind == "header":
        path.write_bytes(path.read_bytes().replace(b"payload.bin", b"payload.bIN", 1))
    if kind == "truncated":
        path.write_bytes(path.read_bytes()[:-8])


with tempfile.TemporaryDirectory(prefix="cloyuri-ota-test-") as directory:
    tmp = Path(directory)
    # Only Android annotations and the null-or-empty string check need host shims.
    for package, name in [
        ("libcore.util", "NonNull"), ("libcore.util", "Nullable"),
        ("androidx.annotation", "NonNull"), ("androidx.annotation", "Nullable"),
        ("android.compat.annotation", "UnsupportedAppUsage"),
    ]:
        file = tmp / package / (name + ".java")
        file.parent.mkdir(exist_ok=True)
        file.write_text("package " + package + "; import java.lang.annotation.*; "
                        "@Target({ElementType.TYPE_USE,ElementType.FIELD,ElementType.METHOD,"
                        "ElementType.CONSTRUCTOR}) public @interface " + name + " {}")
    (tmp / "SystemApi.java").write_text(
        "package android.annotation; public @interface SystemApi {"
        "enum Client {MODULE_LIBRARIES} Client client(); }")
    (tmp / "TextUtils.java").write_text(
        "package android.text; public final class TextUtils { public static boolean "
        "isEmpty(CharSequence s) {return s == null || s.length() == 0;} }")
    subprocess.run([java / "javac", "-encoding", "UTF-8", "-d", tmp,
                    *tmp.rglob("*.java"), *android_json.glob("*.java"),
                    src / "CloyuriOtaClient.java", src / "CloyuriOtaPackageParser.java",
                    HERE / "CloyuriOtaHostTest.java"], check=True)
    fixture(tmp / "ok.zip", "ok")
    extra = []
    for issue in ("truncated", "header", "magic", "compressed", "size", "duplicate",
                  "repeat", "large"):
        fixture(tmp / (issue + ".zip"), issue)
        extra.append("--reject=" + str(tmp / (issue + ".zip")))
    if args.release:
        extra.extend(["--release", *args.release])
    if args.empty_index:
        extra.append("--index=" + str(args.empty_index))
    subprocess.run([java / "java", "-ea", "-Djava.io.tmpdir=" + str(tmp), "-cp", tmp,
                    "com.android.settings.system.CloyuriOtaHostTest",
                    tmp / "ok.zip", *extra, *args.packages], check=True)

    actions = root / "packages/apps/DocumentsUI/src/com/android/documentsui/AbstractActionHandler.java"
    source = actions.read_text()
    methods = []
    for name in ["public void onDocumentOpened(", "private boolean viewDocument(",
                 "protected boolean manageDocument(", "private boolean isManagedDownload(",
                 "protected Intent buildViewIntent("]:
        start = source.index("    " + name)
        methods.append(source[start:source.index("\n    }", start) + 6])
    harness = tmp / "DocumentsUiHostTest.java"
    template = (HERE / "DocumentsUiHostTest.java.in").read_text()
    harness.write_text(template.replace("    // INSERT CHECKOUT METHODS", "\n\n".join(methods)))
    subprocess.run([java / "javac", "-encoding", "UTF-8", "-d", tmp, harness], check=True)
    subprocess.run([java / "java", "-ea", "-Djava.io.tmpdir=" + str(tmp), "-cp", tmp, "DocumentsUiHostTest"], check=True)
