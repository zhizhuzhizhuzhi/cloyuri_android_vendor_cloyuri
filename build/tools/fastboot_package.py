#!/usr/bin/env python3
"""Publish a checked, no-wipe Fastboot archive from the Android updatepackage."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
from zipfile import ZIP_STORED, ZipFile

WIPING_COMMANDS = {'erase', 'format', 'wipe'}


def safe_flash_plan(text):
    lines = []
    for line in text.splitlines():
        words = line.split()
        if words and not words[0].startswith('#'):
            if words[0] == 'if-wipe':
                continue
            if words[0] in WIPING_COMMANDS:
                raise ValueError(f'Unexpected wipe command in fastboot-info.txt: {line}')
            if words[0] == 'flash' and any(
                    word.split('_')[0] in ('userdata', 'metadata') for word in words[1:]):
                raise ValueError(f'Unexpected data partition in fastboot-info.txt: {line}')
        lines.append(line)
    return '\n'.join(lines) + '\n'


def package(source, output, device):
    with tempfile.TemporaryDirectory(prefix='.cloyuri-fastboot-', dir=output.parent) as work:
        temporary = Path(work) / output.name
        with ZipFile(source) as original, ZipFile(temporary, 'w', ZIP_STORED) as result:
            entries = original.namelist()
            if len(set(entries)) != len(entries):
                raise ValueError('Duplicate archive paths')
            requirements = original.read('android-info.txt').decode()
            matches = re.findall(r'^\s*require\s+(?:board|product)\s*=\s*(\S+)', requirements, re.M)
            if not any(device in allowed.split('|') for allowed in matches):
                raise ValueError(f'Archive does not target {device}')
            for name in entries:
                path = PurePosixPath(name)
                if path.is_absolute() or '..' in path.parts:
                    raise ValueError(f'Unexpected archive entry: {name}')
                if path.name in ('userdata.img', 'metadata.img'):
                    continue
                if name == 'fastboot-info.txt':
                    result.writestr(name, safe_flash_plan(original.read(name).decode()))
                else:
                    zip64 = original.getinfo(name).file_size >= (1 << 31) - 1
                    with original.open(name) as src, result.open(
                            name, 'w', force_zip64=zip64) as dst:
                        shutil.copyfileobj(src, dst, length=8 * 1024 * 1024)
        with ZipFile(temporary) as result:
            if result.testzip() is not None:
                raise ValueError('Fastboot ZIP failed CRC verification')
        with temporary.open('rb') as package_file:
            digest = hashlib.file_digest(package_file, 'sha256').hexdigest()
        temporary.replace(output)
        output.with_suffix('.zip.sha256').write_text(f'{digest}  {output.name}\n')
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--device', required=True)
    args = parser.parse_args()
    package(args.source, args.output, args.device)


if __name__ == '__main__':
    main()
