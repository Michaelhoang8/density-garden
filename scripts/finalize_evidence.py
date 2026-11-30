"""Inventory existing source/evidence and actual captured JPEGs; never render media."""

import hashlib
import json
import re
import struct
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = "evidence/inventory.json"
CAPTURES = {
    "overview": "Open canvas with accepted PBMC3k study; analysis pane collapsed.",
    "gene-expression": "Original gene expression linked to the accepted study and source barcode.",
    "cell-trace": "Barcode, UMI counts, detected genes, mitochondrial fraction and PCA density membership.",
    "quality-control": "Declared QC boundaries and the actual mitochondrial exclusion cohort.",
    "analysis": "Complete declared QC, feature and PCA-density settings.",
    "source": "Publisher attribution, source hash and explicit analytical scope.",
    "features": "Selected source genes, authored variance ranking and PCA loadings.",
    "radius-result": "Actual radius-8 run: 1,828/606-cell components and 204 noise cells.",
    "cancellation": "Actual radius-9 cancellation with prior accepted baseline retained and draft settings separate.",
    "mobile": "Pane-closed PCA view at a 390 by 844 viewport; no document horizontal overflow.",
    "legacy": "Preserved nine-point ambiguous-border example: two components, eight core points and one border.",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8", newline="\n")


def dimensions(path: Path) -> tuple[int, int]:
    """Read JPEG SOF dimensions without importing an image-rendering dependency."""
    raw = path.read_bytes()
    if raw[:2] != b"\xff\xd8":
        raise ValueError(f"Not a JPEG: {path}")
    index = 2
    while index < len(raw):
        if raw[index] != 0xFF:
            raise ValueError(f"Invalid JPEG marker: {path}")
        while index < len(raw) and raw[index] == 0xFF:
            index += 1
        marker = raw[index]
        index += 1
        if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
            continue
        size = struct.unpack(">H", raw[index : index + 2])[0]
        if size < 2 or index + size > len(raw):
            raise ValueError(f"Invalid JPEG segment: {path}")
        if marker in {
            0xC0,
            0xC1,
            0xC2,
            0xC3,
            0xC5,
            0xC6,
            0xC7,
            0xC9,
            0xCA,
            0xCB,
            0xCD,
            0xCE,
            0xCF,
        }:
            height, width = struct.unpack(">HH", raw[index + 3 : index + 7])
            return width, height
        index += size
    raise ValueError(f"JPEG has no dimensions: {path}")


def main():
    captured = []
    for slug, meaning in CAPTURES.items():
        path = ROOT / f"docs/screenshots/{slug}.jpg"
        width, height = dimensions(path)
        captured.append(
            {
                "path": path.relative_to(ROOT).as_posix(),
                "sha256": sha(path),
                "bytes": path.stat().st_size,
                "width": width,
                "height": height,
                "captured_file_mtime_utc": datetime.fromtimestamp(
                    path.stat().st_mtime, timezone.utc
                ).isoformat(),
                "meaning": meaning,
                "viewport": {"width": 390, "height": 844}
                if slug == "mobile"
                else {"width": 1280, "height": 720},
            }
        )
    write(
        ROOT / "docs/screenshots/manifest.json",
        {
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "capture": "Actual running local app, root CUA browser session; original JPEG bytes retained. No render mockups or generated plots substituted for screenshots.",
            "desktop_client_width": 1265,
            "mobile_client_and_scroll_width": 375,
            "notes": "Desktop images include full-page captures and viewport dialogs; their byte dimensions above are authoritative. All final images follow the canonical receipt correction. Main and legacy local fonts were loaded. Root reported no console errors/warnings.",
            "images": captured,
        },
    )
    readme = ROOT / "README.md"
    gallery = "\n\n".join(
        f"**{slug.replace('-', ' ').capitalize()}.** {meaning}\n\n![{slug.replace('-', ' ').capitalize()}](docs/screenshots/{slug}.jpg)"
        for slug, meaning in CAPTURES.items()
        if slug != "overview"
    )
    text = readme.read_text(encoding="utf-8")
    start, end = "<!-- WORKFLOW_GALLERY -->", "<!-- /WORKFLOW_GALLERY -->"
    replacement = (
        start
        + "\n\n<details>\n<summary>Inspect ten more running workflows</summary>\n\n"
        + gallery
        + "\n\n</details>\n\n"
        + end
    )
    if end in text:
        text = re.sub(
            re.escape(start) + r"[\s\S]*?" + re.escape(end), lambda _: replacement, text
        )
    else:
        assert start in text
        text = text.replace(start, replacement)
    readme.write_text(text, encoding="utf-8", newline="\n")

    names = set(
        subprocess.check_output(
            ["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT
        )
        .decode("utf-8")
        .split("\0")
    )
    files = [
        ROOT / name
        for name in sorted(names)
        if name and name != INVENTORY and (ROOT / name).is_file()
    ]
    missing = []
    for path in files:
        if path.suffix != ".md":
            continue
        for target in re.findall(
            r"\]\(([^\s)]+)(?:\s+[^)]*)?\)", path.read_text(encoding="utf-8")
        ):
            if "://" in target or target.startswith(("#", "mailto:")):
                continue
            target = target.split("#", 1)[0]
            if target and not (path.parent / target).exists():
                missing.append([path.relative_to(ROOT).as_posix(), target])
    if missing:
        raise ValueError(f"Broken local Markdown links: {missing}")
    assert json.loads(
        (ROOT / "evidence/local-checks.json").read_text(encoding="utf-8")
    )["passed"]
    write(
        ROOT / INVENTORY,
        {
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "hash_policy": "Exact current bytes; raw sources, licences, fonts and native browser downloads use byte-preserving Git attributes. Authored source is LF. This inventory excludes only itself and Git-ignored files.",
            "read_only_inventory_command": "git ls-files -co --exclude-standard -z",
            "local_markdown_links_checked": True,
            "files": {
                path.relative_to(ROOT).as_posix(): {
                    "sha256": sha(path),
                    "bytes": path.stat().st_size,
                }
                for path in files
            },
        },
    )
    print(
        json.dumps(
            {"screenshots": len(captured), "files": len(files), "local_links": "pass"}
        )
    )


if __name__ == "__main__":
    main()
