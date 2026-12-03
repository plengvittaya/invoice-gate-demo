"""สกัดรายการสินค้าทุกบรรทัด (รหัส, ชื่อสินค้า, จำนวน, หน่วย, ราคา/หน่วย, ส่วนลด, จำนวนเงิน) จากผล OCR แบบมีตำแหน่ง
กฎทั่วไป ไม่ผูกกับผู้ขาย: หาแถวหัวตาราง → อ่านทีละแถวจนถึงแถวยอดรวม → ใช้เลขคณิตยืนยันแถวสินค้า
(จำนวน × ราคา − ส่วนลด = จำนวนเงิน) → รวมแถวที่ OCR แยกบรรทัด → ตรวจผลรวมรายการกับยอดท้ายบิล"""
import re
from itertools import permutations
import codes as C

NUM = re.compile(r"(?<![\w/])(\d{1,3}(?:[,.]\d{3})*(?:[.,]\s?\d{1,3})?|\d+)(?![\w/])")
UNITS = re.compile(r"^(แผ่น|เส้น|ท่อน|ตัว|อัน|ถุง|กระสอบ|คิว|ลบ\.?ม\.?|ม้วน|กล่อง|แพ็ค|ชุด|ชิ้น|หลอด|แกลลอน|ปี๊บ|กระป๋อง|เที่ยว|วัน|ใบ|ห่อ|ลิตร|EA|TIM|เซ็ต|ลำ)", re.I)
HEADROW = re.compile(r"จำนวน|Quantity|Qty|ปริม", re.I)


def tonum(s):
    s = s.replace(" ", "")
    if re.fullmatch(r"\d{1,4}\.\d{3}", s):  # จำนวนทศนิยม 3 ตำแหน่ง เช่น 10.000
        return float(s)
    m = re.fullmatch(r"(\d{1,3}(?:[,.]\d{3})*|\d+)[.,](\d{1,2})", s)
    if m and len(m.group(2)) == 2:
        return float(m.group(1).replace(",", "").replace(".", "") + "." + m.group(2))
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", s):
        return float(s.replace(",", ""))
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def numbers(t):
    out = []
    for m in NUM.finditer(t):
        v = tonum(m.group(1))
        if v is not None:
            out.append((v, m.start(), m.end()))
    return out


def solve(nums):
    """หา (จำนวน, ราคา/หน่วย, ส่วนลด, จำนวนเงิน) ที่เลขคณิตลงตัว"""
    vals = [v for v, _, _ in nums]
    if len(vals) < 2:
        return None
    for a_i in range(len(vals) - 1, 0, -1):  # จำนวนเงินมักอยู่ท้ายแถว
        a = vals[a_i]
        if a <= 0:
            continue
        rest = [v for i, v in enumerate(vals) if i != a_i]
        for q, p in permutations(rest, 2):
            if q <= 0 or p <= 0 or q > 100000:
                continue
            tol = max(0.02, a * 0.0005)
            if abs(q * p - a) <= tol:
                return q, p, 0.0, a
            for d in rest:
                if d in (q, p):
                    continue
                if abs(q * p - d - a) <= tol:
                    return q, p, d, a
                if 0 < d < 100 and abs(q * p * (1 - d / 100) - a) <= max(tol, 0.01 * q):
                    return q, p, f"{d}%", a
                if abs(q * (p - d) - a) <= tol:
                    return q, p, round(q * d, 2), a
        if len(rest) == 1 and abs(rest[0] - a) <= 0.005 and a > 0:  # จำนวน 1 หน่วย ราคา = จำนวนเงิน
            return 1.0, a, 0.0, a
    return None


def describe(t, code, nums):
    s = t
    for v, a, b in sorted(nums, key=lambda x: -x[1]):
        s = s[:a] + " " + s[b:]
    s = re.sub(r"^\s*\d{1,2}\s+", "", s)
    if code:
        s = s.replace(code, " ", 1)
    s = re.sub(r"\b(V7|HO|H0|SK|SB3|WA|V|N)\b|ภาษี\S*|\(รวม\)", " ", s)
    s = re.sub(r"[|\[\]]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .:-")
    unit = None
    m = re.search(r"(?:^|\s)(แผ่น|เส้น|ท่อน|ตัว|อัน|ถุง|กระสอบ|คิว|ลบ\.?ม\.?|ม้วน|กล่อง|แพ็ค|ชุด|ชิ้น|หลอด|แกลลอน|ปี๊บ|กระป๋อง|เที่ยว|วัน|ใบ|ห่อ|ลิตร|EA|TIM|เซ็ต)(?:\s|$)", s)
    if m:
        unit = m.group(1); s = (s[:m.start()] + " " + s[m.end():]).strip()
    return re.sub(r"\s+", " ", s).strip(), unit


def split_row(l):
    """แยกเลขลำดับและรหัสสินค้าออกตามตำแหน่ง (ไม่ใช้ค่าตัวเลข) แล้วคืนตัวเลขที่เหลือ"""
    m = re.match(r"^\s*(?:\d{1,2}\s+)?(?:[VN]\s+|V7\s+)?[\[(]?", l)
    pos = m.end() if m else 0
    tok = C.lead_token(l)
    code = None
    if C.is_code(tok):
        k = l.find(tok, 0)
        if k >= 0:
            pos = max(pos, k + len(tok)); code = C.norm_code(tok)
    br = C.BRACKET.search(l.upper())
    spans = [(0, pos)] + ([br.span()] if br else [])
    if br and not code:
        code = C.brackets([l])[0] if C.brackets([l]) else None
    nums = [n for n in numbers(l) if not any(a <= n[1] < b for a, b in spans)]
    return code, nums


def extract(rows_text):
    """rows_text = ข้อความเรียงเป็นแถวตามตำแหน่ง (rowtext). คืน (รายการ, แถวที่ไม่แน่ใจ)"""
    lines = rows_text.splitlines()
    h = C.header_index(lines)
    if h is None:
        h = next((i for i, l in enumerate(lines) if HEADROW.search(l) and C.COLS.search(l)), None)
    if h is None:
        return [], []
    # ข้ามบรรทัดหัวตารางที่สอง (ภาษาอังกฤษ)
    start = h + 1
    while start < len(lines) and re.search(r"Description|Quantity|Amount|Unit|Item|รายการ|จำนวน", lines[start], re.I) and not numbers(lines[start]):
        start += 1
    items, unsure, i = [], [], start
    while i < len(lines):
        l = lines[i]
        if C.STOP.search(l) and not re.search(r"^\s*\d{1,2}\s", l) and (numbers(l) or len(l.strip()) > 12):
            break
        code, nums_wo_code = split_row(l)
        sol = solve(nums_wo_code)
        for extra in (1, 2):  # OCR แยกแถวสินค้าเป็นหลายบรรทัด: ลองรวมกับ 1–2 บรรทัดถัดไป
            if sol or nums_wo_code == [] or i + extra >= len(lines):
                break
            nxt = lines[i + 1:i + 1 + extra]
            if any(C.STOP.search(x) and (numbers(x) or len(x.strip()) > 12) for x in nxt) or any(re.match(r"^\s*\d{1,2}\s+\S", x) for x in nxt):
                break
            j = " ".join([l] + nxt)
            _, nj = split_row(j)
            s2 = solve(nj)
            if s2:
                l, nums_wo_code, sol = j, nj, s2; i += extra
        if sol:
            q, p, d, a = sol
            desc, unit = describe(l, code, nums_wo_code)
            items.append({"code": code, "desc": desc, "qty": q, "unit": unit, "price": p, "disc": d, "amount": a})
        elif nums_wo_code and len(nums_wo_code) >= 2:
            unsure.append(l)
        elif items and not nums_wo_code and len(l) < 80 and not re.search(r"Batch|หมายเหตุ|^\(?รวม\)?$|ภาษี", l.strip()):
            items[-1]["desc"] = (items[-1]["desc"] + " " + l.strip()).strip()  # บรรทัดต่อของชื่อสินค้า
        i += 1
    return items, unsure


SUM_TOL = 0.06


def reconcile(its, total, base):
    """ตรวจผลรวมรายการกับยอดท้ายบิล ถ้าเกินมาเท่ากับรายการใดพอดี (เช่น แถวส่วนลด/ของแถม) ให้ตัดรายการนั้น"""
    s = sum(x["amount"] for x in its)
    for tgt in (total, base):
        if abs(s - tgt) < SUM_TOL:
            return its, True
    for tgt in (total, base):
        for k, x in enumerate(its):
            if abs(s - x["amount"] - tgt) < SUM_TOL:
                return its[:k] + its[k + 1:], True
    return its, False
