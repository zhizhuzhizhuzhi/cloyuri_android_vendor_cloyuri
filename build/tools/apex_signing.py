# SPDX-License-Identifier: Apache-2.0
"""Check installed APEX signing identities before and after Android release signing."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import shlex
import shutil
import ssl
import subprocess
import tempfile
from zipfile import ZipFile


@dataclass(frozen=True)
class ExpectedApex:
    certificate: str = ""
    payload: str = ""
    preserved: str = ""


def installed(archive):
    names = {}
    for path in archive.namelist():
        if path.partition("/")[0] not in {
                "SYSTEM", "SYSTEM_EXT", "PRODUCT", "VENDOR", "ODM", "SYSTEM_DLKM", "VENDOR_DLKM"}:
            continue
        if not path.endswith((".apex", ".capex")):
            continue
        name = Path(path).stem + ".apex"
        if name in names:
            raise ValueError("Ambiguous installed APEX " + name)
        names[name] = path
    if not names:
        raise ValueError("Missing APEX files")
    return names


def key_overrides(args):
    """APEX containers need an explicit -e even when there are -k mappings."""
    containers = {}
    payloads = {}
    options = {"-e": containers, "--extra_apks": containers,
               "--extra_apex_payload_key": payloads}
    it = iter(args)
    for token in it:
        flag, eq, value = token.partition("=")
        if flag not in options:
            continue
        if not eq:
            value = next(it, "")
        names, sep, key = value.partition("=")
        if not sep or not names:
            raise ValueError("Invalid release signing argument " + flag)
        for name in names.split(","):
            if name in options[flag]:
                raise ValueError("Multiple signing overrides for " + name)
            options[flag][name] = key
    return containers, payloads


def entry_hash(archive, path):
    with archive.open(path) as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def certificate_digest(certificate):
    der = ssl.PEM_cert_to_DER_cert(certificate.read_text())
    return hashlib.sha256(der).hexdigest()


def apex_plan(archive, args):
    containers, payloads = key_overrides(args)
    inputs = {}
    for line in archive.read("META/apexkeys.txt").decode().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        row = dict(field.split("=", 1) for field in shlex.split(line))
        if row["name"] in inputs:
            raise ValueError("Duplicate APEX identity " + row["name"])
        inputs[row["name"]] = row
    plan = {}
    for name, path in installed(archive).items():
        if name not in inputs:
            raise ValueError("Unknown APEX " + name)
        row = inputs[name]
        presigned = row["container_certificate"] == "PRESIGNED"
        if presigned != (row["private_key"] == "PRESIGNED"):
            raise ValueError("Mixed presigned APEX " + name)
        if presigned:
            if containers.get(name) or payloads.get(name):
                raise ValueError("Unexpected override for presigned APEX " + name)
            plan[path] = ExpectedApex(preserved=entry_hash(archive, path))
            continue
        if not containers.get(name) or not payloads.get(name):
            raise ValueError("Explicit container and payload keys required for " + name)
        cert = Path(containers[name] + ".x509.pem")
        payload = Path(payloads[name])
        if not cert.is_absolute() or not payload.is_absolute():
            raise ValueError("Expected absolute release key paths for " + name)
        if not cert.is_file() or not payload.is_file():
            raise ValueError("Missing release identity for " + name)
        reference = Path(row["container_certificate"])
        if (payload.resolve() == Path(row["private_key"]).resolve()
                or (reference.is_file() and certificate_digest(cert) == certificate_digest(reference))):
            raise ValueError("APEX still uses its source identity " + name)
        plan[path] = ExpectedApex(certificate=certificate_digest(cert), payload=str(payload))
    return plan


def check_signer(file, certificate, host, env):
    output = subprocess.check_output(
        [host / "apksigner", "verify", "--print-certs", file], env=env, text=True)
    matches = re.findall(
        r"^(?:Signer #\d+|V3\.[01] Signer:)(?: \(minSdkVersion=(\d+), maxSdkVersion=(\d+)\))?"
        r" certificate SHA-256 digest: ([0-9a-f]{64})$", output, re.M)
    active = [digest for low, high, digest in matches if not low or int(low) <= 37 <= int(high)]
    if active != [certificate]:
        raise ValueError("Unexpected container certificate for " + file.name)


def extract(archive, name, path):
    with archive.open(name) as src, path.open("xb") as dst:
        shutil.copyfileobj(src, dst, length=1024 * 1024)


def check_signed_apex(archive, plan, host, env, work):
    if set(installed(archive).values()) != plan.keys():
        raise ValueError("Installed APEX set changed during signing")
    for name, expected in sorted(plan.items()):
        if expected.preserved:
            if entry_hash(archive, name) != expected.preserved:
                raise ValueError("Presigned APEX changed " + name)
            continue
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            root = Path(tmp)
            apex = root / Path(name).name
            extract(archive, name, apex)
            check_signer(apex, expected.certificate, host, env)
            if apex.suffix == ".capex":
                with ZipFile(apex) as outer:
                    apex = apex.with_suffix(".apex")
                    extract(outer, "original_apex", apex)
                check_signer(apex, expected.certificate, host, env)
            with ZipFile(apex) as payload:
                image = root / "apex_payload.img"
                extract(payload, image.name, image)
                key = root / "apex_pubkey"
                subprocess.run([host / "avbtool", "extract_public_key", "--key", expected.payload,
                                "--output", key], env=env, check=True)
                if key.read_bytes() != payload.read("apex_pubkey"):
                    raise ValueError("Unexpected APEX payload public key " + name)
                subprocess.run([host / "avbtool", "verify_image", "--image", image,
                                "--key", expected.payload], env=env, check=True,
                               stdout=subprocess.DEVNULL)
