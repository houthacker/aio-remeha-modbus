"""Module to contain shared error types."""

from enum import Enum

type Placeholders = dict[str, str | int | bool | Enum | Placeholders]
"""Type declaration for placeholders in a translateable error."""


class RemehaApiError(Exception):
    """Base class for Remeha Modbus API exceptions."""

    translation_key: str
    """The key used to look up translations of this error."""

    translation_placeholders: Placeholders
    """Placeholders for values within the error message."""

    def __init__(
        self,
        translation_key: str,
        translation_placeholders: Placeholders = {},
    ) -> None:
        """Create a new RemehaApiError."""
        super().__init__()

        self.translation_key = translation_key
        self.translation_placeholders = translation_placeholders
