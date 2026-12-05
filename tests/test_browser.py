"""Actual local Chromium workflows; required, not skipped, in qualification."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
import pytest
from aetherthermo.examples import TEMPLATES
from aetherthermo.sdk import Experiment
@pytest.mark.skipif(not os.environ.get("AETHER_REQUIRE_BROWSER"),reason="browser qualification lane only")
def test_real_browser(tmp_path):
    from playwright.sync_api import sync_playwright,expect
    with socket.socket() as s:
        s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    from aetherthermo.studio import serve
    script="from aetherthermo.studio import serve; import sys; serve(sys.argv[1],int(sys.argv[2]))"
    # A real file with main guard is needed for multiprocessing spawn.
    f=tmp_path/"server.py";f.write_text("if __name__=='__main__':\n    "+script+"\n",encoding="utf-8")
    with (tmp_path/"server.log").open("w") as log:
        proc=subprocess.Popen([sys.executable,str(f),str(tmp_path/"workspace"),str(port)],stdout=log,stderr=log)
        try:
            for _ in range(150):
                try:
                    with urlopen(base+"/api/v1/health",timeout=1):break
                except OSError:time.sleep(.2)
            else:pytest.fail("local studio did not start")
            with sync_playwright() as pw:
                browser=pw.chromium.launch()
                page=browser.new_page(viewport={"width":1280,"height":720})
                external=[]
                def route(r):
                    if r.request.url.startswith(base+"/"):r.continue_()
                    else:external.append(r.request.url);r.abort()
                page.route("**/*",route)
                page.goto(base)
                expect(page.locator("#template option")).to_have_count(len(TEMPLATES))
                page.locator("#template").select_option("otto")
                page.locator("#load").click()
                page.locator("#run").click()
                expect(page.locator("#status")).to_contain_text("VALID",timeout=60000)
                expect(page.locator("#state-table tbody tr")).to_have_count(4)
                page.locator("#state-table tbody tr").nth(2).click()
                expect(page.locator("#state-table tbody tr").nth(2)).to_have_attribute("aria-selected","true")
                expect(page.locator("#figure")).to_be_visible(timeout=60000)
                first=json.loads(page.locator("#result").inner_text())
                exp=json.loads(page.locator("#draft").input_value());exp["parameters"]["compression_ratio"]=9
                page.locator("#draft").fill(json.dumps(exp))
                page.locator("#run").click()
                expect(page.locator("#history option")).to_have_count(2,timeout=60000)
                expect(page.locator("#run")).to_be_enabled(timeout=60000)
                second=json.loads(page.locator("#result").inner_text())
                assert first["values"]["efficiency"]!=second["values"]["efficiency"]
                page.locator("#scene").select_option("cycle-pv")
                page.locator("#compare-run").select_option(first["run_id"]);page.locator("#compare").click()
                expect(page.locator("#comparison-note")).to_contain_text("Overlay")
                expect(page.locator("#liveplot svg")).to_be_visible()
                overlay=page.locator("#liveplot polyline[stroke=\"#a997f5\"]")
                expect(overlay).to_have_count(4)
                expect(overlay.first).to_be_visible()
                assert overlay.first.evaluate("(p) => p.points.numberOfItems === 41 && p.getBBox().width > 0 && p.getBBox().height > 0")
                page.locator("#clear-comparison").click()
                expect(page.locator("#comparison-note")).to_have_text("")
                # A delayed comparison must not reappear after explicit clear.
                pending=[]
                def hold_compare(route):pending.append(route)
                page.route("**/api/v1/compare/**",hold_compare)
                page.locator("#compare").click()
                for _ in range(50):
                    if pending:break
                    page.wait_for_timeout(20)
                assert pending
                page.locator("#clear-comparison").click()
                pending.pop().continue_()
                page.unroute("**/api/v1/compare/**",hold_compare)
                page.wait_for_timeout(250)
                expect(page.locator("#comparison-note")).to_have_text("")
                assert page.locator("#liveplot polyline[stroke=\"#a997f5\"]").count()==0
                page.locator("#undo").click();assert json.loads(page.locator("#draft").input_value())["parameters"]["compression_ratio"]==8
                page.locator("#redo").click();assert json.loads(page.locator("#draft").input_value())["parameters"]["compression_ratio"]==9
                page.reload()
                expect(page.locator("#template option")).to_have_count(len(TEMPLATES))
                page.locator("#open").click()
                expect(page.locator("#history option")).to_have_count(2,timeout=60000)
                expect(page.locator("#figure")).to_be_visible(timeout=60000)
                out=Path(os.environ.get("AETHER_SCREENSHOTS",str(tmp_path)));out.mkdir(parents=True,exist_ok=True)
                page.screenshot(path=str(out/"otto-1280.png"))
                page.set_viewport_size({"width":1920,"height":1080})
                page.locator("#template").select_option("slab-insulated");page.locator("#load").click()
                page.locator("#run").click()
                expect(page.locator("#timebar")).to_be_visible(timeout=60000)
                page.locator("#sample").focus();page.keyboard.press("End")
                expect(page.locator("#sample-label")).not_to_have_text("t = 0 s")
                expect(page.locator("#figure")).to_be_visible(timeout=60000)
                page.locator("#refine").click()
                expect(page.locator("#convergence-plot svg")).to_be_visible(timeout=60000)
                expect(page.locator("#model-diagnostics")).to_contain_text("Two-grid sensitivity")
                page.screenshot(path=str(out/"slab-1920.png"))
                # Run every editable successful example in the actual workstation.
                for name in TEMPLATES:
                    if name in ("otto","slab-insulated"):continue
                    page.locator("#template").select_option(name)
                    page.locator("#load").click()
                    previous=page.locator("#history option").count()
                    page.locator("#run").click()
                    expect(page.locator("#history option")).to_have_count(previous+1,timeout=60000)
                    expect(page.locator("#run")).to_be_enabled(timeout=60000)
                    result=json.loads(page.locator("#result").inner_text())
                    assert result["qualified"],(name,result["status"],result["diagnostics"])
                page.set_viewport_size({"width":600,"height":850})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth+1")
                if not page.locator("#invalid-template").is_visible():page.locator("summary").first.click()
                page.locator("#invalid-template").select_option("unstable-explicit-slab")
                previous=page.locator("#history option").count()
                page.locator("#invalid-load").click()
                fixture=json.loads(page.locator("#draft").input_value());assert fixture["parameters"]["dt"]==.016
                page.locator("#run").click()
                expect(page.locator("#history option")).to_have_count(previous+1,timeout=60000)
                expect(page.locator("#run")).to_be_enabled(timeout=60000)
                invalid=json.loads(page.locator("#result").inner_text())
                assert invalid["input"]==Experiment.from_dict(fixture).to_dict() and not invalid["qualified"]
                assert invalid["status"]=="INVALID_INPUT" and "unstable" in invalid["diagnostics"][0]["message"]
                expect(page.locator("#model-diagnostics")).to_contain_text("unstable")
                page.locator("#model-diagnostics button").first.click()
                expect(page.locator("#param-dt")).to_be_focused()
                assert not external,external
                browser.close()
        finally:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
