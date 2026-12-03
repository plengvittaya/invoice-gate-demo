"""ตรรกะตรวจบิลด้วยกฎบัญชี R1–R4 (ใช้โค้ดชุดเดียวกับบทความ: rules.py, items.py, codes.py)"""
import html
import re

import rules
import items as I

rules.RULES_VERSION = 2          # กฎ v2: อ่านชื่อเดือนไทย, หาเลขภาษีข้างคำว่า "เลขประจำตัวผู้เสียภาษี"


def rowtext(lines, step=18):
    """เรียงกล่องข้อความของ PaddleOCR เป็นแถวตามตำแหน่ง (เหมือน eval2.rowtext)"""
    ls = sorted(lines, key=lambda l: (round(((l["box"][0][1] + l["box"][2][1]) / 2) / step), l["box"][0][0]))
    rows, cur, key = [], [], None
    for l in ls:
        k = round(((l["box"][0][1] + l["box"][2][1]) / 2) / step)
        if key is not None and k != key:
            rows.append(" ".join(cur)); cur = []
        cur.append(l["text"]); key = k
    rows.append(" ".join(cur))
    return "\n".join(rows)


def html_to_text(s):
    """แปลง Markdown/HTML ของ Typhoon OCR เป็นข้อความรายแถว (เหมือน run_typhoon2.html_to_text)"""
    s = re.sub(r"</t[dh]>\s*<t[dh][^>]*>", " ", s or "", flags=re.I)
    s = re.sub(r"</tr>|<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"^\s*\|?\s*:?-{3,}.*$", "", s, flags=re.M).replace("|", " ")
    s = re.sub(r"^#+\s*", "", s, flags=re.M)
    return html.unescape(re.sub(r"[ \t]+", " ", s)).strip()


def check(text):
    """คืนผลตรวจหนึ่งบิล: ฟิลด์ที่อ่านได้, รายการสินค้า, ผลแต่ละกฎ และผลรวม (รับ/ส่งตรวจ)"""
    f = rules.extract(text)
    its, _ = I.extract(text)
    r4 = False
    for t in [x for x in (f.get("total"), f.get("base")) if x is not None]:
        if its:
            its2, ok = I.reconcile(its, t, t)
            if ok:
                its, r4 = its2, True
                break
    res = {
        "R1 เลขผู้เสียภาษี": rules.taxid_valid(f.get("taxid")),
        "R2 VAT = 7/107": f.get("total") is not None and f.get("vat") is not None,
        "R3 วันที่": bool(f.get("date")),
        "R4 ยอดรายการ = ยอดรวม": r4,
    }
    fails = [k for k, v in res.items() if not v]
    return {"fields": f, "items": its, "rules": res, "fails": fails, "accepted": not fails}
