"""A caller who asks for end-to-end encryption never uploads without it.

The server offers a public key only to an account with end-to-end encryption.
Without one the client used to upload the drawing as it was and mention it at
INFO, although the caller had passed ``encryption_keys``.
"""

import asyncio
import json

import pytest

from tests.test_priority_error_envelope import _call_with_callback, _FakeResponse
from tests.test_unread_request_reconnect import _Harness
from werk24 import EncryptionKeys
from werk24.models.v2.asks import AskBalloons
from werk24.techread import Werk24Client
from werk24.utils.crypt import generate_new_key_pair
from werk24.utils.exceptions import EncryptionException, UnauthorizedException

DRAWING = b"%PDF-1.7 drawing"


@pytest.fixture(scope="module")
def keys():
    private_pem, public_pem = generate_new_key_pair(b"passphrase")
    return EncryptionKeys(
        client_public_key_pem=public_pem,
        client_private_key_pem=private_pem,
        client_private_key_passphrase=b"passphrase",
    )


async def _read(client, **kwargs):
    return [m async for m in client.read_drawing(DRAWING, [AskBalloons()], **kwargs)]


def _offer_key(harness, public_pem: bytes):
    """Let the server offer *public_pem* when a request is initialized."""
    connect = harness.connect.side_effect

    async def connect_and_offer():
        await connect()
        connection = harness.connections[-1]
        recv = connection.recv

        async def recv_with_key():
            message = json.loads(await recv())
            if message["message_subtype"] == "INITIALIZATION_SUCCESS":
                message["payload_dict"]["public_key"] = public_pem.decode()
            return json.dumps(message)

        connection.recv = recv_with_key

    harness.connect.side_effect = connect_and_offer


@pytest.mark.asyncio
class TestReadDrawing:
    async def test_it_stops_before_the_upload_when_no_key_is_offered(self, keys):
        h = _Harness()
        with h.patched():
            async with h.client:
                with pytest.raises(EncryptionException, match="nothing was uploaded"):
                    await _read(h.client, encryption_keys=keys)
        h.upload.assert_not_awaited()
        assert h.connections[0].sent == ["INITIALIZE"]

    async def test_the_message_says_what_to_do(self, keys):
        h = _Harness()
        with h.patched():
            async with h.client:
                with pytest.raises(EncryptionException) as exc:
                    await _read(h.client, encryption_keys=keys)
        assert "enable it" in str(exc.value)
        assert "without encryption_keys" in str(exc.value)

    async def test_the_same_client_reads_on_afterwards(self, keys):
        h = _Harness()
        with h.patched():
            async with h.client:
                with pytest.raises(EncryptionException):
                    await _read(h.client, encryption_keys=keys)
                await asyncio.wait_for(_read(h.client), 5)
        h.upload.assert_awaited_once()
        assert not h.connections[-1].refused

    async def test_a_read_without_keys_is_unchanged(self):
        h = _Harness()
        with h.patched():
            async with h.client:
                await _read(h.client)
        assert h.upload.await_args.kwargs["public_server_key"] is None

    async def test_an_offered_key_is_the_one_the_upload_gets(self, keys):
        _, server_public_pem = generate_new_key_pair(b"server")
        h = _Harness()
        _offer_key(h, server_public_pem)
        with h.patched():
            async with h.client:
                await _read(h.client, encryption_keys=keys)
        assert h.upload.await_args.kwargs["public_server_key"] == server_public_pem


def _refusal(slug="END_TO_END_NOT_BOOKED"):
    return {
        "code": "403",
        "message": "End-to-end encryption is not booked for this account.",
        "details": {"error": slug},
    }


@pytest.mark.asyncio
class TestReadDrawingWithCallback:
    async def test_the_refusal_is_an_encryption_error_not_an_auth_error(self):
        client = Werk24Client(token="t", region="r")
        with pytest.raises(EncryptionException, match="not booked"):
            await _call_with_callback(client, _FakeResponse(403, _refusal()), None)

    async def test_any_other_403_is_still_an_auth_error(self):
        client = Werk24Client(token="t", region="r")
        with pytest.raises(UnauthorizedException):
            await _call_with_callback(
                client, _FakeResponse(403, _refusal("SOMETHING_ELSE")), None
            )
