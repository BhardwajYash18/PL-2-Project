"""
fintrack/ingestion.py
=====================
Multi-format file ingestion with memory-efficient generators.

Supported formats
-----------------
- CSV  (.csv)
- JSON (.json)
- PDF  (.pdf)  — reads tabular data via pdfplumber

Design
------
Each ingester is a class with a ``stream()`` generator method that
**yields** one ``Transaction`` at a time — never loading the entire
file into memory.

``FileScanner`` discovers files in a directory and dispatches them to
the correct ingester, raising ``InvalidFileFormatError`` for unsupported
extensions.

Functional programming with ``map``, ``filter``, and ``lambda`` is used
throughout the data-cleaning pipeline.
"""

from __future__ import annotations

import csv
import json
import os
from datetime import date, datetime
from typing import Generator, List

try:
    import pdfplumber
    _PDFPLUMBER_AVAILABLE = True
except ImportError:
    _PDFPLUMBER_AVAILABLE = False

from fintrack.exceptions import InvalidFileFormatError
from fintrack.models import Transaction

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SUPPORTED_EXTENSIONS: set[str] = {".csv", ".json", ".pdf"}


def _parse_date(raw: str) -> date:
    """
    Parse a date string into a ``datetime.date`` object.

    Tries multiple common formats before raising ValueError.

    Parameters
    ----------
    raw : Raw date string from the source file.

    Returns
    -------
    datetime.date object.
    """
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(raw.strip(), fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognised date format: '{raw}'")


def _clean_amount(raw: str) -> float:
    """
    Strip currency symbols and commas; convert to float.

    Negative amounts denote expenses; positive amounts denote income.

    Parameters
    ----------
    raw : Raw amount string (e.g. '₹1,200.50', '-800', '3000.00').

    Returns
    -------
    float
    """
    cleaned = raw.strip().replace(",", "").replace("₹", "").replace("$", "").replace(" ", "")
    return float(cleaned)


def _clean_string(raw: str) -> str:
    """Strip and title-case a raw string field."""
    return raw.strip().title()


# ---------------------------------------------------------------------------
# CSV Ingester
# ---------------------------------------------------------------------------

class CsvIngester:
    """
    Generator-based ingester for CSV transaction files.

    Expected columns (case-insensitive):
        date, amount, category, description

    Attributes
    ----------
    filepath : Absolute path to the CSV file.
    """

    def __init__(self, filepath: str) -> None:
        self.filepath: str = filepath
        self._source: str = os.path.basename(filepath)

    def stream(self) -> Generator[Transaction, None, None]:
        """
        Yield one Transaction per CSV row.

        Uses ``filter`` to skip rows with a zero or missing amount,
        and ``map`` to clean string fields.

        Yields
        ------
        Transaction objects.

        Raises
        ------
        InvalidFileFormatError
            If required columns are missing.
        """
        try:
            with open(self.filepath, newline="", encoding="utf-8") as fh:
                reader = csv.DictReader(fh)

                # Normalise headers to lowercase
                if reader.fieldnames is None:
                    raise InvalidFileFormatError(self._source, "CSV file has no headers.")

                headers = list(map(lambda h: h.strip().lower(), reader.fieldnames))
                required = {"date", "amount", "category", "description"}
                missing = required - set(headers)
                if missing:
                    raise InvalidFileFormatError(
                        self._source,
                        f"Missing required columns: {missing}"
                    )

                for row in reader:
                    # Normalise keys
                    norm: dict[str, str] = {k.strip().lower(): v for k, v in row.items()}

                    # Skip rows with blank or zero amounts (functional filter via continue)
                    raw_amount = norm.get("amount", "").strip()
                    if not raw_amount:
                        continue

                    try:
                        amount = _clean_amount(raw_amount)
                    except ValueError:
                        continue

                    if amount == 0.0:
                        continue

                    yield Transaction(
                        date=_parse_date(norm["date"]),
                        amount=amount,
                        category=_clean_string(norm["category"]),
                        description=_clean_string(norm["description"]),
                        source=self._source,
                    )

        except FileNotFoundError:
            raise InvalidFileFormatError(self._source, "File not found.")
        except UnicodeDecodeError:
            raise InvalidFileFormatError(self._source, "File encoding is not UTF-8.")


# ---------------------------------------------------------------------------
# JSON Ingester
# ---------------------------------------------------------------------------

class JsonIngester:
    """
    Generator-based ingester for JSON transaction files.

    Expected schema: a top-level list (or dict with a 'transactions' key)
    of objects, each with keys: date, amount, category, description.

    Attributes
    ----------
    filepath : Absolute path to the JSON file.
    """

    def __init__(self, filepath: str) -> None:
        self.filepath: str = filepath
        self._source: str = os.path.basename(filepath)

    def stream(self) -> Generator[Transaction, None, None]:
        """
        Yield one Transaction per JSON object.

        Applies ``map`` to normalise keys to lowercase.

        Yields
        ------
        Transaction objects.

        Raises
        ------
        InvalidFileFormatError
            If the JSON schema is unexpected.
        """
        try:
            with open(self.filepath, encoding="utf-8") as fh:
                raw_data = json.load(fh)

            # Accept both list root and {"transactions": [...]} envelope
            if isinstance(raw_data, dict):
                records = raw_data.get("transactions", [])
            elif isinstance(raw_data, list):
                records = raw_data
            else:
                raise InvalidFileFormatError(
                    self._source, "JSON root must be a list or an object with 'transactions'."
                )

            for record in records:
                # Normalise keys using map + lambda
                norm: dict[str, str] = dict(
                    map(lambda kv: (kv[0].strip().lower(), str(kv[1])), record.items())
                )

                raw_amount = norm.get("amount", "").strip()
                if not raw_amount:
                    continue
                try:
                    amount = _clean_amount(raw_amount)
                except ValueError:
                    continue

                if amount == 0.0:
                    continue

                yield Transaction(
                    date=_parse_date(norm.get("date", "")),
                    amount=amount,
                    category=_clean_string(norm.get("category", "Uncategorised")),
                    description=_clean_string(norm.get("description", "")),
                    source=self._source,
                )

        except FileNotFoundError:
            raise InvalidFileFormatError(self._source, "File not found.")
        except json.JSONDecodeError as exc:
            raise InvalidFileFormatError(self._source, f"JSON parse error: {exc}")


# ---------------------------------------------------------------------------
# PDF Ingester
# ---------------------------------------------------------------------------

class PdfIngester:
    """
    Generator-based ingester for PDF bank statements.

    Uses ``pdfplumber`` to extract tabular data from each page.
    Expects tables with columns: date, amount, category, description.

    Attributes
    ----------
    filepath : Absolute path to the PDF file.
    """

    def __init__(self, filepath: str) -> None:
        self.filepath: str = filepath
        self._source: str = os.path.basename(filepath)

    def stream(self) -> Generator[Transaction, None, None]:
        """
        Yield one Transaction per PDF table row.

        Iterates pages lazily — only one page is in memory at a time.

        Yields
        ------
        Transaction objects.

        Raises
        ------
        InvalidFileFormatError
            If the PDF cannot be opened or contains no tables.
        """
        if not _PDFPLUMBER_AVAILABLE:
            raise InvalidFileFormatError(
                self._source,
                "pdfplumber is not installed. Run: pip install pdfplumber"
            )
        try:
            with pdfplumber.open(self.filepath) as pdf:
                for page in pdf.pages:
                    tables = page.extract_tables()
                    for table in tables:
                        if not table:
                            continue

                        # First row is treated as the header
                        header_row = list(map(lambda h: (h or "").strip().lower(), table[0]))

                        # Map header names to column indices
                        col_map: dict[str, int] = {
                            name: idx for idx, name in enumerate(header_row)
                        }

                        required = {"date", "amount", "category", "description"}
                        if not required.issubset(col_map.keys()):
                            continue  # Skip tables that don't match the schema

                        for row in table[1:]:
                            if not row or all(cell is None or cell.strip() == "" for cell in row):
                                continue

                            try:
                                raw_date = (row[col_map["date"]] or "").strip()
                                raw_amount = (row[col_map["amount"]] or "").strip()
                                raw_cat = (row[col_map["category"]] or "").strip()
                                raw_desc = (row[col_map["description"]] or "").strip()

                                amount = _clean_amount(raw_amount)
                                if amount == 0.0:
                                    continue

                                yield Transaction(
                                    date=_parse_date(raw_date),
                                    amount=amount,
                                    category=_clean_string(raw_cat),
                                    description=_clean_string(raw_desc),
                                    source=self._source,
                                )
                            except (ValueError, IndexError):
                                continue

        except FileNotFoundError:
            raise InvalidFileFormatError(self._source, "File not found.")
        except Exception as exc:
            raise InvalidFileFormatError(self._source, f"PDF parsing failed: {exc}")


# ---------------------------------------------------------------------------
# File Scanner
# ---------------------------------------------------------------------------

class FileScanner:
    """
    Scans a directory for supported financial data files and dispatches
    them to the correct ingester.

    Attributes
    ----------
    directory : Path to the folder containing transaction files.
    """

    def __init__(self, directory: str) -> None:
        self.directory: str = directory

    def discover(self) -> List[str]:
        """
        Return a sorted list of file paths for all supported files found.

        Returns
        -------
        List of absolute file paths.

        Raises
        ------
        FileNotFoundError
            If ``self.directory`` does not exist.
        """
        if not os.path.isdir(self.directory):
            raise FileNotFoundError(f"Data directory not found: '{self.directory}'")

        paths = []
        for fname in sorted(os.listdir(self.directory)):
            ext = os.path.splitext(fname)[1].lower()
            if ext in SUPPORTED_EXTENSIONS:
                paths.append(os.path.join(self.directory, fname))
        return paths

    def stream_all(self) -> Generator[Transaction, None, None]:
        """
        Yield all transactions from all discovered files.

        Lazily streams transactions file-by-file, one record at a time.
        Unknown file extensions raise ``InvalidFileFormatError``.

        Yields
        ------
        Transaction objects.
        """
        files = self.discover()
        for filepath in files:
            ext = os.path.splitext(filepath)[1].lower()
            if ext == ".csv":
                ingester = CsvIngester(filepath)
            elif ext == ".json":
                ingester = JsonIngester(filepath)
            elif ext == ".pdf":
                ingester = PdfIngester(filepath)
            else:
                raise InvalidFileFormatError(
                    os.path.basename(filepath),
                    f"Extension '{ext}' is not supported."
                )
            yield from ingester.stream()
