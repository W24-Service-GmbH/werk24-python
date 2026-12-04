import logging
from contextlib import suppress
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Union

from pydantic import (
    UUID4,
    BaseModel,
    Field,
    HttpUrl,
    Json,
    ValidationError,
    ValidationInfo,
    field_validator,
)

from werk24 import __version__, _crypto_support
from werk24.models.v1.ask import (
    W24AskResponse,
    W24AskType,
    deserialize_ask_response,
)
from werk24.models.v2.asks import AskType, AskUnion
from werk24.models.v2.enums import TechreadExceptionLevel
from werk24.models.v2.responses import RESPONSE_SUBCLASSES, ResponseUnion

# Map the v2 ``ask_type`` discriminator to its concrete response class so that
# payload deserialization can dispatch in O(1) instead of trial-validating every
# response subclass (and constructing/swallowing a ValidationError for each
# non-matching one) on every message.
_V2_RESPONSE_BY_ASK_TYPE = {
    c.model_fields["ask_type"].default.value: c
    for c in RESPONSE_SUBCLASSES
    if "ask_type" in c.model_fields
    and c.model_fields["ask_type"].default is not None
}

_logger = logging.getLogger("werk24")

#: What has already been reported, so that a long-running client warns once
#: per field, not once per message.
_REPORTED_UNKNOWN_FIELDS: set = set()
_REPORTED_UNPARSED: set = set()


def _unknown_fields(value: Any, path: str = "") -> List[str]:
    """The paths of the fields in ``value`` that its model does not declare.

    A response parsed by ``_parse_v2_response`` keeps every field the server
    sent, including the ones this version of the library does not know yet
    (in ``model_extra``). This lists them, nested models included, as
    ``slots`` or ``fasteners[].thread``; list positions are left out so the
    same field in every list item is one path.
    """
    found: List[str] = []
    if isinstance(value, BaseModel):
        for name in value.model_extra or {}:
            found.append(f"{path}{name}")
        for name in type(value).model_fields:
            found.extend(_unknown_fields(getattr(value, name, None), f"{path}{name}."))
    elif isinstance(value, (list, tuple)):
        prefix = f"{path[:-1]}[]." if path else ""
        for item in value:
            for name in _unknown_fields(item, prefix):
                if name not in found:
                    found.append(name)
    elif isinstance(value, dict):
        for key, item in value.items():
            found.extend(_unknown_fields(item, f"{path}{key}."))
    return found


def _parse_v2_response(c_class: type, payload: dict) -> Any:
    """Parse a v2 answer, keeping the fields this version does not know.

    The server can be newer than the client: a release that adds a field to
    a response reaches every caller at once, while each caller upgrades this
    library on its own schedule. Parsed the default way, pydantic drops the
    fields a model does not declare, so the caller got an answer with fields
    missing and nothing to say so. Now they stay on the parsed model, as
    plain data under their own names (``response.slots``,
    ``response.model_extra``), and the first time each one is seen a
    warning names it and says to upgrade.

    The models' own configuration is unchanged, so they still drop unknown
    fields when constructed directly and still leave them out of
    ``model_dump()``.
    """
    response = c_class.model_validate(payload, extra="allow")
    new = [
        name
        for name in _unknown_fields(response)
        if (c_class.__name__, name) not in _REPORTED_UNKNOWN_FIELDS
    ]
    if new:
        _REPORTED_UNKNOWN_FIELDS.update((c_class.__name__, name) for name in new)
        _logger.warning(
            "The server sent fields that werk24 %s does not know in %s: %s. "
            "They are kept on the response as plain data (for example "
            "response.%s, or response.model_extra), but are not typed and "
            "are left out of model_dump(). Upgrade with `pip install -U werk24` "
            "to read them as models.",
            __version__,
            c_class.__name__,
            ", ".join(new),
            new[0].split(".")[0].split("[")[0],
        )
    return response


def _report_unparsed(c_class: type, error: ValidationError) -> None:
    """Warn, once per kind of failure, that an answer stays a plain dict.

    This happens when the server sends a value this version cannot accept,
    such as a new member of an enum. The message still arrives, with
    ``payload_dict`` as the dict the server sent, which is a different type
    from every other answer, so it is worth saying why.
    """
    first = error.errors()[0]
    location = ".".join(str(part) for part in first["loc"])
    key = (c_class.__name__, location, first["type"])
    if key in _REPORTED_UNPARSED:
        return
    _REPORTED_UNPARSED.add(key)
    _logger.warning(
        "werk24 %s could not read the server's answer as %s (%d error(s), the "
        "first at %s: %s), so payload_dict is the plain dict the server sent. "
        "Upgrade with `pip install -U werk24`.",
        __version__,
        c_class.__name__,
        error.error_count(),
        location or "the top level",
        first["msg"],
    )


class TechreadMessageType(str, Enum):
    """Message Type of the message that is sent
    from the server to the client in response to
    a request.
    """

    ASK = "ASK"
    PROGRESS = "PROGRESS"
    ERROR = "ERROR"


class TechreadMessageSubtype(str, Enum):
    """Message Subtype for the MessageType: PROGRESS"""

    PROGRESS_COMPLETED = "COMPLETED"
    PROGRESS_INITIALIZATION_SUCCESS = "INITIALIZATION_SUCCESS"
    PROGRESS_STARTED = "STARTED"
    ERROR_INTERNAL = "INTERNAL"


#: Key-exchange formats this client can ENCRYPT A DRAWING TO.
#:
#: The server generates a key pair per end-to-end request and sends the public
#: half; this client encrypts the drawing to it and the server's reader
#: decrypts with the private half. So a name here says "I can encrypt to a
#: public key of this kind", and naming one the client cannot use means a
#: drawing it cannot send.
#:
#: Declared rather than inferred from ``client_version``, because the version
#: only identifies THIS client. There are others -- the API has seen a
#: ``node22-werk24-client/1.0.0`` -- and a server that read the Python
#: version string would hand an X25519 key to a JavaScript client that cannot
#: use one. A capability list says what the sender can actually do, in any
#: language, and an old client that sends none is served RSA as before.
KEY_EXCHANGE_RSA_OAEP = "rsa-oaep"
KEY_EXCHANGE_X25519 = "x25519"

#: The hybrid of X25519 and ML-KEM-768 (FIPS 203), safe against a quantum
#: computer as long as either half holds. See ``werk24.utils.crypt``.
KEY_EXCHANGE_X25519_MLKEM768 = "x25519-mlkem768"


def _supported_key_exchanges() -> List[str]:
    """What this installation can encrypt to, best first.

    The hybrid only where the installed cryptography has ML-KEM: offering it
    without would get a key this client cannot load. RSA stays in the list:
    the server chooses.
    """
    exchanges = [KEY_EXCHANGE_X25519, KEY_EXCHANGE_RSA_OAEP]
    if _crypto_support.mlkem_supported():
        exchanges.insert(0, KEY_EXCHANGE_X25519_MLKEM768)
    return exchanges


#: What this client supports, best first.
SUPPORTED_KEY_EXCHANGES = _supported_key_exchanges()


class TechreadRequest(BaseModel):
    asks: List[AskUnion] = Field(..., description="List of asks")
    client_version: str = Field(default=__version__, description="Client version")
    max_pages: int = Field(..., ge=1, description="Maximum number of pages to process")
    allow_resolution_too_low: bool = Field(
        default=False,
        description=(
            "Allow pages that would be refused with DRAWING_RESOLUTION_TOO_LOW "
            "(resolution or lettering too small to read reliably). With this "
            "set, such a page is read, and each message carrying its results "
            "has DRAWING_RESOLUTION_TOO_LOW at the WARNING level instead of "
            "ERROR: every value read from that page needs a careful check."
        ),
    )
    """False by default, so a server reads the request as before.

    A server that predates the field ignores it, and the page is refused
    with DRAWING_RESOLUTION_TOO_LOW at the ERROR level as before. Callers
    must therefore handle both levels.
    """
    supported_key_exchanges: List[str] = Field(
        default_factory=list,
        description=(
            "Key-exchange formats this client can use for the end-to-end "
            "encryption key the server returns. Absent on older clients, "
            "which the server must read as RSA-OAEP only."
        ),
    )
    """Empty by default, and that default is load-bearing.

    The server parses this same model out of the client's JSON. Defaulting to
    ``SUPPORTED_KEY_EXCHANGES`` would make every request from a client too old
    to send the field claim support for everything in it, which is precisely
    backwards: the absent field means "this client predates the capability".
    The client fills it in at the call site (see ``init_request``), where the
    claim is true.
    """


class TechreadAction(str, Enum):
    """List of supported actions by the Techread API"""

    INITIALIZE = "INITIALIZE"
    READ = "READ"


class Hook(BaseModel):
    """
    A Utility class to register callback requests for a specific message_type or W24Ask.

    The 'Hook' object is used for handling and maintaining callback requests. Registering
    an 'ask' should include a complete W24Ask definition, not just the ask type.

    Attributes:
    ----------
    message_type (Optional[W24TechreadMessageType]): Specifies the type of the message.
    message_subtype (Optional[W24TechreadMessageSubtype]): Specifies the subtype of the message.
    ask (Optional[W24Ask]): The complete definition of W24Ask, if any.
    function (Callable): The callback function to be invoked when the resulting information
        is available.

    Note:
    ----
    Either a message_type or an ask must be registered. Be careful when registering an ask;
    a complete W24Ask definition is required, not just the ask type.
    """

    message_type: Optional[TechreadMessageType] = None
    message_subtype: Optional[TechreadMessageSubtype] = None
    ask: Optional[AskUnion] = None
    function: Callable


class EncryptionKeys(BaseModel):
    """
    A class to hold the encryption keys for the client.

    Attributes:
    ----------
    public_key_pem (str): The public key in PEM format.
    private_key_pem (str): The private key in PEM format.
    """

    client_public_key_pem: bytes
    client_private_key_pem: bytes
    client_private_key_passphrase: Optional[bytes] = None


class TechreadExceptionType(str, Enum):
    """List of all the error types that can possibly
    be associated to the error type.
    """

    DRAWING_FILE_FORMAT_UNSUPPORTED = "DRAWING_FILE_FORMAT_UNSUPPORTED"
    """ The Drawing was submitted in a file format that is not supproted
    by the API at this stage.
    """

    DRAWING_FILE_SIZE_TOO_LARGE = "DRAWING_FILE_SIZE_TOO_LARGE"
    """ The Drawing file size exceeded the limit
    """

    DRAWING_RESOLUTION_TOO_LOW = "DRAWING_RESOLUTION_TOO_LOW"
    """ The page was too small to read reliably: its resolution
    (dots per inch) was too low, or most of its lettering was too
    small. At the ERROR level the page was not read. At the WARNING
    level (only when the request set ``allow_resolution_too_low``) it was
    read anyway, and every value from it needs a careful check.
    """

    DRAWING_CONTENT_NOT_UNDERSTOOD = "DRAWING_CONTENT_NOT_UNDERSTOOD"
    """ The file you submitted as drawing might not actually
    be a drawing
    """

    CONFIGURATION_INCORRECT = "CONFIGURATION_INCORRECT"
    """ The configuration is incomplete or malformed.
    Requires client version 2.3.0 or newer. Older clients
    will receive DRAWING_CONTENT_NOT_UNDERSTOOD instead.
    """

    DRAWING_PAPER_SIZE_TOO_LARGE = "DRAWING_PAPER_SIZE_TOO_LARGE"
    """ The paper size is larger that the allowed paper size
    """

    DRAWING_PAGE_COUNT_TOO_LARGE = "DRAWING_PAGE_COUNT_TOO_LARGE"
    """ The document has more pages than can be processed for an output
    that must cover the whole document (e.g. redaction).
    """

    READ_INCOMPLETE = "READ_INCOMPLETE"
    """ The read completed, but the server knows part of the result is
    missing: a stage timed out or failed, or a region could not be read.
    Sent at the WARNING level, so the results that were delivered stand.
    ``ask_type`` names the affected ask when it is known. The warning says
    that the read is incomplete, never why.
    """


class TechreadException(BaseModel):
    """
    Error message that accompanies the W24TechreadMessage
    if an error occured.

    Attributes:
    ----------
    - exception_level (TechreadExceptionLevel): How severe it is. Only
        ERROR means the processing stopped.
    - exception_type (TechreadExceptionType): Error Type that allows the
        API-user to translate the message to a user-info.
    - ask_type (Optional[str]): The ask the exception concerns, when it
        concerns one. Set on a ``READ_INCOMPLETE`` warning.

    A type this client does not know is kept as its plain string rather
    than refused. The server adds types over time, and every consumer that
    installs this package would otherwise fail to parse the whole message,
    results included, the day it starts sending a new one. The level stays
    strict: it decides ``is_successful``, and the server validates what it
    replays from its cache against it.
    """

    exception_level: TechreadExceptionLevel
    exception_type: Union[TechreadExceptionType, str] = Field(
        ..., union_mode="left_to_right"
    )
    # Left out of a dump while unset, so every exception that does not use
    # it serializes exactly as it did before it existed. The server dumps
    # these into its callbacks and its cache, and consumers compare
    # the dicts.
    ask_type: Optional[str] = Field(default=None, exclude_if=lambda v: v is None)


#: Exception levels that leave the results of a message standing.
_NON_FATAL_LEVELS = frozenset(
    {TechreadExceptionLevel.INFO, TechreadExceptionLevel.WARNING}
)


class TechreadBaseResponse(BaseModel):
    """
    BaseFormat for messages returned by the server.

    Attributes:
    ----------
    - exceptions (List[W24TechreadException]): List of exceptions
      that occured during the processing.
    """

    exceptions: List[TechreadException] = []

    @property
    def is_successful(self) -> bool:
        """Check whether an exception of the ERROR level was returned.

        Otherwise return True.

        INFO and WARNING do not count: they ride on a message whose results
        stand, such as a COMPLETED read with a ``READ_INCOMPLETE`` warning.

        Returns:
        -------
        - True if no exception stopped the processing, False otherwise.
        """
        return not any(
            e.exception_level not in _NON_FATAL_LEVELS for e in self.exceptions
        )


class PresignedPost(BaseModel):
    """
    Represents the details of a presigned POST request for uploading a file
    to the Werk24 file system.

    Attributes:
    ----------
    - url (HttpUrl): The URL where the POST request should be sent.
    - fields (Dict[str, str]): A dictionary of form fields to include in the POST request.
    """

    url: HttpUrl
    fields: Dict[str, str] = Field(alias="fields", default={})


class TechreadInitResponse(TechreadBaseResponse):
    """API response to the Initialize request

    Attributes:
    ----------
    - drawing_presigned_post: Presigned Post for uploading the drawing
    - model_presigned_post: Presigned Post for uploading the model
    - exceptions (List[W24TechreadException]): List of exceptions that occured
    """

    drawing_presigned_post: PresignedPost
    model_presigned_post: Optional[PresignedPost] = None
    public_key: Optional[str] = None


class TechreadMessage(TechreadBaseResponse):
    """
    Represents a message sent from the server to the client.

    This class encapsulates the structure of a message that the server sends to
    the client, providing metadata and payload for processing.

    Attributes:
    ----------
    - request_id (UUID4): Unique identifier (UUID4) for the request, generated by
      the server.
    - message_type (TechreadMessageType): The main message type indicating the
      category of the message.
    - message_subtype (TechreadMessageSubtype): The subtype specifying additional
      details about the message.
    - page_number (int): The page number the message corresponds to (starting from 0).
    - payload_dict (Optional[Any]): The structured payload data. For a v2
      answer (an ASK message) it is the response model of its ask type, for
      example ``ResponseFeaturesComponentDrawing``; fields the server sent
      that this version does not know are kept on it as plain data
      (``model_extra``) and logged once as a warning. It stays the plain dict
      the server sent only when the answer cannot be read as that model,
      also with a warning; payloads that cannot be deserialized at all
      (e.g., a non-mapping value) are preserved unchanged.
    - payload_url (Optional[HttpUrl]): A URL for downloading binary data
      (e.g., images or large files).
    - payload_bytes (Optional[bytes]): Binary content downloaded from the `payload_url`.
      This wil initially be None, and will be populated when the client downloads the
      content from the `payload_url`. If you implement your own client, you need to
      download the content from the `payload_url` and set the `payload_bytes` attribute.
    """

    request_id: UUID4
    message_type: TechreadMessageType
    message_subtype: Union[TechreadMessageSubtype, AskType, W24AskType]
    page_number: int = 0
    # Usually a ResponseUnion, TechreadInitResponse, W24AskResponse, or dict,
    # but the deserializer preserves payloads it cannot deserialize unchanged,
    # so the field must accept any value.
    payload_dict: Optional[Any] = None
    payload_url: Optional[HttpUrl] = None
    payload_bytes: Optional[bytes] = None

    @field_validator("payload_dict", mode="plain")
    @classmethod
    def deserialize_payload(
        cls,
        v: Any,
        info: ValidationInfo,
    ) -> Optional[Any]:

        # If we have a None value, return None
        if v is None:
            return None

        # If it is already deserialized, return it
        if isinstance(v, (ResponseUnion, TechreadInitResponse, W24AskResponse)):
            return v

        # Special Case for TechreadInitResponse. Use .get() so that an
        # unrecognized/invalid message_subtype (absent from info.data when its
        # own validation failed) does not raise a bare KeyError out of
        # model_validate.
        if (
            info.data.get("message_subtype")
            == TechreadMessageSubtype.PROGRESS_INITIALIZATION_SUCCESS
        ):
            return TechreadInitResponse.model_validate(v)

        # Everything below dispatches on dictionary keys. If the server sends a
        # non-mapping payload we cannot deserialize it further, so return it
        # unchanged instead of raising an AttributeError.
        if not isinstance(v, dict):
            return v

        # Deserialize V2 responses. Dispatch on the ask_type discriminator so we
        # validate only the matching subclass instead of trying every one.
        if v.get("ask_version") == "v2":
            c_class = _V2_RESPONSE_BY_ASK_TYPE.get(v.get("ask_type"))
            if c_class is not None:
                try:
                    return _parse_v2_response(c_class, v)
                except ValidationError as error:
                    _report_unparsed(c_class, error)
            # Fallback: unknown ask_type, try each subclass.
            for c_class in RESPONSE_SUBCLASSES:
                with suppress(ValidationError):
                    return _parse_v2_response(c_class, v)

        # Desirialize V1 responses
        try:
            return deserialize_ask_response(v, info)

        # Fallback to pure dictionary
        except ValidationError:
            return v


class TechreadWithCallbackPayload(BaseModel):
    """
    Payload sent to the API to trigger a drawing read process with a callback URL.

    This class encapsulates the details required for initiating a drawing read request
    and registering a callback URL to receive the results.

    Attributes:
    ----------
    - asks (List[W24AskUnion]): List of asks specifying the required information.
    - callback_url (HttpUrl): The URL to call once processing is completed.
      Must be an https:// URL on port 443 (or with no port). Plain http://
      URLs are refused, because results and callback headers would otherwise
      travel unencrypted.
    - callback_headers (Optional[Dict[str, str]]): Headers to include with the callback
      request.
    - max_pages (int): Maximum number of pages to process. Defaults to 5.
    - client_version (str): The version of the client making the request.
    - public_key (Optional[str]): Public key for encrypting the callback payload,
      if applicable.
    """

    asks: List[AskUnion] = Field(
        default_factory=list,
        description="List of asks specifying the desired information to extract from the drawing.",
    )

    callback_url: HttpUrl = Field(
        ...,
        description=(
            "The URL to which the API will send the callback request after processing is completed. "
            "Must be an https:// URL on port 443 (or with no port). Plain http:// URLs are refused, "
            "because results and callback headers would otherwise travel unencrypted."
        ),
    )

    callback_headers: Optional[Dict[str, str]] = Field(
        default=None,
        description="Optional headers to include in the callback request. Headers must start with 'X-' or be whitelisted.",
    )

    max_pages: int = Field(
        ...,
        ge=1,
        description="Maximum number of pages to process. Must be at least 1.",
    )

    client_version: str = Field(
        default=__version__, description="Version of the client making the request."
    )
    public_key: Optional[str] = Field(
        default=None,
        description="Optional public key for encrypting the callback payload. Feature availability depends on the service level.",
    )

    priority: Optional[str] = Field(
        default=None,
        description="Optional priority level for the request. Valid values are PRIO1 (Express), PRIO2 (Priority) and PRIO3 (Best-effort). If not specified, the account's default tier is used.",
    )

    @field_validator("callback_headers", mode="before")
    @classmethod
    def validate_callback_headers(
        cls,
        headers: Optional[Dict[str, str]],
        max_name_length: int = 128,
        max_value_length: int = 4096,
    ) -> Optional[Dict[str, str]]:
        """
        Validate the callback headers to ensure compliance with server-side constraints.

        Headers must:
        - Be either whitelisted (`authorization`) or prefixed with "X-".
        - Not exceed the maximum length for names and values.

        Args:
        ----
        - headers (Optional[Dict[str, str]]): The callback headers to validate.
        - max_name_length (int): Maximum allowed length for header names.
        - max_value_length (int): Maximum allowed length for header values.

        Returns:
        -------
        - Optional[Dict[str, str]]: The validated callback headers.

        Raises:
        ------
        - ValueError: If any header name or value violates the constraints.
        """
        ALLOWED_CALLBACK_HEADERS = {"authorization"}

        if headers is None:
            return None

        for name, value in headers.items():
            # Validate header name
            if (
                name.lower() not in ALLOWED_CALLBACK_HEADERS
                and not name.lower().startswith("x-")
            ):
                raise ValueError(
                    f'Invalid header "{name}": must start with "X-" or be one of {ALLOWED_CALLBACK_HEADERS}.'
                )

            if len(name) > max_name_length:
                raise ValueError(
                    f'Header name "{name}" exceeds maximum length of {max_name_length} characters.'
                )

            # Validate header value
            if len(value) > max_value_length:
                raise ValueError(
                    f'Header value for "{name}" exceeds maximum length of {max_value_length} characters.'
                )

        return headers


class TechreadCommand(BaseModel):
    """Command that is sent from the client to the Server"""

    action: TechreadAction
    message: Json
