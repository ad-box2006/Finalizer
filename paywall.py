import hashlib
import json
import gspread
from google.oauth2.service_account import Credentials
import urllib.parse
import uuid
import streamlit as st


FREE_LIMIT = 3
PAYFAST_URL = "https://www.payfast.co.za/eng/process"
PLANS = {
    "pack_5": {"name": "5 Credits", "amount": "300.00", "credits": 5},
    "pack_50": {"name": "50 Credits", "amount": "650.00", "credits": 50},
}
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]
@st.cache_resource
def _get_worksheet():
    creds = Credentials.from_service_account_info(
        dict(st.secrets["gcp_service_account"]), scopes=SCOPES
    )
    client = gspread.authorize(creds)
    sheet = client.open_by_url(st.secrets["SHEET_URL"])
    return sheet.worksheet("users")

def _load_or_create_user(email: str) -> dict:
    email = email.strip().lower()
    ws = _get_worksheet()
    records = ws.get_all_records()
    for idx, row in enumerate(records, start=2):
        if str(row.get("email", "")).strip().lower() == email:
            return {
                "row_idx": idx,
                "email": email,
                "paid_credits": int(row.get("paid_credits") or 0),
                "free_used": int(row.get("free_used") or 0),
                "redeemed_codes": set(json.loads(row.get("redeemed_codes") or "[]")),
                "used_refs": set(json.loads(row.get("used_refs") or "[]")),
            }
    new_row = [email, 0, 0, "[]", "[]"]
    ws.append_row(new_row)
    return {
        "row_idx": len(records) + 2,
        "email": email,
        "paid_credits": 0,
        "free_used": 0,
        "redeemed_codes": set(),
        "used_refs": set(),
    }
def _save_user(record: dict):
    ws = _get_worksheet()
    row_idx = record["row_idx"]
    ws.update(
        f"A{row_idx}:E{row_idx}",
        [[
            record["email"],
            int(record["paid_credits"]),
            int(record["free_used"]),
            json.dumps(sorted(record["redeemed_codes"])),
            json.dumps(sorted(record["used_refs"])),
        ]],
    )
def _init_state():
    st.session_state.setdefault("user_email", "")
    st.session_state.setdefault("free_used", 0)
    st.session_state.setdefault("paid_credits", 0)
    st.session_state.setdefault("used_refs", set())
    st.session_state.setdefault("redeemed_codes", set())
    st.session_state.setdefault("user_row_idx", None)
    
def _sync_from_sheet(email: str):
    record = _load_or_create_user(email)
    st.session_state.user_email = record["email"]
    st.session_state.user_row_idx = record["row_idx"]
    st.session_state.paid_credits = record["paid_credits"]
    st.session_state.free_used = record["free_used"]
    st.session_state.redeemed_codes = record["redeemed_codes"]
    st.session_state.used_refs = record["used_refs"]

def _persist_current_user():
    email = st.session_state.get("user_email", "").strip().lower()
    if not email:
        return
    if st.session_state.get("user_row_idx") is None:
        record = _load_or_create_user(email)
        st.session_state.user_row_idx = record["row_idx"]
    _save_user({
        "row_idx": st.session_state.user_row_idx,
        "email": email,
        "paid_credits": st.session_state.paid_credits,
        "free_used": st.session_state.free_used,
        "redeemed_codes": st.session_state.redeemed_codes,
        "used_refs": st.session_state.used_refs,
    })
    
def _sign(data: dict, passphrase: str) -> str:
    pairs = [
        f"{k}={urllib.parse.quote_plus(str(v).strip())}"
        for k, v in data.items()
        if str(v).strip() != ""
    ]
    if passphrase:
        pairs.append(f"passphrase={urllib.parse.quote_plus(passphrase.strip())}")
    return hashlib.md5("&".join(pairs).encode("utf-8")).hexdigest()

def _payfast_url(plan_key: str) -> str:
    plan = PLANS[plan_key]
    ref = f"{plan_key}_{uuid.uuid4().hex[:10]}"
    app_url = st.secrets["APP_URL"].rstrip("/")
    payload = {
        "merchant_id": st.secrets["PAYFAST_MERCHANT_ID"],
        "merchant_key": st.secrets["PAYFAST_MERCHANT_KEY"],
        "return_url": f"{app_url}/?pf_ok=1&ref={ref}&plan={plan_key}",
        "cancel_url": f"{app_url}/?pf_cancel=1",
        "m_payment_id": ref,
        "amount": plan["amount"],
        "item_name": plan["name"],
    }
    if st.session_state.get("user_email"):
        payload["email_address"] = st.session_state["user_email"]
    payload["signature"] = _sign(payload, st.secrets.get("PAYFAST_PASSPHRASE", ""))
    return f"{PAYFAST_URL}?{urllib.parse.urlencode(payload)}"

def get_user_status() -> dict:
    _init_state()
    params = st.query_params
    if params.get("pf_ok") == "1":
        ref = params.get("ref", "")
        plan_key = params.get("plan", "")
        if ref and plan_key in PLANS and ref not in st.session_state.used_refs:
            st.session_state.used_refs.add(ref)
            st.session_state.paid_credits += PLANS[plan_key]["credits"]
            st.success(f"Added {PLANS[plan_key]['credits']} credits.")
        st.query_params.clear()
    elif params.get("pf_cancel") == "1":
        st.warning("Payment cancelled.")
        st.query_params.clear()
        
    free_left = max(0, FREE_LIMIT - st.session_state.free_used)
    paid_left = st.session_state.paid_credits
    return {
        "free_left": free_left,
        "paid_left": paid_left,
        "can_download": (free_left + paid_left) > 0,
    }
def consume_download_credit(label: str = ""):
    _init_state()
    if st.session_state.paid_credits > 0:
        st.session_state.paid_credits -= 1
    elif st.session_state.free_used < FREE_LIMIT:
        st.session_state.free_used += 1
    _persist_current_user()
        
def save_user_workspace(firm_name: str, preparer_name: str, saved_clients: dict):
    st.session_state["workspace_backup"] = {
        "firm_name": firm_name,
        "preparer_name": preparer_name,
        "saved_clients": saved_clients,
    }
    
def render_paywall_modal(key_prefix: str = "pw"):
    _init_state()
    with st.sidebar:
        st.markdown("---")
        st.warning("Free download limit reached. Top up credits via PayFast or redeem voucher.")
        
        email_in = st.text_input(
            "Account Email (saves your credits when our app restarts/reboots)",
            value=st.session_state.user_email,
            placeholder="you@firm.co.za",
            key=f"app_sidebar_email",
        )
        if email_in.strip().lower() != st.session_state.user_email and "@" in email_in:
            _sync_from_sheet(email_in)
            st.rerun()
        
        st.link_button("5 Credits — R300", _payfast_url("pack_5"), use_container_width=True)
        st.link_button("50 Credits — R650", _payfast_url("pack_50"), use_container_width=True)
        
        promo_codes = {
            str(k).strip().upper(): int(v)
            for k, v in st.secrets.get("PROMO_CODES", {}).items()
        }
        if promo_codes:
            with st.form(f"{key_prefix}_voucher_form", clear_on_submit=True):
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
                        _persist_current_user()
                        st.success(f"Voucher applied! Added {credits} credits.")
                        st.rerun()
                    else:
                        st.error("Invalid voucher code.")