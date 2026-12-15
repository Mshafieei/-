#!/usr/bin/env python3
"""patch_footers.py — سازگاری WPS برای شماره‌گذاری صفحات.

۱) در هر sectPr، fmt شماره صفحه (upperRoman/decimal) را می‌خواند و
   فوترِ ارجاع‌شده را پیدا می‌کند؛ instrText فوتر را به
   «PAGE \\* ROMAN \\* MERGEFORMAT» یا «PAGE \\* arabic \\* MERGEFORMAT» پچ می‌کند.
۲) <w:pgNumType/> خالی (سکشن جلد) را از document.xml حذف می‌کند.
"""
import re
import sys
import zipfile


def main(path):
    zin = zipfile.ZipFile(path)
    contents = {n: zin.read(n) for n in zin.namelist()}
    zin.close()

    docxml = contents["word/document.xml"].decode("utf-8")
    rels = contents["word/_rels/document.xml.rels"].decode("utf-8")

    # rel id -> footer file
    relmap = {}
    for m in re.finditer(r"<Relationship\b[^>]*>", rels):
        tag = m.group(0)
        mid = re.search(r'Id="([^"]+)"', tag)
        mtg = re.search(r'Target="([^"]+)"', tag)
        if mid and mtg and "footer" in mtg.group(1):
            relmap[mid.group(1)] = mtg.group(1).split("/")[-1]

    # footer file -> fmt
    footer_fmt = {}
    for sect in re.finditer(r"<w:sectPr\b[\s\S]*?</w:sectPr>", docxml):
        s = sect.group(0)
        fmt = re.search(r'<w:pgNumType[^>]*w:fmt="([^"]+)"', s)
        if not fmt:
            continue
        kind = "roman" if "oman" in fmt.group(1) else "arabic"
        for fid in re.findall(r'<w:footerReference[^>]*r:id="([^"]+)"', s):
            if fid in relmap:
                footer_fmt["word/" + relmap[fid]] = kind

    patched = []
    for fname, kind in footer_fmt.items():
        if fname not in contents:
            continue
        xml = contents[fname].decode("utf-8")
        switch = "ROMAN" if kind == "roman" else "arabic"
        new_xml, n = re.subn(
            r"(<w:instrText[^>]*>)\s*PAGE\s*(</w:instrText>)",
            lambda m: m.group(1) + " PAGE \\* " + switch + " \\* MERGEFORMAT " + m.group(2),
            xml,
        )
        if n:
            contents[fname] = new_xml.encode("utf-8")
            patched.append(f"{fname}:{kind}:{n}")

    # حذف pgNumType خالی
    docxml2, removed = re.subn(r"<w:pgNumType\s*/>", "", docxml)
    contents["word/document.xml"] = docxml2.encode("utf-8")

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
        for n, data in contents.items():
            zout.writestr(n, data)

    print("patched footers:", patched or "none", "| empty pgNumType removed:", removed)


if __name__ == "__main__":
    main(sys.argv[1])
