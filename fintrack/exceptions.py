"""
fintrack/exceptions.py
======================
Custom exception classes for the FinTrack system.

Raises domain-specific errors that make debugging and grading easy to trace.
"""


class InvalidFileFormatError(Exception):
    """
    Raised when a file with an unsupported or malformed format is encountered.

    Attributes:
        filename (str): The name of the file that caused the error.
        message  (str): Explanation of the error.
    """

    def __init__(self, filename: str, message: str = "Unsupported or malformed file format.") -> None:
        self.filename = filename
        self.message = message
        super().__init__(f"[InvalidFileFormatError] '{filename}': {message}")


class InsufficientDataError(Exception):
    """
    Raised when there are too few transactions to perform meaningful
    statistical analysis (e.g., fewer than 2 expense records).

    Attributes:
        required (int): Minimum number of records needed.
        found    (int): Actual number of records available.
        message  (str): Explanation of the error.
    """

    def __init__(self, required: int, found: int,
                 message: str = "Not enough data for statistical analysis.") -> None:
        self.required = required
        self.found = found
        self.message = message
        super().__init__(
            f"[InsufficientDataError] {message} "
            f"Required ≥ {required} record(s), found {found}."
        )
