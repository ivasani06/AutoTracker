from fpdf import FPDF
from datetime import datetime
import io

try:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    pdf.cell(200, 10, txt="Monthly Bill Report", ln=1, align="C")
    
    # Test with some data that mimics the app
    pdf.cell(200, 10, txt=f"Generated on: {datetime.now().strftime('%Y-%m-%d')}", ln=1, align="L")
    pdf.ln(10)
    
    # Header
    pdf.set_font("Arial", 'B', 10)
    pdf.cell(40, 10, "Category", 1)
    pdf.cell(40, 10, "Amount", 1)
    pdf.cell(40, 10, "Due Date", 1)
    pdf.cell(40, 10, "Status", 1)
    pdf.ln()
    
    # Rows - Test with standard and potential edge case data
    bills = [
        {"category": "Utility", "amount": 1240.00, "due": "2026-02-16", "status": "Paid"},
        {"category": "Services", "amount": 646951.00, "due": "2026-02-06", "status": "Unpaid"},
        {"category": "Café", "amount": 50.00, "due": "2026-02-20", "status": "Paid"}, # Test unicode
    ]
    
    pdf.set_font("Arial", size=10)
    for bill in bills:
        pdf.cell(40, 10, bill['category'], 1)
        pdf.cell(40, 10, f"Rs. {bill['amount']:.2f}", 1)
        pdf.cell(40, 10, bill['due'], 1)
        pdf.cell(40, 10, bill['status'], 1)
        pdf.ln()

    # The line in app.py:
    # pdf_content = pdf.output(dest='S').encode('latin-1')
    res = pdf.output(dest='S')
    print(f"Output type: {type(res)}")
    if isinstance(res, str):
        pdf_content = res.encode('latin-1')
        print("Encoded successfully")
    elif isinstance(res, bytes):
        print("Output is already bytes")
    
    print("PDF Generated Successfully")

except Exception as e:
    print(f"Error: {e}")
