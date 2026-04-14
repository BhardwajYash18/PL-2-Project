"""Smoke test for FinTrack core modules."""
import os
from fintrack.ingestion import CsvIngester, JsonIngester, PdfIngester
from fintrack.models import Account
from fintrack.analysis import FinancialAnalyzer
from fintrack.report import HealthReporter
from fintrack.exceptions import InvalidFileFormatError

account = Account("Test Account")

for txn in CsvIngester("sample_data/transactions.csv").stream():
    account.add_transaction(txn)

for txn in JsonIngester("sample_data/bank_statement.json").stream():
    account.add_transaction(txn)

try:
    for txn in PdfIngester("sample_data/credit_card.pdf").stream():
        account.add_transaction(txn)
except InvalidFileFormatError as e:
    print(f"PDF skipped: {e}")

print(f"Total transactions: {account.transaction_count}")
print(f"Total income:  Rs.{account.total_income:,.2f}")
print(f"Total expenses: Rs.{account.total_expenses:,.2f}")
print(f"Net balance:    Rs.{account.net_balance:,.2f}")

analyzer = FinancialAnalyzer(account)
print(f"Mean expense:  Rs.{analyzer.mean_expense():,.2f}")
print(f"Std deviation: Rs.{analyzer.std_expense():,.2f}")
outliers = analyzer.detect_outliers()
print(f"Outliers detected: {len(outliers)}")
for txn, z in outliers:
    print(f"  -> {txn.date} | {txn.category} | Rs.{txn.abs_amount():,.2f} | z={z:+.2f}")

reporter = HealthReporter(account)
score = reporter.financial_health_score()
print(f"Health score: {score:.2f}/100")
burn = reporter.burn_rate()
monthly = burn["monthly_burn"]
runway = burn["months_left"]
print(f"Monthly burn: Rs.{monthly:,.2f}")
print(f"Runway: {runway} months")
path = reporter.export_report()
print(f"Report saved: {path}")
