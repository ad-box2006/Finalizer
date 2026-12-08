import hashlib
import urllib.parse
import uuid
import streamlit as st


FREE_LIMIT = 3
PAYFAST_URL = "https://www.payfast.co.za/eng/process"
PLANS = {
    "pack_5": {"name": "5 Credits", "amount": "300.00", "credits": 5},
    "pack_50": {"name": "50 Credits", "amount": "650.00", "credits": 50},
}
def _init_state():
    st.session_state.setdefault("free_used", 0)
    st.session_state.setdefault("paid_credits", 0)
    st.session_state.setdefault("used_refs", set())
    st.session_state.setdefault("redeemed_codes", set())
    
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
                    if not code:
                        st.warning("Enter a Voucher code first.")
                    elif code in st.session_state.redeemed_codes:
                        st.error("This voucher code has already been redeemed.")
                    elif code in promo_codes:
                        credits = promo_codes[code]
                        st.session_state.redeemed_codes.add(code)
                        st.session_state.paid_credits += credits
                        st.success(f"Voucher applied! Added {credits} credits.")
                        st.rerun()
                    else:
                        st.error("Invalid voucher code.")