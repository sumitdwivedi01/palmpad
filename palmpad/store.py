"""What PalmPad remembers between runs: the pairing key and its certificates."""

from __future__ import annotations

import os
import secrets
import ssl
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def default_directory() -> Path:
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "PalmPad"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/PalmPad"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "palmpad"


class Store:
    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or default_directory()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.directory.chmod(0o700)

    def pairing_key(self, reset: bool = False) -> str:
        """The secret in the QR code. Anyone who has it can control this laptop."""
        path = self.directory / "pairing-key"
        if not reset and path.exists():
            key = path.read_text().strip()
            if len(key) >= 20:
                return key
        key = secrets.token_urlsafe(18)
        _write_private(path, key.encode() + b"\n")
        return key

    def identity(self) -> bytes:
        """Permanent certificate and key for direct connections, as PEM.

        Its fingerprint is in the QR code, so replacing it unpairs every phone.
        """
        path = self.directory / "identity.pem"
        if not path.exists():
            key, certificate = _self_signed(days=3650)
            _write_private(path, key + certificate)
        return path.read_bytes()

    def tls_context(self) -> ssl.SSLContext:
        """For --local. Browsers reject certificates that are valid for years."""
        cert_path, key_path = self.directory / "cert.pem", self.directory / "key.pem"
        if not (key_path.exists() and _still_valid(cert_path)):
            key, certificate = _self_signed(days=800, host="palmpad.local")
            _write_private(key_path, key)
            _write_private(cert_path, certificate)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert_path, key_path)
        return context


def _write_private(path: Path, content: bytes) -> None:
    # On Windows the user's profile folder is private already, and the mode is ignored.
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags, 0o600), "wb") as file:
        file.write(content)


def _self_signed(days: int, host: str | None = None) -> tuple[bytes, bytes]:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "PalmPad")])
    now = datetime.now(UTC)
    builder = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=days))
    )
    if host:
        names = x509.SubjectAlternativeName([x509.DNSName(host)])
        builder = builder.add_extension(names, critical=False)
    pem = serialization.Encoding.PEM
    return (
        key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()),
        builder.sign(key, hashes.SHA256()).public_bytes(pem),
    )


def _still_valid(path: Path) -> bool:
    if not path.exists():
        return False
    certificate = x509.load_pem_x509_certificate(path.read_bytes())
    return certificate.not_valid_after_utc > datetime.now(UTC) + timedelta(days=7)
