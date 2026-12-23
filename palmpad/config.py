"""Pairing key, TLS certificate and network addresses."""

from __future__ import annotations

import json
import os
import secrets
import socket
import ssl
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "palmpad"
VIRTUAL_INTERFACES = ("lo", "docker", "br-", "veth", "virbr", "lxc", "lxd", "tun", "tap", "wg")


def _private_dir() -> Path:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.chmod(0o700)
    return CONFIG_DIR


def load_key(reset: bool = False) -> str:
    """The secret in the QR code. Anyone who has it can control this laptop."""
    path = _private_dir() / "pairing-key"
    if not reset and path.exists():
        key = path.read_text().strip()
        if len(key) >= 20:
            return key
    key = secrets.token_urlsafe(18)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as file:
        file.write(key + "\n")
    return key


def tls_context() -> ssl.SSLContext:
    directory = _private_dir()
    cert, key = directory / "cert.pem", directory / "key.pem"
    if not (cert.exists() and key.exists() and _still_valid(cert)):
        old_umask = os.umask(0o077)
        try:
            subprocess.run(
                [
                    "openssl", "req", "-x509", "-newkey", "ec",
                    "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-days", "800",
                    "-subj", "/CN=PalmPad", "-addext", "subjectAltName=DNS:palmpad.local",
                    "-keyout", str(key), "-out", str(cert),
                ],
                check=True,
                capture_output=True,
            )
        finally:
            os.umask(old_umask)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    return context


def identity() -> bytes:
    """Permanent certificate and key for direct connections, as PEM.

    Its fingerprint is in the QR code, so replacing it unpairs every phone.
    """
    path = _private_dir() / "identity.pem"
    if not path.exists():
        private = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "PalmPad")])
        now = datetime.now(UTC)
        certificate = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(private.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=3650))
            .sign(private, hashes.SHA256())
        )
        pem = private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ) + certificate.public_bytes(serialization.Encoding.PEM)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as file:
            file.write(pem)
    return path.read_bytes()


def _still_valid(cert: Path) -> bool:
    week = str(7 * 24 * 3600)
    result = subprocess.run(
        ["openssl", "x509", "-checkend", week, "-noout", "-in", str(cert)], capture_output=True
    )
    return result.returncode == 0


def local_addresses() -> list[str]:
    """IPv4 addresses a phone could reach, the main network first."""
    addresses: list[str] = []
    try:
        output = subprocess.run(
            ["ip", "-j", "-4", "addr", "show", "up"], capture_output=True, check=True, text=True
        ).stdout
        for interface in json.loads(output):
            if interface.get("ifname", "").startswith(VIRTUAL_INTERFACES):
                continue
            addresses += [a["local"] for a in interface.get("addr_info", []) if "local" in a]
    except (OSError, subprocess.CalledProcessError, ValueError):
        pass

    # Connecting a UDP socket sends nothing; it only asks which address would be used.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
            main = probe.getsockname()[0]
        except OSError:
            main = None
    if main in addresses:
        addresses.remove(main)
        addresses.insert(0, main)
    return addresses
