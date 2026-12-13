from __future__ import annotations

import datetime
import hashlib
import os
import socket
import ssl

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from mylinux.remote.config import DIR

CERT = DIR / "certificate.pem"
KEY = DIR / "key.pem"
VALID_DAYS = 365 * 20


def _certificate(key: ec.EllipticCurvePrivateKey) -> x509.Certificate:
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"MyLinux {socket.gethostname()}")])
    now = datetime.datetime.now(datetime.timezone.utc)
    return (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=VALID_DAYS))
        .sign(key, hashes.SHA256())
    )


def ensure() -> None:
    if CERT.exists() and KEY.exists():
        return
    DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    key = ec.generate_private_key(ec.SECP256R1())
    fd = os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(
            key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
            )
        )
    CERT.write_bytes(_certificate(key).public_bytes(serialization.Encoding.PEM))


def fingerprint() -> str:
    ensure()
    der = ssl.PEM_cert_to_DER_cert(CERT.read_text(encoding="ascii"))
    return hashlib.sha256(der).hexdigest()


def server_context() -> ssl.SSLContext:
    ensure()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(CERT, KEY)
    return context
