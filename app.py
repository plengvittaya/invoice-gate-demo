"""เดโม: ตรวจใบกำกับภาษีซื้อด้วยกฎบัญชี (R1–R4) ก่อนลงรายงานภาษีซื้อ
รันบนเครื่องในบริษัท:  streamlit run app.py
"""
import io
import os
import time

import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image

import gate

st.set_page_config(page_title="BillGate: ด่านตรวจบิลภาษีซื้อ", layout="wide")
HERE = os.path.dirname(os.path.abspath(__file__))


def secret(name, default=""):
    try:
        return st.secrets.get(name, os.environ.get(name, default))
    except Exception:  # noqa: BLE001  (ไม่มีไฟล์ secrets ตอนรันในเครื่อง)
        return os.environ.get(name, default)


PASSWORD = secret("APP_PASSWORD")
if PASSWORD and not st.session_state.get("ok"):
    st.title("BillGate: ด่านตรวจบิลภาษีซื้อ")
    pw = st.text_input("รหัสผ่าน", type="password")
    if pw:
        if pw == PASSWORD:
            st.session_state["ok"] = True
            st.rerun()
        st.error("รหัสผ่านไม่ถูกต้อง")
    st.stop()

MODELS = {  # PP-OCRv5 รุ่นเดียวกับในบทความ (RapidOCR 3.10.0) พร้อม SHA256
    "ch_PP-OCRv5_det_mobile.onnx": ("https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/det/ch_PP-OCRv5_det_mobile.onnx",
                                    "4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae"),
    "th_PP-OCRv5_rec_mobile.onnx": ("https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/th_PP-OCRv5_rec_mobile.onnx",
                                   "de541dd83161c241ff426f7ecfd602a0ba77d686cf3ab9a6c255ea82fd08006e"),
}


def ensure_models(d):
    """ถ้ายังไม่มีไฟล์โมเดล (เช่น บน Streamlit Cloud) ให้ดาวน์โหลดและตรวจ SHA256"""
    import hashlib
    import urllib.request
    os.makedirs(d, exist_ok=True)
    for fn, (url, sha) in MODELS.items():
        p = os.path.join(d, fn)
        if not os.path.exists(p):
            with st.spinner(f"กำลังดาวน์โหลดโมเดล {fn} (ครั้งแรกครั้งเดียว)"):
                urllib.request.urlretrieve(url, p + ".part")
                if hashlib.sha256(open(p + ".part", "rb").read()).hexdigest() != sha:
                    os.remove(p + ".part")
                    raise RuntimeError(f"ไฟล์โมเดล {fn} ไม่ตรง SHA256")
                os.replace(p + ".part", p)


# ---------------- เครื่องอ่าน ----------------
@st.cache_resource
def paddle_engine(engine_dir):
    from rapidocr import RapidOCR
    ensure_models(engine_dir)
    return RapidOCR(params={
        "Det.model_path": os.path.join(engine_dir, "ch_PP-OCRv5_det_mobile.onnx"),
        "Rec.model_path": os.path.join(engine_dir, "th_PP-OCRv5_rec_mobile.onnx"),
        "Global.use_cls": False, "Global.log_level": "warning",
        "Det.limit_side_len": 1536, "Det.limit_type": "max"})


def read_paddle(img, engine_dir):
    r = paddle_engine(engine_dir)(np.array(img.convert("L")))
    lines = [{"box": [[float(x) for x in pt] for pt in b], "text": s, "conf": float(c)}
             for b, s, c in zip(r.boxes if r.boxes is not None else [], r.txts or [], r.scores or [])]
    return gate.rowtext(lines) if lines else ""


def read_typhoon(img, key, model, version):
    from typhoon_ocr2 import TyphoonOCR
    ocr = TyphoonOCR(base_url="https://api.opentyphoon.ai/v1", model=model, version=version, api_key=key,
                     upscale=True, max_workers=1)   # key อยู่ในหน่วยความจำเท่านั้น ไม่บันทึกลงไฟล์
    res = ocr.parse(img.convert("RGB"), keep_header_footer=True)[0]
    return gate.html_to_text(res.markdown or "")


def pages_from_upload(f):
    """PDF → ภาพรายหน้า 200 dpi, รูปภาพ → 1 หน้า"""
    data = f.read()
    if f.name.lower().endswith(".pdf"):
        import fitz
        doc = fitz.open(stream=data, filetype="pdf")
        for i, p in enumerate(doc):
            pix = p.get_pixmap(dpi=200, colorspace=fitz.csGRAY)
            yield f"{f.name} หน้า {i + 1}", Image.frombytes("L", (pix.width, pix.height), pix.samples)
    else:
        yield f.name, Image.open(io.BytesIO(data))


# ---------------- แถบด้านข้าง ----------------
st.sidebar.header("ตั้งค่า")
mode = st.sidebar.radio("เครื่องอ่าน", ["PaddleOCR (ในเครื่อง)", "Typhoon OCR (API)", "PaddleOCR + Typhoon (รับถ้าตัวใดผ่าน)"])
use_p = mode.startswith("PaddleOCR")
use_t = "Typhoon" in mode
engine_dir = st.sidebar.text_input("โฟลเดอร์โมเดล PaddleOCR", os.environ.get("PP_ENGINES", os.path.join(HERE, "engines")), disabled=not use_p)
KEY = secret("TYPHOON_API_KEY")
if KEY:
    key = KEY
    if use_t:
        st.sidebar.caption("ใช้ Typhoon API key ที่ตั้งไว้ในระบบ")
else:
    key = st.sidebar.text_input("Typhoon API key (ไม่บันทึก)", type="password", disabled=not use_t)
model = st.sidebar.text_input("Typhoon model", "typhoon-ocr-v1.5", disabled=not use_t)
version = st.sidebar.text_input("Typhoon version", "v1.5", disabled=not use_t)
buyer = st.sidebar.text_input("เลขผู้เสียภาษีของบริษัทเรา (ไม่ให้นับเป็นของผู้ขาย)", secret("BUYER_TAX_ID"))
gate.rules.BUYER_TAXID = buyer.strip()
if use_t:
    st.sidebar.warning("โหมด Typhoon API ส่งภาพบิลไปประมวลผลนอกบริษัท")

st.title("BillGate: ด่านตรวจบิลภาษีซื้อ")
st.caption("บิลที่ผ่านกฎครบ 4 ข้อ (R1 เลขผู้เสียภาษี, R2 VAT = 7/107 ของยอดรวม, R3 วันที่, R4 ยอดรายการ = ยอดรวม) "
           "ลงรายงานได้เลย ส่วนบิลที่เหลือส่งให้พนักงานตรวจ | เดโมนี้ถือว่า 1 หน้า = 1 บิล")

tab_up, tab_txt = st.tabs(["อัปโหลดบิล (PDF/รูป)", "วางข้อความ OCR (ทดลองกฎ)"])

with tab_up:
    ups = st.file_uploader("ไฟล์สแกนบิล", type=["pdf", "png", "jpg", "jpeg"], accept_multiple_files=True)
    if ups and st.button("ตรวจบิล", type="primary"):
        if use_t and not key:
            st.error("ใส่ Typhoon API key ก่อน"); st.stop()
        rows, prog = [], st.progress(0.0)
        pages = [pg for f in ups for pg in pages_from_upload(f)]
        for n, (name, img) in enumerate(pages):
            t0, outs = time.time(), []
            try:
                if use_p: outs.append(("PaddleOCR", gate.check(read_paddle(img, engine_dir))))
                if use_t: outs.append(("Typhoon", gate.check(read_typhoon(img, key, model, version))))
            except Exception as e:  # noqa: BLE001
                st.error(f"{name}: อ่านไม่ได้ ({e})"); continue
            best = next((o for o in outs if o[1]["accepted"]), outs[0])
            rows.append({"name": name, "img": img, "by": best[0], "res": best[1], "sec": time.time() - t0})
            prog.progress((n + 1) / len(pages))
        st.session_state["rows"] = rows

with tab_txt:
    txt = st.text_area("ข้อความที่อ่านได้จากบิล", height=220,
                       placeholder="วางข้อความ OCR ของบิลหนึ่งใบ เพื่อดูว่าผ่านกฎข้อไหน")
    if txt.strip():
        r = gate.check(txt)
        st.subheader("รับอัตโนมัติ ✅" if r["accepted"] else "ส่งให้คนตรวจ 🔎")
        st.table(pd.DataFrame({"กฎ": list(r["rules"]), "ผล": ["ผ่าน" if v else "ไม่ผ่าน" for v in r["rules"].values()]}))
        st.json(r["fields"])
        if r["items"]: st.dataframe(pd.DataFrame(r["items"]))

rows = st.session_state.get("rows")
if rows:
    acc = sum(r["res"]["accepted"] for r in rows)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("บิลทั้งหมด", len(rows)); c2.metric("รับอัตโนมัติ", acc)
    c3.metric("ส่งให้คนตรวจ", len(rows) - acc)
    c4.metric("เวลาคีย์ที่ประหยัด (ประมาณ)", f"{acc * 2}–{acc * 3} นาที")

    table = []
    for r in rows:
        f = r["res"]["fields"]
        table.append({"บิล": r["name"], "สถานะ": "รับอัตโนมัติ" if r["res"]["accepted"] else "ส่งตรวจ",
                      "ไม่ผ่านกฎ": ", ".join(k.split()[0] for k in r["res"]["fails"]),
                      "วันที่": f.get("date"), "เลขผู้เสียภาษีผู้ขาย": f.get("taxid"),
                      "มูลค่าก่อน VAT": f.get("base"), "VAT": f.get("vat"), "ยอดรวม": f.get("total"),
                      "จำนวนรายการ": len(r["res"]["items"]), "อ่านโดย": r["by"], "ไซต์งาน": ""})
    df = pd.DataFrame(table)
    dup = df.duplicated(subset=["เลขผู้เสียภาษีผู้ขาย", "ยอดรวม", "วันที่"], keep=False) & df["ยอดรวม"].notna()
    if dup.any():
        st.warning(f"พบบิลที่อาจซ้ำกัน {int(dup.sum())} รายการ (เลขภาษี วันที่ และยอดรวมตรงกัน)")
    st.caption("แก้ค่าในตารางได้ (เช่น บิลที่ส่งตรวจ) และใส่ไซต์งาน แล้วกดดาวน์โหลด")
    edited = st.data_editor(df, use_container_width=True, hide_index=True,
                            disabled=["บิล", "ไม่ผ่านกฎ", "จำนวนรายการ", "อ่านโดย"])

    out = io.BytesIO()
    edited.to_excel(out, index=False, sheet_name="รายงานภาษีซื้อ")
    st.download_button("ดาวน์โหลด Excel", out.getvalue(), "purchase_tax_report.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    st.subheader("ดูบิลทีละใบ")
    pick = st.selectbox("เลือกบิล", [r["name"] for r in rows])
    r = next(x for x in rows if x["name"] == pick)
    a, b = st.columns([3, 2])
    a.image(r["img"], use_container_width=True)
    b.table(pd.DataFrame({"กฎ": list(r["res"]["rules"]),
                          "ผล": ["ผ่าน" if v else "ไม่ผ่าน" for v in r["res"]["rules"].values()]}))
    if r["res"]["items"]:
        b.dataframe(pd.DataFrame(r["res"]["items"])[["code", "desc", "qty", "price", "amount"]], hide_index=True)
