"""Public exception types for the A/B testing framework."""


class ExperimentError(Exception):
    """Base exception for experiment-related failures."""


class ExperimentNotFoundError(ExperimentError):
    """Raised when an experiment ID does not exist."""


class ExperimentNotRunningError(ExperimentError):
    """Raised when assignment is requested for a non-running experiment."""


class InvalidConfigurationError(ExperimentError):
    """Raised when experiment configuration fails validation."""


class StorageError(ExperimentError):
    """Raised when a storage backend operation fails."""
