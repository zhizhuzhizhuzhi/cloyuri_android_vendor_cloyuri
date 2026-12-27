# SPDX-License-Identifier: Apache-2.0
"""Verify signed APK inputs, installed copies and per-ABI native code."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

assert __debug__
tools = Path(sys.argv[1])
root = Path(__file__).resolve().parent
pins = json.loads((root / 'sources.json').read_text())
installed = Path(sys.argv[2]) / 'product/app' if len(sys.argv) > 2 else None
for name, details in pins['files'].items():
    module = {'MiPushManager.apk': 'CloyuriMiPush', 'Xmsf.apk': 'CloyuriXmsf'}[name]
    apk = root / name
    assert hashlib.sha256(apk.read_bytes()).hexdigest() == details['sha256']
    report = subprocess.check_output([tools / 'apksigner', 'verify', '--print-certs', apk], text=True)
    assert 'certificate SHA-256 digest: ' + pins['certificate_sha256'] in report
    subprocess.run([tools / 'zipalign', '-c', '-P', '16', '4', apk], check=True)
    manifest = subprocess.check_output([tools / 'aapt2', 'dump', 'badging', apk], text=True)
    assert "package: name='" + details['package'] + "'" in manifest
    if installed:
        dest = installed / module
        assert (dest / (module + '.apk')).read_bytes() == apk.read_bytes()
    with zipfile.ZipFile(apk) as package:
        for path in package.namelist():
            if not (path.startswith('lib/') and path.endswith('.so')):
                continue
            code = package.read(path)
            assert (root / path).read_bytes() == code
            if installed:
                abi = path.split('/')[1]
                arch = {'arm64-v8a': 'arm64', 'armeabi-v7a': 'arm'}.get(abi, abi)
                if (dest / 'lib' / arch).is_dir():
                    assert (dest / 'lib' / arch / Path(path).name).read_bytes() == code
    if installed:
        assert any((dest / 'lib').glob('*/*.so'))
    print(module, details['package'], details['sha256'])
