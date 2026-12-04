class ServiceError(Exception):
    """An upstream API could not answer. The message is safe to show to the user."""
