class DomainError(Exception):
    """Base exception for domain errors."""
    pass


class NotFoundError(DomainError):
    """Resource not found."""
    def __init__(self, resource: str, identifier: str | int):
        self.resource = resource
        self.identifier = identifier
        super().__init__(f"{resource} with id {identifier} not found")


class ConflictError(DomainError):
    """Resource conflict (duplicate, constraint violation)."""
    def __init__(self, message: str):
        super().__init__(message)


class ExternalAPIError(DomainError):
    """Error calling external API (ESPN, etc.)."""
    def __init__(self, service: str, message: str, status_code: int | None = None):
        self.service = service
        self.status_code = status_code
        super().__init__(f"{service} error: {message}")


class ValidationError(DomainError):
    """Data validation error."""
    pass


class EnrichmentError(DomainError):
    """Error during match enrichment."""
    pass
