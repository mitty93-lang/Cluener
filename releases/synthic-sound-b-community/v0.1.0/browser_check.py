"""Optional actual browser UI wiring test with simulated audio API, no audio generated/played."""
import shutil,threading
from playwright.sync_api import sync_playwright
from sound_b import Board,LocalServer
b=Board({"victory":(b"TEST_ONLY_OPAQUE_NON_AUDIO_BYTES",1.0)})
s=LocalServer(b,0);t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
try:
 with sync_playwright() as p:
  chromium=shutil.which("chromium") or p.chromium.executable_path
  browser=p.chromium.launch(executable_path=chromium,headless=True,chromium_sandbox=True)
  page=browser.new_page()
  # Explicit simulation: tests UI sequencing without creating any audio stream.
  page.add_init_script("""window.__played=[]; window.AudioContext=class { constructor(){this.destination={}} async resume(){} async decodeAudioData(b){window.__played.push(b.byteLength);return {duration:1}} createBufferSource(){return {connect(){},start(){setTimeout(()=>this.onended?.(),0)},stop(){}}}};""")
  page.goto(s.origin+'/#'+b.token)
  page.get_by_role("button",name="Enable sound").click()
  page.get_by_role("button",name="victory").wait_for()
  b.trigger("victory")
  page.wait_for_function("window.__played.length===1")
  assert page.locator("#status").inner_text() in ("Ready for local cues.","Playing local cue: victory")
  page.get_by_role("button",name="Stop and disconnect").click()
  assert page.get_by_role("button",name="Enable sound").is_enabled()
  assert page.url==s.origin+"/"
  browser.close()
  print("Browser UI wiring PASS (simulated audio API; no audible playback)")
finally:s.shutdown();s.server_close()
