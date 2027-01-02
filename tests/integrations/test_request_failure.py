from __future__ import annotations

import pytest
import requests

from integrations.request_failure import request_failure_reason


@pytest.mark.parametrize(
    "exc, expected",
    [
        (requests.exceptions.Timeout("timeout"), "timeout"),
        (requests.exceptions.ProxyError("proxy"), "proxy_error"),
        (requests.exceptions.SSLError("ssl"), "tls_error"),
        (requests.exceptions.ConnectionError("conn"), "connection_error"),
        (requests.exceptions.RequestException("other"), "request_error"),
    ],
)
def test_request_failure_reason_classifies_exceptions_in_subclass_order(exc: requests.RequestException, expected: str) -> None:
    assert request_failure_reason(exc) == expected
