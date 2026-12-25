"""Hosted Chromium workflow; local screenshots are captured separately in a local browser."""

import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    directory = ROOT / ".runtime/browser"
    directory.mkdir(parents=True, exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    log = (directory / "server.log").open("wb")
    server = subprocess.Popen(
        [
            sys.executable,
            "serve.py",
            "--port",
            str(port),
            "--state",
            str(directory / "state"),
        ],
        cwd=ROOT,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    checks = []
    try:
        deadline = time.monotonic() + 40
        while time.monotonic() < deadline:
            try:
                with urlopen(base + "/api/meta", timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(0.15)
        else:
            raise AssertionError("Owned browser server did not become ready")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context(
                viewport={"width": 1440, "height": 1000},
                accept_downloads=True,
                record_video_dir=str(directory / "video"),
                record_video_size={"width": 1440, "height": 1000},
            )
            context.tracing.start(screenshots=True, snapshots=True)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            try:
                page.goto(base)
                expect(page.locator("#population")).to_contain_text(
                    "2,638 of 2,700", timeout=40000
                )
                expect(page.locator("#inspector")).to_be_hidden()
                assert page.evaluate("document.fonts.check('16px Hanken')")
                checks.append("boot verified study with full plot and local font")
                page.screenshot(path=str(directory / "overview.png"), full_page=True)
                page.get_by_role(
                    "button", name="Settings and details", exact=True
                ).click()
                page.get_by_role("button", name="One cell", exact=True).click()
                page.get_by_label("A cell’s code or number").fill("AAACATACAACCAC-1")
                page.locator("#barcode-form").get_by_role(
                    "button", name="Find", exact=True
                ).click()
                expect(page.locator("#cell-detail")).to_contain_text("2,421")
                expect(page.locator("#cell-detail")).to_contain_text("AAACATACAACCAC-1")
                page.get_by_label("Find a gene").fill("MS4A1")
                page.get_by_role("button", name="Show it", exact=True).click()
                page.locator("#gene-results").get_by_role(
                    "button", name="MS4A1 ENSG00000156738", exact=True
                ).click()
                expect(page.locator("#color-by")).to_have_value("expression")
                page.screenshot(
                    path=str(directory / "gene-expression.png"), full_page=True
                )
                with page.expect_download() as download:
                    page.get_by_role(
                        "button", name="Save them (CSV)", exact=True
                    ).click()
                download.value.save_as(directory / "cohort.csv")
                with page.expect_download() as download:
                    page.get_by_role("link", name="Download it", exact=True).click()
                download.value.save_as(directory / "study.json")
                subprocess.run(
                    [
                        sys.executable,
                        "scripts/verify_reference.py",
                        str(directory / "study.json"),
                        "--csv",
                        str(directory / "cohort.csv"),
                        "--output",
                        str(directory / "download-verification.json"),
                    ],
                    cwd=ROOT,
                    check=True,
                    timeout=60,
                    capture_output=True,
                )
                checks.append(
                    "barcode trace, gene selection and independently reconciled native downloads"
                )
                page.locator("#color-by").select_option("cluster")
                page.get_by_role("button", name="Settings", exact=True).click()
                page.get_by_label("How far is a neighbour?", exact=True).fill("8")
                expect(page.locator("#draft-state")).to_contain_text("Changed.")
                page.get_by_role("button", name="Run it", exact=True).click()
                expect(page.locator("#notice")).to_contain_text("Done.", timeout=120000)
                expect(page.locator("#legend")).to_contain_text("On their own: 204")
                assert page.locator("#study-select option").count() == 2
                page.screenshot(
                    path=str(directory / "radius-result.png"), full_page=True
                )
                page.get_by_role("button", name="Run it", exact=True).click()
                expect(
                    page.get_by_role("button", name="Run it", exact=True)
                ).to_be_enabled(timeout=20000)
                assert page.locator("#study-select option").count() == 2
                page.reload()
                expect(
                    page.get_by_label("How far is a neighbour?", exact=True)
                ).to_have_value("8", timeout=40000)
                checks.append("actual radius analysis, idempotent retry and reload")
                page.get_by_role(
                    "button", name="Settings and details", exact=True
                ).click()
                page.get_by_label("Fewest genes", exact=True).fill("499")
                page.get_by_label("Most genes", exact=True).fill("500")
                page.get_by_role("button", name="Run it", exact=True).click()
                expect(page.locator("#notice")).to_contain_text(
                    "Fewer than 100", timeout=120000
                )
                expect(page.locator("#legend")).to_contain_text("On their own: 204")
                checks.append("failed QC preserves the previous accepted plot")
                page.goto(base + "/blood/")
                expect(page.locator("body")).to_have_attribute("data-ready", "yes")
                page.get_by_role("button", name="Let the computer draw fences").click()
                expect(page.locator("#fsay")).to_contain_text(
                    "4 patches, and 564 cells"
                )
                page.screenshot(path=str(directory / "garden.png"), full_page=True)
                checks.append("the garden page draws the same patches as the study")
                page.goto(base + "/legacy/")
                page.locator("#example").select_option("border")
                expect(page.locator("#plot .point")).to_have_count(9, timeout=15000)
                assert page.evaluate("document.fonts.check('16px Hanken')")
                checks.append("legacy worker executes the ambiguous-border fixture")
                mobile = browser.new_page(viewport={"width": 390, "height": 844})
                mobile.goto(base)
                expect(mobile.locator("#population")).to_contain_text(
                    "2,638 of 2,700", timeout=40000
                )
                assert mobile.evaluate(
                    "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
                )
                mobile.get_by_role(
                    "button", name="Settings and details", exact=True
                ).click()
                assert mobile.evaluate(
                    "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
                )
                mobile.screenshot(path=str(directory / "mobile.png"), full_page=True)
                checks.append(
                    "390px plot and expanded controls have no document overflow"
                )
                mobile.close()
                assert not errors, errors
            except BaseException:
                try:
                    page.screenshot(
                        path=str(directory / "failure.png"),
                        full_page=True,
                        timeout=5000,
                    )
                    (directory / "failure.html").write_text(
                        page.content(), encoding="utf-8"
                    )
                except Exception:
                    pass
                raise
            finally:
                context.tracing.stop(path=str(directory / "trace.zip"))
                context.close()
                browser.close()
        (directory / "checks.json").write_text(
            json.dumps(
                {"passed": True, "checks": checks, "page_errors": errors}, indent=2
            )
            + "\n",
            encoding="utf-8",
            newline="\n",
        )
    finally:
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)
        log.close()


if __name__ == "__main__":
    main()
