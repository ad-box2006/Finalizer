import streamlit as st
from io import BytesIO
import pandas as pd
import logging
from fpdf import FPDF
import re
import io
import balance_sheet
import income_statement
import pdf_generator
import paywall

# 1. Cached File Loader: Reads uploaded CSV or Excel files and caches them in memory to make the app faster
@st.cache_data(show_spinner=False)
def load_trial_balance_file(file_bytes, file_name):
    try:
        if file_name.lower().endswith('.csv'):
            df_raw = pd.read_csv(BytesIO(file_bytes), header=None)
            sheet_name = None
        else:
            xls = pd.ExcelFile(BytesIO(file_bytes))
            sheet_name = xls.sheet_names[0]
            df_raw = pd.read_excel(BytesIO(file_bytes), sheet_name=sheet_name, header=None)
        return df_raw, sheet_name
    except Exception as e:
        return None, str(e)
    
#Clean numbers: Removes currency symbols, commas, and handles negative values in brackets (e.g., "(1,000)" -> -1000.0)
def clean_number(value_str):
    if pd.isna(value_str):
        return 0.0
    if isinstance(value_str, (int, float)):
        return float(value_str)
    value_str = str(value_str).strip()
    if value_str.startswith("(") and value_str.endswith(")"):
        value_str = "-" + value_str[1:-1]
    value_str = re.sub(r"[,\s$R]", "", value_str)
    try:
        return float(value_str)
    except Exception:
        return 0.0

#Guard Check: catches if someone mistakenly uploads a balance sheet file instead of a trial balance
def validate_trial_balance_structure(df):
    """Detects if the user accidentally uploaded a trial balance into the balance sheet tab."""
    text_content = df.to_string().lower()
    trial_balance_markers = ["unadjusted debit", "adjustments debit", "trial balance worksheet", "adjusted debit"]
    if "current assets" in text_content and "unadjusted debit" not in text_content and "debit" not in text_content:
        return False, " **Document Type Mismatch:** This appears to be a Balance sheet, but you are in the Trial Balance section. Please switch to the Balance Sheet section."
    return True, ""    
#Manages firm branding, PDF logo upload, and saved client presets
def sidebar_profiles():
    
    st.session_state.setdefault("firm_profile", {"firm_name": "", "preparer_name": "", "logo_bytes": None})
    st.session_state.setdefault("saved_clients", {})
    
    st.sidebar.markdown("---")
    st.sidebar.markdown("### Report Name Branding (ZAR)")
    
    firm_name = st.sidebar.text_input("Accounting Firm Name", value=st.session_state.firm_profile["firm_name"], placeholder="e.g. Mid-tier & global networks Inc.",)
    preparer_name = st.sidebar.text_input("Preparer Name", value=st.session_state.firm_profile["preparer_name"], placeholder="e.g. T.Mokoena CA(SA)",)
    logo_file = st.sidebar.file_uploader("Firm Logo (PNG / JPG)", type=["png", "jpg", "jpeg"], key="firm_logo_uploader")
    
    if logo_file is not None:
        st.session_state.firm_profile["logo_bytes"] = logo_file.getvalue()
        st.sidebar.caption(f"Logo attached for PDF: {logo_file.name}")
        
    if st.sidebar.button("Save Firm Profile"):
        st.session_state.firm_profile.update({"firm_name": firm_name.strip(), "preparer_name": preparer_name.strip()})
        paywall.save_user_workspace(firm_name.strip(), preparer_name.strip(), st.session_state.saved_clients)
        st.sidebar.success("Firm profile saved!")
        
    client_keys = ["+ New Client"] + list(st.session_state.saved_clients.keys())
    selected = st.sidebar.selectbox("Saved Clients", client_keys)
    preset = st.session_state.saved_clients.get(selected, {"name": "", "entity": "(Pty) Ltd"})
    client_name = st.sidebar.text_input("Client Company Name", value=preset["name"], placeholder="e.g. Tshwane Logistics",)
    entities = ["(Pty) Ltd", "CC", "Inc.", "Sole Prop", "Trust"]
    entity_type = st.sidebar.selectbox("Legal Entity Type", entities, index=entities.index(preset["entity"]))
    
    if st.sidebar.button("Save Client Profile") and client_name.strip():
        key = f"{client_name.strip()} {entity_type}"
        st.session_state.saved_clients[key] = {"name": client_name.strip(), "entity": entity_type}
        paywall.save_user_workspace(firm_name.strip(), preparer_name.strip(), st.session_state.saved_clients)
        st.sidebar.success(f"Saved {key}")
    return firm_name.strip(), preparer_name.strip(), client_name.strip(), entity_type, st.session_state.firm_profile["logo_bytes"] 

#Main trial balance ui: handles file upload, parsing, validation, financial statements, and downloads
def trial_balance_ui():
    firm_name, preparer_name, client_name, entity_type, logo_bytes = sidebar_profiles()
        
    uploaded_file = st.file_uploader("Upload your trial balance file", type=["csv", "xlsx", "xls"], key="tb_uploader")
    
    use_sample = st.button("Try with sample data")
    if use_sample:
        file_path = "Trial-Balance-Worksheet-Template-1-1.xlsx"
        with open(file_path, "rb") as f:
            file_bytes = f.read()
            
        file_name = file_path
        file_size = len(file_bytes)
    elif uploaded_file:
        file_bytes = uploaded_file.read()
        file_name = uploaded_file.name
        file_size = uploaded_file.size
    else:        
        st.info("Please upload a trial balance file (CSV or Excel)\nor click **Try with sample data**.")
        return
    
    if file_size > 10 * 1024 * 1024:
        st.error("file exceeds 10mb limit. Please upload a smaller document.")
        return
    
    with st.spinner("Processing file..."):
        
        df_raw, sheet_name = load_trial_balance_file(file_bytes, file_name)
        
        if df_raw is None:
            st.error(f"Failed to read file: {sheet_name}")
            return
        if df_raw.empty:
            st.warning("Uploaded file is empty.")
            return
        
        is_valid, error_msg = validate_trial_balance_structure(df_raw)
        if not is_valid:
            st.error(error_msg)
            return
        
        #Find where table header row starts        
        header_row_idx = 0
        for idx, row in df_raw.head(100).iterrows():
            row_str = " ".join([str(val) for val in row.values if pd.notna(val)]).lower()
            if ('debit' in row_str or 'dr' in row_str) and ('credit' in row_str or 'cr' in row_str or 'account' in row_str):
                header_row_idx = idx
                break
        try:
            if file_name.lower().endswith(".csv"):
                df = pd.read_csv(BytesIO(file_bytes), skiprows=header_row_idx)
            else:
                df = pd.read_excel(BytesIO(file_bytes), sheet_name=sheet_name, skiprows=header_row_idx)
        except Exception as e:
            st.error(f"Failed to parse file structure: {e}")
            return
        df.columns = df.columns.astype(str).str.strip()
        
        # Detect relevant columns including adjustments and adjusted balances
        def detect_cols(df):
            cols = {str(col).lower().strip(): col for col in df.columns}
            def find_col(targets):
                for name in targets:
                    if name in cols:
                        return cols[name]
                for name in targets:
                    for c in cols:
                        if name in c or c in name:
                            return cols[c]
                return None
            return {
                "account_code": find_col(["account code", "code", "acc code", "acc no", "account no"]), 
                "account": find_col(["account name", "account description", "description", "name", "account"]),
                "unadj_debit": find_col(["unadjusted debit", "unadj debit", "debit", "dr"]),
                "unadj_credit": find_col(["unadjusted credit", "unadj credit", "credit", "cr"]),
                "adj_debit": find_col(["adjustments debit", "adj debit"]),
                "adj_credit": find_col(["adjustments credit", "adj credit"]),     
                "adj_bal_debit": find_col(["adjusted debit", "final debit"]),
                "adj_bal_credit": find_col(["adjusted credit", "final credit"]),
            }
                
        cols = detect_cols(df)
        clean_col = lambda c: df[c].apply(clean_number) if c else pd.Series([0.0] * len(df))       
        df["Unadj_Debit"] = clean_col(cols["unadj_debit"])
        df["Unadj_Credit"] = clean_col(cols["unadj_credit"])
        df["Adj_Debit"] = clean_col(cols["adj_debit"])
        df["Adj_Credit"] = clean_col(cols["adj_credit"])
        df["AdjBal_Debit"] = clean_col(cols["adj_bal_debit"])
        df["AdjBal_Credit"] = clean_col(cols["adj_bal_credit"])
                
        # Use adjusted balances if available, else calculate from unadjusted + adjustments
        if cols["adj_bal_debit"] and cols["adj_bal_credit"]:
            df["Adjusted_Debit"] = df["AdjBal_Debit"]
            df["Adjusted_Credit"] = df["AdjBal_Credit"]
        elif cols["adj_debit"] or cols["adj_credit"]:
            df["Adjusted_Debit"] = df["Unadj_Debit"] + df["Adj_Debit"]
            df["Adjusted_Credit"] = df["Unadj_Credit"] + df["Adj_Credit"]
        else:
            df["Adjusted_Debit"] = df["Unadj_Debit"]
            df["Adjusted_Credit"] = df["Unadj_Credit"]
        
        #Flag rows with balances but missing account names so zero data is lost
        account_col = cols["account"] or "Account Name"
        if cols["account"] is None:
            df[account_col] = "[UNMAPPED / MISSING ACCOUNT NAME]"
        df[account_col] = df[account_col].apply(
            lambda x: "[UNMAPPED / MISSING ACCOUNT NAME]" if pd.isna(x) or str(x).strip().strip() == "" else str(x).strip()
        )
        code_col = cols["account_code"]
        df["Account_Code_Clean"] = df[code_col].fillna("").astype(str).str.strip() if code_col else ""
        
        #Remove completetly blank rows and existing total/subtotal rows
        has_values = (df["Adjusted_Debit"] != 0) | (df["Adjusted_Credit"] != 0)
        df = df[has_values | (df[account_col] != "[UNMAPPED / MISSING ACCOUNT NAME]")].copy()
        subtotal_keywords = [
            "total", "totals", "subtotal", "sub-total", "balance carried forward",
            "b/f", "c/f", "summary", "grand total", "net income", "profit/(loss)", "status", "tip", "difference",
            "profit/(loss)", "status", "tip", "difference"
        ]
        def is_invalid_row(val):
            val_str = str(val).lower().strip()
            return pd.isna(val) or any(kw == val_str or kw in val_str for kw in subtotal_keywords) or (
                bool(re.match(r"^[\-*\=_\s]+.*[\-*\=_\s]+$", val_str)) and len(val_str) > 3
            )
        
        df_clean = df[~df[account_col].apply(is_invalid_row)].copy()
        neg_debits = df_clean[df_clean["Adjusted_Debit"] < 0]
        neg_credits = df_clean[df_clean["Adjusted_Credit"] < 0]
        zero_balances = df_clean[(df_clean["Adjusted_Debit"] == 0) & (df_clean["Adjusted_Credit"] == 0)]
        unmapped_rows = df_clean[df_clean[account_col] == "[UNMAPPED / MISSING ACCOUNT NAME]"]
                
        # Totals and validation
        total_debits = df_clean["Adjusted_Debit"].sum()
        total_credits = df_clean["Adjusted_Credit"].sum()
        difference = total_debits - total_credits
        debit_credit_ratio = (total_debits / total_credits) if total_credits > 0 else 0.0
        is_balanced = abs(difference) < 0.01
        
        #group accounts together for the summary table breakdown
        df_clean["Net_Balance"] = df_clean["Adjusted_Debit"] - df_clean["Adjusted_Credit"]
        summary_df = df_clean.groupby(account_col, as_index=False).agg({
            "Adjusted_Debit": "sum",
            "Adjusted_Credit": "sum",
            "Net_Balance": "sum"
        })
        summary_df.columns = ["Account Name", "Adjusted Debit", "Adjusted Credit", "Net Balance"]
        
        #Classify accounts and calculate income statement and balance sheet figures
        df_clean["Category"] = df_clean.apply(
            lambda r: balance_sheet.classify_bs_account(r[account_col], r["Account_Code_Clean"], r["Net_Balance"]),
            axis=1,
        )
        classified_df = pd.DataFrame({
            "Account": df_clean[account_col],
            "Category": df_clean["Category"],
            "Adjusted_Debit": df_clean["Adjusted_Debit"],
            "Adjusted_Credit": df_clean["Adjusted_Credit"],
        })
        is_data = income_statement.calculate_income_statement(classified_df)
        bs_data = balance_sheet.calculate_balance_sheet(classified_df, is_data["net_profit"])
        #Display top kpi summary cards
        m1, m2, m3 = st.columns(3)
        m1.markdown(f'<div class="metric-card"><div class="metric-label">Adjusted Debits</div><div class="metric-value">R {total_debits:,.2f}</div></div>', unsafe_allow_html=True)
        m2.markdown(f'<div class="metric-card"><div class="metric-label">Adjusted Credits</div><div class="metric-value">R {total_credits:,.2f}</div></div>', unsafe_allow_html=True)
        m3.markdown(f'<div class="metric-card"><div class="metric-label">Difference (Ratio: {debit_credit_ratio:,.2f})</div><div class="metric-value">R {difference:,.2f}</div></div>', unsafe_allow_html=True) 
        
        #Display trial balance table and audit exception warnings
        st.markdown('<div class="statement-box">', unsafe_allow_html=True)
        st.markdown("### Trial Balance (Adjusted)")
        
        if not unmapped_rows.empty:
            st.error(f" **Audit Exception Alert:** Found {len(unmapped_rows)} row(s) with valid balances but missing Account Description. Flagged as '[UNMAPPED / MISSING ACCOUNT NAME]' to preserve zero data loss.")
        if not neg_debits.empty:
            st.warning(f"Found {len(neg_debits)} adjusted debit entries with negative values.")
        if not neg_credits.empty:
            st.warning(f"Found {len(neg_credits)} adjusted credit entries with negative values.")
        if not zero_balances.empty:
            st.warning(f"Found {len(zero_balances)} adjusted entries with zero debit and credit.")
            
        def highlight_large(val):
            return "background-color: #3b1d2a; color: #fca5a5" if isinstance(val, (int, float)) and abs(val) > 100000 else ""
        
        st.dataframe(
            summary_df.style.map(highlight_large).format(
                {"Adjusted Debit": "R {:,.2f}", "Adjusted Credit": "R {:,.2f}", "Net Balance": "R {:,.2f}"}
            ),
            use_container_width=True,
            hide_index=True,
        )
        
        st.markdown("---")   
        if is_balanced:
            st.success(f"**ADJUSTED TRIAL BALANCE IS BALANCED: R {total_debits:,.2f}**")
        else:
            st.error(f"**ADJUSTED TRIAL BALANCE IS OUT OF BALANCE (Difference: R {difference:,.2f})**")
        st.markdown("</div>", unsafe_allow_html=True)
        
        #Render income statement and balance sheet figures
        income_statement.render_income_statement_ui(is_data)
        balance_sheet.render_balance_sheet_ui(bs_data)
        
        ############################################3
        rev = is_data["total_revenue"]
        gross_margin = (is_data["gross_profit"] / rev * 100) if rev > 0 else 0.0
        net_margin = (is_data["net_profit"] / rev * 100) if rev > 0 else 0.0
        roa = (is_data["net_profit"] / bs_data["total_assets"] * 100) if bs_data["total_assets"] > 0 else 0.0
        debt_to_equity = (bs_data["total_liabilities"] / bs_data["total_equity"]) if bs_data["total_equity"] > 0 else 0.0
        
        gm_status, gm_col = ("Strong", "#10b981") if gross_margin >= 40 else (("Moderate", "#f59e0b") if gross_margin >= 20 else ("Low", "#ef4444"))
        nm_status, nm_col = ("Healthy", "#10b981") if net_margin >= 15 else (("Fair", "#f59e0b") if net_margin >= 5 else ("Tight / Loss", "#ef4444"))
        roa_status, roa_col = ("Efficient", "#10b981") if roa >= 10 else (("Moderate", "#f59e0b") if roa >= 5 else ("Low Return", "#ef4444"))
        dte_status, dte_col = ("Safe Leverage", "#10b981") if debt_to_equity <= 1.0 else (("Moderate Debt", "#f59e0b") if debt_to_equity <= 2.0 else ("High Leverage", "#ef4444"))
        
        
        st.markdown("### Key Financial Ratios")
        r1, r2, r3, r4 = st.columns(4)
        r1.markdown(f'<div class="metric-card" style="border-left-color:{gm_col}"><div class="metric-label">Gross Margin</div><div class="metric-value">{gross_margin:.1f}%</div><div style="font-size:0.75rem;color:{gm_col};font-weight:600;margin-top:0.2rem;">{gm_status}</div></div>', unsafe_allow_html=True)
        r2.markdown(f'<div class="metric-card" style="border-left-color:{nm_col}"><div class="metric-label">Net Profit Margin</div><div class="metric-value">{net_margin:.1f}%</div><div style="font-size:0.75rem;color:{nm_col};font-weight:600;margin-top:0.2rem;">{nm_status}</div></div>', unsafe_allow_html=True)
        r3.markdown(f'<div class="metric-card" style="border-left-color:{roa_col}"><div class="metric-label">Return on Assets</div><div class="metric-value">{roa:.1f}%</div><div style="font-size:0.75rem;color:{roa_col};font-weight:600;margin-top:0.2rem;">{roa_status}</div></div>', unsafe_allow_html=True)
        r4.markdown(f'<div class="metric-card" style="border-left-color:{dte_col}"><div class="metric-label">Debt-To-Equity</div><div class="metric-value">{debt_to_equity:.2f} : 1</div><div style="font-size:0.75rem;color:{dte_col};font-weight:600;margin-top:0.2rem;">{dte_status}</div></div>', unsafe_allow_html=True)
        
        with st.expander("Raw Trial Balance Data (Parsed & Filtered)"):
            st.dataframe(df_clean, use_container_width=True, hide_index=True)
    
        # prepare data for downloading cleaned files
        to_download = df_clean[[account_col, "Adjusted_Debit", "Adjusted_Credit"]].copy()
        to_download.columns = ["Account", "Adjusted_Debit", "Adjusted_Credit"]
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            to_download.to_excel(writer, index=False, sheet_name="Cleaned Trial Balance")
        excel_data = output.getvalue()
        
        #download buttons for both excel and pdf audit report
        st.caption(f"free_used: {st.session_state.get('free_used')}, paid_credits: {st.session_state.get('paid_credits')}")
        status = paywall.get_user_status()
        if not status["can_download"]:
            paywall.render_paywall_modal(key_prefix="tb_limit")
        else:
            if status["paid_left"] == 0:
                st.info(f"Free Trial Mode: **{status['free_left']} of 3** unbranded downloads remaining.")
             
            col1, col2 = st.columns(2)
            with col1:
                st.download_button(
                    label="Download Cleaned Trial Balance (Excel)",
                    data=output.getvalue(),
                    file_name="cleaned_trial_balance.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    on_click=paywall.consume_download_credit,
                    args=("Excel Trial Balance",),
                    key="dl_excel_btn"
                )
            with col2:
                pdf_bytes = pdf_generator.generate_pdf_report(total_debits, total_credits, difference, is_balanced, firm_name, summary_df, preparer_name, client_name, entity_type, logo_bytes, is_data=is_data, bs_data=bs_data)
                st.download_button(
                    label="Download PDF Audit Report",
                    data=pdf_bytes,
                    file_name="audit_report.pdf",
                    mime="application/pdf",
                    on_click=paywall.consume_download_credit,
                    args=("PDF Audit Report",),
                    key="dl_pdf_btn"
                )
if __name__ == "__main__":
    trial_balance_ui()
    
    
    
    
    
    
    
    
    
    
    
    
