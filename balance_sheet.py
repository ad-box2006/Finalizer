import streamlit as st
import pandas as pd
import income_statement
#Account classifier maps accounts to income statement or balance sheet categories
def classify_bs_account(account_name, account_code="", net_dr=0.0):
    #first checks if the account belongs on the income statement
    income_cat = income_statement.classify_income_account(account_name, account_code)
    if income_cat is not None:
        return income_cat
    name = str(account_name).lower()
    code = str(account_code).strip()
    
    #Classify by standard 4-digit SA chart of accounts code prefix
    if code and code.isdigit() and len(code) >= 4:
        prefix = int(code[0])
        if prefix == 5:
            return "Equity"
        elif prefix == 6:
            return "Liabilities"
        elif prefix in (7, 8, 9):
            return "Assets"
        
    #keyword lists for south african balance sheet accounts    
    equity_kw = [
        "capital", "share capital", "retained", "accumulated profit", "accumulated loss",
        "drawings", "dividends", "reserves", "owner", "members contribution", "members loan"
    ]
    asset_kw = [
        "bank", "cash", "petty cash", "debtors", "receivable", "trading stock", "inventory",
        "equipment", "vehicles", "motor", "machinery", "land", "buildings", "property",
        "computer", "furniture", "fittings", "prepaid", "prepayments", "investment",
        "fixed deposit", "vat input", "goodwill", "intangible", "accumulated depreciation",
        "loan receivable", "deposits paid"
    ]
    liability_kw = [
        "payable", "creditors", "loan", "mortgage", "overdraft", "vat output", "vat control",
        "sars", "paye", "uif", "sdl", "accrued", "provision", "unearned", "credit card", "instalment sale",
        "lease liability"
    ]
   
    #Check equity before liabilities so 'capital' matches equity first
    if any(k in name for k in equity_kw):
        return "Equity"
    if any(k in name for k in asset_kw):
        return "Assets"
    if any(k in name for k in liability_kw):
        return "Liabilities"
    #fallback based on dedit + or credit - balance sign   
    return "Assets" if net_dr >= 0 else "Liabilities"

#balance sheet calculator: aggregates assets, equity (with net profit), and liabilities once per dataset
@st.cache_data(show_spinner=False)
def calculate_balance_sheet(classified_df, net_profit):
    records = []
    for _, row in classified_df.iterrows():
        cat = row["Category"]
        if cat in ["Assets", "Equity", "Liabilities"]:
            records.append({
                "Account": row["Account"],
                "Category": cat,
                "Net_Dr": row["Adjusted_Debit"] - row["Adjusted_Credit"],
                "Net_Cr": row["Adjusted_Credit"] - row["Adjusted_Debit"],
            }) 
        
    stmt_df = pd.DataFrame(records)
    empty = pd.DataFrame(columns=["Account", "Net_Dr", "Net_Cr"])
    if stmt_df.empty:
        assets_df, liab_df, eq_df = empty, empty, empty
    else:  
        assets_df = stmt_df[stmt_df["Category"] == "Assets"].groupby("Account", as_index=False)["Net_Dr"].sum()
        liab_df = stmt_df[stmt_df["Category"] == "Liabilities"].groupby("Account", as_index=False)["Net_Cr"].sum()
        eq_df = stmt_df[stmt_df["Category"] == "Equity"].groupby("Account", as_index=False)["Net_Cr"].sum()
    
    #calculate totals and roll current period net profit into total equity
    total_assets = assets_df["Net_Dr"].sum() if not assets_df.empty else 0.0
    total_liabilities = liab_df["Net_Cr"].sum() if not liab_df.empty else 0.0
    base_equity = eq_df["Net_Cr"].sum() if not eq_df.empty else 0.0
    total_equity = base_equity + net_profit
    total_eq_and_liab = total_equity + total_liabilities
    
    return {
        "assets_df": assets_df,
        "liab_df": liab_df,
        "eq_df": eq_df,
        "total_equity": total_equity,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "base_equity": base_equity,
        "net_profit": net_profit,
        "total_eq_and_liab": total_eq_and_liab,
    }
def render_balance_sheet_ui(bs_data):
    st.markdown('<div class="statement-box">', unsafe_allow_html=True)
    st.markdown("### Statement of Financial Position (Balance Sheet)")
    
    st.markdown("**Assets**")
    if not bs_data["assets_df"].empty:
        assets_display = bs_data["assets_df"].rename(columns={"Net_Dr": "Amount (ZAR)"})
        st.dataframe(assets_display.style.format({"Amount (ZAR)": "R {:,.2f}"}), hide_index=True)
    st.markdown(f"**Total Assets:** R {bs_data['total_assets']:,.2f}")
    
    st.markdown("**Equity**")
    if not bs_data["eq_df"].empty:
        eq_display = bs_data["eq_df"].rename(columns={"Net_Cr": "Amount (ZAR)"})
        st.dataframe(eq_display.style.format({"Amount (ZAR)": "R {:,.2f}"}), hide_index=True)
    st.markdown(f"*Current Period Net Profit/(Loss):* R {bs_data['net_profit']:,.2f}")
    st.markdown(f"**Total Equity:** R {bs_data['total_equity']:,.2f}")
    
    st.markdown("**Liabilities**")
    if not bs_data["liab_df"].empty:
        liab_display = bs_data["liab_df"].rename(columns={"Net_Cr": "Amount (ZAR)"})
        st.dataframe(liab_display.style.format({"Amount (ZAR)": "R {:,.2f}"}), hide_index=True)
    st.markdown(f"**Total Liabilities:** R {bs_data['total_liabilities']:,.2f}")
    
    st.markdown("---")
    bs_diff = abs(bs_data["total_assets"] - bs_data["total_eq_and_liab"])
    if bs_diff < 0.01:
        st.success(f"**TOTAL EQUITY AND LIABILITIES: R {bs_data['total_eq_and_liab']:,.2f}**")
    else:
        st.warning(f"**TOTAL EQUITY AND LIABILITIES: R {bs_data['total_eq_and_liab']:,.2f}** (Variance: R {bs_diff:,.2f})")
    st.markdown("</div>", unsafe_allow_html=True)
    
    
        
        
        
        
        
        
                
        
        
        
        
        
        
        
        
        
        
        
        
        
        
        