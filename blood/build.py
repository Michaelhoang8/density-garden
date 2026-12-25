"""Pack the page and the cells into one file that opens anywhere. python -m blood.build"""

import base64
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def page() -> str:
    from .cells import cells, pack

    def read(name: str) -> str:
        return (HERE / name).read_text(encoding="utf-8")

    def font(name: str) -> str:
        return base64.b64encode((HERE / "page" / name).read_bytes()).decode()

    code = re.sub(r"^export ", "", read("garden.js") + read("page/page.js"), flags=re.M)
    out = read("page/source.html")
    parts = {
        "@@SHOW@@": font("Sansita.woff2"),
        "@@TEXT@@": font("Hanken.woff2"),
        "@@DATA@@": pack(cells()),
        "@@CODE@@": code,
    }
    for key, value in parts.items():
        out = out.replace(key, value)
    return out


if __name__ == "__main__":
    (HERE / "index.html").write_text(page(), encoding="utf-8", newline="\n")
