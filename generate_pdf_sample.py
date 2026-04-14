"""
generate_pdf_sample.py
======================
One-time setup script that creates ``sample_data/credit_card.pdf``
using the fpdf library (v1.x API — available in the environment).

Run once before starting FinTrack:
    python generate_pdf_sample.py
"""

import os

TRANSACTIONS = [
    ("2024-01-08",  "-650.00",  "Food",          "Coffee Shop & Lunch"),
    ("2024-01-13", "-1400.00",  "Shopping",       "H&M Clothing"),
    ("2024-01-18",  "-890.00",  "Entertainment",  "Gaming Purchase - Steam"),
    ("2024-01-23",  "-320.00",  "Transport",      "Toll + Parking Fees"),
    ("2024-01-30",  "-560.00",  "Health",         "Eye Checkup & Spectacles"),
    ("2024-02-05", "-2200.00",  "Shopping",       "Sports Equipment"),
    ("2024-02-08",  "-780.00",  "Food",           "Restaurant Business Dinner"),
    ("2024-02-13",  "-450.00",  "Entertainment",  "Theme Park Tickets"),
    ("2024-02-19",  "-340.00",  "Transport",      "Cab & Metro Weekly"),
    ("2024-02-24",  "-980.00",  "Health",         "Blood Tests & Pharmacy"),
    ("2024-03-02", "-1650.00",  "Shopping",       "Home Decor Items"),
    ("2024-03-06",  "-520.00",  "Food",           "Weekly Grocery"),
    ("2024-03-14",  "-870.00",  "Entertainment",  "Live Sports Event Tickets"),
    ("2024-03-21",  "-290.00",  "Transport",      "Monthly Bus Pass"),
    ("2024-03-28",  "-740.00",  "Health",         "Yoga & Fitness Classes"),
]


def build_pdf_fpdf2(output_path: str) -> None:
    """Build using fpdf2 (new API)."""
    from fpdf import FPDF

    pdf = FPDF(orientation="L", unit="pt", format="A4")
    pdf.set_auto_page_break(auto=True, margin=40)
    pdf.add_page()

    # Title bar
    pdf.set_fill_color(30, 30, 50)
    pdf.rect(0, 0, pdf.w, 70, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_xy(30, 15)
    pdf.cell(0, 20, "FinTrack Credit Card Statement", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_xy(30, 42)
    pdf.cell(0, 14, "Period: Jan 2024 - Mar 2024  |  Account: XXXX-XXXX-XXXX-4291")
    pdf.set_y(85)

    col_w = [55, 48, 62, 135]
    headers = ["date", "amount", "category", "description"]

    # Header row
    pdf.set_fill_color(70, 130, 200)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 10)
    for h, w in zip(["Date", "Amount (Rs.)", "Category", "Description"], col_w):
        pdf.cell(w, 22, h, border=0, align="C", fill=True)
    pdf.ln()

    # Data rows
    pdf.set_text_color(30, 30, 30)
    pdf.set_font("Helvetica", "", 10)
    for i, (dt, amt, cat, desc) in enumerate(TRANSACTIONS):
        r, g, b = (245, 248, 255) if i % 2 == 0 else (255, 255, 255)
        pdf.set_fill_color(r, g, b)
        for val, w in zip([dt, amt, cat, desc], col_w):
            pdf.cell(w, 20, val, border=0, align="C", fill=True)
        pdf.ln()

    total = sum(float(r[1]) for r in TRANSACTIONS)
    pdf.set_y(pdf.get_y() + 10)
    pdf.set_fill_color(30, 30, 50)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 24, f"   Total Statement Charges:  Rs.{abs(total):,.2f}", fill=True)

    pdf.output(output_path)


def build_pdf_fpdf1(output_path: str) -> None:
    """Build using fpdf v1.x (legacy API)."""
    from fpdf import FPDF

    pdf = FPDF(orientation="L", unit="pt", format="A4")
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=40)

    col_w = [55, 48, 62, 135]

    # Title
    pdf.set_fill_color(30, 30, 50)
    pdf.rect(0, 0, pdf.w, 60)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Arial", "B", 18)
    pdf.set_xy(25, 12)
    pdf.cell(0, 18, "FinTrack Credit Card Statement", ln=1)
    pdf.set_font("Arial", "", 10)
    pdf.set_xy(25, 36)
    pdf.cell(0, 12, "Period: Jan 2024 - Mar 2024  |  Account: XXXX-XXXX-XXXX-4291", ln=1)
    pdf.set_y(70)

    # Header row
    pdf.set_fill_color(70, 130, 200)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Arial", "B", 10)
    for h, w in zip(["Date", "Amount (Rs.)", "Category", "Description"], col_w):
        pdf.cell(w, 20, h, border=0, align="C", fill=1)
    pdf.ln()

    # Data rows
    pdf.set_text_color(30, 30, 30)
    pdf.set_font("Arial", "", 10)
    for i, (dt, amt, cat, desc) in enumerate(TRANSACTIONS):
        r, g, b = (245, 248, 255) if i % 2 == 0 else (255, 255, 255)
        pdf.set_fill_color(r, g, b)
        for val, w in zip([dt, amt, cat, desc], col_w):
            pdf.cell(w, 18, val, border=0, align="C", fill=1)
        pdf.ln()

    total = sum(float(r[1]) for r in TRANSACTIONS)
    pdf.set_y(pdf.get_y() + 8)
    pdf.set_fill_color(30, 30, 50)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Arial", "B", 11)
    pdf.cell(0, 22, "   Total Statement Charges:  Rs.{:,.2f}".format(abs(total)), fill=1)

    pdf.output(output_path)


def build_pdf(output_path: str) -> None:
    """
    Build the sample credit card PDF statement.

    Tries fpdf2 API first, falls back to fpdf v1 API.
    """
    try:
        # Check which version: fpdf2 has FPDF.page attribute as int; v1 also does.
        # Better check: fpdf2 cell() signature requires no 'fill' positional
        import fpdf as _fpdf_mod
        version = getattr(_fpdf_mod, "__version__", "1")
        if version.startswith("2") or int(version.split(".")[0]) >= 2:
            build_pdf_fpdf2(output_path)
        else:
            build_pdf_fpdf1(output_path)
    except Exception:
        build_pdf_fpdf1(output_path)


if __name__ == "__main__":
    os.makedirs("sample_data", exist_ok=True)
    out = "sample_data/credit_card.pdf"
    try:
        build_pdf(out)
        print(f"  [OK] PDF created  ->  {out}")
    except ImportError:
        print("  [SKIP] fpdf / fpdf2 not installed. PDF sample will not be available.")
        print("         Only CSV and JSON sources will be used.")
    except Exception as exc:
        print(f"  [ERROR] Could not create PDF: {exc}")
