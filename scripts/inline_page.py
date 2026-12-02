#!/usr/bin/env python3
"""Inline web/hdmxt/* into the extracted ttyd page. Called by build_page.sh."""

from __future__ import annotations

import pathlib
import sys

BEGIN, END = "<!-- ov:begin -->", "<!-- ov:end -->"


def main() -> None:
    src, out, ovdir = (pathlib.Path(a) for a in sys.argv[1:4])
    html = src.read_text(encoding="utf-8")

    while BEGIN in html:
        a = html.index(BEGIN)
        b = html.index(END, a) + len(END)
        html = html[:a] + html[b:]

    parts = []
    for name, tag in (("hdmxt.css", "style"), ("hdmxt_boot.js", "script"), ("hdmxt.js", "script")):
        code = (ovdir / name).read_text(encoding="utf-8")
        if f"</{tag}" in code.lower():
            sys.exit(f"inline_page: {name} contains </{tag}, cannot inline safely")
        parts.append(f"<{tag}>\n{code}\n</{tag}>")

    block = BEGIN + "".join(parts) + END
    if "</head>" not in html:
        sys.exit("inline_page: no </head> in ttyd index")

    html = html.replace("</head>", block + "</head>", 1)
    out.write_text(html, encoding="utf-8")
    print(f"inline_page: {len(html)} chars -> {out}")


if __name__ == "__main__":
    main()
