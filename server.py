"""
server.py
=========
Flask web server for the FinTrack UI.

Endpoints
---------
  GET  /                        -> serve index.html
  POST /api/upload              -> upload and process transaction files
  POST /api/clear               -> clear uploaded data, reload sample_data
  GET  /api/months              -> list available monthly folders in sample_data/
  GET  /api/audit?month=        -> stats + Z-score outliers (optional month filter)
  GET  /api/report?month=       -> health score + burn rate (optional month filter)
  GET  /api/chart/pie?month=&category=    -> pie chart (base64 PNG)
  GET  /api/chart/line?month=&category=   -> line chart (base64 PNG)
  GET  /api/chart/monthly       -> grouped bar chart comparing all months
  GET  /api/monthly-summary     -> month-by-month stats for Monthly Report view
  POST /api/export?month=       -> download .txt health report

Usage
-----
    python server.py
"""

from __future__ import annotations

import io
import os
import re
import base64
from datetime import datetime
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np

from flask import Flask, request, jsonify, send_from_directory, send_file

from fintrack.ingestion import CsvIngester, JsonIngester, PdfIngester
from fintrack.models import Account
from fintrack.analysis import FinancialAnalyzer
from fintrack.report import HealthReporter
from fintrack.exceptions import InvalidFileFormatError, InsufficientDataError

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR  = os.path.join(BASE_DIR, "uploads")
SAMPLE_DIR  = os.path.join(BASE_DIR, "sample_data")
REPORTS_DIR = os.path.join(BASE_DIR, "reports")

for d in (UPLOAD_DIR, REPORTS_DIR):
    os.makedirs(d, exist_ok=True)

app = Flask(
    __name__,
    static_folder=os.path.join(BASE_DIR, "static"),
    template_folder=os.path.join(BASE_DIR, "templates"),
)
app.secret_key = "fintrack-secret-2024"

# ---------------------------------------------------------------------------
# Global state
# ---------------------------------------------------------------------------

_account:   Account | None = None
_load_log:  list[dict]     = []

CHART_PALETTE = [
    "#d4af37", "#f0c040", "#b8860b", "#c9a227", "#e8c84a",
    "#a07820", "#ffd700", "#8b6914", "#daa520", "#f5c842",
]

# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------

_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
_YEAR_RE  = re.compile(r"^\d{4}$")


def _is_month_dir(name: str) -> bool:
    return bool(_MONTH_RE.match(name))


def _is_year(name: str) -> bool:
    return bool(_YEAR_RE.match(name))


def _discover_months() -> list[str]:
    """Return sorted list of YYYY-MM subdirectories under sample_data/."""
    if not os.path.isdir(SAMPLE_DIR):
        return []
    return sorted(
        e for e in os.listdir(SAMPLE_DIR)
        if os.path.isdir(os.path.join(SAMPLE_DIR, e)) and _is_month_dir(e)
    )


def _discover_years() -> list[str]:
    """Return sorted unique YYYY values derived from monthly subdirs."""
    return sorted({m[:4] for m in _discover_months()})


def _months_by_year() -> dict[str, list[str]]:
    """Return a dict mapping YYYY -> [YYYY-MM, …] of available months."""
    result: dict[str, list[str]] = {}
    for m in _discover_months():
        result.setdefault(m[:4], []).append(m)
    return result


def _load_year_data(year: str) -> Account:
    """Load all monthly folders matching the given year YYYY."""
    global _load_log
    _load_log = []
    account = Account(f"FinTrack — {year}")
    for month in _discover_months():
        if month.startswith(year + "-"):
            month_dir = os.path.join(SAMPLE_DIR, month)
            for fname in sorted(os.listdir(month_dir)):
                fpath = os.path.join(month_dir, fname)
                if os.path.isfile(fpath):
                    _ingest_file(fpath, f"{month}/{fname}", account, _load_log)
    return account


def _ingest_file(filepath: str, label: str, account: Account, log: list) -> None:
    """Ingest one file into account; append result to log."""
    ext = os.path.splitext(filepath)[1].lower()
    if ext not in {".csv", ".json", ".pdf"}:
        return
    try:
        if ext == ".csv":
            gen = CsvIngester(filepath).stream()
        elif ext == ".json":
            gen = JsonIngester(filepath).stream()
        else:
            gen = PdfIngester(filepath).stream()
        count = 0
        for txn in gen:
            account.add_transaction(txn)
            count += 1
        log.append({"file": label, "records": count, "status": "ok"})
    except InvalidFileFormatError as exc:
        log.append({"file": label, "records": 0, "status": str(exc)})


def _load_from_dir(directory: str, label_prefix: str = "") -> Account:
    """Load root-level files from a directory (updates global _load_log)."""
    global _load_log
    _load_log = []
    account = Account("FinTrack Account")
    if not os.path.isdir(directory):
        return account
    for fname in sorted(os.listdir(directory)):
        fpath = os.path.join(directory, fname)
        if os.path.isfile(fpath):
            label = f"{label_prefix}{fname}" if label_prefix else fname
            _ingest_file(fpath, label, account, _load_log)
    return account


def _load_all_sample_data() -> Account:
    """Load sample_data root files + every monthly subfolder (updates _load_log)."""
    global _load_log
    _load_log = []
    account = Account("FinTrack Account")
    if not os.path.isdir(SAMPLE_DIR):
        return account

    # Root-level files
    for fname in sorted(os.listdir(SAMPLE_DIR)):
        fpath = os.path.join(SAMPLE_DIR, fname)
        if os.path.isfile(fpath):
            _ingest_file(fpath, fname, account, _load_log)

    # Monthly subfolders
    for month in _discover_months():
        month_dir = os.path.join(SAMPLE_DIR, month)
        for fname in sorted(os.listdir(month_dir)):
            fpath = os.path.join(month_dir, fname)
            if os.path.isfile(fpath):
                _ingest_file(fpath, f"{month}/{fname}", account, _load_log)

    return account


def _load_month_data(month: str) -> Account:
    """Load only files from sample_data/YYYY-MM/ WITHOUT touching globals."""
    month_dir = os.path.join(SAMPLE_DIR, month)
    log: list = []
    account = Account(f"FinTrack — {month}")
    if not os.path.isdir(month_dir):
        return account
    for fname in sorted(os.listdir(month_dir)):
        fpath = os.path.join(month_dir, fname)
        if os.path.isfile(fpath):
            _ingest_file(fpath, fname, account, log)
    return account


def _has_uploads() -> bool:
    """Return True if the uploads directory contains at least one data file."""
    if not os.path.isdir(UPLOAD_DIR):
        return False
    return any(
        os.path.splitext(f)[1].lower() in {".csv", ".json", ".pdf"}
        for f in os.listdir(UPLOAD_DIR)
    )


def _get_account() -> Account:
    """Return (or lazily build) the global account."""
    global _account
    if _account is None:
        if _has_uploads():
            _account = _load_from_dir(UPLOAD_DIR)
        elif os.path.isdir(SAMPLE_DIR):
            _account = _load_all_sample_data()
        else:
            _account = Account("FinTrack Account")
    return _account


def _get_account_for_request() -> Account:
    """
    Return account respecting ?start_date= and ?end_date= query params.
    """
    start_date_str = request.args.get("start_date", "").strip()
    end_date_str = request.args.get("end_date", "").strip()
    
    account = _get_account()
    
    if not start_date_str and not end_date_str:
        return account
        
    try:
        s_date = datetime.strptime(start_date_str, "%Y-%m-%d").date() if start_date_str else None
        e_date = datetime.strptime(end_date_str, "%Y-%m-%d").date() if end_date_str else None
    except ValueError:
        return account
        
    filtered = Account(account.name + " (Filtered)")
    for txn in account.get_transactions():
        if s_date and txn.date < s_date:
            continue
        if e_date and txn.date > e_date:
            continue
        filtered.add_transaction(txn)
        
    return filtered


def _apply_category_filter(account: Account, category: str) -> list:
    """Return expense transactions filtered by category (empty = all)."""
    expenses = account.get_expenses()
    if category and category.lower() != "all":
        expenses = [e for e in expenses if e.category.lower() == category.lower()]
    return expenses


# ---------------------------------------------------------------------------
# Chart helpers
# ---------------------------------------------------------------------------

def _chart_to_base64(fig: plt.Figure) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight",
                facecolor=fig.get_facecolor(), dpi=140)
    buf.seek(0)
    encoded = base64.b64encode(buf.read()).decode("utf-8")
    plt.close(fig)
    return encoded


# ---------------------------------------------------------------------------
# Routes — static
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/static/<path:filename>")
def static_files(filename: str):
    return send_from_directory(app.static_folder, filename)


# ---------------------------------------------------------------------------
# API — Upload
# ---------------------------------------------------------------------------

@app.route("/api/upload", methods=["POST"])
def upload():
    global _account, _load_log

    if "files" not in request.files:
        return jsonify({"error": "No files provided."}), 400

    for f in os.listdir(UPLOAD_DIR):
        os.remove(os.path.join(UPLOAD_DIR, f))

    uploaded = []
    for file in request.files.getlist("files"):
        if file.filename:
            dest = os.path.join(UPLOAD_DIR, file.filename)
            file.save(dest)
            uploaded.append(file.filename)

    if not uploaded:
        return jsonify({"error": "No valid files uploaded."}), 400

    _account = _load_from_dir(UPLOAD_DIR)

    return jsonify({
        "uploaded": uploaded,
        "load_log": _load_log,
        "transaction_count": _account.transaction_count,
    })


# ---------------------------------------------------------------------------
# API — Clear
# ---------------------------------------------------------------------------

@app.route("/api/clear", methods=["POST"])
def clear_data():
    global _account, _load_log

    deleted = []
    for fname in os.listdir(UPLOAD_DIR):
        fpath = os.path.join(UPLOAD_DIR, fname)
        try:
            os.remove(fpath)
            deleted.append(fname)
        except OSError:
            pass

    if os.path.isdir(SAMPLE_DIR):
        _account = _load_all_sample_data()
    else:
        _account = Account("FinTrack Account")
        _load_log = []

    return jsonify({
        "cleared": deleted,
        "transaction_count": _account.transaction_count,
        "load_log": _load_log,
        "message": "Uploads cleared. Reloaded from sample_data.",
    })


# ---------------------------------------------------------------------------
# API — Months
# ---------------------------------------------------------------------------

@app.route("/api/months")
def months():
    """Return available monthly/yearly folders and a list of all categories."""
    account = _get_account()
    all_cats = sorted({t.category for t in account.get_expenses()})
    return jsonify({
        "months":        _discover_months(),
        "years":         _discover_years(),
        "months_by_year": _months_by_year(),
        "categories":   all_cats,
        "has_uploads":  _has_uploads(),
    })


# ---------------------------------------------------------------------------
# API — Monthly Summary (for Monthly Report view)
# ---------------------------------------------------------------------------

@app.route("/api/monthly-summary")
def monthly_summary():
    """
    Return month-by-month income / expenses / net / per-category totals.
    If uploads are active, split the upload data by calendar month instead.
    """
    if _has_uploads():
        # Segment upload account by month
        account = _get_account()
        month_map: dict[str, dict] = {}
        for txn in account.get_transactions():
            key = txn.date.strftime("%Y-%m")
            if key not in month_map:
                month_map[key] = {"income": 0.0, "expenses": 0.0,
                                   "transactions": 0, "categories": {}}
            m = month_map[key]
            m["transactions"] += 1
            if txn.amount > 0:
                m["income"] += txn.amount
            else:
                m["expenses"] += abs(txn.amount)
                cat = txn.category
                m["categories"][cat] = m["categories"].get(cat, 0) + abs(txn.amount)

        result = [
            {
                "month": k,
                "income": round(v["income"], 2),
                "expenses": round(v["expenses"], 2),
                "net": round(v["income"] - v["expenses"], 2),
                "transactions": v["transactions"],
                "categories": {c: round(a, 2) for c, a in v["categories"].items()},
            }
            for k, v in sorted(month_map.items())
        ]
        return jsonify({"months": result})

    # No uploads — use monthly folders
    months_list = _discover_months()
    result = []
    for month in months_list:
        acc = _load_month_data(month)
        cat_totals: dict[str, float] = {}
        for txn in acc.get_expenses():
            cat_totals[txn.category] = cat_totals.get(txn.category, 0.0) + txn.abs_amount()
        result.append({
            "month": month,
            "income": round(acc.total_income, 2),
            "expenses": round(acc.total_expenses, 2),
            "net": round(acc.net_balance, 2),
            "transactions": acc.transaction_count,
            "categories": {c: round(a, 2) for c, a in cat_totals.items()},
        })

    # If no monthly folders, fall back to segmenting the full account
    if not result:
        acc = _get_account()
        month_map = {}
        for txn in acc.get_transactions():
            key = txn.date.strftime("%Y-%m")
            if key not in month_map:
                month_map[key] = {"income": 0.0, "expenses": 0.0,
                                   "transactions": 0, "categories": {}}
            m = month_map[key]
            m["transactions"] += 1
            if txn.amount > 0:
                m["income"] += txn.amount
            else:
                m["expenses"] += abs(txn.amount)
                cat = txn.category
                m["categories"][cat] = m["categories"].get(cat, 0) + abs(txn.amount)
        result = [
            {
                "month": k,
                "income": round(v["income"], 2),
                "expenses": round(v["expenses"], 2),
                "net": round(v["income"] - v["expenses"], 2),
                "transactions": v["transactions"],
                "categories": {c: round(a, 2) for c, a in v["categories"].items()},
            }
            for k, v in sorted(month_map.items())
        ]

    return jsonify({"months": result})


# ---------------------------------------------------------------------------
# API — Yearly Summary (for Yearly Report view)
# ---------------------------------------------------------------------------

@app.route("/api/yearly-summary")
def yearly_summary():
    """
    Return year-by-year income / expenses / net / per-category totals.
    If uploads are active, split the upload data by calendar year.
    """
    def _segment_by_year(account: Account) -> list[dict]:
        year_map: dict[str, dict] = {}
        for txn in account.get_transactions():
            key = str(txn.date.year)
            if key not in year_map:
                year_map[key] = {"income": 0.0, "expenses": 0.0,
                                  "transactions": 0, "categories": {}}
            m = year_map[key]
            m["transactions"] += 1
            if txn.amount > 0:
                m["income"] += txn.amount
            else:
                m["expenses"] += abs(txn.amount)
                cat = txn.category
                m["categories"][cat] = m["categories"].get(cat, 0) + abs(txn.amount)
        return [
            {
                "year":         k,
                "income":       round(v["income"], 2),
                "expenses":     round(v["expenses"], 2),
                "net":          round(v["income"] - v["expenses"], 2),
                "transactions": v["transactions"],
                "categories":   {c: round(a, 2) for c, a in v["categories"].items()},
            }
            for k, v in sorted(year_map.items())
        ]

    if _has_uploads():
        return jsonify({"years": _segment_by_year(_get_account())})

    years_list = _discover_years()
    result = []
    for year in years_list:
        acc = _load_year_data(year)
        cat_totals: dict[str, float] = {}
        for txn in acc.get_expenses():
            cat_totals[txn.category] = cat_totals.get(txn.category, 0.0) + txn.abs_amount()
        result.append({
            "year":         year,
            "income":       round(acc.total_income, 2),
            "expenses":     round(acc.total_expenses, 2),
            "net":          round(acc.net_balance, 2),
            "transactions": acc.transaction_count,
            "categories":   {c: round(a, 2) for c, a in cat_totals.items()},
        })

    # Fallback: no yearly folders — segment full account
    if not result:
        result = _segment_by_year(_get_account())

    return jsonify({"years": result})


# ---------------------------------------------------------------------------
# API — Audit  (supports ?month=)
# ---------------------------------------------------------------------------

@app.route("/api/audit")
def audit():
    account = _get_account_for_request()
    try:
        analyzer = FinancialAnalyzer(account)
    except InsufficientDataError as exc:
        return jsonify({"error": str(exc)}), 422

    outliers = analyzer.detect_outliers()
    outlier_list = [
        {
            "date": str(txn.date),
            "category": txn.category,
            "description": txn.description,
            "amount": txn.abs_amount(),
            "z_score": round(z, 3),
        }
        for txn, z in outliers
    ]

    cat_avg   = analyzer.avg_per_category()
    cat_total = analyzer.total_per_category()
    categories = [
        {
            "category": cat,
            "avg":   round(cat_avg[cat], 2),
            "total": round(cat_total[cat], 2),
        }
        for cat in cat_avg
    ]

    return jsonify({
        "total_income":     account.total_income,
        "total_expenses":   account.total_expenses,
        "net_balance":      account.net_balance,
        "transaction_count": account.transaction_count,
        "expense_count":    len(account.get_expenses()),
        "mean_expense":     round(analyzer.mean_expense(), 2),
        "std_expense":      round(analyzer.std_expense(), 2),
        "categories":       categories,
        "outliers":         outlier_list,
        "load_log":         _load_log,
    })


# ---------------------------------------------------------------------------
# API — Health Report  (supports ?month=)
# ---------------------------------------------------------------------------

@app.route("/api/report")
def report():
    account  = _get_account_for_request()
    reporter = HealthReporter(account, output_dir=REPORTS_DIR)

    try:
        score = reporter.financial_health_score()
        label = reporter.score_label(score)
    except InsufficientDataError:
        score = None
        label = "N/A"

    burn = reporter.burn_rate()

    expenses = account.get_expenses()
    cat_totals: dict[str, float] = {}
    for txn in expenses:
        cat_totals[txn.category] = cat_totals.get(txn.category, 0.0) + txn.abs_amount()

    breakdown = [
        {
            "category": cat,
            "total": round(total, 2),
            "pct":   round(total / account.total_expenses * 100, 1) if account.total_expenses else 0,
        }
        for cat, total in sorted(cat_totals.items(), key=lambda kv: kv[1], reverse=True)
    ]

    return jsonify({
        "health_score": score,
        "label":        label,
        "burn":         burn,
        "breakdown":    breakdown,
        "total_income":   account.total_income,
        "total_expenses": account.total_expenses,
        "net_balance":    account.net_balance,
    })


# ---------------------------------------------------------------------------
# API — Pie Chart  (supports ?month= and ?category=)
# ---------------------------------------------------------------------------

@app.route("/api/chart/pie")
def chart_pie():
    account  = _get_account_for_request()
    category = request.args.get("category", "all").strip()
    expenses = _apply_category_filter(account, category)

    if not expenses:
        return jsonify({"error": "No expense data for the selected filter."}), 422

    cat_totals: dict[str, float] = defaultdict(float)
    for txn in expenses:
        cat_totals[txn.category] += txn.abs_amount()

    labels  = list(cat_totals.keys())
    sizes   = list(cat_totals.values())
    colours = CHART_PALETTE[: len(labels)]

    fig, ax = plt.subplots(figsize=(7, 6), facecolor="#0a0a0a")
    ax.set_facecolor("#0a0a0a")

    wedges, texts, autotexts = ax.pie(
        sizes, labels=labels, colors=colours,
        autopct="%1.1f%%", startangle=140, pctdistance=0.80,
        wedgeprops={"linewidth": 2.5, "edgecolor": "#0a0a0a"},
    )
    for text in texts:
        text.set_color("#f0c040"); text.set_fontsize(10); text.set_fontfamily("monospace")
    for autotext in autotexts:
        autotext.set_color("white"); autotext.set_fontweight("bold"); autotext.set_fontsize(9)

    centre_circle = plt.Circle((0, 0), 0.58, fc="#0a0a0a")
    ax.add_patch(centre_circle)

    total = sum(sizes)
    ax.text(0, 0.08, f"Rs.{total:,.0f}", ha="center", va="center",
            fontsize=13, color="#d4af37", fontweight="bold")
    ax.text(0, -0.18, "Total Spend", ha="center", va="center",
            fontsize=9, color="#a0a0a0")

    suffix = f" — {category}" if category and category != "all" else ""
    ax.set_title(f"Spending by Category{suffix}", fontsize=14, color="#d4af37",
                 fontweight="bold", pad=16)

    return jsonify({"image": _chart_to_base64(fig)})


# ---------------------------------------------------------------------------
# API — Line Chart  (supports ?month= and ?category=)
# ---------------------------------------------------------------------------

@app.route("/api/chart/line")
def chart_line():
    from datetime import date as date_type

    account  = _get_account_for_request()
    category = request.args.get("category", "all").strip()
    expenses = _apply_category_filter(account, category)

    if not expenses:
        return jsonify({"error": "No expense data for the selected filter."}), 422

    daily: dict[date_type, float] = defaultdict(float)
    for txn in expenses:
        daily[txn.date] += txn.abs_amount()

    sorted_dates = sorted(daily.keys())
    amounts      = [daily[d] for d in sorted_dates]
    date_labels  = [str(d) for d in sorted_dates]
    cumulative   = list(np.cumsum(amounts))
    x_idx        = list(range(len(sorted_dates)))

    fig, axes = plt.subplots(2, 1, figsize=(10, 7), facecolor="#0a0a0a")
    suffix = f" — {category}" if category and category != "all" else ""
    fig.suptitle(f"Spending Over Time{suffix}", fontsize=15, color="#d4af37",
                 fontweight="bold", y=1.01)

    step = max(1, len(x_idx) // 8)

    for ax, data, color, title in [
        (axes[0], amounts,    "#d4af37", "Daily Expenses"),
        (axes[1], cumulative, "#f0c040", "Cumulative Expenses"),
    ]:
        ax.set_facecolor("#111111")
        ax.plot(x_idx, data, color=color, linewidth=2.5, marker="o", markersize=4, zorder=3)
        ax.fill_between(x_idx, data, alpha=0.18, color=color)
        ax.set_title(title, color="#d4af37", fontsize=11, pad=8)
        ax.set_ylabel("Rs.", color="#888888", fontsize=9)
        ax.tick_params(colors="#888888", labelsize=8)
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"Rs.{v:,.0f}"))
        ax.set_xticks(x_idx[::step])
        ax.set_xticklabels(date_labels[::step], rotation=35, ha="right",
                           fontsize=7, color="#888888")
        ax.grid(axis="y", color="#2a2a2a", linestyle="--", linewidth=0.7)
        ax.spines[["top", "right", "left", "bottom"]].set_color("#2a2a2a")
        for spine in ax.spines.values():
            spine.set_linewidth(0.5)

    plt.tight_layout()
    return jsonify({"image": _chart_to_base64(fig)})


# ---------------------------------------------------------------------------
# API — Monthly Comparison Bar Chart
# ---------------------------------------------------------------------------

@app.route("/api/chart/monthly")
def chart_monthly():
    """Grouped bar chart: Income vs Expenses vs Net per available month."""
    res = monthly_summary()
    data = res.get_json()
    months_data = data.get("months", [])

    if not months_data:
        return jsonify({"error": "No monthly data available."}), 422

    labels   = [m["month"] for m in months_data]
    incomes  = [m["income"]   for m in months_data]
    expenses = [m["expenses"] for m in months_data]
    nets     = [m["net"]      for m in months_data]

    x   = np.arange(len(labels))
    w   = 0.26
    fig, ax = plt.subplots(figsize=(max(8, len(labels) * 1.8), 5.5), facecolor="#0a0a0a")
    ax.set_facecolor("#111111")

    bars_i = ax.bar(x - w,     incomes,  w, label="Income",   color="#50c878", alpha=0.85)
    bars_e = ax.bar(x,         expenses, w, label="Expenses",  color="#d4af37", alpha=0.85)
    bars_n = ax.bar(x + w,     nets,     w, label="Net",       color="#5090e0", alpha=0.85)

    # Value labels on bars
    for bars in (bars_i, bars_e, bars_n):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + abs(h) * 0.02,
                    f"Rs.{h:,.0f}", ha="center", va="bottom",
                    fontsize=6.5, color="white", fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(labels, color="#d4af37", fontsize=9)
    ax.tick_params(colors="#888888", labelsize=8)
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"Rs.{v:,.0f}"))
    ax.set_title("Monthly Comparison — Income vs Expenses vs Net",
                 fontsize=13, color="#d4af37", fontweight="bold", pad=12)
    ax.legend(facecolor="#1a1a1a", edgecolor="#333", labelcolor="white", fontsize=9)
    ax.grid(axis="y", color="#2a2a2a", linestyle="--", linewidth=0.6)
    ax.spines[["top", "right", "left", "bottom"]].set_color("#2a2a2a")
    plt.tight_layout()

    return jsonify({"image": _chart_to_base64(fig)})


# ---------------------------------------------------------------------------
# API — Export TXT  (supports ?month=)
# ---------------------------------------------------------------------------

@app.route("/api/export", methods=["POST"])
def export_report():
    account  = _get_account_for_request()
    reporter = HealthReporter(account, output_dir=REPORTS_DIR)
    path     = reporter.export_report()
    return send_file(path, as_attachment=True,
                     download_name=os.path.basename(path),
                     mimetype="text/plain")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("\n  FinTrack Web UI")
    print("  ================")
    print("  Open: http://127.0.0.1:5000\n")
    app.run(debug=True, port=5000)
