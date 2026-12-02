"""Reading a page that is too small to read reliably, on request.

Such a page is refused with DRAWING_RESOLUTION_TOO_LOW at the ERROR level.
A caller that shows every value to a person for a careful check can ask for
it to be read anyway: ``allow_resolution_too_low`` on the request. The
results then arrive, and the same exception type rides on them at the WARNING level.
"""

import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from werk24 import AskMetaData, Werk24Client
from werk24.models.v2.internal import (
    TechreadExceptionType,
    TechreadMessage,
    TechreadRequest,
)


def test_off_by_default():
    request = TechreadRequest(asks=[AskMetaData()], max_pages=1)
    assert request.allow_resolution_too_low is False


def test_a_request_without_the_field_reads_as_off():
    """What a server makes of a request from a client that predates it."""
    body = json.dumps({"asks": [{"ask_type": "META_DATA"}], "max_pages": 1})
    assert TechreadRequest.model_validate_json(body).allow_resolution_too_low is False


def test_it_travels_in_the_request():
    request = TechreadRequest(asks=[AskMetaData()], max_pages=1, allow_resolution_too_low=True)
    assert json.loads(request.model_dump_json())["allow_resolution_too_low"] is True


def _client_answering_initialize():
    client = Werk24Client(token="t", region="r")
    client._wss_session = SimpleNamespace(
        send=AsyncMock(),
        recv=AsyncMock(
            return_value=json.dumps(
                {
                    "request_id": str(uuid.uuid4()),
                    "message_type": "PROGRESS",
                    "message_subtype": "INITIALIZATION_SUCCESS",
                    "payload_dict": {"drawing_presigned_post": {"url": "https://example.com/", "fields": {}}},
                }
            )
        ),
    )
    client._send_command = AsyncMock()
    return client


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [True, False])
async def test_init_request_sends_what_it_was_given(value):
    client = _client_answering_initialize()
    try:
        await client.init_request([AskMetaData()], 1, allow_resolution_too_low=value)
    except Exception:  # noqa: BLE001 - only the sent request matters here
        pass
    sent = json.loads(client._send_command.await_args.args[1])
    assert sent["allow_resolution_too_low"] is value


@pytest.mark.asyncio
async def test_init_request_keeps_it_off_unless_asked():
    client = _client_answering_initialize()
    try:
        await client.init_request([AskMetaData()], 1)
    except Exception:  # noqa: BLE001
        pass
    sent = json.loads(client._send_command.await_args.args[1])
    assert sent["allow_resolution_too_low"] is False


def test_the_warning_keeps_the_results():
    message = TechreadMessage.model_validate_json(
        json.dumps(
            {
                "request_id": str(uuid.uuid4()),
                "message_type": "ASK",
                "message_subtype": "META_DATA",
                "exceptions": [
                    {
                        "exception_level": "WARNING",
                        "exception_type": "DRAWING_RESOLUTION_TOO_LOW",
                    }
                ],
            }
        )
    )
    assert message.is_successful
    assert (
        message.exceptions[0].exception_type
        == TechreadExceptionType.DRAWING_RESOLUTION_TOO_LOW
    )
