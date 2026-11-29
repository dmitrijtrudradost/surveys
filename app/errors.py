class RateLimited(Exception):
    def __init__(self, retry_after: int):
        self.retry_after = retry_after


class RateLimitUnavailable(Exception):
    pass


class ConflictError(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


class FormInvalid(Exception):
    def __init__(self, errors: list[str], values: dict):
        self.errors = errors
        self.values = values
        super().__init__("; ".join(errors))
