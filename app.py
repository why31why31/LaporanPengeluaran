import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
from fpdf import FPDF
from pypdf import PdfWriter
from google.oauth2 import service_account
from googleapiclient.discovery import build
import io
import os
from PIL import Image
import re
import base64
import uuid
import time

# Impor pypdfium2 untuk konversi PDF ke Gambar Preview
try:
    import pypdfium2 as pdfium
    HAS_PDFIUM = True
except ImportError:
    HAS_PDFIUM = False

# --- SETTING HALAMAN UTAMA (WAJIB DI PALING ATAS) ---
st.set_page_config(page_title="Finpac ServiceApp", layout="wide")

# --- FUNGSI BACKGROUND TAMPILAN (DENGAN CACHE) ---
@st.cache_data
def get_bg_encoded(bg_file):
    with open(bg_file, "rb") as f:
        return base64.b64encode(f.read()).decode()

def set_background():
    bg_file = "bg_finpac.jpg"
    compact_css = """
        .block-container {
            padding-top: 3.5rem !important;
            padding-bottom: 1.5rem !important;
        }
        [data-testid="stSidebarContent"] {
            padding-top: 2rem !important;
        }
        [data-testid="stVerticalBlock"] {
            gap: 0.35rem !important;
        }
        [data-testid="stHorizontalBlock"] {
            gap: 0.55rem !important;
        }
        .stSelectbox, .stDateInput, .stNumberInput, .stTextInput, .stTextArea, .stMultiSelect {
            margin-bottom: 0.1rem !important;
        }
        hr {
            margin-top: 0.35rem !important;
            margin-bottom: 0.35rem !important;
        }
        h1 { font-size: 1.65rem !important; margin-bottom: 0.35rem !important; line-height: 1.25 !important; }
        h2 { font-size: 1.35rem !important; margin-bottom: 0.25rem !important; line-height: 1.25 !important; }
        h3 { font-size: 1.1rem !important; margin-bottom: 0.2rem !important; line-height: 1.25 !important; }
        .st-key-btn_simpan_status button {
            background-color: #198754 !important;
            color: #ffffff !important;
            border: 1px solid #157347 !important;
            font-weight: 600 !important;
        }
        .st-key-btn_simpan_status button:hover {
            background-color: #157347 !important;
            color: #ffffff !important;
            border-color: #146c43 !important;
        }
    """
    if os.path.exists(bg_file):
        encoded_string = get_bg_encoded(bg_file)
        st.markdown(
            f"""
            <style>
            .stApp {{
                background-image: url(data:image/jpeg;base64,{encoded_string});
                background-size: cover;
                background-position: center;
                background-attachment: fixed;
            }}
            .stForm {{ background-color: rgba(255, 255, 255, 0.96); border-radius: 10px; padding: 16px; }}
            [data-testid="stTabs"] {{
                background-color: rgba(255, 255, 255, 0.92);
                border-radius: 10px;
                padding: 12px 16px;
            }}
            {compact_css}
            </style>
            """,
            unsafe_allow_html=True
        )
    else:
        st.markdown(
            f"""
            <style>
            .stApp {{
                background: linear-gradient(135deg, #e0c3fc 0%, #8ec5fc 100%);
            }}
            .stForm {{ background-color: rgba(255, 255, 255, 0.92); border-radius: 10px; padding: 16px; }}
            [data-testid="stTabs"] {{
                background-color: rgba(255, 255, 255, 0.92);
                border-radius: 10px;
                padding: 12px 16px;
            }}
            {compact_css}
            </style>
            """,
            unsafe_allow_html=True
        )

set_background()

# --- FUNGSI KONVERSI PDF (DENGAN PEMBERSIH MEMORI ANTI MALLOC ERROR) ---
def pdf_bytes_to_images(pdf_bytes):
    images = []
    if not HAS_PDFIUM:
        return images
    try:
        with pdfium.PdfDocument(pdf_bytes) as pdf_doc:
            for page in pdf_doc:
                image = page.render(scale=2.0).to_pil()
                images.append(image)
    except Exception:
        pass
    return images

# --- 1. KONFIGURASI ---
USERS_CREDENTIALS = {
    "Asep Wahyu": "as1",
    "Wahyu": "wahyu123",
    "Rangga": "rangga123",
    "Ali": "ali123",
    "Karim": "karim123",
    "Admin": "adminfinpac"
}

CUSTOMER_LIST = [
    "PT Kalbe Farma",
    "PT Beta Pharmacon",
    "PT Dankos Laboratories Tbk",
    "PT Hexpharm Jaya",
    "PT Darya Varia Citeureup",
    "PT Darya Varia Gn.Putri",
    "PT Medifarma Laboratories",
    "PT Dexa Medica Palembang",
    "PT Ferron",
    "PT Mahakam Beta Farma",
    "PT Supra Ferbindo Farma",
    "PT Tempo Scan Pacific",
    "PT Abbot Indonesia",
    "PT Actavis",
    "PT Bayer Indonesia Tbk",
    "PT Bernofarma",
    "PT Bio Farma",
    "PT Bufa Aneka",
    "PT Pratapa Nirmala (Fahrenheit)",
    "PT First Medifarma",
    "PT Henson Farma",
    "PT Indofarma",
    "PT Interbat",
    "PT Ikapharmindo Putramas",
    "PT Kimia Farma",
    "PT Konimex",
    "PT Lapi Laboratories",
    "PT Meiji Indonesia",
    "PT Meprofarm",
    "PT Merck Indonesia",
    "PT Mersifarma",
    "PT Otsuka Indonesia",
    "PT Otto Pharma",
    "PT Pfizer Indonesia Tbk",
    "PT Phapros",
    "PT Pharos Indonesia",
    "PT Pyridam",
    "PT Saka Farma Laboratories",
    "PT Sanbe Farma",
    "PT Caprifarmindo",
    "PT Combiphar",
    "PT Takeda Indonesia",
    "PT Tanabe Indonesia",
    "PT Tropica Mas Pharmaceuticals",
    "PT Zenith Pharmaceutical",
    "Other (Type manually)"
]

LIST_MESIN = ["Kilian", "Romaco", "Macofar", "Siebler", "MG2", "Frewitt", "Truking", "FrymaKoruma", "Stephan", "Lainnya"]

SPREADSHEET_ID = "1IX6TAhHaf1rwJyQKY9MkMXaN1zVye24TyVgmma8YIU8"
USERS_SHEET_NAME = "Users"
KOP_FILE_PATH = "kop_tetap.jpg"

# --- 2. FUNGSI GOOGLE SHEETS ---
@st.cache_resource
def get_gcp_service(service_name, version):
    info = dict(st.secrets["gcp_service_account"])
    creds = service_account.Credentials.from_service_account_info(info)
    return build(service_name, version, credentials=creds)

@st.cache_data(ttl=15)
def get_users_credentials():
    creds_map = dict(USERS_CREDENTIALS)
    try:
        service = get_gcp_service('sheets', 'v4')
        result = service.spreadsheets().values().get(
            spreadsheetId=SPREADSHEET_ID,
            range=f"'{USERS_SHEET_NAME}'!A:B"
        ).execute()
        rows = result.get('values', [])
        for r in rows[1:]:
            if len(r) >= 2 and str(r[0]).strip() and str(r[1]).strip():
                creds_map[str(r[0]).strip()] = str(r[1]).strip()
    except Exception:
        pass
    return creds_map

def save_user_credential(nama_user, password_baru):
    nama_clean = str(nama_user).strip()
    pwd_clean = str(password_baru).strip()
    if not nama_clean or not pwd_clean:
        return False, "Nama user dan password wajib diisi."
    try:
        service = get_gcp_service('sheets', 'v4')
        spreadsheet = service.spreadsheets().get(spreadsheetId=SPREADSHEET_ID).execute()
        sheet_names = [s.get('properties', {}).get('title') for s in spreadsheet.get('sheets', [])]

        if USERS_SHEET_NAME not in sheet_names:
            service.spreadsheets().batchUpdate(
                spreadsheetId=SPREADSHEET_ID,
                body={'requests': [{'addSheet': {'properties': {'title': USERS_SHEET_NAME}}}]}
            ).execute()
            service.spreadsheets().values().update(
                spreadsheetId=SPREADSHEET_ID,
                range=f"'{USERS_SHEET_NAME}'!A1",
                valueInputOption="USER_ENTERED",
                body={'values': [["Nama", "Password"]]}
            ).execute()

        result = service.spreadsheets().values().get(
            spreadsheetId=SPREADSHEET_ID,
            range=f"'{USERS_SHEET_NAME}'!A:B"
        ).execute()
        rows = result.get('values', [])
        target_row = None
        for idx, r in enumerate(rows[1:], start=2):
            if r and str(r[0]).strip().lower() == nama_clean.lower():
                target_row = idx
                break

        if target_row:
            service.spreadsheets().values().update(
                spreadsheetId=SPREADSHEET_ID,
                range=f"'{USERS_SHEET_NAME}'!A{target_row}:B{target_row}",
                valueInputOption="USER_ENTERED",
                body={'values': [[nama_clean, pwd_clean]]}
            ).execute()
        else:
            service.spreadsheets().values().append(
                spreadsheetId=SPREADSHEET_ID,
                range=f"'{USERS_SHEET_NAME}'!A1",
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={'values': [[nama_clean, pwd_clean]]}
            ).execute()

        get_users_credentials.clear()
        return True, f"Credential untuk '{nama_clean}' berhasil disimpan."
    except Exception as e:
        return False, f"Gagal menyimpan user: {e}"

def delete_user_credential(nama_user):
    nama_clean = str(nama_user).strip()
    if not nama_clean:
        return False, "Pilih user yang ingin dihapus."
    if nama_clean in ("Admin", "Asep Wahyu"):
        return False, f"User '{nama_clean}' tidak dapat dihapus."
    if nama_clean in USERS_CREDENTIALS:
        return False, f"User bawaan '{nama_clean}' tidak bisa dihapus permanen dari sistem."
    try:
        service = get_gcp_service('sheets', 'v4')
        spreadsheet = service.spreadsheets().get(spreadsheetId=SPREADSHEET_ID).execute()
        sheet_id = next(
            (s['properties']['sheetId'] for s in spreadsheet.get('sheets', []) if s.get('properties', {}).get('title') == USERS_SHEET_NAME),
            None
        )
        if sheet_id is None:
            return False, "Sheet Users tidak ditemukan."

        result = service.spreadsheets().values().get(
            spreadsheetId=SPREADSHEET_ID,
            range=f"'{USERS_SHEET_NAME}'!A:B"
        ).execute()
        rows = result.get('values', [])
        row_to_delete = None
        for idx, r in enumerate(rows[1:], start=1):
            if r and str(r[0]).strip().lower() == nama_clean.lower():
                row_to_delete = idx
                break

        if row_to_delete is None:
            return False, f"User '{nama_clean}' tidak ditemukan di sheet Users."

        request = {
            'deleteDimension': {
                'range': {
                    'sheetId': sheet_id,
                    'dimension': 'ROWS',
                    'startIndex': row_to_delete,
                    'endIndex': row_to_delete + 1
                }
            }
        }
        service.spreadsheets().batchUpdate(spreadsheetId=SPREADSHEET_ID, body={'requests': [request]}).execute()
        get_users_credentials.clear()
        return True, f"User '{nama_clean}' berhasil dihapus."
    except Exception as e:
        return False, f"Gagal menghapus user: {e}"

def append_to_sheets(nama_user, data, is_lembur=False):
    for attempt in range(3):
        try:
            service = get_gcp_service('sheets', 'v4')
            spreadsheet = service.spreadsheets().get(spreadsheetId=SPREADSHEET_ID).execute()
            
            sheet_id = None
            sheet_names = []
            for s in spreadsheet.get('sheets', []):
                title = s.get('properties', {}).get('title')
                sheet_names.append(title)
                if title == nama_user:
                    sheet_id = s.get('properties', {}).get('sheetId')
            
            if nama_user not in sheet_names:
                batch_request = {'requests': [{'addSheet': {'properties': {'title': nama_user}}}]}
                response = service.spreadsheets().batchUpdate(spreadsheetId=SPREADSHEET_ID, body=batch_request).execute()
                sheet_id = response['replies'][0]['addSheet']['properties']['sheetId']
                header = [["Tanggal", "Customer", "Nama", "Keperluan", "Bensin", "Toll", "Parkir", "Makan Teknisi", "Uang Makan", "Hotel", "Lain-lain", "Total", "Link GDrive", "Status Bayar"]]
                service.spreadsheets().values().update(spreadsheetId=SPREADSHEET_ID, range=f"'{nama_user}'!A1", valueInputOption="USER_ENTERED", body={'values': header}).execute()

            response = service.spreadsheets().values().append(
                spreadsheetId=SPREADSHEET_ID, 
                range=f"'{nama_user}'!A1", 
                valueInputOption="USER_ENTERED", 
                insertDataOption="INSERT_ROWS", 
                body={'values': [data]}
            ).execute()
            
            updated_range = response.get('updates', {}).get('updatedRange', '')
            match = re.search(r'!A(\d+)', updated_range)
            if match and is_lembur:
                row_index = int(match.group(1))
                bg_color = {"red": 1.0, "green": 1.0, "blue": 0.0} 
                requests = [{
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": row_index - 1,
                            "endRowIndex": row_index,
                            "startColumnIndex": 0,
                            "endColumnIndex": 14 
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "backgroundColor": bg_color
                            }
                        },
                        "fields": "userEnteredFormat.backgroundColor"
                    }
                }]
                service.spreadsheets().batchUpdate(spreadsheetId=SPREADSHEET_ID, body={'requests': requests}).execute()
            return True
        except Exception as e:
            if attempt < 2:
                time.sleep(1)
            else:
                st.error(f"Gagal simpan ke Sheets: {e}")
                return False

def get_user_data(nama_user):
    for attempt in range(3):
        try:
            service = get_gcp_service('sheets', 'v4')
            result = service.spreadsheets().values().get(spreadsheetId=SPREADSHEET_ID, range=f"'{nama_user}'!A:N").execute()
            values = result.get('values', [])
            
            result_formula = service.spreadsheets().values().get(spreadsheetId=SPREADSHEET_ID, range=f"'{nama_user}'!A:N", valueRenderOption="FORMULA").execute()
            formulas = result_formula.get('values', [])
            
            lembur_flags = []
            try:
                format_req = service.spreadsheets().get(
                    spreadsheetId=SPREADSHEET_ID,
                    ranges=[f"'{nama_user}'!A:A"],
                    includeGridData=True
                ).execute()
                
                row_data = format_req.get('sheets', [{}])[0].get('data', [{}])[0].get('rowData', [])
                for r in row_data[1:]: 
                    is_l = False
                    try:
                        vals = r.get('values', [])
                        if vals:
                            color = vals[0].get('effectiveFormat', {}).get('backgroundColor', {})
                            if color.get('red', 0) > 0.8 and color.get('green', 0) > 0.8 and color.get('blue', 0) < 0.2:
                                is_l = True
                    except Exception:
                        pass
                    lembur_flags.append(is_l)
            except Exception:
                pass 
            
            if not values or len(values) < 2: 
                return pd.DataFrame()
            
            max_cols = 14
            processed_values = []
            processed_flags = []
            header = ["Tanggal", "Customer", "Nama", "Keperluan", "Bensin", "Toll", "Parkir", "Makan Teknisi", "Uang Makan", "Hotel", "Lain-lain", "Total", "Link GDrive", "Status Bayar"]
            
            for i, row in enumerate(values[1:]):
                row_idx = i + 1
                if not row or row[0] == "":
                    continue
                
                while len(row) < max_cols:
                    row.append("")
                
                if row_idx < len(formulas) and len(formulas[row_idx]) > 12:
                    raw_formula = formulas[row_idx][12]
                    if raw_formula:
                        row[12] = raw_formula
                        
                processed_values.append(row[:max_cols])
                
                flag = False
                if i < len(lembur_flags):
                    flag = lembur_flags[i]
                processed_flags.append(flag)
                
            if not processed_values:
                return pd.DataFrame()
                
            df = pd.DataFrame(processed_values, columns=header)
            df['Is_Lembur'] = processed_flags
            df['Tanggal'] = pd.to_datetime(df['Tanggal'], errors='coerce')
            df = df.dropna(subset=['Tanggal'])
            df = df.sort_values(by='Tanggal', ascending=False)
            return df
        except Exception as e:
            if attempt < 2:
                time.sleep(1)
            else:
                st.error(f"Gagal memproses data riwayat: {e}")
                return pd.DataFrame()

def update_gdrive_link(nama_user, row_index, link, label):
    for attempt in range(3):
        try:
            service = get_gcp_service('sheets', 'v4')
            formula = f'=HYPERLINK("{link}"; "{label}")'
            target_range = f"'{nama_user}'!M{row_index}"
            body = {'values': [[formula]]}
            service.spreadsheets().values().update(spreadsheetId=SPREADSHEET_ID, range=target_range, valueInputOption="USER_ENTERED", body=body).execute()
            return True
        except Exception as e:
            if attempt < 2:
                time.sleep(1)
            else:
                st.error(f"Gagal update link: {e}")
                return False

def update_payment_status(nama_user, row_index, status_text):
    for attempt in range(3):
        try:
            service = get_gcp_service('sheets', 'v4')
            target_range = f"'{nama_user}'!N{row_index}"
            body = {'values': [[status_text]]}
            service.spreadsheets().values().update(spreadsheetId=SPREADSHEET_ID, range=target_range, valueInputOption="USER_ENTERED", body=body).execute()
            return True
        except Exception as e:
            if attempt < 2:
                time.sleep(1)
            else:
                st.error(f"Gagal update status bayar: {e}")
                return False

def delete_user_row(nama_user, row_index):
    for attempt in range(3):
        try:
            service = get_gcp_service('sheets', 'v4')
            spreadsheet = service.spreadsheets().get(spreadsheetId=SPREADSHEET_ID).execute()
            sheet_id = next(s['properties']['sheetId'] for s in spreadsheet['sheets'] if s['properties']['title'] == nama_user)
            request = {'deleteDimension': {'range': {'sheetId': sheet_id, 'dimension': 'ROWS', 'startIndex': row_index, 'endIndex': row_index + 1}}}
            service.spreadsheets().batchUpdate(spreadsheetId=SPREADSHEET_ID, body={'requests': [request]}).execute()
            return True
        except Exception as e:
            if attempt < 2:
                time.sleep(1)
            else:
                st.error(f"Gagal hapus baris: {e}")
                return False

def _pdf_safe_text(text) -> str:
    s = "" if text is None else str(text)
    return s.encode("latin-1", errors="replace").decode("latin-1")

def generate_admin_rekap_pdf(df_export, tgl_mulai, tgl_akhir, target_user):
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()
    if os.path.exists(KOP_FILE_PATH):
        try:
            pdf.image(KOP_FILE_PATH, x=(297 - 80) / 2, y=10, w=80)
            pdf.set_y(40)
        except Exception:
            pdf.set_y(18)
    else:
        pdf.set_y(18)

    pdf.set_font("Arial", "B", 14)
    pdf.cell(0, 8, _pdf_safe_text("REKAPITULASI BIAYA LAPORAN SERVIS"), ln=True, align="C")
    pdf.set_font("Arial", "", 10)
    periode_txt = f"Periode: {tgl_mulai.strftime('%d/%m/%Y')} s/d {tgl_akhir.strftime('%d/%m/%Y')} | Teknisi: {target_user}"
    pdf.cell(0, 6, _pdf_safe_text(periode_txt), ln=True, align="C")
    pdf.ln(6)

    pdf.set_font("Arial", "B", 10)
    pdf.set_fill_color(31, 58, 147)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(35, 8, "Tanggal", 1, 0, "C", True)
    pdf.cell(55, 8, "Teknisi", 1, 0, "C", True)
    pdf.cell(125, 8, "Customer", 1, 0, "C", True)
    pdf.cell(60, 8, "Total Biaya", 1, 1, "C", True)

    pdf.set_font("Arial", "", 9)
    pdf.set_text_color(0, 0, 0)
    total_semua = 0.0
    for _, r in df_export.iterrows():
        tgl_val = str(r.get("Tanggal", "-"))
        try:
            tgl_val = datetime.strptime(tgl_val[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
        except Exception:
            pass
        tek_val = str(r.get("Teknisi", "-"))
        cust_val = str(r.get("Customer", "-"))[:65]
        try:
            tot_val = float(r.get("Total_Angka", 0) or 0)
        except Exception:
            tot_val = 0.0
        total_semua += tot_val

        pdf.cell(35, 7, _pdf_safe_text(tgl_val), 1, 0, "C")
        pdf.cell(55, 7, _pdf_safe_text(tek_val), 1, 0, "L")
        pdf.cell(125, 7, _pdf_safe_text(cust_val), 1, 0, "L")
        pdf.cell(60, 7, _pdf_safe_text(f"Rp {tot_val:,.0f}"), 1, 1, "R")

    pdf.ln(4)
    pdf.set_font("Arial", "B", 11)
    pdf.cell(275, 8, _pdf_safe_text(f"TOTAL KESELURUHAN: Rp {total_semua:,.0f}"), 0, 1, "R")

    out = pdf.output(dest="S")
    if isinstance(out, bytes):
        return out
    if isinstance(out, bytearray):
        return bytes(out)
    return str(out).encode("latin-1", errors="replace")

# --- 3. SISTEM LOGIN ---
def check_password():
    if "password_correct" not in st.session_state:
        st.session_state.password_correct = False
        st.session_state.user_nama = ""
    if not st.session_state.password_correct:
        get_users_credentials.clear()
        creds_map = get_users_credentials()
        st.write("")
        st.write("")
        col1, col2, col3 = st.columns([1, 1.4, 1])
        with col2:
            with st.container(border=True):
                st.markdown("<h2 style='text-align: center; color: #1f3a93;'>🔐 Akses Terkunci - PT. Finpac</h2>", unsafe_allow_html=True)
                st.markdown("<p style='text-align: center; margin-bottom: 0.6rem;'>Silakan login untuk mengakses Sistem Laporan Pengeluaran.</p>", unsafe_allow_html=True)
                user_input = st.selectbox("Pilih Nama Anda:", [""] + list(creds_map.keys()))
                pwd_input = st.text_input("Masukkan Password Anda:", type="password")
                if st.button("Masuk", use_container_width=True):
                    if user_input and creds_map.get(user_input) == pwd_input:
                        st.session_state.password_correct = True
                        st.session_state.user_nama = user_input
                        st.rerun()
                    else:
                        st.error("Password Salah atau User belum dipilih!")
        return False
    return True

# --- 4. APLIKASI UTAMA ---
if check_password():
    creds_map = get_users_credentials()
    st.sidebar.header(f"Halo, {st.session_state.user_nama}")
    if st.sidebar.button("Log Out"):
        st.session_state.password_correct = False
        st.rerun()

    is_admin = st.session_state.user_nama == "Admin"
    is_asep = st.session_state.user_nama == "Asep Wahyu"

    if is_admin:
        tabs = st.tabs(["👨‍💼 Monitoring Admin"])
        
        with tabs[0]:
            st.header("👨‍💼 Monitoring Admin")
            
            list_tim = [""] + ["Semua Teknisi"] + [nama for nama in creds_map.keys() if nama != "Admin"]
            r1_c1, r1_c2, r1_c3 = st.columns([2, 1, 1])
            target_user = r1_c1.selectbox("Teknisi / User", list_tim, index=0, key="sel_tek_admin")
            tgl_mulai_admin = r1_c2.date_input("Dari Tanggal", datetime.now() - timedelta(days=30), key="d1_admin")
            tgl_akhir_admin = r1_c3.date_input("Sampai Tanggal", datetime.now(), key="d2_admin")

            r2_c1, r2_c2, r2_c3 = st.columns(3)
            filter_cust_admin = r2_c1.selectbox("Customer", ["Semua Customer"] + CUSTOMER_LIST[:-1], key="f_cust_admin")
            filter_mesin_admin = r2_c2.selectbox("Mesin", ["Semua Mesin"] + LIST_MESIN, key="f_mesin_admin")
            filter_status_admin = r2_c3.selectbox("Status Bayar", ["Semua Status", "Belum Lunas (Pending)", "Lunas / Dibayar"], key="f_status_admin")

            if not target_user:
                st.info("Pilih teknisi atau 'Semua Teknisi' untuk menampilkan data.")
            else:
                target_list = [nama for nama in creds_map.keys() if nama != "Admin"] if target_user == "Semua Teknisi" else [target_user]
                df_list = []
                for tek in target_list:
                    df_tek = get_user_data(tek)
                    if not df_tek.empty:
                        df_tek = df_tek.copy()
                        df_tek['original_row_index'] = df_tek.index + 2
                        df_tek['Teknisi'] = tek
                        df_list.append(df_tek)

                if df_list:
                    df_admin = pd.concat(df_list, ignore_index=True)
                    df_admin = df_admin.sort_values(by='Tanggal', ascending=False).reset_index(drop=True)
                    df_admin['Total_Angka'] = pd.to_numeric(df_admin['Total'].astype(str).str.replace(',', ''), errors='coerce').fillna(0.0)
                    
                    mask_admin = (df_admin['Tanggal'].dt.date >= tgl_mulai_admin) & (df_admin['Tanggal'].dt.date <= tgl_akhir_admin)
                    if filter_cust_admin != "Semua Customer":
                        mask_admin = mask_admin & df_admin['Customer'].astype(str).str.lower().str.contains(filter_cust_admin.lower(), na=False)
                    if filter_mesin_admin != "Semua Mesin":
                        mask_admin = mask_admin & df_admin['Keperluan'].astype(str).str.lower().str.contains(filter_mesin_admin.lower(), na=False)
                    
                    status_lower = df_admin['Status Bayar'].astype(str).str.lower()
                    is_lunas_series = status_lower.str.contains('dibayar') | status_lower.str.contains('lunas')
                    if filter_status_admin == "Belum Lunas (Pending)":
                        mask_admin = mask_admin & (~is_lunas_series)
                    elif filter_status_admin == "Lunas / Dibayar":
                        mask_admin = mask_admin & is_lunas_series

                    df_admin_filtered = df_admin.loc[mask_admin].copy()
                    
                    if not df_admin_filtered.empty:
                        df_sheet = df_admin_filtered.copy()
                        df_sheet['Tanggal'] = df_sheet['Tanggal'].dt.strftime('%Y-%m-%d')
                        
                        cleaned_links = []
                        for val in df_sheet['Link GDrive']:
                            val_str = str(val)
                            urls = re.findall(r'(https?://[^\s",]+)', val_str)
                            if urls:
                                cleaned_links.append(urls[0])
                            else:
                                cleaned_links.append(None)
                                
                        df_sheet['Link Dokumen'] = cleaned_links
                        df_sheet['Status Lunas'] = df_sheet['Status Bayar'].astype(str).str.lower().apply(lambda s: ('dibayar' in s) or ('lunas' in s))
                        
                        kolom_tampil = ["Status Lunas", "Tanggal", "Teknisi", "Customer", "Keperluan", "Bensin", "Toll", "Parkir", "Makan Teknisi", "Uang Makan", "Hotel", "Lain-lain", "Total", "Link Dokumen"]
                        df_tampil = df_sheet[kolom_tampil]
                        
                        edited_df = st.data_editor(
                            df_tampil,
                            use_container_width=True,
                            hide_index=True,
                            disabled=["Tanggal", "Teknisi", "Customer", "Keperluan", "Bensin", "Toll", "Parkir", "Makan Teknisi", "Uang Makan", "Hotel", "Lain-lain", "Total", "Link Dokumen"],
                            column_config={
                                "Status Lunas": st.column_config.CheckboxColumn(
                                    "Status Lunas",
                                    pinned=True
                                ),
                                "Link Dokumen": st.column_config.LinkColumn(
                                    "Link Dokumen", 
                                    display_text="Buka Lampiran"
                                )
                            }
                        )
                        
                        col_adm_b1, col_adm_b2, col_adm_b3 = st.columns(3)
                        with col_adm_b1:
                            if st.button("Simpan Status", key="btn_simpan_status", use_container_width=True):
                                perubahan_terjadi = False
                                with st.spinner("Menyimpan status ke Google Sheets..."):
                                    for idx, row in edited_df.iterrows():
                                        nilai_baru_checkbox = row['Status Lunas']
                                        nilai_lama_checkbox = df_sheet.loc[idx, 'Status Lunas']
                                        
                                        if nilai_baru_checkbox != nilai_lama_checkbox:
                                            original_row = int(df_admin_filtered.loc[idx, 'original_row_index'])
                                            row_tek = str(df_admin_filtered.loc[idx, 'Teknisi'])
                                            status_teks = "Sudah Dibayar Admin" if nilai_baru_checkbox else ""
                                            update_payment_status(row_tek, original_row, status_teks)
                                            perubahan_terjadi = True
                                            
                                if perubahan_terjadi:
                                    st.success("Status pembayaran berhasil diperbarui.")
                                    st.rerun()
                                else:
                                    st.info("Tidak ada perubahan status pembayaran.")

                        with col_adm_b2:
                            df_csv = df_sheet[["Tanggal", "Teknisi", "Customer", "Keperluan", "Bensin", "Toll", "Parkir", "Makan Teknisi", "Uang Makan", "Hotel", "Lain-lain", "Total"]].copy()
                            for col_name in ["Tanggal", "Teknisi", "Customer", "Keperluan"]:
                                df_csv[col_name] = (
                                    df_csv[col_name]
                                    .astype(str)
                                    .str.replace(r"[\r\n]+", " ", regex=True)
                                    .str.strip()
                                )
                            for num_col in ["Bensin", "Toll", "Parkir", "Makan Teknisi", "Uang Makan", "Hotel", "Lain-lain", "Total"]:
                                df_csv[num_col] = pd.to_numeric(
                                    df_csv[num_col].astype(str).str.replace(",", "").str.strip(),
                                    errors="coerce"
                                ).fillna(0).astype("int64")
                            df_csv["Status Pembayaran"] = edited_df["Status Lunas"].apply(lambda x: "Lunas / Dibayar" if x else "Pending")
                            csv_bytes = df_csv.to_csv(index=False, sep=";").encode("utf-8-sig")
                            st.download_button(
                                "Download CSV",
                                data=csv_bytes,
                                file_name=f"Rekap_Finpac_{datetime.now().strftime('%Y%m%d')}.csv",
                                mime="text/csv",
                                use_container_width=True,
                            )

                        with col_adm_b3:
                            rekap_pdf_bytes = generate_admin_rekap_pdf(df_sheet, tgl_mulai_admin, tgl_akhir_admin, target_user)
                            st.download_button(
                                "Cetak PDF",
                                data=rekap_pdf_bytes,
                                file_name=f"Rekap_PDF_Finpac_{datetime.now().strftime('%Y%m%d')}.pdf",
                                mime="application/pdf",
                                use_container_width=True,
                            )
                                
                        total_terpilih = df_admin_filtered['Total_Angka'].sum()
                        st.metric(label="Total Pengeluaran", value=f"Rp {total_terpilih:,.0f}")
                    
                    else:
                        st.info("Tidak ada data laporan pada filter tersebut.")
                else:
                    st.info(f"Belum ada riwayat data laporan untuk {target_user}.")

    else:
        tab_titles = ["📝 Input Laporan", "📊 Riwayat & Rincian"]
        if is_asep:
            tab_titles.append("👥 Kelola User & Password")
        tabs = st.tabs(tab_titles)

        # --- TAB 1: INPUT LAPORAN ---
        with tabs[0]:
            if st.session_state.get("save_success_msg"):
                st.success(st.session_state.pop("save_success_msg"))

            if "draft_list" not in st.session_state:
                st.session_state.draft_list = []
                if 'saved_draft' in st.session_state and st.session_state.saved_draft:
                    old_d = dict(st.session_state.saved_draft)
                    old_d["draft_id"] = uuid.uuid4().hex
                    old_d["draft_title"] = f"{old_d.get('customer', 'Draf')} ({old_d.get('tgl_input', datetime.now().strftime('%Y-%m-%d'))})"
                    old_d["saved_at"] = datetime.now().strftime('%d/%m/%Y %H:%M')
                    st.session_state.draft_list.append(old_d)

            if st.session_state.draft_list:
                with st.expander(f"📂 Daftar Draf Tersimpan ({len(st.session_state.draft_list)})", expanded=False):
                    for idx_d, item_d in enumerate(list(st.session_state.draft_list)):
                        dc1, dc2, dc3 = st.columns([4, 1, 1])
                        total_d = (
                            int(item_d.get('bensin', 0)) + int(item_d.get('toll', 0)) + int(item_d.get('parkir', 0))
                            + int(item_d.get('makan_teknisi', 0)) + int(item_d.get('uang_makan', 0))
                            + int(item_d.get('hotel', 0)) + int(item_d.get('lain_lain', 0))
                        )
                        dc1.write(f"**{item_d.get('draft_title', 'Draf')}** — Rp {total_d:,.0f} • _{item_d.get('saved_at', '')}_")
                        if dc2.button("📂 Load", key=f"load_draft_{item_d['draft_id']}", use_container_width=True):
                            st.session_state.saved_draft = dict(item_d)
                            st.session_state.active_draft_id = item_d['draft_id']
                            st.toast(f"Draf '{item_d.get('draft_title')}' berhasil dimuat!", icon="📂")
                            st.rerun()
                        if dc3.button("🗑️ Hapus", key=f"del_draft_{item_d['draft_id']}", use_container_width=True):
                            st.session_state.draft_list = [x for x in st.session_state.draft_list if x['draft_id'] != item_d['draft_id']]
                            if st.session_state.get('active_draft_id') == item_d['draft_id']:
                                st.session_state.pop('saved_draft', None)
                                st.session_state.pop('active_draft_id', None)
                            st.rerun()

            if 'saved_draft' in st.session_state and st.session_state.saved_draft:
                col_draft_info, col_draft_clear = st.columns([4, 1])
                with col_draft_info:
                    cust_draft_name = st.session_state.saved_draft.get('customer', 'Tanpa Nama')
                    st.info(f"📂 **Draf Aktif!** Form di bawah telah diisi dari draf customer: **{cust_draft_name}**")
                with col_draft_clear:
                    if st.button("🗑️ Tutup Draf", use_container_width=True):
                        del st.session_state.saved_draft
                        st.session_state.pop('active_draft_id', None)
                        st.rerun()

            d = st.session_state.saved_draft if 'saved_draft' in st.session_state else {}
            opsi_biaya_default = d.get('opsi_biaya', ["Bensin", "Toll", "Parkir"])

            opsi_biaya = st.sidebar.multiselect("Pilih Input:", ["Bensin", "Toll", "Parkir", "Makan Teknisi", "Uang Makan", "Hotel", "Lain-lain"], default=opsi_biaya_default)
            lebar_kop = st.sidebar.slider("Lebar Kop (mm)", 30, 190, 70)
            spasi_bawah = st.sidebar.slider("Spasi Bawah (mm)", 10, 80, 50)
            lebar_nota = st.sidebar.slider("Lebar Nota (mm)", 50, 190, 90)
            kop_exist = os.path.exists(KOP_FILE_PATH)

            customer_options = [""] + CUSTOMER_LIST
            saved_cust = d.get('customer', '')
            if saved_cust and saved_cust in CUSTOMER_LIST[:-1]:
                default_cust_idx = customer_options.index(saved_cust)
                manual_default_val = ""
            elif saved_cust:
                default_cust_idx = customer_options.index("Other (Type manually)")
                manual_default_val = saved_cust
            else:
                default_cust_idx = 0
                manual_default_val = ""

            selected_cust_dropdown = st.selectbox("Nama Customer / Perusahaan:", customer_options, index=default_cust_idx)
            if selected_cust_dropdown == "Other (Type manually)":
                customer = st.text_input("Ketik Nama Customer secara manual:", value=manual_default_val)
            else:
                customer = selected_cust_dropdown

            with st.form("main_form", clear_on_submit=False):
                if kop_exist: 
                    st.image(KOP_FILE_PATH, width=int(lebar_kop * 3))
                
                c_id1, c_id2 = st.columns(2)
                nama_teknisi = c_id1.text_input("Nama Pelaksana", value=st.session_state.user_nama, disabled=True)
                
                tgl_default = d.get('tgl_input', datetime.now())
                if isinstance(tgl_default, str):
                    try:
                        tgl_default = datetime.strptime(tgl_default, '%Y-%m-%d').date()
                    except Exception:
                        tgl_default = datetime.now()
                tgl_input = c_id2.date_input("Tanggal Tugas", tgl_default)
                
                mesin_options = [""] + LIST_MESIN
                idx_mesin = mesin_options.index(d.get('mesin')) if d.get('mesin') in mesin_options else 0
                mesin = st.selectbox("Pilih Mesin:", mesin_options, index=idx_mesin)
                
                detail = st.text_area("Detail Pekerjaan:", value=d.get('detail', ''))
                keperluan = f"[{mesin}] {detail}" if mesin else detail
                
                bensin = toll = parkir = makan_teknisi = uang_makan = hotel = lain_lain = 0
                ket_lain_lain = ""
                col_a, col_b = st.columns(2)
                if "Bensin" in opsi_biaya: bensin = col_a.number_input("Bensin", min_value=0, value=int(d.get('bensin', 0)))
                if "Toll" in opsi_biaya: toll = col_b.number_input("Toll", min_value=0, value=int(d.get('toll', 0)))
                col_c, col_d = st.columns(2)
                if "Parkir" in opsi_biaya: parkir = col_c.number_input("Parkir", min_value=0, value=int(d.get('parkir', 0)))
                if "Makan Teknisi" in opsi_biaya: makan_teknisi = col_d.number_input("Makan Teknisi", min_value=0, value=int(d.get('makan_teknisi', 0)))
                
                if "Uang Makan" in opsi_biaya: uang_makan = st.number_input("Uang Makan (Luar Kota)", min_value=0, value=int(d.get('uang_makan', 0)))
                if "Hotel" in opsi_biaya: hotel = st.number_input("Biaya Hotel", min_value=0, value=int(d.get('hotel', 0)))
                if "Lain-lain" in opsi_biaya:
                    lain_lain = st.number_input("Lain-lain", min_value=0, value=int(d.get('lain_lain', 0)))
                    ket_lain_lain = st.text_input("Keterangan Lain-lain:", value=d.get('ket_lain_lain', ''), placeholder="Contoh: Pembelian sparepart darurat...")
                
                is_lembur = st.checkbox("⚠️ Centang jika kerja Lembur", value=d.get('is_lembur', False))
                
                bukti_files = st.file_uploader("📸 Nota", accept_multiple_files=True, type=['jpg','png','jpeg','pdf'])
                report_file = st.file_uploader("📄 Service Report", type=['pdf'])
                
                draft_title_input = st.text_input(
                    "Nama Draf (Opsional saat simpan draf):",
                    value=f"{customer if customer else 'Draf'} ({tgl_input.strftime('%d/%m/%Y')})"
                )

                c_form_btn1, c_form_btn2 = st.columns(2)
                with c_form_btn1:
                    btn_draft = st.form_submit_button("💾 SIMPAN DRAF LAPORAN")
                with c_form_btn2:
                    btn_preview = st.form_submit_button("🔍 TAMPILKAN PREVIEW LAPORAN")

            if btn_draft:
                new_draft_id = uuid.uuid4().hex
                draft_payload = {
                    "draft_id": new_draft_id,
                    "draft_title": draft_title_input.strip() if draft_title_input.strip() else f"{customer or 'Draf'} ({tgl_input.strftime('%d/%m/%Y')})",
                    "saved_at": datetime.now().strftime('%d/%m/%Y %H:%M'),
                    "customer": customer, "tgl_input": tgl_input, "mesin": mesin, "detail": detail,
                    "bensin": bensin, "toll": toll, "parkir": parkir, "makan_teknisi": makan_teknisi,
                    "uang_makan": uang_makan, "hotel": hotel, "lain_lain": lain_lain,
                    "ket_lain_lain": ket_lain_lain,
                    "is_lembur": is_lembur, "opsi_biaya": opsi_biaya
                }
                st.session_state.saved_draft = draft_payload
                st.session_state.active_draft_id = new_draft_id
                st.session_state.draft_list.insert(0, draft_payload)
                st.toast("✅ Draf isian laporan berhasil disimpan!", icon="💾")
                st.rerun()

            if btn_preview:
                if not customer.strip():
                    st.error("❌ Harap isi Nama Customer terlebih dahulu!")
                else:
                    with st.spinner("Menyiapkan preview laporan & lampiran..."):
                        try:
                            total = bensin + toll + parkir + makan_teknisi + uang_makan + hotel + lain_lain
                            tgl_iso = tgl_input.strftime('%Y-%m-%d')
                            tgl_cetak = tgl_input.strftime('%d/%m/%Y')
                            
                            pdf = FPDF()
                            pdf.add_page()
                            if kop_exist:
                                pdf.image(KOP_FILE_PATH, x=(210 - lebar_kop) / 2, y=10, w=lebar_kop)
                                pdf.set_y(10 + spasi_bawah) 
                            else:
                                pdf.set_y(20)
                            
                            pdf.set_font("Arial", "B", 11)
                            pdf.cell(0, 7, _pdf_safe_text(f"Customer: {customer}"), ln=True)
                            pdf.cell(0, 7, _pdf_safe_text(f"Pelaksana: {nama_teknisi} | Tanggal: {tgl_cetak}"), ln=True)
                            pdf.ln(2); pdf.set_font("Arial", "", 11)
                            pdf.multi_cell(0, 7, _pdf_safe_text(f"Pekerjaan: {keperluan}")); pdf.ln(5)
                            
                            pdf.set_font("Arial", "B", 11); pdf.set_fill_color(240, 240, 240)
                            pdf.cell(100, 10, " Kategori Biaya", 1, 0, 'L', True); pdf.cell(60, 10, " Nominal", 1, 1, 'L', True)
                            pdf.set_font("Arial", "", 11)
                            
                            dict_biaya = {"Bensin": bensin, "Toll": toll, "Parkir": parkir, "Makan Teknisi": makan_teknisi, "Uang Makan (LK)": uang_makan, "Hotel": hotel, "Lain-lain": lain_lain}
                            for k, v in dict_biaya.items():
                                if v > 0:
                                    pdf.cell(100, 8, _pdf_safe_text(f" {k}"), 1); pdf.cell(60, 8, _pdf_safe_text(f" Rp {v:,}"), 1, 1)
                            pdf.set_font("Arial", "B", 11); pdf.cell(100, 10, " TOTAL", 1, 0, 'L', True); pdf.cell(60, 10, _pdf_safe_text(f" Rp {total:,}"), 1, 1, 'L', True)

                            if lain_lain > 0 and ket_lain_lain.strip():
                                pdf.ln(3)
                                pdf.set_font("Arial", "I", 10)
                                pdf.multi_cell(0, 6, _pdf_safe_text(f"Keterangan Lain-lain: {ket_lain_lain.strip()}"))

                            if is_lembur:
                                pdf.ln(4)
                                pdf.set_fill_color(255, 255, 0)
                                pdf.set_font("Arial", "B", 11)
                                pdf.cell(160, 9, _pdf_safe_text(f" Belum termasuk lembur tgl ({tgl_cetak})"), 0, 1, 'L', True)

                            unique_id = uuid.uuid4().hex
                            temp_n = []; nota_pdfs = []
                            
                            if bukti_files:
                                pdf.add_page(); pdf.set_font("Arial", "B", 12); pdf.cell(0, 10, "LAMPIRAN NOTA:", ln=True); pdf.ln(5)
                                for i, f in enumerate(bukti_files):
                                    f.seek(0)
                                    if f.type == "application/pdf": 
                                        nota_pdfs.append(f)
                                    else:
                                        img = Image.open(f).convert("RGB")
                                        t_n = f"temp_nota_{unique_id}_{i}.jpg"
                                        img.save(t_n, "JPEG")
                                        temp_n.append(t_n)
                                        pdf.image(t_n, x=10, w=lebar_nota); pdf.ln(10)

                            main_out = f"temp_render_{unique_id}.pdf"
                            pdf.output(main_out)
                            
                            merger = PdfWriter()
                            merger.append(main_out)
                            for n_pdf in nota_pdfs:
                                n_pdf.seek(0)
                                merger.append(io.BytesIO(n_pdf.read()))
                            if report_file:
                                report_file.seek(0)
                                merger.append(io.BytesIO(report_file.read()))
                            
                            f_buf = io.BytesIO(); merger.write(f_buf); f_buf.seek(0)
                            merged_bytes = f_buf.getvalue()
                            rendered_pages = pdf_bytes_to_images(merged_bytes)
                            
                            st.session_state.preview_pages = rendered_pages
                            st.session_state.preview_pdf_bytes = merged_bytes
                            st.session_state.preview_data = {
                                "customer": customer, "tgl_iso": tgl_iso, "tgl_cetak": tgl_cetak, "nama_teknisi": nama_teknisi,
                                "keperluan": keperluan, "dict_biaya": dict_biaya, "bensin": bensin, "toll": toll, "parkir": parkir,
                                "makan_teknisi": makan_teknisi, "uang_makan": uang_makan, "hotel": hotel,
                                "lain_lain": lain_lain, "ket_lain_lain": ket_lain_lain, "total": total, "is_lembur": is_lembur
                            }
                            
                            if os.path.exists(main_out): os.remove(main_out)
                            for t in temp_n: 
                                if os.path.exists(t): os.remove(t)
                        
                        except Exception as e:
                            st.error(f"Gagal memproses Preview: {e}")

            if 'preview_data' in st.session_state and st.session_state.preview_data:
                st.markdown("---")
                st.subheader("📑 Preview Laporan (Sama dengan Hasil PDF)")
                
                p = st.session_state.preview_data
                rendered_pages = st.session_state.get("preview_pages", [])
                pdf_ready_bytes = st.session_state.get("preview_pdf_bytes")
                
                with st.container(border=True):
                    if rendered_pages:
                        for page_idx, page_img in enumerate(rendered_pages):
                            st.caption(f"Halaman {page_idx + 1} dari {len(rendered_pages)}")
                            st.image(page_img, use_container_width=True)
                    else:
                        if kop_exist:
                            st.image(KOP_FILE_PATH, width=int(lebar_kop * 3))
                        st.markdown(f"### **Customer: {p.get('customer', '')}**")
                        st.write(f"**Pelaksana:** {p.get('nama_teknisi', '')} | **Tanggal:** {p.get('tgl_cetak', '')}")
                        st.write(f"**Detail Pekerjaan:** {p.get('keperluan', '')}")
                        st.divider()
                        df_preview_biaya = pd.DataFrame([
                            {"Kategori Biaya": k, "Nominal": f"Rp {v:,.0f}"} 
                            for k, v in p.get('dict_biaya', {}).items() if v > 0
                        ])
                        if not df_preview_biaya.empty:
                            st.table(df_preview_biaya)
                        if p.get('lain_lain', 0) > 0 and p.get('ket_lain_lain', '').strip():
                            st.caption(f"📝 Keterangan Lain-lain: {p.get('ket_lain_lain')}")
                        st.markdown(f"### **TOTAL PENGELUARAN: Rp {p.get('total', 0):,.0f}**")

                st.write("")
                safe_cust_file = re.sub(r"[^A-Za-z0-9_-]+", "_", str(p.get("customer", "Laporan"))).strip("_") or "Laporan"
                pdf_filename = f"Laporan_{safe_cust_file}_{p.get('tgl_iso', datetime.now().strftime('%Y-%m-%d'))}.pdf"

                col_conf1, col_conf2, col_conf3 = st.columns(3)
                
                with col_conf1:
                    if st.button("✅ Simpan ke Database", use_container_width=True):
                        with st.spinner("Mengunggah data..."):
                            saved_ok = append_to_sheets(
                                p['nama_teknisi'], 
                                [p['tgl_iso'], p['customer'], p['nama_teknisi'], p['keperluan'], 
                                 p['bensin'], p['toll'], p['parkir'], p['makan_teknisi'], 
                                 p['uang_makan'], p['hotel'], p['lain_lain'], p['total'], "", ""], 
                                p['is_lembur']
                            )
                            if saved_ok:
                                st.session_state.save_success_msg = f"✅ Data {p['customer']} Berhasil Disimpan ke Database!"
                                if st.session_state.get('active_draft_id'):
                                    st.session_state.draft_list = [
                                        x for x in st.session_state.draft_list if x['draft_id'] != st.session_state['active_draft_id']
                                    ]
                                    st.session_state.pop('active_draft_id', None)

                                st.session_state.pop('preview_data', None)
                                st.session_state.pop('preview_pages', None)
                                st.session_state.pop('preview_pdf_bytes', None)
                                st.session_state.pop('saved_draft', None)
                                st.rerun()

                with col_conf2:
                    if pdf_ready_bytes:
                        st.download_button(
                            "🖨️ Download / Print PDF",
                            data=pdf_ready_bytes,
                            file_name=pdf_filename,
                            mime="application/pdf",
                            use_container_width=True,
                        )
                    else:
                        st.button("🖨️ Download / Print PDF", disabled=True, use_container_width=True)

                with col_conf3:
                    if st.button("❌ Batal / Edit Kembali", use_container_width=True):
                        st.session_state.pop('preview_data', None)
                        st.session_state.pop('preview_pages', None)
                        st.session_state.pop('preview_pdf_bytes', None)
                        st.rerun()

        # --- TAB 2: RIWAYAT MANDIRI (DENGAN FORM ANTI-MALLOC CRASH) ---
        with tabs[1]:
            col_rh1, col_rh2 = st.columns([5, 1])
            with col_rh1:
                st.header(f"📊 Riwayat: {st.session_state.user_nama}")
            with col_rh2:
                if st.button("🔄 Refresh", use_container_width=True):
                    st.rerun()
            
            st.write("📅 **Filter Tanggal & Status Riwayat**")
            col_u1, col_u2, col_u3 = st.columns(3)
            tgl_mulai_user = col_u1.date_input("Dari Tanggal", datetime.now() - timedelta(days=30), key="d1_user")
            tgl_akhir_user = col_u2.date_input("Sampai Tanggal", datetime.now(), key="d2_user")
            filter_status_user = col_u3.selectbox("Status Pembayaran", ["Semua Status", "Belum Lunas (Pending)", "Lunas / Dibayar"], key="f_status_user")
            st.divider()

            df = get_user_data(st.session_state.user_nama)
            if not df.empty:
                df['original_row_index'] = df.index + 2
                
                mask_user = (df['Tanggal'].dt.date >= tgl_mulai_user) & (df['Tanggal'].dt.date <= tgl_akhir_user)
                status_user_lower = df['Status Bayar'].astype(str).str.lower()
                is_user_lunas = status_user_lower.str.contains('dibayar') | status_user_lower.str.contains('lunas')
                if filter_status_user == "Belum Lunas (Pending)":
                    mask_user = mask_user & (~is_user_lunas)
                elif filter_status_user == "Lunas / Dibayar":
                    mask_user = mask_user & is_user_lunas

                df_filtered = df.loc[mask_user].copy()
                
                if not df_filtered.empty:
                    total_user_filtered = pd.to_numeric(df_filtered['Total'].astype(str).str.replace(',', ''), errors='coerce').fillna(0.0).sum()
                    m_u1, m_u2 = st.columns(2)
                    m_u1.metric("💰 Total Pengeluaran (Sesuai Filter)", f"Rp {total_user_filtered:,.0f}")
                    m_u2.metric("📋 Jumlah Laporan", f"{len(df_filtered)} Laporan")
                    st.write("")

                    for i, row in df_filtered.iterrows():
                        tgl_str = row['Tanggal'].strftime('%d/%m/%Y')
                        cust_name = row.get('Customer', 'Unknown')
                        label_hyperlink = f"{cust_name}_{tgl_str}"
                        lembur_marker = " 🟨 (Lembur)" if row.get('Is_Lembur', False) else ""

                        with st.expander(f"📅 {tgl_str} - {cust_name}{lembur_marker}"):
                            status_bayar_user = str(row.iloc[13]) if len(row) >= 14 else ""
                            is_paid_row = ('dibayar' in status_bayar_user.lower()) or ('lunas' in status_bayar_user.lower())
                            if is_paid_row:
                                st.success("💰 **Bon Sudah Dibayarkan oleh Admin**")
                            else:
                                st.warning("⏳ **Status: Menunggu Pembayaran (Pending)**")
                                
                            raw_link = row.iloc[12] if len(row) >= 13 else ""
                            display_link = ""
                            if 'HYPERLINK' in str(raw_link):
                                urls = re.findall(r'"(http[^"]+)"', str(raw_link))
                                if urls: display_link = urls[0]
                            elif str(raw_link).startswith("http"):
                                display_link = str(raw_link)

                            if display_link:
                                st.success(f"🔗 [{label_hyperlink}]({display_link})")
                            
                            st.divider()
                            
                            if not is_paid_row:
                                with st.form(key=f"form_link_update_{i}"):
                                    st.write("🔗 **Update Link GDrive (Label otomatis rapi):**")
                                    link_val = st.text_input("Paste Link PDF:", value=display_link, label_visibility="collapsed")
                                    btn_save_link = st.form_submit_button("💾 Simpan Link")
                                    
                                    if btn_save_link:
                                        if update_gdrive_link(st.session_state.user_nama, int(row['original_row_index']), link_val, label_hyperlink):
                                            st.toast("Link berhasil disimpan!", icon="✅")
                                            st.rerun()

                                st.divider()

                            list_kategori = {"Bensin": "Bensin", "Toll": "Toll", "Parkir": "Parkir", "Makan Teknisi": "Makan Teknisi", "Uang Makan": "Uang Makan", "Hotel": "Hotel", "Lain-lain": "Lain-lain"}
                            for label, kolom in list_kategori.items():
                                values_cell = row.get(kolom, 0)
                                try:
                                    val = float(str(values_cell).replace(',', ''))
                                    if val > 0: st.write(f"✅ {label}: Rp {val:,.0f}")
                                except Exception: continue
                            
                            st.subheader(f"Total: Rp {float(str(row.get('Total', 0)).replace(',', '')):,.0f}")
                            
                            if not is_paid_row:
                                if st.button(f"🗑️ Hapus Laporan Ini", key=f"del_lap_{i}"):
                                    delete_user_row(st.session_state.user_nama, int(row['original_row_index']) - 1)
                                    st.success("Data berhasil dihapus!"); st.rerun()
                else:
                    st.info(f"Tidak ada laporan pada filter tersebut ({tgl_mulai_user.strftime('%d/%m/%Y')} hingga {tgl_akhir_user.strftime('%d/%m/%Y')}).")
            else:
                st.info("Belum ada data riwayat sama sekali.")

        # --- TAB 3: KELOLA USER & PASSWORD (KHUSUS ASEP WAHYU) ---
        if is_asep:
            with tabs[2]:
                st.header("👥 Manajemen User & Password")
                st.write("Tambah user teknisi baru, ubah password, atau hapus user tambahan.")

                col_u_add, col_u_edit = st.columns(2)

                with col_u_add:
                    with st.form("form_tambah_user"):
                        st.subheader("➕ Tambah User Baru")
                        new_user_name = st.text_input("Nama User Baru")
                        new_user_pwd = st.text_input("Password Awal", type="password")
                        new_user_pwd2 = st.text_input("Ulangi Password Awal", type="password")
                        btn_add_user = st.form_submit_button("Simpan User Baru", use_container_width=True)

                        if btn_add_user:
                            if not new_user_name.strip():
                                st.error("Nama user tidak boleh kosong.")
                            elif not new_user_pwd:
                                st.error("Password tidak boleh kosong.")
                            elif new_user_pwd != new_user_pwd2:
                                st.error("Konfirmasi password tidak sama.")
                            elif new_user_name.strip() in creds_map:
                                st.error("Nama user sudah terdaftar. Gunakan menu Edit Password.")
                            else:
                                ok, msg = save_user_credential(new_user_name.strip(), new_user_pwd)
                                if ok:
                                    st.success(msg)
                                    st.rerun()
                                else:
                                    st.error(msg)

                with col_u_edit:
                    with st.form("form_edit_password"):
                        st.subheader("🔑 Edit Password User")
                        existing_users = [u for u in creds_map.keys() if u != "Admin"] + ["Admin"]
                        selected_edit_user = st.selectbox("Pilih User", existing_users)
                        edit_pwd_baru = st.text_input("Password Baru", type="password")
                        edit_pwd_konf = st.text_input("Konfirmasi Password Baru", type="password")
                        btn_edit_pwd = st.form_submit_button("Update Password", use_container_width=True)

                        if btn_edit_pwd:
                            if not edit_pwd_baru:
                                st.error("Password baru tidak boleh kosong.")
                            elif edit_pwd_baru != edit_pwd_konf:
                                st.error("Konfirmasi password baru tidak sama.")
                            else:
                                ok, msg = save_user_credential(selected_edit_user, edit_pwd_baru)
                                if ok:
                                    st.success(msg)
                                    st.rerun()
                                else:
                                    st.error(msg)

                st.divider()
                st.subheader("🗑️ Hapus User Tambahan")
                deletable_users = [u for u in creds_map.keys() if u not in USERS_CREDENTIALS]
                if deletable_users:
                    col_del_u, col_del_b = st.columns([3, 1])
                    user_to_delete = col_del_u.selectbox("Pilih User untuk Dihapus", deletable_users, key="del_user_select")
                    if col_del_b.button("🗑️ Hapus User", use_container_width=True):
                        ok, msg = delete_user_credential(user_to_delete)
                        if ok:
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)
                else:
                    st.caption("Tidak ada user tambahan yang dapat dihapus.")

                st.divider()
                st.subheader("📋 Daftar User Terdaftar")
                df_users_view = pd.DataFrame([
                    {"Nama User": u, "Role": "Admin" if u == "Admin" else "Teknisi"}
                    for u in creds_map.keys()
                ])
                st.dataframe(df_users_view, use_container_width=True, hide_index=True)
