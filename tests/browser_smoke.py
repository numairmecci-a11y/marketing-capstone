"""Run against a clean Streamlit instance with Playwright Chromium or Edge."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = os.getenv("PREVIEW_URL", "http://127.0.0.1:8501")
SAMPLE = Path(__file__).resolve().parents[1] / "data/sample_campaigns.csv"
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL"))
    page = browser.new_page(viewport={"width": 1400, "height": 900})
    page.set_default_timeout(45000)
    expect.set_options(timeout=30000)
    page.goto(BASE)
    page.locator(
        ".st-key-panel_growth .js-plotly-plot .scatterlayer path"
    ).first.wait_for()
    print("Sparklines", page.locator(".spark").count(), flush=True)
    if os.getenv("SCREEN_DIR"):
        page.screenshot(path=os.environ["SCREEN_DIR"] + "/desktop.png")
    expect(page.locator(".spark")).to_have_count(4)
    page.get_by_text("By channel", exact=True).click()
    page.locator(".st-key-panel_growth .barlayer path").first.wait_for()
    for tab in ["Diagnosis & actions", "Budget scenario", "History", "Data & export"]:
        page.get_by_role("tab", name=tab).click()
        expect(page.get_by_role("tab", name=tab)).to_have_attribute(
            "aria-selected", "true"
        )
    for label, marker in [
        ("Metrics CSV", b"recommendation"),
        ("HTML report", b"Suggested budget shift"),
    ]:
        with page.expect_download() as result:
            page.get_by_text(label, exact=True).click()
        assert marker in result.value.path().read_bytes()
    page.get_by_role("tab", name="Overview").click()
    page.get_by_text("Upload CSV", exact=True).click()
    uploader = page.locator("input[type=file]")
    uploader.set_input_files(
        {
            "name": "bad.csv",
            "mimeType": "text/csv",
            "buffer": b"campaign,channel,spend,impressions,clicks,conversions,revenue\nx,y,100,10,2,1,inf",
        }
    )
    expect(page.get_by_text("Use finite", exact=False)).to_be_visible()
    uploader.set_input_files(str(SAMPLE))
    expect(page.get_by_text("$81,929", exact=True)).to_be_visible()
    phone = browser.new_page(
        viewport={"width": 390, "height": 844}, reduced_motion="reduce"
    )
    phone.goto(BASE)
    phone.locator(".st-key-panel_growth .scatterlayer path").first.wait_for(
        timeout=45000
    )
    phone.locator(".st-key-panel_growth .legendtext").first.wait_for()
    expect(phone.locator(".spark")).to_have_count(4)
    if os.getenv("SCREEN_DIR"):
        phone.screenshot(path=os.environ["SCREEN_DIR"] + "/phone.png")
    for el in phone.get_by_role("tab").all() + phone.locator(".spark").all():
        box = el.bounding_box()
        assert (
            box
            and box["x"] >= 0
            and box["x"] + box["width"] <= 391
            and box["height"] > 0
        ), box
    for session in (phone, page):
        expect(session.locator('[data-testid="stException"]')).to_have_count(0)
    browser.close()
    print("Browser checks passed")
