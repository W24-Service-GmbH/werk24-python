"""What the installed cryptography can do, with no werk24 imports.

Kept apart from ``werk24.utils.crypt`` because the request models need the
answer at import time, and ``werk24.utils`` imports the models.
"""


def mlkem_supported() -> bool:
    """Whether the installed cryptography can use ML-KEM (FIPS 203).

    cryptography offers ML-KEM only when it is built against OpenSSL 3.5 or
    newer, BoringSSL or AWS-LC. The wheels on PyPI bundle a recent OpenSSL;
    a distribution's package built against an older system OpenSSL does not
    have it, and such a client must not offer the hybrid key exchange.
    """
    try:
        from cryptography.hazmat.backends.openssl.backend import backend
        from cryptography.hazmat.primitives.asymmetric import mlkem  # noqa: F401
    except ImportError:
        return False
    try:
        return bool(backend.mlkem_supported())
    except AttributeError:
        return False
