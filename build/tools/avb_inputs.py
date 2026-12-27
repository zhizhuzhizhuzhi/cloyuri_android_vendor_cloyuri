# SPDX-License-Identifier: Apache-2.0
"""Resolve extra AVB descriptor inputs without adding them to the flash plan."""
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import stat
import tempfile


def descriptor_inputs(archive):
    # Match releasetools' BuildVBMeta lookup by basename. Never open a path
    # from a build machine on the signing host.
    lines = archive.read("META/misc_info.txt").decode().splitlines()
    values = [line.split("=", 1)[1] for line in lines if line.startswith("avb_vbmeta_args=")]
    if len(values) > 1:
        raise ValueError("Duplicate avb_vbmeta_args")
    args = iter(shlex.split(values[0] if values else ""))
    result = set()
    for arg in args:
        option, sep, value = arg.partition("=")
        if option != "--include_descriptors_from_image":
            continue
        path = value if sep else next(args, "")
        name = PurePosixPath(path).name
        if (not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_-]*\.img", name)
                or ".." in PurePosixPath(path).parts or "\\" in path or name in result):
            raise ValueError("Invalid or repeated AVB descriptor source")
        result.add(name)
    return result


@contextmanager
def verification_images(archive, images, work):
    """Give avbtool a private view of the verified images and OEM inputs."""
    extra = descriptor_inputs(archive)
    if not extra:
        yield images
        return
    members = set(archive.namelist())
    if len(members) != len(archive.infolist()):
        raise ValueError("Duplicate target-files entries")
    with tempfile.TemporaryDirectory(dir=work, prefix="avb-") as temp:
        root = Path(temp)
        for image in images.glob("*.img"):
            if not image.is_file() or image.is_symlink():
                raise ValueError("Invalid partition image")
            (root / image.name).hardlink_to(image)
        for name in sorted(extra):
            if (root / name).is_file():
                continue
            sources = {f"RADIO/{name}", f"PREBUILT_IMAGES/{name}"} & members
            if len(sources) != 1:
                raise ValueError(f"Expected one AVB descriptor source for {name}")
            info = archive.getinfo(sources.pop())
            if not info.file_size or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
                raise ValueError(f"Invalid AVB descriptor source for {name}")
            with archive.open(info) as src, (root / name).open("xb") as dst:
                shutil.copyfileobj(src, dst, 8 * 1024**2)
        yield root
