"""Error types and machine-readable error codes shared by hub_embed."""

SSO_REQUIRED = "sso_required"
SSO_TOKEN_INVALID = "sso_token_invalid"
SSO_TOKEN_DENIED = "sso_token_denied"
SSO_UNAVAILABLE = "sso_unavailable"
SSO_IDP_UNAVAILABLE = "sso_idp_unavailable"
TOKEN_IN_QUERY = "sso_token_in_query"
# Caller-bound verification (``verify_caller_token``):
SSO_WRONG_CLIENT = "sso_wrong_client"  # 403: token was not issued to the caller's client
SSO_CALLER_UNKNOWN = "sso_caller_unknown"  # 403: no caller client code given, or not configured


class EmbedLaunchError(Exception):
    """Launch could not be prepared; carries the HTTP status and a machine-readable code."""

    def __init__(self, message, status_code=400, error_code=""):
        """Create the error.

        :param message: human-readable message.
        :param status_code: HTTP status for the API response (400/401/403/503).
        :param error_code: machine-readable code, e.g. ``sso_token_invalid`` (refresh the token and retry).
        """
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code

    def as_response_data(self) -> dict:
        """Build the JSON body for the client.

        :return: dict with ``error`` and, when set, ``error_code``.
        """
        data = {"error": str(self)}
        if self.error_code:
            data["error_code"] = self.error_code
        return data


class SsoIdentityError(Exception):
    """An SSO verifier rejected the access token (raised by verifier callables)."""

    def __init__(self, message, status_code=401, error_code=SSO_TOKEN_INVALID):
        """Create the error.

        :param message: human-readable message.
        :param status_code: HTTP status the launch API should answer with.
        :param error_code: one of the ``SSO_*`` codes.
        """
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
