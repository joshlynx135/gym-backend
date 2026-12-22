class GymError(Exception):
    """Base class for all errors raised by the gym domain."""


class NotFoundError(GymError):
    """A member, class, trainer or user does not exist."""


class RuleViolationError(GymError):
    """The operation breaks a rule of the domain."""


class ValidationError(GymError):
    """The input is malformed or has the wrong type or shape."""


class AuthenticationError(GymError):
    """The caller could not be identified."""


class PermissionDeniedError(GymError):
    """The caller is not allowed to do this."""
