"""
fintrack/models.py
==================
Core OOP models for the FinTrack system.

Classes
-------
Transaction  – Represents a single financial transaction.
Account      – Aggregates multiple Transaction objects (composition).
Report       – Wraps an Account to surface high-level metrics.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional


# ---------------------------------------------------------------------------
# Transaction
# ---------------------------------------------------------------------------

@dataclass
class Transaction:
    """
    Represents a single financial transaction.

    Attributes
    ----------
    date        : The date the transaction occurred.
    amount      : Monetary amount (positive = income, negative = expense).
    category    : Category label (e.g., 'Food', 'Rent', 'Salary').
    description : Human-readable description of the transaction.
    source      : Origin file or data source (e.g., 'transactions.csv').
    """

    date: date
    amount: float
    category: str
    description: str
    source: str = "unknown"

    def is_expense(self) -> bool:
        """Return True if this transaction is an expense (amount < 0)."""
        return self.amount < 0

    def is_income(self) -> bool:
        """Return True if this transaction is income (amount > 0)."""
        return self.amount > 0

    def abs_amount(self) -> float:
        """Return the absolute value of the transaction amount."""
        return abs(self.amount)

    def __repr__(self) -> str:
        direction = "EXP" if self.is_expense() else "INC"
        return (
            f"Transaction({direction} | {self.date} | "
            f"{self.category:15s} | ₹{self.abs_amount():>10.2f} | {self.description})"
        )


# ---------------------------------------------------------------------------
# Account
# ---------------------------------------------------------------------------

class Account:
    """
    Aggregates Transaction objects and provides aggregate financial metrics.

    Uses **composition** — an Account *has-a* list of Transactions.

    Attributes
    ----------
    name         : Display name for this account.
    _transactions: Internal list of Transaction objects.
    """

    def __init__(self, name: str = "Primary Account") -> None:
        """Initialise an empty Account."""
        self.name: str = name
        self._transactions: List[Transaction] = []

    # ------------------------------------------------------------------ #
    #  Mutation                                                            #
    # ------------------------------------------------------------------ #

    def add_transaction(self, txn: Transaction) -> None:
        """
        Append a single Transaction to this account.

        Parameters
        ----------
        txn : Transaction object to add.
        """
        self._transactions.append(txn)

    def bulk_add(self, transactions: List[Transaction]) -> None:
        """
        Add multiple Transaction objects at once.

        Parameters
        ----------
        transactions : List of Transaction objects.
        """
        self._transactions.extend(transactions)

    # ------------------------------------------------------------------ #
    #  Queries                                                             #
    # ------------------------------------------------------------------ #

    def get_transactions(self) -> List[Transaction]:
        """Return a copy of all stored transactions."""
        return list(self._transactions)

    def get_expenses(self) -> List[Transaction]:
        """Return only expense transactions (amount < 0)."""
        return list(filter(lambda t: t.is_expense(), self._transactions))

    def get_income(self) -> List[Transaction]:
        """Return only income transactions (amount > 0)."""
        return list(filter(lambda t: t.is_income(), self._transactions))

    # ------------------------------------------------------------------ #
    #  Aggregate properties                                                #
    # ------------------------------------------------------------------ #

    @property
    def total_expenses(self) -> float:
        """Total absolute value of all expense transactions."""
        return sum(map(lambda t: t.abs_amount(), self.get_expenses()))

    @property
    def total_income(self) -> float:
        """Total value of all income transactions."""
        return sum(map(lambda t: t.amount, self.get_income()))

    @property
    def net_balance(self) -> float:
        """Net balance = total income − total expenses."""
        return self.total_income - self.total_expenses

    @property
    def transaction_count(self) -> int:
        """Total number of transactions stored."""
        return len(self._transactions)

    def categories(self) -> List[str]:
        """Return a sorted, deduplicated list of all expense categories."""
        return sorted(set(t.category for t in self.get_expenses()))

    def __repr__(self) -> str:
        return (
            f"Account('{self.name}' | "
            f"{self.transaction_count} txns | "
            f"Balance: ₹{self.net_balance:,.2f})"
        )


# ---------------------------------------------------------------------------
# Report  (inherits nothing — uses composition with Account)
# ---------------------------------------------------------------------------

class Report:
    """
    Wraps an Account to surface summary metrics used by multiple subsystems.

    Uses **composition** — a Report *has-a* reference to an Account.

    Attributes
    ----------
    account : The Account whose data is being reported.
    """

    def __init__(self, account: Account) -> None:
        """
        Initialise Report with the given Account.

        Parameters
        ----------
        account : Fully populated Account object.
        """
        self.account: Account = account

    def summary(self) -> dict:
        """
        Return a high-level dictionary summary of the account.

        Returns
        -------
        dict with keys: total_income, total_expenses, net_balance,
                        transaction_count, categories.
        """
        return {
            "total_income": self.account.total_income,
            "total_expenses": self.account.total_expenses,
            "net_balance": self.account.net_balance,
            "transaction_count": self.account.transaction_count,
            "categories": self.account.categories(),
        }

    def expenses_by_category(self) -> dict[str, float]:
        """
        Compute total spending per category using functional programming.

        Returns
        -------
        dict mapping category name → total absolute expense amount.
        """
        result: dict[str, float] = {}
        for txn in self.account.get_expenses():
            result[txn.category] = result.get(txn.category, 0.0) + txn.abs_amount()
        return dict(sorted(result.items(), key=lambda kv: kv[1], reverse=True))

    def __repr__(self) -> str:
        s = self.summary()
        return (
            f"Report | Income: ₹{s['total_income']:,.2f} | "
            f"Expenses: ₹{s['total_expenses']:,.2f} | "
            f"Balance: ₹{s['net_balance']:,.2f}"
        )
