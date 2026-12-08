import trial_balance
import streamlit as st
from io import BytesIO
import time
import requests
import logging
from datetime import datetime, timezone
import income_statement
import balance_sheet
import pdf_generator
import paywall

logging.basicConfig(level=logging.INFO)
st.set_page_config(
    page_title="Finalizer | SA Trial Balance Analyzer",
    page_icon="asset.jpg",
    layout="wide",
    initial_sidebar_state="expanded"
)

def inject_styles():
    st.markdown("""
        <style>
        .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], .main { background: #0b1220; color: #e5eef8 !important; }
        #MainMenu, footer {visibility: hidden; }
        
        section[data-testid="stSidebar"] {
            background: #0f172a !important;
            border-right: 1px solid #1f2a44 !important;
        }
        
        section[data-testid="stSidebar"] * { color: #e5eef8 !important; }
        
        .stButton > button, div.stFormSubmitButton > button, button[kind="primary"], button[kind="secondary"] {
            border-radius: 10px;
            border: 1px solid #24324f !important;
            background: #172033 !important;
            color: #e5eef8 !important;
            width: 100%;
        }
        .stButton > button:hover, div.stFormSubmitButton > button:hover {
            background: #22314f;
            border-color: #35507a;
            color: #ffffff !important;
        }
        div[data-testid="stSidebar"] .stButton > button {
            background: #111827;
        }
        input, textarea, section[data-testid="stSidebar"], div[data-baseweb="select"] > div {
            background-color: #111827 !important;
            color: #e5eef8 !important;
        }
        div[data-testid="stFileUploader"] section {
            background-color: #0F172A !important;
            border: 1px dashed #35507a !important;
            border-radius: 12px !important;
        } 
        .block-container {
            padding-top: 8rem;
            padding-bottom: 4rem;
            max-width: 900px;
            margin: 0 auto;
        }
        .title {
            font-size: 2.1rem;
            font-weight: 800;
            letter-spacing: -0.04rem;
            margin: 0 0 0.2rem 0;
            color: #ffffff;
        }
        .subtitle {
            font-size: 0.98rem;
            margin: 0 0 1.6rem 0;
            color: #a7b4c7;
        }
        .metric-card {
            background: #0f172a;
            padding: 1.1rem 1.3rem;
            border-radius: 10px;
            border: 1px solid #1f2a44;
            border-left: 4px solid #3b82f6;
        }
        .metric-label {
            font-size: 0.78rem;
            text-transform: uppercase;
            letter-spacing: 0.05rem;
            color: #94a3b8;
            font-weight: 600;
        }
        .metric-value {
            font-size: 1.35rem;
            font-weight: 700;
            color: #f8fafc;
            margin-top: 0.25rem;
        }
        .statement-box {
            background: #0f172a;
            padding: 1.4rem;
            border-radius: 12px;
            border: 1px solid #1f2a44;
            margin-top: 1rem;
        }
        button, summary {
            border-radius: 10px !important;
            border: 1px solid #24324f !important;
            background-color: #172033 !important;
            color: #e5eef8 !important;
        }
        button:hover, summary:hover {
            border-color: #22314f !important;
            background-color: #35507a !important;
            color: #ffffff !important;
        }
        div[data-testid="stLinkButton"] a,
        section[data-testid="stSidebar"] div[data-testid="stLinkButton"] a {
            border-radius: 10px !important;
            border: 1px solid #35507a !important;
            background-color: blue !important;
            color: #e5eef8 !important;
            text-decoration: none !important;
        }
        div[data-testid="stLinkButton"] a:hover,
        section[data-testid="stSidebar"] div[data-testid="stLinkButton"] a:hover {
            border-color: #60a5fa !important;
            background-color: blue !important;
            color: #ffffff !important;
        }
        div[data-testid="stAlert"],
        section[data-testid="stSidebar"] div[data-testid="stAlert"] {
            background-color: #172033 !important;
            border: 1px solid #35507a !important;
            border-radius: 10px !important;
            color: #e5eef8 !important;
        }
        div[data-testid="stAlert"] *,
        section[data-testid="stSidebar"] div[data-testid="stAlert"] * {
            color: #e5eef8 !important;
            background-color: transparent !important;
        }

        </style>
    """, unsafe_allow_html=True)

############################################################################################                    
#Displays data privacy assurances in the sidebar
def privacy_and_data_control_ui():
    st.sidebar.markdown("### Privacy & Data Control")
    st.sidebar.info("""
    - Trial Balance sheets are processed locally and not stored permanently.
    - Data is encrypted and never used to train public AI models.
    """)
    st.markdown("[Privacy policy](#) | [Terms of Service](#)")
#_______________________________________________________________________________________________
def sidebar_paywall_ui(status: dict):
    paywall._init_state()
    free_left = status.get("free_left", 0)
    paid_left = status.get("paid_left", 0)
    total_left = free_left + paid_left
    label_text = f"{total_left} {'use' if total_left == 1 else 'uses'} left"
    with st.sidebar:
        st.markdown("---")
        st.markdown("### Credits & Vouchers")
        if status["can_download"]:
            st.info(f"**{label_text}** ({free_left} free, {paid_left} paid)")
        else:
            st.warning(f"**0 uses left** - Free download limit reached. Top up via PayFast or redeem a voucher.")
        st.info("Note: our PayFast account is still under verification so payments are currently on hold\nusers have 3 downloads to test drive.")
        
        email_in = st.text_input(
            "Account Email (saves credits across restarts)",
            value=st.session_state.user_email,
            placeholder="you@firm.co.za",
            key=f"app_sidebar_email",
        )
        if email_in.strip().lower() != st.session_state.user_email and "@" in email_in:
            paywall._sync_from_sheet(email_in)
            st.rerun()
        
        st.link_button("5 Credits — R300", paywall._payfast_url("pack_5"), use_container_width=True)
        st.link_button("50 Credits — R650", paywall._payfast_url("pack_50"), use_container_width=True)
        
        promo_codes = {
            str(k).strip().upper(): int(v)
            for k, v in st.secrets.get("PROMO_CODES", {}).items()
        }
        if promo_codes:
            with st.form(f"app_sidebar_voucher_form", clear_on_submit=True):
                code_input = st.text_input("Have a voucher code?", placeholder="FIN-84K2M")
                apply_btn = st.form_submit_button("Redeem Voucher")
                if apply_btn:
                    code = code_input.strip().upper()
                    if not st.session_state.user_email:
                        st.warning("Enter your Account Email above first so your credits are saved.")

                    elif not code:
                        st.warning("Enter a Voucher code first.")
                    elif code in st.session_state.redeemed_codes:
                        st.error("This voucher code has already been redeemed.")
                    elif code in promo_codes:
                        credits = promo_codes[code]
                        st.session_state.redeemed_codes.add(code)
                        st.session_state.paid_credits += credits
                        paywall._persist_current_user()
                        st.success(f"Voucher applied! Added {credits} credits.")
                        st.rerun()
                    else:
                        st.error("Invalid voucher code.")    
    
    
    
#Renders a beta feedback form in the sidebar connected to formspree    
def feedback_sidebar_ui():
    st.sidebar.markdown("---")
    st.sidebar.markdown("### Beta Feedback & Leads")
    
    with st.sidebar.form("feedback_form", clear_on_submit=True):
        user_email = st.text_input("Your Email (for beta updates):", placeholder="accountant@firm.co.za")
        feedback_text = st.text_area("Thoughts, feature request, or bug reports?", placeholder="What would make month-end faster for you?")
        submitted = st.form_submit_button("Send Feedback")
        
        if submitted:
            #Block empty submissions
            if not feedback_text.strip() and not user_email.strip():
                st.warning("Please enter your email or feedback first.")
            else:
                formspree_url = "https://formspree.io/f/xzedgjev"
                valid_email = user_email if user_email and "@" in user_email else "beta_user@finalizer.co.za"
                payload = {
                    "user": str(st.session_state.get("current_user", "anonymous")),
                    "email": valid_email,
                    "original_input_email": user_email if user_email else "None provided",
                    "comment": feedback_text   
                }
                headers = {"Accept": "application/json"}
                try:
                    response = requests.post(formspree_url, data=payload, headers=headers, timeout=8)
                    if response.status_code == 200:
                        st.success("Thank You! Feedback sent successfully.")
                    else:
                        st.error(f"Formspree error ({response.status_code}): {response.text}")
                except Exception as e:
                    st.error(f"Detailed error: {e}")
                    logging.error(f"Email dispatch error: {e}", exc_info=True)
                    

#Renders the main page header and launches the trial balance analyzer
def main_app_ui():
    inject_styles()
    st.markdown('<div class="title">Finalizer</div>', unsafe_allow_html=True)
    st.markdown('<div class="subtitle">SA Financial Statement and Audit Suite (ZAR)</div>', unsafe_allow_html=True)
    st.markdown("---")
    #Launch main trial balance, income statement, and balance sheet workflow
    trial_balance.trial_balance_ui()
    st.markdown("---")
#Initializes session state variables and builds the apllication layout    
def main():
    paywall._init_state()
    if "user_consent_time" not in st.session_state:
        st.session_state.user_consent_time = None
    if "current_user" not in st.session_state:
        st.session_state.current_user = "anonymous"
     
    status = paywall.get_user_status() 
    privacy_and_data_control_ui()
    sidebar_paywall_ui(status)
    feedback_sidebar_ui()
    
   
    
    main_app_ui()
if __name__ == "__main__":
    main()
         
 