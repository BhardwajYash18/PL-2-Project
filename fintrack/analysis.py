"""
fintrack/analysis.py
====================
NumPy-powered statistical analysis engine for FinTrack.

Features
--------
- Total and per-category spend using NumPy aggregation
- Mean and standard deviation of expense amounts
- Z-score outlier detection (|z| > Z_THRESHOLD flags anomalous transactions)
- Tabular console output via ``tabulate``

Raises
------
InsufficientDataError
    When fewer than 2 expense records are available.
"""

from __future__ import annotations

from typing import List, Tuple, Optional

import numpy as np

try:
    from tabulate import tabulate as _tabulate
    _TABULATE_AVAILABLE = True
except ImportError:
    _TABULATE_AVAILABLE = False

from fintrack.exceptions import InsufficientDataError
from fintrack.models import Account, Transaction

# Transactions with |z-score| above this value are flagged as anomalies
Z_THRESHOLD: float = 2.0


# ---------------------------------------------------------------------------
# Pure-Python table formatter (fallback when tabulate is not installed)
# ---------------------------------------------------------------------------

def _fmt_table(rows: List[List[str]], headers: Optional[List[str]] = None) -> str:
    """
    Render a list of rows as a plain-text table.

    Parameters
    ----------
    rows    : 2-D list of strings.
    headers : Optional column headers.

    Returns
    -------
    Formatted string.
    """
    all_rows = ([headers] + rows) if headers else rows
    if not all_rows:
        return ""
    col_widths = [
        max(len(str(cell)) for cell in col)
        for col in zip(*all_rows)
    ]
    sep = "+-" + "-+-".join("-" * w for w in col_widths) + "-+"
    lines = [sep]
    for i, row in enumerate(all_rows):
        line = "| " + " | ".join(str(c).ljust(w) for c, w in zip(row, col_widths)) + " |"
        lines.append(line)
        if i == 0 and headers:
            lines.append(sep)
    lines.append(sep)
    return "\n".join(lines)


def _table(rows: List[List[str]], headers: Optional[List[str]] = None) -> str:
    """Use tabulate if available, otherwise fall back to _fmt_table."""
    if _TABULATE_AVAILABLE:
        fmt = "rounded_outline" if headers else "simple"
        kwargs = {"tablefmt": fmt}
        if headers:
            kwargs["headers"] = headers
        return _tabulate(rows, **kwargs)
    return _fmt_table(rows, headers)


class FinancialAnalyzer:
    """
    Performs NumPy-based statistical analysis on an Account's transactions.

    Attributes
    ----------
    account : The Account to analyse.
    """

    def __init__(self, account: Account) -> None:
        """
        Initialise the analyser with the given Account.

        Parameters
        ----------
        account : Fully populated Account object.

        Raises
        ------
        InsufficientDataError
            If the account has fewer than 2 expense transactions.
        """
        self.account: Account = account
        self._expenses: List[Transaction] = account.get_expenses()

        if len(self._expenses) < 2:
            raise InsufficientDataError(required=2, found=len(self._expenses))

        # Build NumPy array of absolute expense amounts
        self._amounts: np.ndarray = np.array(
            [t.abs_amount() for t in self._expenses], dtype=np.float64
        )

    # ------------------------------------------------------------------ #
    #  Core statistics                                                     #
    # ------------------------------------------------------------------ #

    def mean_expense(self) -> float:
        """
        Return the mean of all expense amounts.

        Returns
        -------
        float
        """
        return float(np.mean(self._amounts))

    def std_expense(self) -> float:
        """
        Return the population standard deviation of expense amounts.

        Returns
        -------
        float
        """
        return float(np.std(self._amounts))

    def total_expense(self) -> float:
        """
        Return the total sum of all expense amounts.

        Returns
        -------
        float
        """
        return float(np.sum(self._amounts))

    # ------------------------------------------------------------------ #
    #  Per-category statistics                                             #
    # ------------------------------------------------------------------ #

    def avg_per_category(self) -> dict[str, float]:
        """
        Compute the average expense amount per category using NumPy.

        Returns
        -------
        dict mapping category → mean expense amount.
        """
        categories = list(set(t.category for t in self._expenses))
        result: dict[str, float] = {}
        for cat in sorted(categories):
            cat_amounts = np.array(
                [t.abs_amount() for t in self._expenses if t.category == cat],
                dtype=np.float64,
            )
            result[cat] = float(np.mean(cat_amounts))
        return result

    def total_per_category(self) -> dict[str, float]:
        """
        Compute the total expense amount per category using NumPy.

        Returns
        -------
        dict mapping category → total expense amount.
        """
        categories = list(set(t.category for t in self._expenses))
        result: dict[str, float] = {}
        for cat in sorted(categories):
            cat_amounts = np.array(
                [t.abs_amount() for t in self._expenses if t.category == cat],
                dtype=np.float64,
            )
            result[cat] = float(np.sum(cat_amounts))
        return result

    # ------------------------------------------------------------------ #
    #  Z-Score Outlier Detection                                           #
    # ------------------------------------------------------------------ #

    def z_scores(self) -> np.ndarray:
        """
        Compute the Z-score for each expense transaction.

        Z = (x − μ) / σ

        Returns
        -------
        NumPy array of Z-scores aligned with ``self._expenses``.
        """
        mean = np.mean(self._amounts)
        std = np.std(self._amounts)
        if std == 0:
            return np.zeros_like(self._amounts)
        return (self._amounts - mean) / std

    def detect_outliers(self) -> List[Tuple[Transaction, float]]:
        """
        Return a list of (Transaction, z_score) pairs where |z| > Z_THRESHOLD.

        These represent statistically anomalous (unusually high or low) expenses.

        Returns
        -------
        List of (Transaction, z_score) tuples, sorted by |z| descending.
        """
        zs = self.z_scores()
        outliers = [
            (txn, float(z))
            for txn, z in zip(self._expenses, zs)
            if abs(z) > Z_THRESHOLD
        ]
        return sorted(outliers, key=lambda pair: abs(pair[1]), reverse=True)

    # ------------------------------------------------------------------ #
    #  Console Report                                                      #
    # ------------------------------------------------------------------ #

    def print_audit(self) -> None:
        """
        Print a formatted audit to the console including:
        - Overall statistics
        - Per-category average spend
        - Anomalous transactions detected by Z-score
        """
        divider = "-" * 62

        print(f"\n{'=' * 62}")
        print(f"  [AUDIT REPORT] {self.account.name}")
        print(f"{'=' * 62}")

        # --- Overall stats ---
        print(f"\n  Overall Statistics")
        print(f"  {divider}")
        overview = [
            ["Total Income",    f"Rs.{self.account.total_income:>12,.2f}"],
            ["Total Expenses",  f"Rs.{self.account.total_expenses:>12,.2f}"],
            ["Net Balance",     f"Rs.{self.account.net_balance:>12,.2f}"],
            ["Mean Expense",    f"Rs.{self.mean_expense():>12,.2f}"],
            ["Std Deviation",   f"Rs.{self.std_expense():>12,.2f}"],
            ["Expense Records", f"{len(self._expenses):>13}"],
        ]
        print(_table(overview))

        # --- Per-category averages ---
        print(f"\n  Average Spend per Category")
        print(f"  {divider}")
        cat_avg = self.avg_per_category()
        cat_total = self.total_per_category()
        cat_rows = [
            [cat, f"Rs.{cat_avg[cat]:>10,.2f}", f"Rs.{cat_total[cat]:>12,.2f}"]
            for cat in cat_avg
        ]
        print(_table(cat_rows, headers=["Category", "Avg Spend", "Total Spend"]))

        # --- Outliers ---
        outliers = self.detect_outliers()
        print(f"\n  [!] Anomalous Transactions (|z| > {Z_THRESHOLD:.1f})")
        print(f"  {divider}")
        if not outliers:
            print("  [OK] No anomalies detected.")
        else:
            rows = [
                [
                    str(txn.date),
                    txn.category,
                    txn.description[:35],
                    f"Rs.{txn.abs_amount():>10,.2f}",
                    f"{z:>+.2f}",
                ]
                for txn, z in outliers
            ]
            print(_table(rows, headers=["Date", "Category", "Description", "Amount", "Z-Score"]))

        print(f"\n{'=' * 62}\n")
