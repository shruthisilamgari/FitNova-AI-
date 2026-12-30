class ApiError(Exception):
    """Raised anywhere in the app; main.py turns it into {"error": {"code", "message"}}."""

    def __init__(self, status: int, code: str, message: str, **extra):
        if params := extra.get("params"):  # the app translates the template and fills in the same values
            extra["template"], message = message, message.format(**params)
        super().__init__(message)
        self.status, self.code, self.message, self.extra = status, code, message, extra


def not_found(what: str = "That item") -> ApiError:
    return ApiError(404, "not_found", f"{what} could not be found.")


class AlreadyApplied(Exception):
    """A queued change was replayed after it had already been saved."""
