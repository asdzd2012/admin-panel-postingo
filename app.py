import streamlit as st
import requests
import datetime
import random
import string
import json
from streamlit_js_eval import streamlit_js_eval
from streamlit_local_storage import LocalStorage

# -- الإعدادات الأساسية --
API_BASE_URL = "https://us-central1-license-checker-30b2b.cloudfunctions.net/api"
WEB_API_KEY = "AIzaSyA_rskznAzFDWDH09PnGmmi3wwuLTgq9-k"
MOBILE_BREAKPOINT = 768 # عرض الشاشة الذي يتم عنده التبديل لوضع الهاتف

# -- تهيئة حالة الجلسة (Session State) --
if 'auth_token' not in st.session_state:
    st.session_state.auth_token = None
if 'user_info' not in st.session_state:
    st.session_state.user_info = None
if 'licenses_data' not in st.session_state:
    st.session_state.licenses_data = []
if 'editing_license' not in st.session_state:
    st.session_state.editing_license = None
if 'search_term' not in st.session_state:
    st.session_state.search_term = ""
if 'key_input' not in st.session_state:
    st.session_state.key_input = ""
# (الحل) تهيئة مفتاح التاريخ في حالة الجلسة
if 'expiration_date_input' not in st.session_state:
    st.session_state.expiration_date_input = datetime.date.today() + datetime.timedelta(days=30)


# --- دوال للتواصل مع الـ API ---
class ApiClient:
    def __init__(self, token):
        self.token = token
        self.headers = {'Authorization': f'Bearer {self.token}'} if self.token else {}

    def _request(self, method, endpoint, **kwargs):
        if not self.token:
            st.error("غير مصرح لك بالوصول. الرجاء تسجيل الدخول.")
            return None
        try:
            url = f"{API_BASE_URL}/{endpoint}"
            response = requests.request(method, url, headers=self.headers, timeout=30, **kwargs)
            response.raise_for_status()
            if response.status_code == 204:
                refresh_data()
                return True
            return response.json()
        except requests.exceptions.HTTPError as e:
            error_msg = e.response.json().get('error', e.response.text)
            st.error(f"خطأ من الخادم: {error_msg}")
            return None
        except Exception as e:
            st.error(f"حدث خطأ غير متوقع: {e}")
            return None

    def get_licenses(self, search_term=""):
        params = {'search': search_term} if search_term else {}
        return self._request('get', 'licenses', params=params)

    def add_or_update_license(self, key, data, is_new):
        payload = {'key': key, 'is_new': is_new, **data}
        result = self._request('post', 'licenses', json=payload)
        if result:
            st.session_state.action_success_message = "✅ تم حفظ الترخيص بنجاح!"
        return result

    def delete_license(self, key):
        result = self._request('delete', f'licenses/{key}')
        if result:
            st.session_state.action_success_message = f"🗑️ تم حذف المفتاح بنجاح!"
        return result

    def reset_hwid(self, key):
        result = self._request('put', f'licenses/{key}/reset-hwid')
        if result:
            st.session_state.action_success_message = f"🔄 تم فك ارتباط الجهاز بنجاح!"
        return result

def login(email, password):
    try:
        login_payload = {'email': email, 'password': password}
        response = requests.post(f"{API_BASE_URL}/login", json=login_payload, timeout=20)
        response.raise_for_status()
        login_data = response.json()
        custom_token = login_data.get('token')
        user_info = login_data.get('userInfo', {})

        if not custom_token: return None, None
        
        identity_toolkit_url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithCustomToken?key={WEB_API_KEY}"
        token_exchange_payload = {'token': custom_token, 'returnSecureToken': True}
        response = requests.post(identity_toolkit_url, json=token_exchange_payload, timeout=20)
        response.raise_for_status()
        id_token = response.json().get('idToken')
        return id_token, user_info
    except Exception:
        st.error("خطأ في تسجيل الدخول: تحقق من البريد الإلكتروني أو كلمة المرور.")
        return None, None

# --- دوال مساعدة لواجهة المستخدم ---
def refresh_data():
    api = ApiClient(st.session_state.auth_token)
    licenses = api.get_licenses(st.session_state.search_term)
    if licenses is not None:
        st.session_state.licenses_data = licenses

def start_editing(license_data):
    st.session_state.editing_license = license_data
    st.session_state.key_input = license_data.get('id', '')
    # (الحل) تحديث حالة تاريخ الانتهاء عند بدء التعديل
    exp_date_str = license_data.get('expirationDate', '')
    if exp_date_str and exp_date_str.lower() != 'lifetime':
        try:
            st.session_state.expiration_date_input = datetime.datetime.strptime(exp_date_str, "%Y-%m-%d").date()
        except ValueError:
            st.session_state.expiration_date_input = datetime.date.today() + datetime.timedelta(days=30)
    else:
        st.session_state.expiration_date_input = datetime.date.today() + datetime.timedelta(days=30)


def clear_form():
    st.session_state.editing_license = None
    st.session_state.key_input = ''
    # (الحل) إعادة تعيين التاريخ للقيمة الافتراضية عند تنظيف النموذج
    st.session_state.expiration_date_input = datetime.date.today() + datetime.timedelta(days=30)
    st.rerun()

def generate_random_key():
    chars = string.ascii_uppercase + string.digits
    key_parts = [''.join(random.choice(chars) for _ in range(4)) for _ in range(4)]
    st.session_state.key_input = '-'.join(key_parts)

def set_expiration_preset(days):
    """دالة لتحديث تاريخ الانتهاء بناءً على عدد الأيام المحدد."""
    st.session_state.expiration_date_input = datetime.date.today() + datetime.timedelta(days=days)

# --- دالة لرسم نموذج الإضافة/التعديل ---
def render_license_form(api):
    form_title = "📝 تعديل ترخيص" if st.session_state.editing_license else "➕ إضافة ترخيص جديد"
    st.header(form_title)
    
    license_to_edit = st.session_state.editing_license or {}

    key_col1, key_col2 = st.columns([3, 1])
    with key_col1: st.write("مفتاح التفعيل")
    with key_col2:
        st.write(" ") 
        st.button("🔑", on_click=generate_random_key, help="توليد مفتاح عشوائي", use_container_width=True)
    
    with st.form("license_form", clear_on_submit=False):
        key = st.text_input("مفتاح التفعيل", disabled=bool(st.session_state.editing_license), key="key_input", label_visibility="collapsed")
        buyerName = st.text_input("اسم المشتري", value=license_to_edit.get('buyerName', ''), key="buyerName_input")
        phone = st.text_input("رقم الهاتف", value=license_to_edit.get('phone', ''), key="phone_input")
        
        points_val = license_to_edit.get('points', 0)
        unlimited_points = st.checkbox("نقاط غير محدودة", value=(points_val == -1))
        points = st.number_input("عدد النقاط", value=points_val if points_val != -1 else 0, min_value=0, disabled=unlimited_points)

        exp_date_str = license_to_edit.get('expirationDate', '')
        is_lifetime = (exp_date_str.lower() == 'lifetime')
        lifetime = st.checkbox("ترخيص مدى الحياة", value=is_lifetime)
        
        # (الحل) إزالة معامل 'value' والاعتماد كليًا على حالة الجلسة
        expirationDate = st.date_input("تاريخ الانتهاء", disabled=lifetime, key="expiration_date_input")
        
        notes = st.text_area("ملاحظات", value=license_to_edit.get('notes', ''), key="notes_input")
        
        submitted = st.form_submit_button("💾 حفظ", use_container_width=True)
        if submitted:
            is_new = not bool(st.session_state.editing_license)
            license_data = {
                'buyerName': buyerName, 'phone': phone, 'points': -1 if unlimited_points else points,
                'expirationDate': "lifetime" if lifetime else expirationDate.strftime("%Y-%m-%d"),
                'notes': notes, 'profileLink': ''
            }
            result = api.add_or_update_license(key, license_data, is_new)
            if result:
                st.session_state.form_clear_on_next_run = True
                st.rerun()

    st.write("تحديد سريع للمدة:")
    preset_cols = st.columns(4)
    preset_cols[0].button("يوم", on_click=set_expiration_preset, args=(1,), use_container_width=True)
    preset_cols[1].button("أسبوع", on_click=set_expiration_preset, args=(7,), use_container_width=True)
    preset_cols[2].button("سنة", on_click=set_expiration_preset, args=(365,), use_container_width=True)
    preset_cols[3].button("سنتين", on_click=set_expiration_preset, args=(730,), use_container_width=True)

    if st.session_state.editing_license:
        if st.button("✖️ إلغاء التعديل", use_container_width=True, on_click=clear_form):
            pass

# --- تصميم واجهة المستخدم ---
st.set_page_config(layout="wide", page_title="Admin Panel Postingo")

st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;700&display=swap');
    html, body, [class*="css"], div, p, span, h1, h2, h3, h4, h5, h6 {
        font-family: 'Cairo', sans-serif !important;
        direction: rtl;
    }
    #MainMenu, footer, header { visibility: hidden; }
    .stButton>button { padding: 0.25rem 0.5rem; font-size: 0.8rem; line-height: 1.5; border-radius: 0.2rem; width: 100%; }
    </style>
""", unsafe_allow_html=True)

# 1. نظام تسجيل الدخول
if not st.session_state.auth_token:
    st.title("🔐 تسجيل الدخول للوحة التحكم")
    
    localS = LocalStorage()
    
    saved_credentials_json = localS.getItem("credentials")
    saved_credentials = json.loads(saved_credentials_json) if saved_credentials_json else {}
    saved_email = saved_credentials.get("email", "")
    saved_password = saved_credentials.get("password", "")
    
    col1, col2, col3 = st.columns([1,2,1])
    with col2:
        with st.form("login_form"):
            email = st.text_input("البريد الإلكتروني", value=saved_email)
            password = st.text_input("كلمة المرور", type="password", value=saved_password)
            remember_me = st.checkbox("حفظ بيانات الدخول", value=bool(saved_email))
            
            submitted = st.form_submit_button("تسجيل الدخول", use_container_width=True)
            if submitted:
                token, user_info = login(email, password)
                if token and user_info:
                    if remember_me:
                        credentials_to_save = {"email": email, "password": password}
                        localS.setItem("credentials", json.dumps(credentials_to_save))
                    else:
                        localS.setItem("credentials", "{}")
                        
                    st.session_state.auth_token = token
                    st.session_state.user_info = user_info
                    st.rerun()
else:
    if st.session_state.get("form_clear_on_next_run"):
        st.session_state.editing_license = None
        st.session_state.key_input = ''
        st.session_state.expiration_date_input = datetime.date.today() + datetime.timedelta(days=30)
        del st.session_state.form_clear_on_next_run

    if 'action_success_message' in st.session_state:
        st.toast(st.session_state.action_success_message)
        del st.session_state.action_success_message

    api = ApiClient(st.session_state.auth_token)
    permissions = st.session_state.user_info.get('permissions', {})
    
    screen_width = streamlit_js_eval(js_expressions='window.innerWidth', key='SCR_WIDTH')
    is_mobile = screen_width is not None and screen_width < MOBILE_BREAKPOINT

    if is_mobile:
        st.header("📋 قائمة التراخيص")
        search_col1, search_col2 = st.columns([3,1])
        with search_col1: st.text_input("ابحث...", key="search_term", on_change=refresh_data, label_visibility="collapsed")
        with search_col2: st.button("🔄", on_click=refresh_data, use_container_width=True, help="تحديث")

        with st.expander("➕ إضافة أو تعديل ترخيص", expanded=bool(st.session_state.editing_license)):
            render_license_form(api)
        
        if not st.session_state.licenses_data: refresh_data()
        
        for lic in st.session_state.licenses_data:
            with st.container(border=True):
                key = lic.get('id', 'N/A')
                buyer = lic.get('buyerName', 'بدون اسم')
                points_val = lic.get('points', 'N/A')
                points_str = "غير محدود" if points_val == -1 else str(points_val)

                c1, c2 = st.columns(2)
                c1.markdown(f"**المفتاح:** `{key}`")
                c2.markdown(f"**المشتري:** *{buyer}*")
                c1.markdown(f"**الهاتف:** {lic.get('phone', '-')}")
                c2.markdown(f"**النقاط:** {points_str}")
                st.markdown(f"**معرف الجهاز:** {lic.get('hwid', 'غير مسجل')}")
                st.markdown(f"**تاريخ الانتهاء:** {lic.get('expirationDate', 'N/A')}")
                
                st.divider()
                action_cols = st.columns(3)
                if permissions.get('can_edit_license', False): action_cols[0].button("✏️ تعديل", key=f"edit_{key}", on_click=start_editing, args=(lic,))
                if permissions.get('can_reset_hwid', False): action_cols[1].button("🔄 فك ارتباط", key=f"reset_{key}", on_click=api.reset_hwid, args=(key,))
                if permissions.get('can_delete_license', False): action_cols[2].button("🗑️ حذف", key=f"del_{key}", on_click=api.delete_license, args=(key,))
    else:
        form_col, table_col = st.columns([1, 2])
        with form_col:
            render_license_form(api)
        
        with table_col:
            st.header("📋 قائمة التراخيص")
            user_name = st.session_state.user_info.get('name', 'Admin')
            st.info(f"مرحباً, **{user_name}**")
            
            search_col1, search_col2, search_col3 = st.columns([4,1,1])
            with search_col1: st.text_input("ابحث...", key="search_term", on_change=refresh_data, label_visibility="collapsed")
            with search_col2: st.button("🔄 تحديث", on_click=refresh_data, use_container_width=True)
            with search_col3:
                if st.button("تسجيل الخروج", use_container_width=True):
                    for key in st.session_state.keys(): del st.session_state.key
                    st.rerun()

            if not st.session_state.licenses_data: refresh_data()
            
            header_cols = st.columns([2, 2, 1, 2, 2, 1])
            headers = ["المفتاح (اسم المشتري)", "الهاتف", "النقاط", "معرف الجهاز", "تاريخ الانتهاء", "الإجراءات"]
            for col, header in zip(header_cols, headers): col.markdown(f"**{header}**")
            st.divider()

            if st.session_state.licenses_data:
                for lic in st.session_state.licenses_data:
                    key = lic.get('id', 'N/A')
                    buyer = lic.get('buyerName', 'بدون اسم')
                    points_val = lic.get('points', 'N/A')
                    points_str = "غير محدود" if points_val == -1 else str(points_val)

                    data_cols = st.columns([2, 2, 1, 2, 2, 1])
                    data_cols[0].markdown(f"`{key}`\n\n*{buyer}*")
                    data_cols[1].text(lic.get('phone', '-'))
                    data_cols[2].text(points_str)
                    data_cols[3].text(lic.get('hwid', 'غير مسجل'))
                    data_cols[4].text(lic.get('expirationDate', 'N/A'))
                    
                    action_col = data_cols[5]
                    action_buttons_cols = action_col.columns(3)
                    if permissions.get('can_edit_license', False): action_buttons_cols[0].button("✏️", key=f"edit_{key}", on_click=start_editing, args=(lic,), help="تعديل")
                    if permissions.get('can_reset_hwid', False): action_buttons_cols[1].button("🔄", key=f"reset_{key}", on_click=api.reset_hwid, args=(key,), help="فك ارتباط الجهاز")
                    if permissions.get('can_delete_license', False): action_buttons_cols[2].button("🗑️", key=f"del_{key}", on_click=api.delete_license, args=(key,), help="حذف")

                    st.divider()
            else:
                st.warning("لا توجد تراخيص لعرضها.")
