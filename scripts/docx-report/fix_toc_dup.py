#!/usr/bin/env python3
"""fix_toc_dup.py — رفع تکرار مدخل اول فهرست.

مشکل: add_toc_placeholders مدخل اول را هم به‌صورت hyperlink+PAGEREF داخل پاراگراف
فیلد TOC می‌سازد (بدون شماره‌ی صفحه‌ی کش‌شده) و هم به‌صورت مدخل استاتیک با شماره صفحه.
راه‌حل: مدخل استاتیک تکراری حذف و شماره صفحه‌ی آن به نتیجه‌ی کش‌شده‌ی PAGEREF منتقل می‌شود.
"""
import sys
import zipfile
from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def q(tag):
    return f"{{{W}}}{tag}"


def ptext(p):
    return "".join(t.text or "" for t in p.iter(q("t")))


def main(path):
    zin = zipfile.ZipFile(path)
    contents = {n: zin.read(n) for n in zin.namelist()}
    zin.close()

    root = etree.fromstring(contents["word/document.xml"])
    body = root.find(q("body"))
    # docx-js فیلد TOC را داخل w:sdt/w:sdtContent می‌پیچد — همه‌ی پاراگراف‌ها در هر عمقی
    paras = list(root.iter(q("p")))

    toc_para = None
    for p in paras:
        for it in p.iter(q("instrText")):
            if it.text and it.text.strip().startswith("TOC"):
                toc_para = p
                break
        if toc_para is not None:
            break
    if toc_para is None:
        print("TOC field paragraph not found — nothing to do")
        return

    hl = toc_para.find(q("hyperlink"))
    if hl is None:
        print("no hyperlink entry in TOC paragraph — nothing to do")
        return
    entry_text = ptext(hl).strip()

    # مدخل استاتیک تکراری همان متن را پیدا و حذف کن؛ شماره صفحه‌اش را نگه دار
    page_num = None
    sib = toc_para.getnext()
    if sib is not None and sib.tag == q("p") and sib.find(q("hyperlink")) is None \
            and ptext(sib).strip().startswith(entry_text):
        texts = [t.text or "" for t in sib.iter(q("t"))]
        if len(texts) >= 2:
            page_num = texts[-1].strip()
        sib.getparent().remove(sib)
    else:
        print("no static duplicate found right after TOC paragraph")
        page_num = "1"

    # شماره صفحه‌ی کش‌شده در PAGEREF (بین separate و end)
    # ساختار: ممکن است begin/instrText/separate/end همه در یک w:r ادغام باشند
    cached = False
    for r in hl.findall(q("r")):
        for fc in r.findall(q("fldChar")):
            if fc.get(q("fldCharType")) == "separate":
                t = etree.Element(q("t"))
                t.text = page_num or "1"
                r.insert(r.index(fc) + 1, t)
                cached = True
                break
        if cached:
            break

    contents["word/document.xml"] = etree.tostring(
        root, xml_declaration=True, encoding="UTF-8", standalone=True)

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
        for n, data in contents.items():
            zout.writestr(n, data)

    print(f"dup removed for: {entry_text[:40]} | cached page={page_num} | PAGEREF cached={cached}")


if __name__ == "__main__":
    main(sys.argv[1])
