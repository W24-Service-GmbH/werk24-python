"""The hybrid X25519 + ML-KEM-768 key exchange (post-quantum).

A package encrypted to a hybrid key opens only with both private halves, the
wire layout is the old one with a longer key block, and a client without
ML-KEM never offers the hybrid.
"""

import os
import unittest
from unittest import mock

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import mlkem, x25519

from werk24 import _crypto_support
from werk24.models.v2 import internal
from werk24.utils.crypt import (
    HYBRID_KEY_BLOCK_BYTES,
    HybridPrivateKey,
    HybridPublicKey,
    decrypt_with_private_key,
    encrypt_with_public_key,
    generate_new_hybrid_key_pair,
    generate_new_key_pair,
    hybrid_decapsulate,
    hybrid_encapsulate,
    is_post_quantum_public_key,
    load_private_key,
    load_public_key,
)

PASSPHRASE = b"correct horse battery staple"

def _legacy_rsa_key_pair():
    """An RSA key pair, the deprecated type, without the warning it raises."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        return generate_new_key_pair(PASSPHRASE, key_type="rsa")

DRAWING = os.urandom(50_000)


def _pem_public(key) -> bytes:
    return key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )


class TestRoundTrip(unittest.TestCase):
    def test_a_package_opens_with_the_hybrid_private_key(self):
        private_pem, public_pem = generate_new_hybrid_key_pair(PASSPHRASE)
        package = encrypt_with_public_key(public_pem, DRAWING)
        self.assertEqual(
            decrypt_with_private_key(private_pem, PASSPHRASE, package), DRAWING
        )

    def test_str_keys_and_password_work_as_bytes_do(self):
        private_pem, public_pem = generate_new_hybrid_key_pair(PASSPHRASE)
        package = encrypt_with_public_key(public_pem.decode(), DRAWING)
        self.assertEqual(
            decrypt_with_private_key(
                private_pem.decode(), PASSPHRASE.decode(), package
            ),
            DRAWING,
        )

    def test_the_layout_is_the_old_one_with_a_longer_key_block(self):
        _, public_pem = generate_new_hybrid_key_pair(PASSPHRASE)
        package = encrypt_with_public_key(public_pem, DRAWING)
        self.assertEqual(HYBRID_KEY_BLOCK_BYTES, 32 + 1088)
        self.assertEqual(len(package) - len(DRAWING), HYBRID_KEY_BLOCK_BYTES + 12 + 16)

    def test_each_package_has_its_own_key_block(self):
        _, public_pem = generate_new_hybrid_key_pair(PASSPHRASE)
        first = encrypt_with_public_key(public_pem, DRAWING)
        second = encrypt_with_public_key(public_pem, DRAWING)
        self.assertNotEqual(
            first[:HYBRID_KEY_BLOCK_BYTES], second[:HYBRID_KEY_BLOCK_BYTES]
        )


class TestBothHalvesAreNeeded(unittest.TestCase):
    """The AES key depends on both secrets: break either and nothing opens."""

    def setUp(self):
        private_pem, public_pem = generate_new_hybrid_key_pair(PASSPHRASE)
        self.private = load_private_key(private_pem, PASSPHRASE)
        self.public = load_public_key(public_pem)
        self.aes_key, self.block = hybrid_encapsulate(self.public)

    def test_the_right_keys_recover_the_aes_key(self):
        self.assertEqual(hybrid_decapsulate(self.private, self.block), self.aes_key)

    def test_a_different_x25519_half_gives_a_different_key(self):
        wrong = HybridPrivateKey(
            x25519.X25519PrivateKey.generate(), self.private.mlkem768
        )
        self.assertNotEqual(hybrid_decapsulate(wrong, self.block), self.aes_key)

    def test_a_different_mlkem_half_gives_a_different_key(self):
        # ML-KEM decapsulates with the wrong key to a pseudorandom secret
        # (implicit rejection) rather than raising.
        wrong = HybridPrivateKey(
            self.private.x25519, mlkem.MLKEM768PrivateKey.generate()
        )
        self.assertNotEqual(hybrid_decapsulate(wrong, self.block), self.aes_key)

    def test_a_flipped_bit_in_the_mlkem_ciphertext_fails_the_package(self):
        private_pem, public_pem = generate_new_hybrid_key_pair(PASSPHRASE)
        package = bytearray(encrypt_with_public_key(public_pem, DRAWING))
        package[500] ^= 1
        with self.assertRaises(InvalidTag):
            decrypt_with_private_key(private_pem, PASSPHRASE, bytes(package))

    def test_a_key_block_of_the_wrong_length_is_refused(self):
        with self.assertRaises(ValueError):
            hybrid_decapsulate(self.private, self.block[:-1])


class TestKeyFormat(unittest.TestCase):
    def test_the_public_key_is_two_blocks_x25519_first(self):
        _, public_pem = generate_new_hybrid_key_pair(PASSPHRASE)
        self.assertEqual(public_pem.count(b"-----BEGIN PUBLIC KEY-----"), 2)
        key = load_public_key(public_pem)
        self.assertIsInstance(key, HybridPublicKey)
        self.assertIsInstance(key.x25519, x25519.X25519PublicKey)
        self.assertIsInstance(key.mlkem768, mlkem.MLKEM768PublicKey)

    def test_the_wrong_order_is_refused_not_half_used(self):
        a = x25519.X25519PrivateKey.generate().public_key()
        b = mlkem.MLKEM768PrivateKey.generate().public_key()
        with self.assertRaises(ValueError):
            load_public_key(_pem_public(b) + _pem_public(a))

    def test_two_x25519_keys_are_refused(self):
        a = x25519.X25519PrivateKey.generate().public_key()
        with self.assertRaises(ValueError):
            encrypt_with_public_key(_pem_public(a) + _pem_public(a), DRAWING)

    def test_three_blocks_are_refused(self):
        _, public_pem = generate_new_hybrid_key_pair(PASSPHRASE)
        a = x25519.X25519PrivateKey.generate().public_key()
        with self.assertRaises(ValueError):
            load_public_key(public_pem + _pem_public(a))

    def test_the_private_key_needs_the_passphrase(self):
        private_pem, _ = generate_new_hybrid_key_pair(PASSPHRASE)
        with self.assertRaises((TypeError, ValueError)):
            load_private_key(private_pem, None)

    def test_only_the_hybrid_counts_as_post_quantum(self):
        _, hybrid_pem = generate_new_hybrid_key_pair(PASSPHRASE)
        _, rsa_pem = _legacy_rsa_key_pair()
        x_pem = _pem_public(x25519.X25519PrivateKey.generate().public_key())
        self.assertTrue(is_post_quantum_public_key(hybrid_pem))
        self.assertFalse(is_post_quantum_public_key(rsa_pem))
        self.assertFalse(is_post_quantum_public_key(x_pem))
        self.assertFalse(is_post_quantum_public_key(b"not a key"))


class TestOldFormatsStillWork(unittest.TestCase):
    def test_rsa(self):
        private_pem, public_pem = _legacy_rsa_key_pair()
        package = encrypt_with_public_key(public_pem, DRAWING)
        self.assertEqual(
            decrypt_with_private_key(private_pem, PASSPHRASE, package), DRAWING
        )

    def test_x25519(self):
        key = x25519.X25519PrivateKey.generate()
        private_pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(PASSPHRASE),
        )
        package = encrypt_with_public_key(_pem_public(key.public_key()), DRAWING)
        self.assertEqual(len(package) - len(DRAWING), 32 + 12 + 16)
        self.assertEqual(
            decrypt_with_private_key(private_pem, PASSPHRASE, package), DRAWING
        )


class TestOfferedOnlyWhenSupported(unittest.TestCase):
    def test_without_mlkem_the_hybrid_is_not_offered(self):
        with mock.patch.object(_crypto_support, "mlkem_supported", return_value=False):
            exchanges = internal._supported_key_exchanges()
        self.assertNotIn(internal.KEY_EXCHANGE_X25519_MLKEM768, exchanges)
        self.assertEqual(
            exchanges, [internal.KEY_EXCHANGE_X25519, internal.KEY_EXCHANGE_RSA_OAEP]
        )

    def test_with_mlkem_it_is_offered_first(self):
        with mock.patch.object(_crypto_support, "mlkem_supported", return_value=True):
            exchanges = internal._supported_key_exchanges()
        self.assertEqual(exchanges[0], internal.KEY_EXCHANGE_X25519_MLKEM768)

    def test_generating_a_hybrid_key_without_mlkem_says_why(self):
        with mock.patch.object(_crypto_support, "mlkem_supported", return_value=False):
            with self.assertRaises(RuntimeError):
                generate_new_hybrid_key_pair(PASSPHRASE)


if __name__ == "__main__":
    unittest.main()


class TestHybridIsTheDefaultAndLegacyIsDeprecated(unittest.TestCase):
    def test_generate_new_key_pair_makes_a_hybrid_key_by_default(self):
        import warnings

        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            private_pem, public_pem = generate_new_key_pair(PASSPHRASE)
        self.assertIsInstance(load_public_key(public_pem), HybridPublicKey)
        self.assertIsInstance(load_private_key(private_pem, PASSPHRASE), HybridPrivateKey)

    def test_an_rsa_key_pair_raises_a_deprecation_warning(self):
        with self.assertWarns(DeprecationWarning):
            generate_new_key_pair(PASSPHRASE, key_type="rsa")

    def test_an_unknown_key_type_is_refused(self):
        with self.assertRaises(ValueError):
            generate_new_key_pair(PASSPHRASE, key_type="dsa")

    def test_encrypting_to_a_legacy_key_raises_a_deprecation_warning(self):
        x_pem = _pem_public(x25519.X25519PrivateKey.generate().public_key())
        with self.assertWarns(DeprecationWarning):
            encrypt_with_public_key(x_pem, DRAWING)

    def test_the_hybrid_and_old_packages_raise_no_warning_on_decrypt(self):
        import warnings

        _, hybrid_public = generate_new_key_pair(PASSPHRASE)
        rsa_private, rsa_public = _legacy_rsa_key_pair()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            old_package = encrypt_with_public_key(rsa_public, DRAWING)
        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            encrypt_with_public_key(hybrid_public, DRAWING)
            # An old file must still open quietly.
            self.assertEqual(
                decrypt_with_private_key(rsa_private, PASSPHRASE, old_package), DRAWING
            )
