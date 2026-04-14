"""
fintrack/visualization.py
=========================
Matplotlib / Seaborn chart generation for FinTrack.

Charts
------
1. Pie chart of total spending by category.
2. Line graph of cumulative daily spending over time.

Both charts use a dark background with a professional colour palette.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import List

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np

try:
    import seaborn as sns
    _SEABORN_AVAILABLE = True
except ImportError:
    _SEABORN_AVAILABLE = False

from fintrack.models import Account, Transaction

# ---------------------------------------------------------------------------
# Colour palette (high-contrast, accessible)
# ---------------------------------------------------------------------------
PALETTE = [
    "#f72585", "#7209b7", "#3a0ca3", "#4361ee", "#4cc9f0",
    "#06d6a0", "#ffd166", "#ef476f", "#118ab2", "#073b4c",
]


class ChartGenerator:
    """
    Generates professional charts for an Account's financial data.

    Attributes
    ----------
    account : The Account whose data will be visualised.
    """

    def __init__(self, account: Account) -> None:
        """
        Initialise ChartGenerator.

        Parameters
        ----------
        account : Fully populated Account object.
        """
        self.account: Account = account
        plt.style.use("dark_background")
        if _SEABORN_AVAILABLE:
            sns.set_context("talk")

    # ------------------------------------------------------------------ #
    #  Pie Chart — Spending by Category                                    #
    # ------------------------------------------------------------------ #

    def plot_category_pie(self) -> None:
        """
        Display a pie chart of total spending broken down by category.

        Uses Matplotlib with a dark theme and percentage + label annotations.
        """
        expenses = self.account.get_expenses()
        if not expenses:
            print("  ⚠  No expense data to plot.")
            return

        # Aggregate totals per category via functional programming
        cat_totals: dict[str, float] = defaultdict(float)
        for txn in filter(lambda t: t.is_expense(), expenses):
            cat_totals[txn.category] += txn.abs_amount()

        labels = list(cat_totals.keys())
        sizes = list(cat_totals.values())
        colours = PALETTE[: len(labels)]

        fig, ax = plt.subplots(figsize=(9, 7), facecolor="#0d0d0d")
        ax.set_facecolor("#0d0d0d")

        wedges, texts, autotexts = ax.pie(
            sizes,
            labels=labels,
            colors=colours,
            autopct="%1.1f%%",
            startangle=140,
            pctdistance=0.82,
            wedgeprops={"linewidth": 2, "edgecolor": "#0d0d0d"},
        )

        for text in texts:
            text.set_color("white")
            text.set_fontsize(11)
        for autotext in autotexts:
            autotext.set_color("white")
            autotext.set_fontweight("bold")
            autotext.set_fontsize(10)

        centre_circle = plt.Circle((0, 0), 0.60, fc="#0d0d0d")
        ax.add_patch(centre_circle)

        # Centre annotation
        total = sum(sizes)
        ax.text(
            0, 0,
            f"₹{total:,.0f}\nTotal",
            ha="center", va="center",
            fontsize=14, color="white", fontweight="bold",
        )

        ax.set_title(
            "💸  Spending by Category",
            fontsize=16, color="white", fontweight="bold", pad=20,
        )

        plt.tight_layout()
        plt.show()

    # ------------------------------------------------------------------ #
    #  Line Graph — Daily Spending Over Time                               #
    # ------------------------------------------------------------------ #

    def plot_spending_over_time(self) -> None:
        """
        Display a line graph of daily expense totals over the data period.

        Uses Seaborn line plot with shaded area and gridlines.
        """
        expenses = self.account.get_expenses()
        if not expenses:
            print("  ⚠  No expense data to plot.")
            return

        # Group expenses by date
        daily: dict[date, float] = defaultdict(float)
        for txn in expenses:
            daily[txn.date] += txn.abs_amount()

        sorted_dates = sorted(daily.keys())
        amounts = [daily[d] for d in sorted_dates]
        date_labels = [str(d) for d in sorted_dates]

        # Cumulative spending
        cumulative = list(np.cumsum(amounts))

        fig, axes = plt.subplots(2, 1, figsize=(12, 8), facecolor="#0d0d0d")
        fig.suptitle(
            "📈  Spending Over Time",
            fontsize=18, color="white", fontweight="bold", y=1.01,
        )

        x_idx = range(len(sorted_dates))

        # ── Daily Spend ──────────────────────────────────────────────── #
        ax1 = axes[0]
        ax1.set_facecolor("#111111")
        ax1.plot(x_idx, amounts, color="#4cc9f0", linewidth=2.5, marker="o",
                 markersize=5, label="Daily Spend")
        ax1.fill_between(x_idx, amounts, alpha=0.25, color="#4cc9f0")
        ax1.set_title("Daily Expenses", color="white", fontsize=13)
        ax1.set_ylabel("Amount (₹)", color="#aaaaaa")
        ax1.tick_params(colors="#aaaaaa")
        ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"₹{v:,.0f}"))
        ax1.set_xticks(list(x_idx)[::max(1, len(x_idx) // 8)])
        ax1.set_xticklabels(date_labels[::max(1, len(x_idx) // 8)], rotation=30, ha="right")
        ax1.grid(axis="y", color="#333333", linestyle="--", linewidth=0.7)
        ax1.spines[["top", "right"]].set_visible(False)
        ax1.legend(labelcolor="white", facecolor="#1a1a1a")

        # ── Cumulative Spend ─────────────────────────────────────────── #
        ax2 = axes[1]
        ax2.set_facecolor("#111111")
        ax2.plot(x_idx, cumulative, color="#f72585", linewidth=2.5, marker="s",
                 markersize=4, label="Cumulative Spend")
        ax2.fill_between(x_idx, cumulative, alpha=0.20, color="#f72585")
        ax2.set_title("Cumulative Expenses", color="white", fontsize=13)
        ax2.set_ylabel("Amount (₹)", color="#aaaaaa")
        ax2.tick_params(colors="#aaaaaa")
        ax2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"₹{v:,.0f}"))
        ax2.set_xticks(list(x_idx)[::max(1, len(x_idx) // 8)])
        ax2.set_xticklabels(date_labels[::max(1, len(x_idx) // 8)], rotation=30, ha="right")
        ax2.grid(axis="y", color="#333333", linestyle="--", linewidth=0.7)
        ax2.spines[["top", "right"]].set_visible(False)
        ax2.legend(labelcolor="white", facecolor="#1a1a1a")

        plt.tight_layout()
        plt.show()
