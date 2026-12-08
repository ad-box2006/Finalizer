import streamlit as st
import pandas as pd

#Income statement classifier: maps accounts to cost of sales, revenue, or operating expenses
def classify_income_account(account_name, account_code=""):
    name = str(account_name).lower()
    code = str(account_code).strip()
    
    #keyword lists for south african / ifrs income statement accounts
    cos_kw = [
        "cost of sales", "cost of goods", "purchases", "purchase returns",
        "opening stock", "closing stock", "carriage inwards", "freight in", "discount received"
    ]
    revenue_kw = [
        "sales", "sales returns", "credit notes", "revenue", "turnover",
        "fee income", "fees earned", "services rendered", "service income", "discount allowed",
        "interest received", "commission received", "other income", "rent received"
    ]  
    expense_kw = [
        "expense", "rent", "salaries", "wages", "water", "electricity", "telephone", "internet",       
        "insurance", "depreciation", "bank charges", "advertising", "marketing", "repairs",
        "maintenance", "stationery", "printing", "fuel", "travel", "audit fees", "accounting fees",
        "interest paid", "bad debts", "cleaning", "security", "subscriptions", "rates and taxes",
        "uif", "sdl", "wca", "tax", "taxation"
    ]
    
    bs_override_kw = ["prepaid", "accrued", "accumulated depreciation"]
    if any(k in name for k in bs_override_kw):
        return None
    #check cost of sales before revenue so cost of sales is not caught by sales
    if any(k in name for k in cos_kw):
        return "Cost of Sales"
    if any(k in name for k in revenue_kw):
        return "Revenue"
    if any(k in name for k in expense_kw):
        return "Operating Expenses"
 
    #fallback: classify by standard 4-digit sa chart of accounts prefix    
    if code and code.isdigit() and len(code) >= 4:
        prefix = int(code[0])
        if prefix == 1:
            return "Revenue"
        elif prefix == 2:
            return "Cost of Sales"
        elif prefix in (3, 4):
            return "Operating Expenses"
    return None
#calculator aggregates revenue, cost of sales, and expenses once per dataset
@st.cache_data(show_spinner=False)
def calculate_income_statement(classified_df):
    records = []
    for _, row in classified_df.iterrows():
        cat = row["Category"]
        if cat in ["Revenue", "Cost of Sales", "Operating Expenses"]:
            records.append({
                "Account": row["Account"],
                "Category": cat,
                "Net_Dr": row["Adjusted_Debit"] - row["Adjusted_Credit"],
                "Net_Cr": row["Adjusted_Credit"] - row["Adjusted_Debit"],
            })
    stmt_df = pd.DataFrame(records)
    empty = pd.DataFrame(columns=["Account", "Net_Dr", "Net_Cr"])
    if stmt_df.empty:
        return {
            "rev_df": empty,
            "cos_df": empty,
            "exp_df": empty,
            "total_revenue": 0.0,
            "total_cos": 0.0,
            "gross_profit": 0.0,
            "total_expenses": 0.0,
            "net_profit": 0.0,
        }
    
    #group balances by account name within each section
    rev_df = stmt_df[stmt_df["Category"] == "Revenue"].groupby("Account", as_index=False)["Net_Cr"].sum()
    cos_df = stmt_df[stmt_df["Category"] == "Cost of Sales"].groupby("Account", as_index=False)["Net_Dr"].sum()
    exp_df = stmt_df[stmt_df["Category"] == "Operating Expenses"].groupby("Account", as_index=False)["Net_Dr"].sum()
    #calculate gross profit and net profit
    total_revenue = rev_df["Net_Cr"].sum() if not rev_df.empty else 0.0
    total_cos = cos_df["Net_Dr"].sum() if not cos_df.empty else 0.0
    gross_profit = total_revenue - total_cos
    total_expenses = exp_df["Net_Dr"].sum() if not exp_df.empty else 0.0
    net_profit = gross_profit - total_expenses
    
    return {
        "rev_df": rev_df,
        "cos_df": cos_df,
        "exp_df": exp_df,
        "total_revenue": total_revenue,
        "total_cos": total_cos,
        "gross_profit": gross_profit,
        "total_expenses": total_expenses,
        "net_profit": net_profit,
    }

def render_income_statement_ui(is_data):
    st.markdown('<div class="statement-box">', unsafe_allow_html=True)
    st.markdown("### Statement of Profit or Loss (Income Statement)")
    
    st.markdown("**Revenue**")
    if not is_data["rev_df"].empty:
        rev_display = is_data["rev_df"].rename(columns={"Net_Cr": "Amount (ZAR)"})
        st.dataframe(rev_display.style.format({"Amount (ZAR)": "R {:,.2f}"}), hide_index=True)
    st.markdown(f"**Total Revenue:** R {is_data['total_revenue']:,.2f}")
    
    st.markdown("**Cost of Sales**")
    if not is_data["cos_df"].empty:
        cos_display = is_data["cos_df"].rename(columns={"Net_Dr": "Amount (ZAR)"})
        st.dataframe(cos_display.style.format({"Amount (ZAR)": "R {:,.2f}"}), hide_index=True)
    st.info(f"**GROSS PROFIT:** R {is_data['gross_profit']:,.2f}")
    
    st.markdown("**Operating Expenses**")
    if not is_data["exp_df"].empty:
        exp_display = is_data["exp_df"].rename(columns={"Net_Dr": "Amount (ZAR)"})
        st.dataframe(exp_display.style.format({"Amount (ZAR)": "R {:,.2f}"}), hide_index=True)
    st.markdown(f"**Total Operating Expenses:** R {is_data['total_expenses']:,.2f}")
    
    st.markdown("---")
    if is_data["net_profit"] >= 0:
        st.success(f"**NET PROFIT FOR THE PERIOD: R {is_data['net_profit']:,.2f}**")
    else:
        st.error(f"**NET LOSS FOR THE PERIOD: R {is_data['net_profit']:,.2f}**")
    st.markdown("</div>", unsafe_allow_html=True)
    
    
        
        
        
        
        
        
        


    
    
        