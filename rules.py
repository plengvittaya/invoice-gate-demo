"""กฎสกัดฟิลด์หัวบิลจากข้อความ OCR (ใช้เหมือนกันทุกวิธีที่ให้ผลเป็นข้อความ) + กฎตรวจสอบทางบัญชี"""
import os, re

BUYER_TAXID = os.environ.get("BUYER_TAX_ID", "")  # buyer (own company) tax ID, excluded from supplier search
THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
MONTHS = [None, "ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]


def taxid_valid(t):
    """เลขประจำตัวผู้เสียภาษีไทย 13 หลัก ตรวจ check digit"""
    t = (t or "").rstrip("?")
    if len(t) != 13 or not t.isdigit():
        return False
    s = sum(int(t[i]) * (13 - i) for i in range(12))
    return (11 - s % 11) % 10 == int(t[12])


def norm(text):
    return (text or "").translate(THAI_DIGITS)


def find_taxid(text):
    text = norm(text)
    cands = []
    for m in re.finditer(r"(?<!\d)(\d[\d\s\-]{11,20}\d)(?!\d)", text):
        d = re.sub(r"\D", "", m.group(1))
        if len(d) == 13 and d != BUYER_TAXID:
            cands.append(d)
    valid = [c for c in cands if taxid_valid(c)]
    return (valid or cands or [None])[0]


def find_amounts(text):
    text = norm(text)
    out = []
    for m in re.finditer(r"(?<![\d.,])(\d{1,3}(?:[,.]\d{3})+|\d+)[.,](\d{2})(?![\d,])", text):
        try:
            out.append(round(float(m.group(1).replace(",", "").replace(".", "") + "." + m.group(2)), 2))
        except ValueError:
            pass
    return out


VAT_TOL = 0.06


def find_vat_total(text):
    """หา (ยอดรวม, VAT) ที่ VAT ≈ ยอดรวม×7/107 — กฎความสอดคล้อง"""
    nums = sorted(set(find_amounts(text)))
    best = None
    for t in nums:
        for v in nums:
            if 0 < v < t and abs(v - t * 7 / 107) <= VAT_TOL:
                if best is None or t > best[0]:
                    best = (t, v)
    if best:
        return best[0], best[1], round(best[0] - best[1], 2)
    return None, None, None


DATE_MONTHS = (8, 10)   # frozen dev setting (Aug–Oct); post-hoc fix: (1, 12)


def find_date(text):
    text = norm(text)
    for m in re.finditer(r"(?<!\d)(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4}|\d{2})(?!\d)", text):
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y = 2500 + y if y > 50 else 2000 + y
        if y < 2400:
            y += 543
        if 1 <= d <= 31 and DATE_MONTHS[0] <= mo <= DATE_MONTHS[1] and (y == 2569 if DATE_MONTHS == (8, 10) else 2568 <= y <= 2570):
            return f"{d:02d}/{mo:02d}/{y}"
    return None


def contains(text, needle):
    if not needle:
        return None
    a = re.sub(r"[\s\-_/.,:]", "", norm(text)).upper()
    b = re.sub(r"[\s\-_/.,:]", "", needle.rstrip("?")).upper()
    return b in a


def extract(text):
    if RULES_VERSION == 2:
        return extract_v2(text)
    total, vat, base = find_vat_total(text)
    return {"taxid": find_taxid(text), "date": find_date(text), "total": total, "vat": vat, "base": base}


def checks(f):
    """กฎตรวจสอบ คืนรายการปัญหา (ว่าง = ผ่าน)"""
    probs = []
    if not taxid_valid(f.get("taxid")):
        probs.append("เลขผู้เสียภาษีไม่ผ่าน checksum")
    if f.get("total") is None or f.get("vat") is None:
        probs.append("ไม่พบยอดรวม/VAT")
    elif abs((f.get("base") or 0) + f["vat"] - f["total"]) > 0.02:
        probs.append("มูลค่า+VAT≠ยอดรวม")
    if not f.get("date"):
        probs.append("ไม่พบวันที่")
    return probs


# ---------------- rules v2 (post-hoc improvements, developed on October data only) ----------------
RULES_VERSION = 1          # 1 = frozen rules used in the paper's main results; 2 = improved
MONTH_NAMES = {"ม.ค": 1, "มกราคม": 1, "ก.พ": 2, "กุมภาพันธ์": 2, "มี.ค": 3, "มีนาคม": 3, "เม.ย": 4, "เมษายน": 4,
               "พ.ค": 5, "พฤษภาคม": 5, "มิ.ย": 6, "มิถุนายน": 6, "ก.ค": 7, "กรกฎาคม": 7, "ส.ค": 8, "สิงหาคม": 8,
               "ก.ย": 9, "กันยายน": 9, "ต.ค": 10, "ตุลาคม": 10, "พ.ย": 11, "พฤศจิกายน": 11, "ธ.ค": 12, "ธันวาคม": 12,
               "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6, "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12}
DATE_LABEL = re.compile(r"วันที่|Date|ลงวันที่", re.I)
DUE_LABEL = re.compile(r"ครบกำหนด|Due|กำหนดชำระ|ส่งของ", re.I)
TAX_LABEL = re.compile(r"ประจำตัวผู้เสียภาษี|ผู้เสียภาษี|Tax\s*I\.?D|TAX\s*NO|เลขภาษี", re.I)


def _year(y):
    y = int(y)
    if y < 100: y = 2500 + y if y > 50 else 2000 + y
    if y < 2400: y += 543
    return y


def _dates_in(line):
    out = []
    for m in re.finditer(r"(?<!\d)(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4}|\d{2})(?!\d)", line):
        out.append((int(m.group(1)), int(m.group(2)), _year(m.group(3))))
    names = "|".join(sorted((re.escape(k) for k in MONTH_NAMES), key=len, reverse=True))
    for m in re.finditer(r"(?<!\d)(\d{1,2})\s*(" + names + r")\.?\s*(\d{4}|\d{2})(?!\d)", line, re.I):
        out.append((int(m.group(1)), MONTH_NAMES[m.group(2).upper() if m.group(2).isascii() else m.group(2)], _year(m.group(3))))
    return [(d, mo, y) for d, mo, y in out if 1 <= d <= 31 and 1 <= mo <= 12 and 2568 <= y <= 2570]


def find_date_v2(text):
    lines = norm(text).splitlines()
    pref, rest = [], []
    for i, l in enumerate(lines):
        if DUE_LABEL.search(l):
            continue
        near = DATE_LABEL.search(l) or (i > 0 and DATE_LABEL.search(lines[i - 1]) and not DUE_LABEL.search(lines[i - 1]))
        (pref if near else rest).extend(_dates_in(l))
    for d, mo, y in pref + rest:
        return f"{d:02d}/{mo:02d}/{y}"
    return None


def find_taxid_v2(text):
    lines = norm(text).splitlines(); scored = []
    for i, l in enumerate(lines):
        lab = bool(TAX_LABEL.search(l)) or (i > 0 and bool(TAX_LABEL.search(lines[i - 1])))
        for m in re.finditer(r"(?<!\d)(\d[\d\s\-]{11,20}\d)(?!\d)", l):
            d = re.sub(r"\D", "", m.group(1))
            if len(d) != 13 or d == BUYER_TAXID: continue
            barcode = d.startswith("885") and not lab          # GS1 Thailand product prefix
            scored.append((not taxid_valid(d), not lab, barcode, i, d))
    scored = [s for s in scored if not s[2]]
    return sorted(scored)[0][4] if scored else None


def extract_v2(text):
    total, vat, base = find_vat_total(text)
    return {"taxid": find_taxid_v2(text), "date": find_date_v2(text), "total": total, "vat": vat, "base": base}
