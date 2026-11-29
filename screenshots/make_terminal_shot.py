"""Render real captured console output as a terminal-style screenshot image
using headless Chromium (Playwright). The text content is genuine program
output (not fabricated) - this just gives it a readable, presentable look
for the Word report's 'System Test' section.
"""
import html
import sys
from playwright.sync_api import sync_playwright

TEMPLATE = """<!doctype html>
<html><head><meta charset="utf-8"><style>
  body {{ margin:0; background:#0d1117; }}
  .win {{ width: {width}px; font-family: 'Menlo','Consolas',monospace; }}
  .bar {{ background:#21262d; border-radius:10px 10px 0 0; padding:10px 14px; display:flex; align-items:center; gap:8px;}}
  .dot {{ width:12px;height:12px;border-radius:50%; }}
  .r{{background:#ff5f56;}} .y{{background:#ffbd2e;}} .g{{background:#27c93f;}}
  .title {{ color:#8b949e; font-size:13px; margin-left:10px; }}
  pre {{ color:#c9d1d9; background:#0d1117; margin:0; padding:18px 20px 24px 20px;
         font-size:15px; line-height:1.5; border-radius:0 0 10px 10px; white-space:pre-wrap; }}
  .ok {{ color:#3fb950; }} .warn {{ color:#d29922; }} .path{{color:#58a6ff;}}
</style></head>
<body>
<div class="win">
  <div class="bar"><div class="dot r"></div><div class="dot y"></div><div class="dot g"></div>
      <div class="title">{title}</div></div>
  <pre>{body}</pre>
</div>
</body></html>"""


def render(title, text, out_png, width=980):
    body = html.escape(text)
    page_html = TEMPLATE.format(width=width, title=html.escape(title), body=body)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 100}, device_scale_factor=2)
        page.set_content(page_html)
        page.wait_for_timeout(50)
        page.screenshot(path=out_png, full_page=True)
        browser.close()
    print("wrote", out_png)


if __name__ == "__main__":
    title, infile, outfile = sys.argv[1], sys.argv[2], sys.argv[3]
    with open(infile, encoding="utf-8") as f:
        text = f.read()
    render(title, text, outfile)
