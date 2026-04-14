"""
main.py
=======
FinTrack — Personal Finance Intelligence System
Entry point with an interactive CLI menu.

Usage
-----
    python main.py [--data-dir PATH]

If ``--data-dir`` is omitted, files are loaded from ``./sample_data/``.
"""

from __future__ import annotations

import argparse
import sys
import os

# Force UTF-8 output on Windows (PowerShell / cmd may default to cp1252)
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # Python 3.7+
    except AttributeError:
        pass

from fintrack.ingestion import FileScanner
from fintrack.models import Account
from fintrack.analysis import FinancialAnalyzer
from fintrack.visualization import ChartGenerator
from fintrack.report import HealthReporter
from fintrack.exceptions import InvalidFileFormatError, InsufficientDataError


# ---------------------------------------------------------------------------
# ANSI colour helpers (work on modern Windows terminals / all Unix)
# ---------------------------------------------------------------------------

RESET = "\033[0m"
BOLD = "\033[1m"
CYAN = "\033[96m"
YELLOW = "\033[93m"
GREEN = "\033[92m"
RED = "\033[91m"
MAGENTA = "\033[95m"
DIM = "\033[2m"


def colour(text: str, code: str) -> str:
    """Wrap text with an ANSI colour code."""
    return f"{code}{text}{RESET}"


# ---------------------------------------------------------------------------
# Banner
# ---------------------------------------------------------------------------

BANNER = f"""
{CYAN}{BOLD}
  ███████╗██╗███╗   ██╗████████╗██████╗  █████╗  ██████╗██╗  ██╗
  ██╔════╝██║████╗  ██║╚══██╔══╝██╔══██╗██╔══██╗██╔════╝██║ ██╔╝
  █████╗  ██║██╔██╗ ██║   ██║   ██████╔╝███████║██║     █████╔╝ 
  ██╔══╝  ██║██║╚██╗██║   ██║   ██╔══██╗██╔══██║██║     ██╔═██╗ 
  ██║     ██║██║ ╚████║   ██║   ██║  ██║██║  ██║╚██████╗██║  ██╗
  ╚═╝     ╚═╝╚═╝  ╚═══╝   ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝
{RESET}  {DIM}Personal Finance Intelligence System  •  v1.0{RESET}
"""

MENU = f"""
{YELLOW}{BOLD}  ╔══════════════════════════════════════╗
  ║           MAIN  MENU                 ║
  ╠══════════════════════════════════════╣
  ║  1 │ 📊  Audit (Stats + Outliers)   ║
  ║  2 │ 📈  Graphs (Pie + Line Chart)  ║
  ║  3 │ 🏥  Health Report (Export TXT) ║
  ║  4 │ 🚀  All of the Above           ║
  ║  5 │ 🚪  Exit                       ║
  ╚══════════════════════════════════════╝{RESET}
"""


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def load_account(data_dir: str) -> Account:
    """
    Scan ``data_dir`` and load all transactions into an Account.

    Parameters
    ----------
    data_dir : Path to the folder containing financial data files.

    Returns
    -------
    Populated Account object.
    """
    print(colour(f"\n  🔍  Scanning '{data_dir}' for financial data files …", CYAN))

    scanner = FileScanner(data_dir)
    account = Account(name="FinTrack — Personal Account")

    loaded = 0
    errors = 0

    try:
        discovered = scanner.discover()
        if not discovered:
            print(colour("  ⚠  No supported files found (.csv / .json / .pdf).", YELLOW))
            return account

        for filepath in discovered:
            fname = os.path.basename(filepath)
            ext = os.path.splitext(fname)[1].upper()
            try:
                # Generator: stream one transaction at a time
                gen = _ingester_for(filepath)
                count = 0
                for txn in gen:
                    account.add_transaction(txn)
                    count += 1
                print(colour(f"  ✅  [{ext}] {fname:<35} {count:>3} records loaded", GREEN))
                loaded += count
            except InvalidFileFormatError as exc:
                print(colour(f"  ❌  [{ext}] {fname}: {exc}", RED))
                errors += 1

    except FileNotFoundError as exc:
        print(colour(f"  ❌  {exc}", RED))
        sys.exit(1)

    print(
        colour(
            f"\n  📦  Total loaded: {loaded} transactions across "
            f"{len(discovered)} file(s).  Errors: {errors}\n",
            CYAN,
        )
    )
    return account


def _ingester_for(filepath: str):
    """Return the correct generator for a given file path."""
    from fintrack.ingestion import CsvIngester, JsonIngester, PdfIngester
    ext = os.path.splitext(filepath)[1].lower()
    if ext == ".csv":
        return CsvIngester(filepath).stream()
    elif ext == ".json":
        return JsonIngester(filepath).stream()
    elif ext == ".pdf":
        return PdfIngester(filepath).stream()
    else:
        raise InvalidFileFormatError(os.path.basename(filepath), f"Unsupported: {ext}")


# ---------------------------------------------------------------------------
# Menu actions
# ---------------------------------------------------------------------------

def run_audit(account: Account) -> None:
    """Option 1 — Run statistical audit."""
    try:
        analyzer = FinancialAnalyzer(account)
        analyzer.print_audit()
    except InsufficientDataError as exc:
        print(colour(f"\n  ⚠  {exc}\n", YELLOW))


def run_graphs(account: Account) -> None:
    """Option 2 — Display charts."""
    charts = ChartGenerator(account)
    print(colour("\n  📊  Rendering Pie Chart …", CYAN))
    charts.plot_category_pie()
    print(colour("  📈  Rendering Line Graph …", CYAN))
    charts.plot_spending_over_time()


def run_health_report(account: Account) -> None:
    """Option 3 — Generate and export health report."""
    reporter = HealthReporter(account, output_dir="reports")
    reporter.print_report_preview()
    try:
        path = reporter.export_report()
        print(colour(f"  💾  Report saved → {path}\n", GREEN))
    except Exception as exc:
        print(colour(f"  ❌  Failed to save report: {exc}", RED))


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

def main() -> None:
    """
    Entry point for the FinTrack application.

    Parses CLI args, loads data, and drives the interactive menu loop.
    """
    # Enable ANSI colours on Windows
    if sys.platform == "win32":
        os.system("color")

    parser = argparse.ArgumentParser(
        prog="fintrack",
        description="FinTrack — Personal Finance Intelligence System",
    )
    parser.add_argument(
        "--data-dir",
        default="sample_data",
        help="Path to folder containing CSV/JSON/PDF transaction files (default: sample_data/)",
    )
    args = parser.parse_args()

    print(BANNER)

    # 1. Load data
    account = load_account(args.data_dir)

    if account.transaction_count == 0:
        print(colour("  ⚠  No transactions were loaded. Please check your data files.", YELLOW))
        print(colour("  💡  Run `python generate_pdf_sample.py` to create sample data.\n", DIM))
        sys.exit(0)

    # 2. Print account summary
    print(colour(f"  {account}\n", MAGENTA))

    # 3. Menu loop
    while True:
        print(MENU)
        choice = input(colour("  Enter choice [1-5]: ", BOLD)).strip()

        if choice == "1":
            run_audit(account)

        elif choice == "2":
            run_graphs(account)

        elif choice == "3":
            run_health_report(account)

        elif choice == "4":
            run_audit(account)
            run_graphs(account)
            run_health_report(account)

        elif choice == "5":
            print(colour("\n  👋  Goodbye! Stay financially savvy.\n", CYAN))
            break

        else:
            print(colour("  ⚠  Invalid choice. Please enter 1–5.", YELLOW))


if __name__ == "__main__":
    main()
