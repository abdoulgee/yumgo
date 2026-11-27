"""Domain errors, translated to HTTP responses by the routers."""


class EscrowError(Exception):
    """Base class. `status_code` is what the API should return."""

    status_code = 400

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFound(EscrowError):
    status_code = 404


class Unauthorized(EscrowError):
    status_code = 401


class Forbidden(EscrowError):
    status_code = 403


class Conflict(EscrowError):
    status_code = 409


class InvalidTransition(EscrowError):
    status_code = 409
