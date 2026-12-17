class GymError(Exception):
    """Base class for all Gym-related errors."""
    pass
class NotFoundError(GymError):
    """Raised when a  we cant find a member or class."""
    pass
class RuleViolationError(GymError):
    """Raised when a rule violation occurs."""
    pass
class ValidationError(GymError):
    """Raised when input is malformed or has the wrong type/shape."""
    pass
class AuthenticationError(GymError):
    """Raised when the caller could not be identified."""


class PermissionDeniedError(GymError):
    """Raised when the caller is not allowed to do this."""