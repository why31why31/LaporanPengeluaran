import io
import json
import base64
from datetime import datetime, date, timedelta
import urllib.parse
import requests
import pandas as pd
import streamlit as st
from fpdf import FPDF
from pypdf import PdfReader, PdfWriter

# ==============================================================================
# KONFIGURASI HALAMAN & ENDPOINT
# ==============================================================================
st.set_page_config(
    page_title="Finpac ServiceApp",
    page_icon="📋",
    layout="wide",
)

SCRIPT_URL = "https://script.google.com/macros/s/AKfycbyWNOrv_y8LAauZQT86acpt_vxjJ-XEhpeve-LuatVdHuHMYg1iRRxjeRBsyjLmHXes/exec"

USERS_CREDENTIALS = {
    "Asep Wahyu": "as1",
    "Wahyu": "wahyu123",
    "Rangga": "rangga123",
    "Ali": "ali123",
    "Karim": "karim123",
    "Admin": "adminfinpac",
}

TEKNISI_LIST = ["Asep Wahyu", "Wahyu", "Rangga", "Ali", "Karim"]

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
    "Other (Type manually)",
]

MESIN_LIST = [
    "Kilian",
    "Romaco",
    "Macofar",
    "Siebler",
    "MG2",
    "Frewitt",
    "Truking",
    "FrymaKoruma",
    "Stephan",
    "Lainnya",
]

BIAYA_OPTIONS = [
    "Bensin",
    "Toll",
    "Parkir",
    "Makan Teknisi",
    "Uang Makan",
    "Hotel",
    "Lain-lain",
]

STATUS_OPTIONS = [
    "Semua Status",
    "Belum Lunas (Pending)",
    "Lunas / Dibayar",
]


# ==============================================================================
# HELPER GOOGLE APPS SCRIPT & DATA
# ==============================================================================
def post_to_script(payload: dict) -> tuple[bool, dict | str]:
    try:
        resp = requests.post(
            SCRIPT_URL,
            data=json.dumps(payload),
            headers={"Content-Type": "text/plain; charset=utf-8"},
            timeout=60,
        )
        if resp.status_code == 200:
            text = resp.text.strip()
            if not text:
                return True, {}
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed.get("status") == "success", parsed
            return True, text
        return False, f"HTTP {resp.status_code}: {resp.text}"
    except Exception as exc:
        return False, str(exc)


@st.cache_data(ttl=15, show_spinner=False)
def get_sheet_data(nama_user: str) -> list[list]:
    try:
        encoded = urllib.parse.quote(nama_user)
        resp = requests.get(f"{SCRIPT_URL}?sheetName={encoded}", timeout=45)
        if resp.status_code == 200:
            decoded = resp.json()
            if isinstance(decoded, list):
                rows = []
                for row in decoded:
                    if not isinstance(row, list) or len(row) == 0:
                        continue
                    r = list(row)
                    while len(r) <= 13:
                        r.append("")
                    rows.append(r)
                return rows
    except Exception as exc:
        st.error(f"Error ambil data Google Sheets: {exc}")
    return []


def parse_row_date(raw_val) -> date | None:
    if raw_val is None:
        return None
    s = str(raw_val).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except Exception:
        return None


def is_row_lunas(row: list) -> bool:
    status_str = str(row[13]).lower() if len(row) > 13 else ""
    return ("lunas" in status_str) or ("dibayar" in status_str)


def format_rupiah(val: float | int) -> str:
    return f"Rp {int(round(val)):,}".replace(",", ".")


# ==============================================================================
# GENERATOR PDF LAPORAN & PENGGABUNGAN LAMPIRAN
# ==============================================================================
def build_merged_pdf(
    nama_user: str,
    tanggal_tugas: date,
    customer: str,
    mesin: str,
    detail: str,
    biaya: dict[str, int],
    ket_lain_lain: str,
    is_lembur: bool,
    lebar_kop: int,
    spasi_bawah: int,
    nota_items: list[dict],
    service_report_bytes: bytes | None,
) -> bytes:
    pdf = FPDF(unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Kop surat jika tersedia
    kop_path = "assets/kop_tetap.jpg"
    try:
        pdf.image(kop_path, x=(210 - lebar_kop) / 2, y=12, w=lebar_kop)
        pdf.set_y(12 + (lebar_kop * 0.35) + (spasi_bawah * 0.2))
    except Exception:
        pdf.set_y(20)

    def clean_txt(t: str) -> str:
        return t.encode("latin-1", errors="replace").decode("latin-1")

    tgl_str = tanggal_tugas.strftime("%d/%m/%Y")
    keperluan = f"[{mesin}] {detail}"

    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 8, clean_txt(f"Customer: {customer}"), ln=True)

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, clean_txt(f"Pelaksana: {nama_user} | Tanggal: {tgl_str}"), ln=True)

    pdf.set_font("Helvetica", "", 11)
    pdf.multi_cell(0, 6, clean_txt(f"Pekerjaan: {keperluan}"))
    pdf.ln(5)

    total = sum(biaya.values())
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(224, 224, 224)
    pdf.cell(110, 8, "Kategori Biaya", border=1, fill=True)
    pdf.cell(70, 8, "Nominal", border=1, fill=True, ln=True)

    pdf.set_font("Helvetica", "", 10)
    label_map = [
        ("Bensin", biaya.get("Bensin", 0)),
        ("Toll", biaya.get("Toll", 0)),
        ("Parkir", biaya.get("Parkir", 0)),
        ("Makan Teknisi", biaya.get("Makan Teknisi", 0)),
        ("Uang Makan", biaya.get("Uang Makan", 0)),
        ("Hotel", biaya.get("Biaya Hotel", 0)),
        ("Lain-lain", biaya.get("Lain-lain", 0)),
    ]
    for nama_label, nominal in label_map:
        if nominal > 0:
            pdf.cell(110, 7, clean_txt(nama_label), border=1)
            pdf.cell(70, 7, clean_txt(format_rupiah(nominal)), border=1, ln=True)

    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(110, 8, "TOTAL", border=1)
    pdf.cell(70, 8, clean_txt(format_rupiah(total)), border=1, ln=True)

    if biaya.get("Lain-lain", 0) > 0 and ket_lain_lain.strip():
        pdf.ln(3)
        pdf.set_font("Helvetica", "I", 10)
        pdf.multi_cell(0, 6, clean_txt(f"Keterangan Lain-lain: {ket_lain_lain.strip()}"))

    if is_lembur:
        pdf.ln(5)
        pdf.set_fill_color(255, 255, 0)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 8, clean_txt(f"Belum termasuk lembur tgl ({tgl_str})"), border=1, fill=True, ln=True)

    # Halaman lampiran nota gambar
    for idx, item in enumerate(nota_items):
        if not item.get("isPdf", False) and item.get("bytes"):
            pdf.add_page()
            pdf.set_font("Helvetica", "B", 12)
            pdf.cell(0, 8, clean_txt(f"LAMPIRAN NOTA ({idx + 1}): {item.get('name', 'Nota')}"), ln=True)
            img_stream = io.BytesIO(item["bytes"])
            try:
                pdf.image(img_stream, x=15, y=25, w=180)
            except Exception:
                pdf.cell(0, 8, clean_txt("(Gambar tidak dapat ditampilkan di PDF)"), ln=True)

    base_pdf_bytes = bytes(pdf.output())

    # Gabungkan PDF tambahan (nota PDF + Service Report PDF)
    extra_pdfs = []
    for item in nota_items:
        if item.get("isPdf", False) and item.get("bytes"):
            extra_pdfs.append(item["bytes"])
    if service_report_bytes:
        extra_pdfs.append(service_report_bytes)

    if not extra_pdfs:
        return base_pdf_bytes

    try:
        writer = PdfWriter()
        reader_main = PdfReader(io.BytesIO(base_pdf_bytes))
        for page in reader_main.pages:
            writer.add_page(page)

        for pdf_data in extra_pdfs:
            reader_extra = PdfReader(io.BytesIO(pdf_data))
            for page in reader_extra.pages:
                writer.add_page(page)

        out_buf = io.BytesIO()
        writer.write(out_buf)
        return out_buf.getvalue()
    except Exception:
        return base_pdf_bytes


# ==============================================================================
# HALAMAN LOGIN
# ==============================================================================
def render_login():
    col_l, col_m, col_r = st.columns([1, 1.4, 1])
    with col_m:
        st.markdown("### 🔒 Akses Terkunci")
        st.caption("PT. Finpac Anugerah Indonesia")

        try:
            st.image("assets/app_icon.png", width=90)
        except Exception:
            pass

        selected_user = st.selectbox("Pilih Nama Anda:", options=[""] + list(USERS_CREDENTIALS.keys()))
        password = st.text_input("Masukkan Password Anda:", type="password")

        if st.button("MASUK", type="primary", use_container_width=True):
            if selected_user and USERS_CREDENTIALS.get(selected_user) == password:
                st.session_state["logged_in_user"] = selected_user
                st.rerun()
            else:
                st.error("❌ Password Salah atau User belum dipilih!")


# ==============================================================================
# HALAMAN TEKNISI
# ==============================================================================
def render_teknisi_screen(nama_user: str):
    if "drafts" not in st.session_state:
        st.session_state["drafts"] = []
    if "nota_files" not in st.session_state:
        st.session_state["nota_files"] = []
    if "service_report_bytes" not in st.session_state:
        st.session_state["service_report_bytes"] = None
    if "service_report_name" not in st.session_state:
        st.session_state["service_report_name"] = None
    if "active_draft_id" not in st.session_state:
        st.session_state["active_draft_id"] = None

    # Sidebar Teknisi
    with st.sidebar:
        st.markdown(f"### Halo, {nama_user}")
        if st.button("Log Out", use_container_width=True):
            st.session_state.pop("logged_in_user", None)
            st.rerun()

        st.divider()
        selected_biaya = st.multiselect(
            "Pilih Input Pengeluaran:",
            options=BIAYA_OPTIONS,
            default=["Bensin", "Toll", "Parkir"],
        )
        lebar_kop = st.slider("Lebar Kop PDF (mm)", min_value=30, max_value=150, value=70)
        spasi_bawah = st.slider("Spasi Bawah PDF (mm)", min_value=10, max_value=100, value=50)

    tab_input, tab_riwayat = st.tabs(["📝 Input Laporan", "📊 Riwayat"])

    # --- TAB 1: INPUT LAPORAN ---
    with tab_input:
        try:
            st.image("assets/kop_tetap.jpg", width=lebar_kop * 2)
        except Exception:
            pass

        st.subheader("Informasi Pekerjaan")
        c1, c2 = st.columns(2)
        with c1:
            st.text_input("Nama Pelaksana", value=nama_user, disabled=True)
        with c2:
            tgl_tugas = st.date_input("Tanggal Tugas", value=date.today(), format="YYYY/MM/DD")

        cust_choice = st.selectbox("Nama Customer / Perusahaan:", options=[""] + CUSTOMER_LIST)
        if cust_choice == "Other (Type manually)":
            customer_name = st.text_input("Ketik nama customer secara manual:", value="")
        else:
            customer_name = cust_choice

        mesin_choice = st.selectbox("Pilih Mesin:", options=MESIN_LIST)
        detail_pekerjaan = st.text_area("Detail Pekerjaan:", height=90)

        st.subheader("Rincian Biaya Pengeluaran")
        biaya_vals = {
            "Bensin": 0,
            "Toll": 0,
            "Parkir": 0,
            "Makan Teknisi": 0,
            "Uang Makan": 0,
            "Biaya Hotel": 0,
            "Lain-lain": 0,
        }

        col_b1, col_b2 = st.columns(2)
        with col_b1:
            if "Bensin" in selected_biaya:
                biaya_vals["Bensin"] = int(st.number_input("Bensin", min_value=0, step=1000, value=0))
            if "Parkir" in selected_biaya:
                biaya_vals["Parkir"] = int(st.number_input("Parkir", min_value=0, step=1000, value=0))
            if "Uang Makan" in selected_biaya:
                biaya_vals["Uang Makan"] = int(st.number_input("Uang Makan", min_value=0, step=5000, value=0))
        with col_b2:
            if "Toll" in selected_biaya:
                biaya_vals["Toll"] = int(st.number_input("Toll", min_value=0, step=1000, value=0))
            if "Makan Teknisi" in selected_biaya:
                biaya_vals["Makan Teknisi"] = int(st.number_input("Makan Teknisi", min_value=0, step=5000, value=0))
            if "Lain-lain" in selected_biaya:
                biaya_vals["Lain-lain"] = int(st.number_input("Lain-lain", min_value=0, step=1000, value=0))

        if "Hotel" in selected_biaya:
            biaya_vals["Biaya Hotel"] = int(st.number_input("Biaya Hotel", min_value=0, step=10000, value=0))

        ket_lain_lain = ""
        if "Lain-lain" in selected_biaya:
            ket_lain_lain = st.text_input("Keterangan Lain-lain:", placeholder="Contoh: Pembelian sparepart darurat...")

        is_lembur = st.checkbox("Centang ini jika termasuk kerja Lembur")

        st.subheader("Dokumen Lampiran")
        uploaded_notas = st.file_uploader(
            "Upload Nota (Foto/PDF)",
            type=["jpg", "jpeg", "png", "pdf"],
            accept_multiple_files=True,
        )
        if uploaded_notas:
            existing_names = {n["name"] for n in st.session_state["nota_files"]}
            for up in uploaded_notas:
                if up.name not in existing_names:
                    st.session_state["nota_files"].append(
                        {
                            "name": up.name,
                            "bytes": up.getvalue(),
                            "isPdf": up.name.lower().endswith(".pdf"),
                        }
                    )

        if st.session_state["nota_files"]:
            st.caption("Lampiran Nota Terpilih:")
            for idx, n_item in enumerate(st.session_state["nota_files"]):
                col_n1, col_n2 = st.columns([6, 1])
                with col_n1:
                    st.write(f"- {n_item['name']}")
                with col_n2:
                    if st.button("Hapus", key=f"del_nota_{idx}"):
                        st.session_state["nota_files"].pop(idx)
                        st.rerun()

        uploaded_sr = st.file_uploader("Service Report (PDF saja)", type=["pdf"], accept_multiple_files=False)
        if uploaded_sr:
            st.session_state["service_report_bytes"] = uploaded_sr.getvalue()
            st.session_state["service_report_name"] = uploaded_sr.name

        if st.session_state["service_report_name"]:
            col_sr1, col_sr2 = st.columns([6, 1])
            with col_sr1:
                st.success(f"Service Report: {st.session_state['service_report_name']}")
            with col_sr2:
                if st.button("Hapus SR", key="del_sr"):
                    st.session_state["service_report_bytes"] = None
                    st.session_state["service_report_name"] = None
                    st.rerun()

        st.divider()
        act1, act2, act3 = st.columns([1.5, 1.5, 2.5])

        with act1:
            draft_title = st.text_input(
                "Nama Draf",
                value=f"{customer_name or 'Draf'} ({tgl_tugas.strftime('%d/%m/%Y')})",
                label_visibility="collapsed",
            )
            if st.button("💾 Simpan Draf", use_container_width=True):
                total_b = sum(biaya_vals.values())
                draft_id = f"draft_{int(datetime.now().timestamp() * 1000)}"
                serialized_notas = [
                    {
                        "name": x["name"],
                        "base64": base64.b64encode(x["bytes"]).decode("utf-8"),
                        "isPdf": x.get("isPdf", False),
                    }
                    for x in st.session_state["nota_files"]
                ]
                sr_b64 = (
                    base64.b64encode(st.session_state["service_report_bytes"]).decode("utf-8")
                    if st.session_state["service_report_bytes"]
                    else None
                )
                st.session_state["drafts"].insert(
                    0,
                    {
                        "id": draft_id,
                        "title": draft_title.strip() or f"Draf {datetime.now().strftime('%d/%m %H:%M')}",
                        "savedAt": datetime.now().strftime("%d/%m/%Y %H:%M"),
                        "totalBiaya": total_b,
                        "lampiranCount": len(serialized_notas) + (1 if sr_b64 else 0),
                        "customer": customer_name,
                        "mesin": mesin_choice,
                        "detail": detail_pekerjaan,
                        "biaya": biaya_vals.copy(),
                        "ketLainLain": ket_lain_lain,
                        "lembur": is_lembur,
                        "tanggal": tgl_tugas.isoformat(),
                        "notas": serialized_notas,
                        "serviceReportBase64": sr_b64,
                        "serviceReportName": st.session_state["service_report_name"],
                    },
                )
                st.session_state["active_draft_id"] = draft_id
                st.success("💾 Draf tersimpan di sesi ini.")

        with act2:
            if st.button("📂 Daftar Draf", use_container_width=True):
                st.session_state["show_draft_box"] = not st.session_state.get("show_draft_box", False)

        with act3:
            kirim_clicked = st.button("🚀 Simpan ke Database", type="primary", use_container_width=True)

        if st.session_state.get("show_draft_box", False):
            st.markdown("#### Draf Tersimpan")
            if not st.session_state["drafts"]:
                st.info("Belum ada draf tersimpan.")
            else:
                for d_idx, d_item in enumerate(list(st.session_state["drafts"])):
                    d_col1, d_col2, d_col3 = st.columns([4, 1, 1])
                    with d_col1:
                        st.write(
                            f"**{d_item['title']}** — {format_rupiah(d_item['totalBiaya'])} "
                            f"({d_item['lampiranCount']} lampiran) • {d_item['savedAt']}"
                        )
                    with d_col2:
                        if st.button("Load", key=f"load_d_{d_idx}"):
                            loaded_notas = []
                            for n in d_item.get("notas", []):
                                loaded_notas.append(
                                    {
                                        "name": n["name"],
                                        "bytes": base64.b64decode(n["base64"]),
                                        "isPdf": n.get("isPdf", False),
                                    }
                                )
                            st.session_state["nota_files"] = loaded_notas
                            if d_item.get("serviceReportBase64"):
                                st.session_state["service_report_bytes"] = base64.b64decode(
                                    d_item["serviceReportBase64"]
                                )
                                st.session_state["service_report_name"] = d_item.get("serviceReportName")
                            st.session_state["active_draft_id"] = d_item["id"]
                            st.info(
                                f"Draf dimuat: Customer={d_item.get('customer')}, Mesin={d_item.get('mesin')}, "
                                f"Detail={d_item.get('detail')}"
                            )
                    with d_col3:
                        if st.button("Hapus", key=f"del_d_{d_idx}"):
                            st.session_state["drafts"].pop(d_idx)
                            st.rerun()

        if kirim_clicked:
            if not customer_name.strip():
                st.error("❌ Harap isi Nama Customer terlebih dahulu!")
            else:
                with st.spinner("Mengirim data ke Google Sheets..."):
                    total_biaya = sum(biaya_vals.values())
                    keperluan_full = f"[{mesin_choice}] {detail_pekerjaan}"
                    row_data = [
                        tgl_tugas.strftime("%Y-%m-%d"),
                        customer_name.strip(),
                        nama_user,
                        keperluan_full,
                        str(biaya_vals["Bensin"]),
                        str(biaya_vals["Toll"]),
                        str(biaya_vals["Parkir"]),
                        str(biaya_vals["Makan Teknisi"]),
                        str(biaya_vals["Uang Makan"]),
                        str(biaya_vals["Biaya Hotel"]),
                        str(biaya_vals["Lain-lain"]),
                        str(total_biaya),
                        "",
                        "Menunggu Pembayaran (Pending)",
                    ]

                    ok, info = post_to_script(
                        {
                            "action": "appendData",
                            "sheetName": nama_user,
                            "rowData": row_data,
                        }
                    )

                if ok:
                    if st.session_state.get("active_draft_id"):
                        st.session_state["drafts"] = [
                            d for d in st.session_state["drafts"] if d["id"] != st.session_state["active_draft_id"]
                        ]
                        st.session_state["active_draft_id"] = None
                    st.session_state["nota_files"] = []
                    st.session_state["service_report_bytes"] = None
                    st.session_state["service_report_name"] = None
                    get_sheet_data.clear()
                    st.success("✅ Data Laporan Berhasil Disimpan ke Google Sheets!")

                    pdf_bytes = build_merged_pdf(
                        nama_user=nama_user,
                        tanggal_tugas=tgl_tugas,
                        customer=customer_name.strip(),
                        mesin=mesin_choice,
                        detail=detail_pekerjaan,
                        biaya=biaya_vals,
                        ket_lain_lain=ket_lain_lain,
                        is_lembur=is_lembur,
                        lebar_kop=lebar_kop,
                        spasi_bawah=spasi_bawah,
                        nota_items=[],
                        service_report_bytes=None,
                    )
                    safe_cust = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in customer_name.strip())
                    st.download_button(
                        label="⬇️ Unduh PDF Rekap Laporan",
                        data=pdf_bytes,
                        file_name=f"Laporan_{safe_cust}_{tgl_tugas.strftime('%d-%m-%Y')}.pdf",
                        mime="application/pdf",
                    )
                else:
                    st.error(f"❌ Gagal simpan ke server: {info}")

    # --- TAB 2: RIWAYAT ---
    with tab_riwayat:
        col_h1, col_h2 = st.columns([6, 1])
        with col_h1:
            st.subheader("Riwayat Laporan")
        with col_h2:
            if st.button("🔄 Refresh", use_container_width=True):
                get_sheet_data.clear()
                st.rerun()

        f_col1, f_col2, f_col3 = st.columns(3)
        with f_col1:
            start_dt = st.date_input("Dari Tanggal", value=date.today() - timedelta(days=30), key="hist_start")
        with f_col2:
            end_dt = st.date_input("Sampai Tanggal", value=date.today(), key="hist_end")
        with f_col3:
            status_filter = st.selectbox("Status Pembayaran", options=STATUS_OPTIONS, key="hist_status")

        raw_rows = get_sheet_data(nama_user)
        filtered = []
        for idx in range(1, len(raw_rows)):
            row = raw_rows[idx]
            r_date = parse_row_date(row[0])
            if r_date and (r_date < start_dt or r_date > end_dt):
                continue

            lunas = is_row_lunas(row)
            if status_filter == "Belum Lunas (Pending)" and lunas:
                continue
            if status_filter == "Lunas / Dibayar" and not lunas:
                continue

            filtered.append({"rowIndex": idx + 1, "rowData": row, "dateObj": r_date or date.min})

        filtered.sort(key=lambda x: x["dateObj"], reverse=True)

        total_pengeluaran = 0.0
        for item in filtered:
            r = item["rowData"]
            try:
                total_pengeluaran += float(r[11])
            except Exception:
                pass

        m1, m2 = st.columns(2)
        m1.metric("Total Pengeluaran", format_rupiah(total_pengeluaran))
        m2.metric("Jumlah Laporan", f"{len(filtered)} Laporan")

        if not filtered:
            st.info("Belum ada data riwayat yang sesuai filter.")
        else:
            for item in filtered:
                row = item["rowData"]
                actual_row_idx = item["rowIndex"]
                tgl_disp = item["dateObj"].strftime("%d/%m/%Y") if item["dateObj"] != date.min else str(row[0])
                cust_disp = str(row[1]) if len(row) > 1 else "-"
                status_disp = str(row[13]) if len(row) > 13 and str(row[13]).strip() else "Menunggu Pembayaran (Pending)"
                link_val = str(row[12]).strip() if len(row) > 12 else ""
                lunas = is_row_lunas(row)

                with st.expander(f"📋 {tgl_disp} - {cust_disp} ({status_disp})"):
                    st.write(f"**Keperluan:** {row[3] if len(row) > 3 else '-'}")
                    st.write(
                        f"Bensin: {row[4] if len(row) > 4 else 0} | "
                        f"Toll: {row[5] if len(row) > 5 else 0} | "
                        f"Parkir: {row[6] if len(row) > 6 else 0} | "
                        f"Makan Teknisi: {row[7] if len(row) > 7 else 0} | "
                        f"Uang Makan: {row[8] if len(row) > 8 else 0} | "
                        f"Hotel: {row[9] if len(row) > 9 else 0} | "
                        f"Lain-lain: {row[10] if len(row) > 10 else 0}"
                    )
                    st.write(f"**Total Biaya:** {format_rupiah(float(row[11] or 0))}")

                    if link_val.startswith("http"):
                        st.markdown(f"📎 **Lampiran:** [{cust_disp}_{tgl_disp}]({link_val})")

                    if not lunas:
                        new_link = st.text_input(
                            "Update Link GDrive",
                            value=link_val if link_val.startswith("http") else "",
                            key=f"link_in_{actual_row_idx}",
                        )
                        u_col, d_col = st.columns([1, 1])
                        with u_col:
                            if st.button("Simpan Link", key=f"btn_link_{actual_row_idx}"):
                                trimmed = new_link.strip()
                                formula = (
                                    f'=HYPERLINK("{trimmed}"; "{cust_disp}_{tgl_disp}")'
                                    if trimmed.startswith("http")
                                    else trimmed
                                )
                                ok, err = post_to_script(
                                    {
                                        "action": "updateLink",
                                        "sheetName": nama_user,
                                        "rowIndex": actual_row_idx,
                                        "link": formula,
                                    }
                                )
                                if ok:
                                    get_sheet_data.clear()
                                    st.success("✅ Link GDrive berhasil disimpan!")
                                    st.rerun()
                                else:
                                    st.error(f"❌ Gagal simpan link: {err}")

                        with d_col:
                            if st.button("🗑️ Hapus Laporan Ini", key=f"btn_del_{actual_row_idx}"):
                                ok, err = post_to_script(
                                    {
                                        "action": "deleteRow",
                                        "sheetName": nama_user,
                                        "rowIndex": actual_row_idx,
                                    }
                                )
                                if ok:
                                    get_sheet_data.clear()
                                    st.success("🗑️ Laporan berhasil dihapus!")
                                    st.rerun()
                                else:
                                    st.error(f"❌ Gagal hapus laporan: {err}")


# ==============================================================================
# HALAMAN ADMIN
# ==============================================================================
def render_admin_screen():
    with st.sidebar:
        st.markdown("### Halo, Admin")
        if st.button("Log Out", use_container_width=True):
            st.session_state.pop("logged_in_user", None)
            st.rerun()

    st.title("🛡️ Panel Monitoring Admin")
    st.caption("Pantau rincian biaya, konfirmasi pembayaran bon tim, dan hitung pengeluaran.")

    teknisi_pilihan = st.selectbox("🎯 Pilih Nama Teknisi/User:", options=[""] + ["Semua Teknisi"] + TEKNISI_LIST)
    c1, c2 = st.columns(2)
    with c1:
        adm_start = st.date_input("Dari Tanggal", value=date.today() - timedelta(days=30), key="adm_start")
    with c2:
        adm_end = st.date_input("Sampai Tanggal", value=date.today(), key="adm_end")

    f1, f2, f3 = st.columns(3)
    with f1:
        cust_filter = st.selectbox("Pilih Customer", options=["Semua Customer"] + CUSTOMER_LIST[:-1])
    with f2:
        mesin_filter = st.selectbox("Pilih Mesin", options=["Semua Mesin"] + MESIN_LIST)
    with f3:
        status_filter = st.selectbox("Status Pembayaran", options=STATUS_OPTIONS)

    if not teknisi_pilihan:
        st.info("Silakan pilih nama teknisi terlebih dahulu.")
        return

    targets = TEKNISI_LIST if teknisi_pilihan == "Semua Teknisi" else [teknisi_pilihan]
    records = []

    with st.spinner("Memuat data laporan..."):
        for tek in targets:
            rows = get_sheet_data(tek)
            for idx in range(1, len(rows)):
                row = rows[idx]
                r_date = parse_row_date(row[0])
                if r_date and (r_date < adm_start or r_date > adm_end):
                    continue

                cust_val = str(row[1]) if len(row) > 1 else ""
                if cust_filter != "Semua Customer" and cust_filter.lower() not in cust_val.lower():
                    continue

                kep_val = str(row[3]) if len(row) > 3 else ""
                if mesin_filter != "Semua Mesin" and mesin_filter.lower() not in kep_val.lower():
                    continue

                lunas = is_row_lunas(row)
                if status_filter == "Belum Lunas (Pending)" and lunas:
                    continue
                if status_filter == "Lunas / Dibayar" and not lunas:
                    continue

                records.append(
                    {
                        "Teknisi": tek,
                        "RowIndex": idx + 1,
                        "Tanggal": r_date.strftime("%Y-%m-%d") if r_date else str(row[0]),
                        "Customer": cust_val,
                        "Keperluan": kep_val,
                        "Bensin": row[4] if len(row) > 4 else 0,
                        "Toll": row[5] if len(row) > 5 else 0,
                        "Parkir": row[6] if len(row) > 6 else 0,
                        "Makan Teknisi": row[7] if len(row) > 7 else 0,
                        "Uang Makan": row[8] if len(row) > 8 else 0,
                        "Hotel": row[9] if len(row) > 9 else 0,
                        "Lain-lain": row[10] if len(row) > 10 else 0,
                        "Total": float(row[11] or 0) if len(row) > 11 else 0.0,
                        "Link": row[12] if len(row) > 12 else "",
                        "Lunas": lunas,
                    }
                )

    records.sort(key=lambda x: x["Tanggal"], reverse=True)

    if not records:
        st.warning("Belum ada laporan yang sesuai dengan filter ini.")
        return

    df = pd.DataFrame(records)
    edited_df = st.data_editor(
        df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Lunas": st.column_config.CheckboxColumn("Status Lunas", default=False),
            "Total": st.column_config.NumberColumn("Total", format="Rp %.0f"),
            "Link": st.column_config.LinkColumn("Link Dokumen"),
        },
        disabled=[
            "Teknisi",
            "RowIndex",
            "Tanggal",
            "Customer",
            "Keperluan",
            "Bensin",
            "Toll",
            "Parkir",
            "Makan Teknisi",
            "Uang Makan",
            "Hotel",
            "Lain-lain",
            "Total",
            "Link",
        ],
    )

    total_filtered = float(edited_df["Total"].sum())
    st.metric("Total Pengeluaran (Berdasarkan Hasil Filter)", format_rupiah(total_filtered))

    b_col1, b_col2 = st.columns([1.5, 1.5])
    with b_col1:
        if st.button("💾 Simpan Perubahan Pembayaran", type="primary", use_container_width=True):
            updated_ok = 0
            for i in range(len(df)):
                orig_lunas = bool(df.iloc[i]["Lunas"])
                new_lunas = bool(edited_df.iloc[i]["Lunas"])
                if orig_lunas != new_lunas:
                    ok, _ = post_to_script(
                        {
                            "action": "updatePayment",
                            "sheetName": df.iloc[i]["Teknisi"],
                            "rowIndex": int(df.iloc[i]["RowIndex"]),
                            "isLunas": new_lunas,
                        }
                    )
                    if ok:
                        updated_ok += 1
            get_sheet_data.clear()
            st.success(f"✅ {updated_ok} data pembayaran berhasil diupdate!")
            st.rerun()

    with b_col2:
        csv_bytes = edited_df.drop(columns=["RowIndex"]).to_csv(index=False).encode("utf-8")
        st.download_button(
            label="📥 Download Excel (CSV)",
            data=csv_bytes,
            file_name=f"Rekap_Finpac_{date.today().strftime('%Y%m%d')}.csv",
            mime="text/csv",
            use_container_width=True,
        )


# ==============================================================================
# ENTRY POINT
# ==============================================================================
def main():
    user = st.session_state.get("logged_in_user")
    if not user:
        render_login()
    elif user == "Admin":
        render_admin_screen()
    else:
        render_teknisi_screen(user)


if __name__ == "__main__":
    main()
