"""
fintrack/report.py
==================
Financial health report generator for FinTrack.

Computes
--------
- Financial Health Score  (0–100, based on savings-to-expense ratio)
- Burn Rate               (average daily spend + months until savings deplete)

Exports a structured .txt report to the ``reports/`` directory.
"""

from __future__ import annotations

import os
from datetime import datetime, date
from typing import List

from fintrack.exceptions import InsufficientDataError
from fintrack.models import Account


class HealthReporter:
    """
    Generates a Financial Health Report for an Account.

    Attributes
    ----------
    account      : Source Account object.
    output_dir   : Directory where the .txt report is saved.
    """

    def __init__(self, account: Account, output_dir: str = "reports") -> None:
        """
        Initialise the reporter.

        Parameters
        ----------
        account    : Fully populated Account object.
        output_dir : Directory to write the report file into.
        """
        self.account: Account = account
        self.output_dir: str = output_dir
        os.makedirs(output_dir, exist_ok=True)

    # ------------------------------------------------------------------ #
    #  Metrics                                                             #
    # ------------------------------------------------------------------ #

    def financial_health_score(self) -> float:
        """
        Compute a Financial Health Score between 0 and 100.

        Formula:
            score = min(100, (net_balance / total_income) * 100)

        A score of 100 means all income is saved; 0 or below means
        expenses exceed income.

        Returns
        -------
        float in [0.0, 100.0]

        Raises
        ------
        InsufficientDataError
            If total income is zero (cannot compute ratio).
        """
        income = self.account.total_income
        if income == 0:
            raise InsufficientDataError(
                required=1,
                found=0,
                message="Cannot compute Health Score: no income records found.",
            )
        balance = self.account.net_balance
        raw_score = (balance / income) * 100.0
        return round(max(0.0, min(100.0, raw_score)), 2)

    def burn_rate(self) -> dict:
        """
        Compute the average daily burn rate and project months until
        savings are depleted.

        Uses the date range of transactions to determine the observation window.

        Returns
        -------
        dict with keys:
            daily_burn    (float) — average spending per day
            monthly_burn  (float) — projected monthly spend
            savings       (float) — current net balance
            months_left   (float or str) — months until savings = 0
        """
        expenses = self.account.get_expenses()
        if not expenses:
            return {
                "daily_burn": 0.0,
                "monthly_burn": 0.0,
                "savings": self.account.net_balance,
                "months_left": "N/A",
            }

        all_txns = self.account.get_transactions()
        dates: List[date] = [t.date for t in all_txns]
        span_days = max((max(dates) - min(dates)).days, 1)

        total_exp = self.account.total_expenses
        daily_burn = total_exp / span_days
        monthly_burn = daily_burn * 30.44  # average days per month
        savings = self.account.net_balance

        if daily_burn > 0 and savings > 0:
            months_left: float | str = round(savings / monthly_burn, 1)
        elif savings <= 0:
            months_left = "Already depleted"
        else:
            months_left = "∞"

        return {
            "daily_burn": round(daily_burn, 2),
            "monthly_burn": round(monthly_burn, 2),
            "savings": round(savings, 2),
            "months_left": months_left,
        }

    # ------------------------------------------------------------------ #
    #  Score Label                                                         #
    # ------------------------------------------------------------------ #

    @staticmethod
    def score_label(score: float) -> str:
        """
        Return a human-readable label for a given health score.

        Parameters
        ----------
        score : float in [0, 100].

        Returns
        -------
        str label.
        """
        if score >= 75:
            return "[Excellent]"
        elif score >= 50:
            return "[Good]"
        elif score >= 25:
            return "[Fair]"
        else:
            return "[Poor]"

    # ------------------------------------------------------------------ #
    #  Export                                                              #
    # ------------------------------------------------------------------ #

    def export_report(self) -> str:
        """
        Write the Financial Health Report to a timestamped .txt file.

        Returns
        -------
        str : Absolute path of the written report file.
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"fintrack_report_{timestamp}.txt"
        filepath = os.path.join(self.output_dir, filename)

        try:
            score = self.financial_health_score()
            score_str = f"{score:.2f}/100  [{self.score_label(score)}]"
        except InsufficientDataError as exc:
            score_str = f"N/A — {exc}"

        burn = self.burn_rate()

        lines = [
            "=" * 64,
            "        FinTrack  -  Financial Health Report",
            "=" * 64,
            f"  Generated     : {datetime.now().strftime('%d %b %Y, %I:%M %p')}",
            f"  Account       : {self.account.name}",
            f"  Transactions  : {self.account.transaction_count}",
            "=" * 64,
            "",
            "  INCOME & EXPENSES",
            "  " + "-" * 40,
            f"  Total Income   : Rs.{self.account.total_income:>12,.2f}",
            f"  Total Expenses : Rs.{self.account.total_expenses:>12,.2f}",
            f"  Net Balance    : Rs.{self.account.net_balance:>12,.2f}",
            "",
            "  FINANCIAL HEALTH SCORE",
            "  " + "-" * 40,
            f"  Score          : {score_str}",
            "",
            "  BURN RATE ANALYSIS",
            "  " + "-" * 40,
            f"  Daily Burn     : Rs.{burn['daily_burn']:>10,.2f}",
            f"  Monthly Burn   : Rs.{burn['monthly_burn']:>10,.2f}",
            f"  Current Savings: Rs.{burn['savings']:>10,.2f}",
            f"  Runway         : {burn['months_left']} month(s)",
            "",
            "  CATEGORY BREAKDOWN",
            "  " + "-" * 40,
        ]

        # Category totals
        expenses = self.account.get_expenses()
        cat_totals: dict[str, float] = {}
        for txn in expenses:
            cat_totals[txn.category] = cat_totals.get(txn.category, 0.0) + txn.abs_amount()

        for cat, total in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True):
            pct = (total / self.account.total_expenses * 100) if self.account.total_expenses else 0
            lines.append(f"  {cat:<22}: Rs.{total:>10,.2f}   ({pct:.1f}%)")

        lines += [
            "",
            "  RECOMMENDATIONS",
            "  " + "-" * 40,
        ]

        try:
            s = self.financial_health_score()
            if s >= 75:
                lines.append("  [OK] Your savings rate is healthy. Consider investing the surplus.")
            elif s >= 50:
                lines.append("  [>>] Good balance - look for areas to trim 10-15% further.")
            elif s >= 25:
                lines.append("  [!]  Savings are limited. Review top-spend categories.")
            else:
                lines.append("  [!!] Expenses are outpacing income. Immediate budget review recommended.")
        except InsufficientDataError:
            lines.append("  [!]  Insufficient income data to generate recommendations.")

        lines += [
            "",
            "=" * 64,
            "  End of Report - FinTrack v1.0",
            "=" * 64,
        ]

        with open(filepath, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))

        return filepath

    def print_report_preview(self) -> None:
        """Print a concise health summary to the console."""
        divider = "-" * 62

        print(f"\n{'=' * 62}")
        print(f"  [HEALTH REPORT] {self.account.name}")
        print(f"{'=' * 62}")

        try:
            score = self.financial_health_score()
            label = self.score_label(score)
            print(f"\n  Health Score : {score:.2f} / 100   {label}")
        except InsufficientDataError as exc:
            print(f"\n  Health Score : N/A  ({exc})")

        burn = self.burn_rate()
        print(f"\n  {divider}")
        print(f"  Daily Burn Rate   : Rs.{burn['daily_burn']:,.2f}")
        print(f"  Monthly Burn Rate : Rs.{burn['monthly_burn']:,.2f}")
        print(f"  Current Savings   : Rs.{burn['savings']:,.2f}")
        print(f"  Savings Runway    : {burn['months_left']} month(s)")
        print(f"\n{'=' * 62}\n")
