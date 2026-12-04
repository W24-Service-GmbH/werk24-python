import io
import os
import re
import warnings
from typing import NamedTuple, Optional, Tuple, Union

from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa, x25519
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from werk24 import _crypto_support

try:  # ML-KEM arrived in cryptography 47; the floor here is 46.0.5.
    from cryptography.hazmat.primitives.asymmetric import mlkem
except ImportError:  # pragma: no cover - only on an old cryptography
    mlkem = None  # type: ignore[assignment]

# the cryptography backend is stateless; creating it once avoids repeated
# initialisation cost in hot paths
BACKEND = default_backend()

#: Bytes an X25519 package carries in front of the IV: the sender's ephemeral
#: public key, raw-encoded. It plays the part RSA-OAEP's wrapped AES key plays
#: in the other format, and it is a fixed 32 rather than ``key_size // 8``.
X25519_EPHEMERAL_KEY_BYTES = 32

#: HKDF context for the AES key derived from an X25519 exchange.
#:
#: Binds the derived key to this protocol and this use. Two parties sharing a
#: secret for one purpose must not end up with the same AES key for another,
#: and an ``info`` string is what keeps that true without a second exchange.
#: Changing it is a wire-format break.
X25519_KDF_INFO = b"werk24-drawing-encryption-v1"


def derive_x25519_key(shared_secret: bytes) -> bytes:
    """The AES-256 key for an X25519 package, from the raw shared secret.

    HKDF rather than the raw X25519 output. The exchange returns a point with
    algebraic structure, and an AES key must be indistinguishable from
    uniformly random bytes; HKDF-SHA256 is what turns the first into the
    second. Both sides call this, so it is defined once.
    """
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=X25519_KDF_INFO,
        backend=BACKEND,
    ).derive(shared_secret)


# --------------------------------------------------------------------------
# Hybrid post-quantum key exchange: X25519 + ML-KEM-768
# --------------------------------------------------------------------------
#
# RSA-OAEP and X25519 are both broken by a large enough quantum computer, so
# a package recorded today could be opened later. The hybrid runs X25519 and
# ML-KEM-768 (FIPS 203) side by side and derives the AES key from both
# secrets, the way TLS 1.3 does with X25519MLKEM768: the key stays secret as
# long as EITHER of the two holds.
#
# A hybrid key is two PEM blocks in one string, the X25519 key first and the
# ML-KEM-768 key second. There is no standard single-block encoding for a
# composite key yet, and two standard blocks load with any PEM tooling.
#
# The package layout is the same as the other two formats; only the key
# block differs:
#
#     x25519_ephemeral_public[32] || mlkem768_ciphertext[1088]
#         || iv[12] || tag[16] || AES-256-GCM(data)

#: Bytes of an ML-KEM-768 ciphertext (FIPS 203, table 3).
MLKEM768_CIPHERTEXT_BYTES = 1088

#: The hybrid key block: the ephemeral X25519 public key, then the ML-KEM
#: ciphertext.
HYBRID_KEY_BLOCK_BYTES = X25519_EPHEMERAL_KEY_BYTES + MLKEM768_CIPHERTEXT_BYTES

#: HKDF context for the hybrid's AES key. A different string from the X25519
#: format's, so the two formats can never derive the same key. Changing it is
#: a wire-format break.
HYBRID_KDF_INFO = b"werk24-drawing-encryption-v2-x25519-mlkem768"

_PEM_BLOCK = re.compile(
    rb"-----BEGIN ([A-Z0-9 ]+)-----.+?-----END \1-----", re.DOTALL
)


class HybridPublicKey(NamedTuple):
    """The two public halves of a hybrid key, as loaded objects."""

    x25519: "x25519.X25519PublicKey"
    mlkem768: "mlkem.MLKEM768PublicKey"


class HybridPrivateKey(NamedTuple):
    """The two private halves of a hybrid key, as loaded objects."""

    x25519: "x25519.X25519PrivateKey"
    mlkem768: "mlkem.MLKEM768PrivateKey"


def mlkem_supported() -> bool:
    """Whether the installed cryptography can use ML-KEM; see
    ``werk24._crypto_support``."""
    return _crypto_support.mlkem_supported()


def _pem_blocks(pem: bytes) -> list:
    return [m.group(0) for m in _PEM_BLOCK.finditer(pem)]


def _as_bytes(value: Union[bytes, str]) -> bytes:
    return value.encode("utf-8") if isinstance(value, str) else value


def load_public_key(public_key_pem: Union[bytes, str]):
    """Load a public key in any format this module encrypts to.

    Returns an RSA or X25519 public key object for a single PEM block, or a
    :class:`HybridPublicKey` for the two-block hybrid. Raises ``ValueError``
    for anything else, including two blocks of the wrong types or order:
    ``load_pem_public_key`` alone would read only the first block of a hybrid
    key and silently encrypt to its X25519 half.
    """
    pem = _as_bytes(public_key_pem)
    blocks = _pem_blocks(pem)
    if len(blocks) == 2:
        first = serialization.load_pem_public_key(blocks[0], backend=BACKEND)
        second = serialization.load_pem_public_key(blocks[1], backend=BACKEND)
        if not isinstance(first, x25519.X25519PublicKey) or mlkem is None or not (
            isinstance(second, mlkem.MLKEM768PublicKey)
        ):
            raise ValueError(
                "A hybrid public key is an X25519 key followed by an ML-KEM-768 key."
            )
        return HybridPublicKey(first, second)
    if len(blocks) > 2:
        raise ValueError("A public key has one PEM block, or two for the hybrid.")
    return serialization.load_pem_public_key(pem, backend=BACKEND)


def load_private_key(
    private_key_pem: Union[bytes, str], password: Optional[Union[bytes, str]]
):
    """Load a private key in any format this module decrypts with.

    The counterpart of :func:`load_public_key`: one PEM block is an RSA or
    X25519 key, two blocks (X25519 then ML-KEM-768, both under the same
    password) are a :class:`HybridPrivateKey`.
    """
    pem = _as_bytes(private_key_pem)
    password = _as_bytes(password) if password is not None else None
    blocks = _pem_blocks(pem)
    if len(blocks) == 2:
        first = serialization.load_pem_private_key(
            blocks[0], password=password, backend=BACKEND
        )
        second = serialization.load_pem_private_key(
            blocks[1], password=password, backend=BACKEND
        )
        if not isinstance(first, x25519.X25519PrivateKey) or mlkem is None or not (
            isinstance(second, mlkem.MLKEM768PrivateKey)
        ):
            raise ValueError(
                "A hybrid private key is an X25519 key followed by an ML-KEM-768 key."
            )
        return HybridPrivateKey(first, second)
    if len(blocks) > 2:
        raise ValueError("A private key has one PEM block, or two for the hybrid.")
    return serialization.load_pem_private_key(pem, password=password, backend=BACKEND)


def is_post_quantum_public_key(public_key_pem: Union[bytes, str]) -> bool:
    """Whether a PEM public key is the hybrid (and so safe against a quantum
    computer). False for RSA, X25519 and anything that does not load."""
    try:
        return isinstance(load_public_key(public_key_pem), HybridPublicKey)
    except Exception:  # noqa: BLE001 - "not hybrid" is the whole answer
        return False


def _raw_public(key) -> bytes:
    return key.public_bytes(
        encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
    )


def derive_hybrid_key(
    mlkem_shared_secret: bytes,
    x25519_shared_secret: bytes,
    x25519_ephemeral_public: bytes,
    x25519_recipient_public: bytes,
    mlkem_ciphertext: bytes,
) -> bytes:
    """The AES-256 key for a hybrid package.

    HKDF-SHA256 over both shared secrets, the ML-KEM one first as in TLS's
    X25519MLKEM768. The ``info`` binds the key to both ciphertexts and to the
    recipient's X25519 key, as the X-Wing construction does, so a ciphertext
    cannot be lifted into another package or aimed at another recipient.
    """
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=HYBRID_KDF_INFO
        + x25519_ephemeral_public
        + x25519_recipient_public
        + mlkem_ciphertext,
        backend=BACKEND,
    ).derive(mlkem_shared_secret + x25519_shared_secret)


def hybrid_encapsulate(public_key: HybridPublicKey) -> Tuple[bytes, bytes]:
    """A fresh AES-256 key for *public_key*, and the key block that carries it.

    Returns ``(aes_key, key_block)``; the key block is
    :data:`HYBRID_KEY_BLOCK_BYTES` long.
    """
    ephemeral = x25519.X25519PrivateKey.generate()
    ephemeral_public = _raw_public(ephemeral.public_key())
    x25519_secret = ephemeral.exchange(public_key.x25519)
    mlkem_secret, mlkem_ciphertext = public_key.mlkem768.encapsulate()
    aes_key = derive_hybrid_key(
        mlkem_secret,
        x25519_secret,
        ephemeral_public,
        _raw_public(public_key.x25519),
        mlkem_ciphertext,
    )
    return aes_key, ephemeral_public + mlkem_ciphertext


def hybrid_decapsulate(private_key: HybridPrivateKey, key_block: bytes) -> bytes:
    """The AES-256 key a hybrid key block carries, for *private_key*."""
    if len(key_block) != HYBRID_KEY_BLOCK_BYTES:
        raise ValueError("Hybrid key block has the wrong length.")
    ephemeral_public = key_block[:X25519_EPHEMERAL_KEY_BYTES]
    mlkem_ciphertext = key_block[X25519_EPHEMERAL_KEY_BYTES:]
    x25519_secret = private_key.x25519.exchange(
        x25519.X25519PublicKey.from_public_bytes(ephemeral_public)
    )
    mlkem_secret = private_key.mlkem768.decapsulate(mlkem_ciphertext)
    return derive_hybrid_key(
        mlkem_secret,
        x25519_secret,
        ephemeral_public,
        _raw_public(private_key.x25519.public_key()),
        mlkem_ciphertext,
    )


def key_block_length(private_key) -> int:
    """How many bytes of key block a package for *private_key* starts with."""
    if isinstance(private_key, HybridPrivateKey):
        return HYBRID_KEY_BLOCK_BYTES
    if isinstance(private_key, x25519.X25519PrivateKey):
        return X25519_EPHEMERAL_KEY_BYTES
    return private_key.key_size // 8


def generate_new_hybrid_key_pair(passphrase: bytes) -> Tuple[bytes, bytes]:
    """Generate a hybrid X25519 + ML-KEM-768 key pair.

    Returns ``(private_key_pem, public_key_pem)``, each two PEM blocks, the
    private ones encrypted with *passphrase*. Use the public key as the
    end-to-end key for your results; it is safe against a quantum computer.

    Raises ``RuntimeError`` when the installed cryptography has no ML-KEM
    (see :func:`mlkem_supported`).
    """
    if not isinstance(passphrase, bytes):
        raise ValueError("Passphrase must be of type 'bytes'.")
    if not mlkem_supported():
        raise RuntimeError(
            "This installation of cryptography has no ML-KEM. Install the "
            "cryptography wheel from PyPI, or one built against OpenSSL 3.5 "
            "or newer."
        )
    keys = (x25519.X25519PrivateKey.generate(), mlkem.MLKEM768PrivateKey.generate())
    encryption = serialization.BestAvailableEncryption(passphrase)
    private_pem = b"".join(
        key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=encryption,
        )
        for key in keys
    )
    public_pem = b"".join(
        key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        for key in keys
    )
    return private_pem, public_pem


#: ``generate_new_key_pair`` key types.
KEY_TYPE_HYBRID = "x25519-mlkem768"
KEY_TYPE_RSA = "rsa"

_LEGACY_KEY_WARNING = (
    "{what} RSA or X25519 alone, which a quantum computer can break. These "
    "key types are deprecated and the API stops accepting them for "
    "end-to-end encryption; use a hybrid key from generate_new_key_pair()."
)


def _warn_legacy(what: str, stacklevel: int = 3) -> None:
    warnings.warn(
        _LEGACY_KEY_WARNING.format(what=what), DeprecationWarning, stacklevel=stacklevel
    )


def generate_new_key_pair(
    passphrase: bytes,
    public_exponent=65537,
    key_size=2048,
    key_type: str = KEY_TYPE_HYBRID,
) -> Tuple[bytes, bytes]:
    """
    Generate a new key pair and return the private and public key as PEM encoded bytes.

    By default the key pair is the post-quantum hybrid of X25519 and
    ML-KEM-768 (see :func:`generate_new_hybrid_key_pair`): two PEM blocks
    each. ``key_type="rsa"`` still makes an RSA key, with a
    ``DeprecationWarning``.

    Args:
    ----
    - passphrase (bytes): The passphrase to encrypt the private key with.
    - public_exponent (int): RSA only. The public exponent. Default is 65537.
    - key_size (int): RSA only. The size of the key in bits. Default is 2048.
    - key_type (str): ``"x25519-mlkem768"`` (default) or ``"rsa"`` (deprecated).

    Returns:
    -------
    tuple[bytes, bytes]: The private key and public key as PEM encoded bytes.
    """
    if key_type == KEY_TYPE_HYBRID:
        return generate_new_hybrid_key_pair(passphrase)
    if key_type != KEY_TYPE_RSA:
        raise ValueError(f"key_type must be {KEY_TYPE_HYBRID!r} or {KEY_TYPE_RSA!r}.")
    _warn_legacy("generate_new_key_pair(key_type='rsa') makes", stacklevel=3)
    try:
        # Validate parameters
        if not isinstance(passphrase, bytes):
            raise ValueError("Passphrase must be of type 'bytes'.")
        if public_exponent <= 1 or public_exponent % 2 == 0:
            raise ValueError("Public exponent must be an odd integer greater than 1.")
        if key_size < 2048:
            raise ValueError("Key size must be at least 2048 bits for security.")

        private_key = rsa.generate_private_key(
            public_exponent=public_exponent,
            key_size=key_size,
            backend=BACKEND,
        )
        private_key_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.BestAvailableEncryption(passphrase),
        )
        public_key_pem = private_key.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        return private_key_pem, public_key_pem

    except Exception as e:
        raise RuntimeError(f"Failed to generate RSA key pair: {e}") from e


def encrypt_with_public_key(
    public_key_pem: bytes,
    data: Union[bytes, io.BufferedReader],
) -> bytes:
    """
    Encrypt the data with the given public key.

    Args:
    ----
    - public_key_pem (bytes): The public key to use for encryption.
    - data (bytes): The data to encrypt.

    Returns:
    -------
    - bytes: The encrypted data.
    """

    # Load the recipient's public key: RSA, X25519, or the two-block hybrid
    public_key = load_public_key(public_key_pem)

    # ensure that the data is in bytes
    raw_data = data.read() if hasattr(data, "read") else data
    if not isinstance(raw_data, bytes):
        raise ValueError("Data must be bytes or a file-like object.")

    # The key type decides the format. Nothing else does, and nothing needs
    # to: the recipient loads its own private key before it reads a byte of
    # the package, so it already knows which prefix to expect. A version flag
    # in the payload would be a second source of truth for the same fact.
    if isinstance(public_key, HybridPublicKey):
        # X25519 + ML-KEM-768: safe as long as either holds.
        aes_key, key_block = hybrid_encapsulate(public_key)
    elif isinstance(public_key, x25519.X25519PublicKey):
        _warn_legacy("encrypt_with_public_key() was given")
        # ECIES. The AES key comes from an exchange with a throwaway key
        # pair, so nothing is wrapped and nothing is transmitted but the
        # ephemeral public half.
        ephemeral = x25519.X25519PrivateKey.generate()
        aes_key = derive_x25519_key(ephemeral.exchange(public_key))
        key_block = ephemeral.public_key().public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
    else:
        # RSA-OAEP key wrapping, the original format.
        _warn_legacy("encrypt_with_public_key() was given")
        aes_key = os.urandom(32)  # 256-bit AES key
        key_block = public_key.encrypt(
            aes_key,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )

    # Encrypt the file content with AES key in GCM mode
    iv = os.urandom(12)  # GCM standard IV size is 96 bits (12 bytes)

    cipher = Cipher(algorithms.AES(aes_key), modes.GCM(iv), backend=BACKEND)
    encryptor = cipher.encryptor()
    encrypted_data = encryptor.update(raw_data) + encryptor.finalize()

    # Combine the key block, IV, tag, and encrypted data. The layout is the
    # same for every format; only the length of the first field differs.
    encrypted_package = key_block + iv + encryptor.tag + encrypted_data
    return encrypted_package


def decrypt_with_private_key(
    private_key_pem: bytes,
    password: Optional[str],
    encrypted_package: bytes,
) -> bytes:
    """
    Decrypt the encrypted package with the given private key.

    Args:
    ----
    private_key_pem (bytes): The private key to use for decryption.
    passphrase (Optional[str]): The master key to decrypt the private key.
    encrypted_package (bytes): The encrypted package to decrypt.

    Returns:
    -------
    bytes: The decrypted data.
    """
    # Load the recipient's private key: RSA, X25519, or the two-block hybrid
    private_key = load_private_key(private_key_pem, password)

    # The private key's own type says which format this package is in; see
    # encrypt_with_public_key.
    block_length = key_block_length(private_key)

    # Extract the key block, IV, tag, and encrypted data
    key_block = encrypted_package[:block_length]
    iv = encrypted_package[block_length : block_length + 12]
    tag = encrypted_package[block_length + 12 : block_length + 28]
    encrypted_data = encrypted_package[block_length + 28 :]

    if isinstance(private_key, HybridPrivateKey):
        aes_key = hybrid_decapsulate(private_key, key_block)
    elif isinstance(private_key, x25519.X25519PrivateKey):
        peer_public_key = x25519.X25519PublicKey.from_public_bytes(key_block)
        aes_key = derive_x25519_key(private_key.exchange(peer_public_key))
    else:
        # Decrypt the AES key with the recipient's RSA private key
        aes_key = private_key.decrypt(
            key_block,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )

    # Decrypt the file content with the decrypted AES key in GCM mode
    cipher = Cipher(
        algorithms.AES(aes_key),
        modes.GCM(iv, tag),
        backend=BACKEND,
    )
    decryptor = cipher.decryptor()
    decrypted_data = decryptor.update(encrypted_data) + decryptor.finalize()

    return decrypted_data
