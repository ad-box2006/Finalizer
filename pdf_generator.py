import os
import tempfile
from datetime import datetime
from fpdf import FPDF
from io import BytesIO
from PIL import Image, ImageDraw

def _clean(text):
    return str(text).encode("latin-1", "replace").decode("latin-1")
def _draw_header(pdf, title, subtitle, logo_bytes=None):
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(0, 0, 210, 32, "F")
    pdf.set_fill_color(59, 130, 246)
    pdf.rect(0, 32, 210, 1.5, "F")
    
    text_x = 12
    tmp_logo = None
    if logo_bytes:
        src = Image.open(BytesIO(logo_bytes)).convert("RGBA")
        side = min(src.size)
        left = (src.width - side) // 2
        top = (src.height - side) // 2
        src = src.crop((left, top, left + side, top + side)).resize((184, 184), Image.LANCZOS)
        
        padded = Image.new("RGBA", (240, 240), (15, 23, 42, 255))
        padded.paste(src, (28, 28), mask=src)
        
        mask = Image.new("L", (240,240), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, 240, 240), fill=255)
        bg = Image.new("RGBA", (240, 240), (15, 23, 42, 255))
        bg.paste(padded, (0, 0), mask=mask)
        ImageDraw.Draw(bg).ellipse((3, 3, 236, 236), outline=(96, 165, 250, 255), width=6)
        
        with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as f:
            bg.convert("RGB").save(f, "JPEG", quality=95)
            tmp_logo = f.name
        pdf.image(tmp_logo, x=6, y=6, h=19)
        os.remove(tmp_logo)
        text_x = 30
        
                
    pdf.set_xy(text_x, 8)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Arial", "B", 15)
    pdf.cell(0, 7, _clean(title), ln=True)
    
    pdf.set_x(text_x)
    pdf.set_font("Arial", "", 9.5)
    pdf.set_text_color(148, 163, 184)
    pdf.cell(0, 6, _clean(subtitle), ln=True)
    pdf.ln(14)
    

def _draw_footer(pdf):
    pdf.ln(4)
    pdf.set_font("Arial", "I", 8)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 6, f"Generated on {datetime.now().strftime('%d %b %Y %H:%M')} | Currency: ZAR (R)", align="R")
    
def _draw_statement_section(pdf, section_title, df, amount_col, total_label, total_val, highlight_total=False):
    pdf.set_fill_color(15, 23, 42)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Arial", "B", 9.5)
    pdf.cell(140, 8, f" {_clean(section_title)}", fill=True)
    pdf.cell(50, 8, "Amount (ZAR) ", align="R", fill=True)
    pdf.ln()
    
    pdf.set_font("Arial", "", 9)
    if df is not None and not df.empty:
        for idx, (_, row) in enumerate(df.iterrows()):
            fill = idx % 2 == 1
            pdf.set_fill_color(248, 250, 252)
            pdf.set_text_color(30, 41, 59)
            pdf.cell(140, 6.5, f" {_clean(str(row['Account'])[:60])}", fill=fill)
            pdf.cell(50, 6.5, f"{row[amount_col]:,.2f} ", align="R", fill=fill)
            pdf.ln()
    else:
        pdf.set_text_color(100, 116, 139)
        pdf.cell(190, 6.5, " No entries recorded for this section", ln=True)
        
    if highlight_total:
        pdf.set_fill_color(219, 234, 254)
        pdf.set_text_color(15, 23, 42)
    else:
        pdf.set_fill_color(226, 232, 240)
        pdf.set_text_color(15, 23, 42)
    pdf.set_font("Arial", "B", 9.5)
    pdf.cell(140, 7.5, f" {_clean(total_label)}", fill=True)
    pdf.cell(50, 7.5, f"R {total_val:,.2f} ", align="R", fill=True)
    pdf.ln(10)        
    
def generate_pdf_report(total_debits, total_credits, difference, is_balanced, firm_name, summary_df, preparer_name, client_name, entity_type, logo_bytes=None, is_data=None, bs_data=None):
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    
    client_str =  f"{client_name} {entity_type}".strip() if client_name else ""
    meta_parts =  [x for x in [firm_name, f"Client: {client_str}" if client_str else "", f"Preparer: {preparer_name}" if preparer_name else ""] if x]
        
    subtitle = " | ".join(meta_parts)
    
    pdf.add_page()
    _draw_header(pdf, "TRIAL BALANCE AUDIT REPORT", subtitle, logo_bytes)
    
    kpis = [
        ("ADJUSTED DEBITS", f"R {total_debits:,.2f}", (59, 130, 246)),
        ("ADJUSTED CREDITS", f"R {total_credits:,.2f}", (59, 130, 246)),
        ("DIFFERENCE", f"R {difference:,.2f}", (16, 185, 129) if is_balanced else (239, 68, 68)),
        ("STATUS", "BALANCED" if is_balanced else "OUT OF BALANCE", (16, 185, 129) if is_balanced else (239, 68, 68)),      
    ]
    y = pdf.get_y()
    for i, (label, val, color) in enumerate(kpis):
        x = 10 + i * 48
        pdf.set_fill_color(248, 250, 252)
        pdf.set_draw_color(226, 232, 240)
        pdf.rect(x, y, 45, 17, "DF")
        pdf.set_fill_color(*color)
        pdf.rect(x, y, 1.5, 17, "F")
        
        pdf.set_xy(x + 3, y + 2.5)
        pdf.set_font("Arial", "B", 7)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(40, 4, label)
        
        pdf.set_xy(x + 3, y + 8.5)
        pdf.set_font("Arial", "B", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(40, 6, val)
    pdf.set_y(y + 23)
    # Account Summary Table Header
    if summary_df is not None and not summary_df.empty:
        pdf.set_fill_color(15, 23, 42)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Arial", "B", 9)
        pdf.cell(90, 8, "Account Name", fill=True)
        pdf.cell(33, 8, "Adjusted Debit", align="R", fill=True)
        pdf.cell(33, 8, "Adjusted Credit", align="R", fill=True)
        pdf.cell(34, 8, "Net Balance ", align="R", fill=True)
        pdf.ln()
        
        pdf.set_font("Arial", "", 9)
        for idx, row in summary_df.iterrows():
            fill = idx % 2 == 1
            pdf.set_fill_color(248, 250, 252)
            pdf.set_text_color(30, 41, 59)
            pdf.cell(90, 6.5, f" {_clean(str(row.iloc[0])[:42])}", fill=fill)  # truncate long names
            pdf.cell(33, 6.5, f"{row['Adjusted Debit']:,.2f}", align="R", fill=fill)
            pdf.cell(33, 6.5, f"{row['Adjusted Credit']:,.2f}", align="R", fill=fill)
            pdf.cell(34, 6.5, f"{row['Net Balance']:,.2f}", align="R", fill=fill)
            pdf.ln()
            
        pdf.set_fill_color(226, 232, 240)
        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Arial", "B", 9)
        pdf.cell(90, 7.5, " TOTALS", fill=True)
        pdf.cell(33, 7.5, f"{total_debits:,.2f}", align="R", fill=True)
        pdf.cell(33, 7.5, f"{total_credits:,.2f}", align="R", fill=True)
        pdf.cell(34, 7.5, f"{difference:,.2f} ", align="R", fill=True)
        pdf.ln(8)
    _draw_footer(pdf)
    if is_data is not None:
        pdf.add_page()
        
        _draw_header(pdf, "STATEMENT OF PROFIT OR LOSS (INCOME STATEMENT)", subtitle, logo_bytes)
            
        _draw_statement_section(pdf, "Revenue", is_data["rev_df"], "Net_Cr", "Total Revenue", is_data["total_revenue"])
            
        _draw_statement_section(pdf, "Cost of Sales", is_data["cos_df"], "Net_Dr", "GROSS PROFIT", is_data["gross_profit"])
            
        _draw_statement_section(pdf, "Operating Expenses", is_data["exp_df"], "Net_Dr", "Total Operating Expenses", is_data["total_expenses"])
            
        net_profit = is_data["net_profit"]
        is_profit = net_profit >= 0
        pdf.set_fill_color(209, 250, 229) if is_profit else pdf.set_fill_color(254, 226, 226)
        pdf.set_text_color(6, 95, 70) if is_profit else pdf.set_text_color(153, 27, 27)
        pdf.set_font("Arial", "B", 10.5)
        label = "NET PROFIT FOR THE PERIOD" if is_profit else "NET LOSS FOR THE PERIOD"
        pdf.cell(140, 9.5, f" {label}", fill=True)
        pdf.cell(50, 9.5, f"R {net_profit:,.2f} ", align="R", fill=True)
        pdf.ln(8)
        _draw_footer(pdf)
            
    if bs_data is not None:
        pdf.add_page()
        _draw_header(pdf, "STATEMENT OF FINANCIAL POSITION (BALANCE SHEET)", subtitle, logo_bytes)
        _draw_statement_section(pdf, "Assets", bs_data["assets_df"], "Net_Dr", "TOTAL ASSETS", bs_data["total_assets"], highlight_total=True)
        
        pdf.set_fill_color(15, 23, 42)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Arial", "B", 9.5)
        pdf.cell(140, 8, " Equity", fill=True)
        pdf.cell(50, 8, "Amount (ZAR) ", align="R", fill=True)
        pdf.ln()
            
        pdf.set_font("Arial", "", 9)
        eq_df = bs_data["eq_df"]
        row_idx = 0
        if eq_df is not None and not eq_df.empty:
            for _, row in eq_df.iterrows():
                fill = row_idx % 2 == 1
                pdf.set_fill_color(248, 250, 252)
                pdf.set_text_color(30, 41, 59)
                pdf.cell(140, 6.5, f" {_clean(str(row['Account'])[:60])}", fill=fill)
                pdf.cell(50, 6.5, f"{row['Net_Cr']:,.2f} ", align="R", fill=fill)
                pdf.ln()
                row_idx += 1
        fill = row_idx % 2 == 1
        pdf.set_fill_color(248, 250, 252)
        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Arial", "I", 9)
        pdf.cell(140, 6.5, " Current Period Net Profit / (Loss)", fill=fill)
        pdf.cell(50, 6.5, f"{bs_data['net_profit']:,.2f} ", align="R", fill=fill)
        pdf.ln()
        
        pdf.set_fill_color(226, 232, 240)
        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Arial", "B", 9.5)
        pdf.cell(140, 7.5, " Total Equity", fill=True)
        pdf.cell(50, 7.5, f"R {bs_data['total_equity']:,.2f} ", align="R", fill=True)
        pdf.ln(10)
            
        _draw_statement_section(pdf, "Liabilities", bs_data["liab_df"], "Net_Cr", "Total Liabilities", bs_data["total_liabilities"])
            
        bs_diff = abs(bs_data["total_assets"] - bs_data["total_eq_and_liab"])
        bs_balanced = bs_diff < 0.01
        pdf.set_fill_color(209, 250, 229) if bs_balanced else pdf.set_fill_color(254, 243, 199)
        pdf.set_text_color(6, 95, 70) if bs_balanced else pdf.set_text_color(146, 64, 14)
        pdf.set_font("Arial", "B", 10.5)
        total_label = ("TOTAL EQUITY AND LIABILITIES" if bs_balanced else f"TOTAL EQUITY AND LIABILITIES (Variance: R {bs_diff:,.2f})")
        pdf.cell(140, 9.5, f" {total_label}", fill=True)
        pdf.cell(50, 9.5, f"R {bs_data['total_eq_and_liab']:,.2f}", align="R", fill=True)
        pdf.ln(8)
        
        #################################################################################################
        if is_data is not None:
            rev = is_data["total_revenue"]
            gm = (is_data["gross_profit"] / rev * 100) if rev > 0 else 0.0
            nm = (is_data["net_profit"] / rev * 100) if rev > 0 else 0.0
            roa = (is_data["net_profit"] / bs_data["total_assets"] * 100) if bs_data["total_assets"] > 0 else 0.0
            dte = (bs_data["total_liabilities"] / bs_data["total_equity"]) if bs_data["total_equity"] > 0 else 0.0
            
            gm_s, gm_c = ("Strong", (16, 185, 129)) if gm >= 40 else (("Moderate", (217, 119, 6)) if gm >= 20 else ("Low", (239, 68, 68)))
            nm_s, nm_c = ("Healthy", (16, 185, 129)) if nm >= 15 else (("Fair", (217, 119, 6)) if nm >= 5 else ("Tight / Loss", (239, 68, 68)))
            roa_s, roa_c = ("Efficient", (16, 185, 129)) if roa >= 10 else (("Moderate", (217, 119, 6)) if roa >= 5 else ("Low Return", (239, 68, 68)))
            dte_s, dte_c = ("Safe Leverage", (16, 185, 129)) if dte <= 1.0 else (("Moderate Debt", (217, 119, 6)) if dte <= 2.0 else ("High Leverage", (239, 68, 68)))
        
            ratios = [
                ("GROSS MARGIN", f"{gm:.1f}%", gm_s, gm_c),
                ("NET MARGIN", f"{nm:.1f}%", nm_s, nm_c),
                ("RETURN ON ASSETS", f"{roa:.1f}%", roa_s, roa_c),
                ("DEBT-TO-EQUITY", f"{dte:.2f} : 1", dte_s, dte_c),
            ]
            ry = pdf.get_y()
            for i, (r_label, r_val, r_status, r_color) in enumerate(ratios):
                rx = 10 + i * 48
                pdf.set_fill_color(248, 250, 252)
                pdf.set_draw_color(226, 232, 240)
                pdf.rect(rx, ry, 45, 18, "DF")
                pdf.set_fill_color(*r_color)
                pdf.rect(rx, ry, 1.5, 18, "F")
                
                pdf.set_xy(rx + 3, ry + 1.8)
                pdf.set_font("Arial", "B", 6.5)
                pdf.set_text_color(100, 116, 139)
                pdf.cell(40, 3.5, r_label)
                
                pdf.set_xy(rx + 3, ry + 6.5)
                pdf.set_font("Arial", "B", 9.5)
                pdf.set_text_color(15, 23, 42)
                pdf.cell(40, 5, r_val)
                
                pdf.set_xy(rx + 3, ry + 12.2)
                pdf.set_font("Arial", "B", 6.8)
                pdf.set_text_color(*r_color)
                pdf.cell(40, 4, r_status)
            pdf.set_y(ry + 20)
      
        _draw_footer(pdf)
   
    return pdf.output(dest='S').encode('latin-1')













