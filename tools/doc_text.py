# -*- coding: utf-8 -*-
"""Word 97-2003 (.doc) 文本提取：读 OLE piece table（olefile），不依赖 Word / LibreOffice。

用法：
    python tools/doc_text.py <in.doc> <out.txt>
"""
import struct
import sys

import olefile


def strip_fields(s):
    """Word 域：\\x13 指令 \\x14 结果 \\x15 → 只保留结果（去掉 TOC 的 HYPERLINK/PAGEREF 指令）。"""
    out, stack = [], []
    for ch in s:
        if ch == "\x13":
            stack.append("instr")
        elif ch == "\x14":
            if stack:
                stack[-1] = "result"
        elif ch == "\x15":
            if stack:
                stack.pop()
        elif not stack or all(x == "result" for x in stack):
            out.append(ch)
    return "".join(out)


def extract_text(path):
    ole = olefile.OleFileIO(path)
    wd = ole.openstream("WordDocument").read()
    flags = struct.unpack("<H", wd[0x0A:0x0C])[0]
    table_name = "1Table" if ((flags >> 9) & 1) else "0Table"
    table = ole.openstream(table_name).read()

    fc_clx, lcb_clx = struct.unpack("<II", wd[0x01A2:0x01AA])
    clx = table[fc_clx:fc_clx + lcb_clx]

    i = 0
    while i < len(clx) and clx[i] == 0x01:      # 跳过 Prc 块
        cb = struct.unpack("<H", clx[i + 1:i + 3])[0]
        i += 3 + cb
    if clx[i] != 0x02:
        raise ValueError("unexpected CLX structure at %d" % i)
    lcb = struct.unpack("<I", clx[i + 1:i + 5])[0]
    plc = clx[i + 5:i + 5 + lcb]

    n = (len(plc) - 4) // 12
    cps = [struct.unpack("<I", plc[j * 4:j * 4 + 4])[0] for j in range(n + 1)]
    pcd_base = (n + 1) * 4

    out = []
    for k in range(n):
        fc = struct.unpack("<I", plc[pcd_base + k * 8 + 2:pcd_base + k * 8 + 6])[0]
        compressed = bool(fc & 0x40000000)
        off = fc & ~0x40000000
        ln = cps[k + 1] - cps[k]
        if compressed:
            chunk = wd[off // 2:off // 2 + ln].decode("cp1252", errors="replace")
        else:
            chunk = wd[off:off + ln * 2].decode("utf-16le", errors="replace")
        out.append(chunk)

    text = strip_fields("".join(out))
    text = text.replace("\r", "\n").replace("\x0b", "\n").replace("\x07", "\t")
    text = text.replace("\x0c", "\n")
    for ch in ("\x01", "\x02", "\x08"):
        text = text.replace(ch, "")
    lines = [ln.rstrip() for ln in text.split("\n")]
    return "\n".join(lines)


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    txt = extract_text(src)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(txt)
    print("chars:", len(txt), "lines:", txt.count("\n") + 1, "->", dst)
