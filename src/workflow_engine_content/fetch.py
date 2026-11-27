"""Fetching a public page into a text artifact. See ADR 023 §3 and §4.

The body goes to an artifact and never to a parameter: ``state.params`` is written every turn and
carried by the journal and the report, and a page of hundreds of kilobytes has no place there. A
later node reads the text back with ``read_text_file`` on the artifact's path when it needs it on the
bus.

Redirects are followed here rather than by ``urllib``: its handler accepts a redirect to ``ftp:`` and
counts against its own fixed limits, while the bound and the refused scheme must be this function's
and must arrive as their own error codes.
"""

from __future__ import annotations

import http.client
from pathlib import Path
from typing import Annotated
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, OpenerDirector, Request, build_opener

from workflow_engine.exceptions import FunctionRuntimeError
from workflow_engine.models.state import StateReadOnlyView
from workflow_engine.output import ActionNodeOutput
from workflow_engine.registry.function_registry import register_function
from workflow_engine.validators.functions_validators import not_empty_str_arg_validator
from workflow_engine_content._artifact_write import write_text_artifact

FETCH_TIMEOUT = "fetch_timeout"
FETCH_CONNECTION_ERROR = "fetch_connection_error"
FETCH_HTTP_STATUS = "fetch_http_status"
FETCH_BODY_TOO_LARGE = "fetch_body_too_large"
FETCH_BODY_NOT_TEXT = "fetch_body_not_text"
FETCH_SCHEME_REFUSED = "fetch_scheme_refused"
FETCH_TOO_MANY_REDIRECTS = "fetch_too_many_redirects"
FETCH_WRITE_ERROR = "fetch_write_error"

SUPPORTED_SCHEMES = ("http", "https")
REDIRECT_STATUSES = (301, 302, 303, 307, 308)

DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_BYTES = 5 * 1024 * 1024
DEFAULT_MAX_REDIRECTS = 5

USER_AGENT = "workflow-engine"


class _FetchFailure(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _NoRedirect(HTTPRedirectHandler):
    """Hand every redirect back to the caller as the ``HTTPError`` it arrived as."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _check_scheme(url: str) -> None:
    scheme = urlsplit(url).scheme.lower()
    if scheme not in SUPPORTED_SCHEMES:
        raise _FetchFailure(
            FETCH_SCHEME_REFUSED,
            f"Scheme '{scheme}' of '{url}' is refused; only {', '.join(SUPPORTED_SCHEMES)} are fetched.",
        )


def _read_bounded(response: http.client.HTTPResponse, url: str, max_bytes: int) -> str:
    declared = response.headers.get("Content-Length")
    if declared is not None and declared.isdigit() and int(declared) > max_bytes:
        raise _FetchFailure(
            FETCH_BODY_TOO_LARGE, f"'{url}' declares a body of {declared} bytes, over the bound of {max_bytes}."
        )
    body = response.read(max_bytes + 1)
    if len(body) > max_bytes:
        raise _FetchFailure(FETCH_BODY_TOO_LARGE, f"The body of '{url}' is over the bound of {max_bytes} bytes.")
    charset = response.headers.get_content_charset() or "utf-8"
    try:
        text = body.decode(charset)
    except (UnicodeDecodeError, LookupError) as e:
        raise _FetchFailure(FETCH_BODY_NOT_TEXT, f"The body of '{url}' does not decode as '{charset}': {e}") from e
    return text.removeprefix("\ufeff")


def _open_once(opener: OpenerDirector, url: str, timeout_seconds: float, max_bytes: int) -> str:
    """Request one address and return its body as text; a redirect leaves as the ``HTTPError``."""
    request = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(request, timeout=timeout_seconds) as response:
            return _read_bounded(response, url, max_bytes)
    except HTTPError:
        # HTTPError is a URLError: without this clause a redirect would become a connection error.
        raise
    except TimeoutError as e:
        raise _FetchFailure(FETCH_TIMEOUT, f"'{url}' did not answer within {timeout_seconds} seconds.") from e
    except URLError as e:
        if isinstance(e.reason, TimeoutError):
            raise _FetchFailure(FETCH_TIMEOUT, f"'{url}' did not answer within {timeout_seconds} seconds.") from e
        raise _FetchFailure(FETCH_CONNECTION_ERROR, f"'{url}' could not be reached: {e.reason}") from e
    except (http.client.HTTPException, OSError, ValueError) as e:
        raise _FetchFailure(FETCH_CONNECTION_ERROR, f"'{url}' could not be read: {e}") from e


def _fetch(url: str, timeout_seconds: float, max_bytes: int, max_redirects: int) -> tuple[str, str]:
    """Follow redirects within the bound and return the body as text with the address it came from."""
    opener = build_opener(_NoRedirect)
    current = url
    for _ in range(max_redirects + 1):
        _check_scheme(current)
        try:
            return _open_once(opener, current, timeout_seconds, max_bytes), current
        except HTTPError as e:
            location = e.headers.get("Location") if e.headers is not None else None
            e.close()
            if e.code not in REDIRECT_STATUSES or not location:
                raise _FetchFailure(FETCH_HTTP_STATUS, f"'{current}' answered HTTP {e.code} {e.reason}.") from e
            current = urljoin(current, location)
    raise _FetchFailure(FETCH_TOO_MANY_REDIRECTS, f"'{url}' redirected more than {max_redirects} times.")


def _check_bounds(timeout_seconds: float, max_bytes: int, max_redirects: int) -> None:
    problems = []
    if not timeout_seconds > 0:
        problems.append(f"timeout_seconds must be above 0, got {timeout_seconds}")
    if max_bytes < 1:
        problems.append(f"max_bytes must be at least 1, got {max_bytes}")
    if max_redirects < 0:
        problems.append(f"max_redirects must be at least 0, got {max_redirects}")
    if problems:
        raise FunctionRuntimeError(function_name="fetch_url_to_artifact", message="; ".join(problems))


@register_function(
    decorators=[not_empty_str_arg_validator({"url": 0, "artifact_name": 1})],
    summary="Fetch a page over http or https into a text artifact",
)
def fetch_url_to_artifact(
    url: Annotated[str, "Address of the page; only http and https are fetched"],
    artifact_name: Annotated[str, "Name of the artifact the body is written to"],
    state: Annotated[StateReadOnlyView, "Read-only state view used to access parameters and artifacts"],
    artifact_path: Annotated[str | Path | None, "Path to the artifact"] = None,
    artifact_description: Annotated[str | None, "Description of the artifact"] = None,
    timeout_seconds: Annotated[float, "Seconds one request may take to connect or to deliver data"] = (
        DEFAULT_TIMEOUT_SECONDS
    ),
    max_bytes: Annotated[int, "Largest body accepted, in bytes; a larger body fails and is never cut"] = (
        DEFAULT_MAX_BYTES
    ),
    max_redirects: Annotated[int, "Largest number of redirects followed"] = DEFAULT_MAX_REDIRECTS,
    allow_overwrite: Annotated[bool, "Rewrite the artifact this name already registers at the same path"] = False,
) -> ActionNodeOutput:
    """Fetch a page with a GET request and write its body, decoded as text, to an artifact.

    The body is decoded with the charset the response declares, UTF-8 when it declares none, and
    written as UTF-8. It goes to the artifact only; a 'param.' holds nothing of it, and the
    artifact's path reaches a later node as 'artifact.<name>'. The output text is the address the
    body finally came from, after any redirect.

    What may be fetched and published is the operator's responsibility: this function does not read
    'robots.txt', knows nothing of a site's terms and refuses no address beyond its scheme.

    Every failure is an error value under its own code, so the guards of the node route each apart:
    'fetch_timeout' when a request does not answer in time, 'fetch_connection_error' when the host
    cannot be reached or the exchange breaks, 'fetch_http_status' for a status outside success that
    is not a redirect, 'fetch_body_too_large' for a body over 'max_bytes' - never truncated,
    'fetch_body_not_text' for a body that does not decode, 'fetch_scheme_refused' for a scheme other
    than http or https, the original address's or a redirect's, and 'fetch_too_many_redirects' past
    'max_redirects'. An existing artifact name returns 'artifact_overwritten', a path already backing
    another artifact 'artifact_path_conflict', and an OS error while writing 'fetch_write_error'.
    With 'allow_overwrite' a node inside a loop rewrites the artifact its name already registers at
    the same path, one working artifact for every page; an existing name at another path is still
    refused.
    A bound that is not positive is a configuration fault and fails the run.
    """
    _check_bounds(timeout_seconds, max_bytes, max_redirects)
    try:
        text, final_url = _fetch(url, timeout_seconds, max_bytes, max_redirects)
    except _FetchFailure as failure:
        return ActionNodeOutput(output_text="", error_code=failure.code, error_msg=failure.message)

    return write_text_artifact(
        artifact_name=artifact_name,
        artifact_path=artifact_path,
        artifact_description=artifact_description if artifact_description else f"Body of '{url}'",
        default_name=artifact_name + ".html",
        content=text,
        state=state,
        write_error_code=FETCH_WRITE_ERROR,
        output_text=final_url,
        allow_overwrite=allow_overwrite,
    )
