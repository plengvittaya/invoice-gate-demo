"""ดึงรหัสสินค้า: (ก) จากข้อความล้วน ใช้กับ M1–M3  (ข) จากตำแหน่งคอลัมน์ + อ่านซ้ำรายแถว + โหวต = ระบบที่เสนอ M4
ไม่มีกฎผูกกับเลขหน้าหรือชื่อผู้ขาย ใช้ได้กับบิลเดือนใหม่"""
import os, re
from collections import Counter

PARTY = {os.environ.get("BUYER_TAX_ID", "")}
HEAD = re.compile(r"รหัส\s*สิน|รหัสสินค|รหัสสินก|Article\s*N|Product\s*Code|Item\s*Code|รหัส|^\s*Code\b", re.I)
COLS = re.compile(r"รายการ|รายละเอียด|Description|จำนวน|Quantity|Qty|ราคา|หน่วย|ชื่อสินค้า", re.I)
ROWHEAD = re.compile(r"ล[ำํ]?า?[ดค]ับ|Item", re.I)
STOP = re.compile(r"รวม|Total|ยอด|Sub\s*Total|หมายเหตุ|จำนวนเงินตัวอักษร|มูลค่าสินค้า", re.I)
BRACKET = re.compile(r"\[([A-Z]{4}[0-9O]{4})\]?|(?<![A-Z])([A-Z]{4}[0-9O]{4})\]")
TOKEN = re.compile(r"^[A-Z0-9][A-Z0-9\-\(\)/\.]{2,24}$")


def brackets(lines):
    out = []
    for l in lines:
        for a, b in BRACKET.findall(l.upper()):
            c = a or b
            out.append(c[:4] + c[4:].replace("O", "0"))
    return out


def ean_ok(c):
    if not re.fullmatch(r"\d{13}", c):
        return False
    d = [int(x) for x in c]
    return (10 - (sum(d[i] * (3 if i % 2 else 1) for i in range(12)) % 10)) % 10 == d[12]


def lead_token(t):
    """token แรกของบรรทัด ตัดเลขลำดับ คำนำหน้า V7 และตัดส่วนที่ติดภาษาไทย"""
    t = re.sub(r"^\s*\d{1,2}\s+(?=\S)", "", (t or "").strip())
    t = t.lstrip("[(|")
    t = re.sub(r"^V[7X]\s+", "", t, flags=re.I)
    t = re.sub(r"^[VN]\s+(?=\d)", "", t)          # คอลัมน์ V/N (ภาษี/ยกเว้น)
    t = re.sub(r"^\d(?=[A-Z]{3,}\w{2,})", "", t)   # เลขลำดับติดรหัส เช่น 1PVCPH...
    m = re.match(r"[A-Za-z0-9][A-Za-z0-9\-\(\)/\.]*", t)
    return m.group(0) if m else ""


ROWSTART = re.compile(r"^\s*\d{1,2}\s+(?:[VN]\s+)?\[?([A-Z0-9][A-Z0-9\-]{6,20})\b")


def rowstart(lines):
    """ไม่พบหัวตาราง: เก็บรหัสยาว ≥7 ตัวที่ขึ้นต้นบรรทัดถัดจากเลขลำดับ"""
    out = []
    for l in lines:
        m = ROWSTART.match(l.upper())
        if m and is_code(m.group(1)) and re.search(r"\d", m.group(1)):
            out.append(norm_code(m.group(1)))
    return out


def header_index(lines):
    for i, l in enumerate(lines):
        if HEAD.search(l) and COLS.search(l):
            return i
    for i, l in enumerate(lines):
        if ROWHEAD.search(l) and COLS.search(l):
            return i
    return None


def norm_code(s):
    s = s.strip().upper().replace(" ", "")
    s = re.sub(r"^V[7X](?=\d{8,})", "", s)
    return s.strip(".,:;")


def is_code(t):
    t = norm_code(t)
    if not TOKEN.match(t) or not re.search(r"\d", t):
        return False
    if re.fullmatch(r"[\d,]+\.\d{2}", t) or re.fullmatch(r"\d{1,2}[/.]\d{1,2}[/.]\d{2,4}", t):
        return False
    if re.match(r"^\d+X\d+", t) or re.match(r"^R\d+\(", t):  # ขนาด เช่น 60X120
        return False
    if t in PARTY or (t.isdigit() and len(t) < 3):
        return False
    return True


def from_text(text):
    """M1–M3: หาแถวหัวตารางที่มีคำว่า รหัส/Article/Product Code แล้วเก็บ token แรกของแต่ละบรรทัดจนถึงบรรทัดยอดรวม"""
    lines = (text or "").splitlines()
    out = brackets(lines)
    if out:
        return out
    start = header_index(lines)
    if start is None:
        return rowstart(lines)
    for l in lines[start + 1:]:
        if STOP.search(l):
            break
        tok = lead_token(l)
        if is_code(tok):
            out.append(norm_code(tok))
    return out


def _center(b):
    xs = [p[0] for p in b]; ys = [p[1] for p in b]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, min(xs), max(xs), min(ys), max(ys)


def layout_candidates(lines):
    """M4 ขั้นที่ 1: ใช้ตำแหน่งหัวคอลัมน์รหัสสินค้า เลือกกล่องข้อความที่อยู่ในแนวคอลัมน์นั้น"""
    text_all = "\n".join(l["text"] for l in lines)
    br = brackets([l["text"] for l in lines])
    if br:
        return [(m, None, 1.0) for m in br]
    heads = [l for l in lines if HEAD.search(l["text"]) and len(l["text"]) < 30]
    # หัวคอลัมน์ต้องอยู่แถวเดียวกับหัวคอลัมน์อื่น (รายการ/จำนวน/ราคา)
    heads = [h for h in heads if any(COLS.search(o["text"]) and abs(_center(o["box"])[1] - _center(h["box"])[1]) < 30 for o in lines)]
    colmode = bool(heads)
    if not heads:
        heads = [l for l in lines if ROWHEAD.search(l["text"]) and len(l["text"]) < 30
                 and any(COLS.search(o["text"]) and abs(_center(o["box"])[1] - _center(l["box"])[1]) < 30 for o in lines)]
    if not heads:
        from eval2 import rowtext
        return [(c, None, 1.0) for c in rowstart(rowtext(lines).splitlines())]
    h = min(heads, key=lambda l: _center(l["box"])[1])
    hx, hy, hx0, hx1, hy0, hy1 = _center(h["box"])
    hw = max(hx1 - hx0, 60)
    stops = [_center(l["box"])[1] for l in lines if STOP.search(l["text"]) and _center(l["box"])[1] > hy1 + 10]
    ymax = min(stops) if stops else 1e9
    cands = []
    for l in lines:
        cx, cy, x0, x1, y0, y1 = _center(l["box"])
        if not (hy1 - 2 < cy < ymax):
            continue
        if colmode and (x1 < hx0 - 0.5 * hw or x0 > hx1 + 0.3 * hw):
            continue
        tok = lead_token(l["text"])
        if not colmode and x0 > hx1 + 4 * hw:
            continue
        rowmoney = any(re.search(r"\d[\d,]*\.\d{2}", o["text"]) and abs(_center(o["box"])[1] - cy) < 15 for o in lines)
        if not colmode and tok.isdigit() and len(tok) < 5:
            continue
        if is_code(tok) or (colmode and rowmoney and re.fullmatch(r"[A-Z]{4,12}", norm_code(tok)) and len(l["text"].split()) == 1):
            cands.append((norm_code(tok), l["box"], l.get("conf", 1.0)))
    # แนวคอลัมน์: รหัสจริงเริ่มที่ตำแหน่ง x ใกล้กัน ตัดบรรทัดต่อของคำอธิบายที่เยื้องออกไป
    if len(cands) >= 3:
        xs = sorted(min(p[0] for p in c[1]) for c in cands)
        med = xs[len(xs) // 2]
        cands = [c for c in cands if abs(min(p[0] for p in c[1]) - med) < 60]
    return cands


def reread_vote(img, box, rec, n_var=3):
    """M4 ขั้นที่ 2: ครอปกล่องรหัส ขยาย 2 เท่า ปรับภาพ 3 แบบ อ่านซ้ำแล้วโหวต"""
    import numpy as np
    from PIL import Image, ImageOps
    xs = [p[0] for p in box]; ys = [p[1] for p in box]
    pad = 4
    x0, x1 = max(0, int(min(xs)) - pad), int(max(xs)) + pad
    y0, y1 = max(0, int(min(ys)) - pad), int(max(ys)) + pad
    crop = Image.fromarray(img[y0:y1, x0:x1])
    variants = [crop, ImageOps.autocontrast(crop, cutoff=2), crop.point(lambda v: 0 if v < 170 else 255)][:n_var]
    reads = []
    for v in variants:
        r = rec(np.array(v.convert("RGB")), use_det=False, use_cls=False, use_rec=True)
        t = (r.txts or [""])[0] if r.txts else ""
        tok = lead_token(t)
        if is_code(tok):
            reads.append(norm_code(tok))
    return reads


CONF = {"I": "1", "L": "1", "O": "0", "S": "5", "B": "8", "Z": "2"}


def harmonize(cs):
    """ความสอดคล้องภายในบิล: รหัสยาวเท่ากันในบิลเดียว ตำแหน่งที่รหัสอื่นเป็นตัวเลข แต่รหัสนี้เป็นตัวอักษรที่คล้ายตัวเลข → แปลงเป็นตัวเลข
    และตำแหน่งที่รหัสอื่นทุกตัวเหมือนกัน (ส่วนคงที่) แต่รหัสนี้ต่าง 1 ตัว → ใช้ค่าส่วนใหญ่"""
    out = list(cs)
    for i, c in enumerate(cs):
        peers = [d for j, d in enumerate(cs) if j != i and len(d) == len(c) and sum(a != b for a, b in zip(c, d)) <= 2]
        if len(peers) < 2:
            continue
        chars = list(c)
        for k, ch in enumerate(c):
            col = [d[k] for d in peers]
            if all(x.isdigit() for x in col) and ch in CONF:
                chars[k] = CONF[ch]
            elif len(set(col)) == 1 and col[0] != ch and not col[0].isdigit() and not ch.isdigit():
                chars[k] = col[0]
        out[i] = "".join(chars)
    return out


def layout_codes(lines, img=None, rec=None):
    out, flags = [], []
    for tok, box, conf in layout_candidates(lines):
        need = (re.fullmatch(r"\d{12,14}", tok) and not ean_ok(tok)) or conf < 0.85
        if box is None or img is None or rec is None or not need:
            out.append(tok); continue
        reads = [tok] + reread_vote(img, box, rec)
        valid = [r for r in reads if ean_ok(r)] if re.fullmatch(r"\d{12,14}", tok) else []
        if valid:
            out.append(Counter(valid).most_common(1)[0][0])
        else:
            best, n = Counter(reads).most_common(1)[0]
            out.append(best if n >= 3 else tok); flags.append(out[-1])
    return harmonize(out), flags
