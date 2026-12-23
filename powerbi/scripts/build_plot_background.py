#!/usr/bin/env python3
"""Draw the Rule of 40 zone that sits behind the page 1 scatter's plot area.

A transparent PNG with a teal polygon where x + y >= 40%, the dashed x + y = 40% line and its
label. It covers exactly the fixed axis ranges in build_report_pages.py, so with the image fit
set to Stretch the line stays on x + y = 40% at any plot size.

    python powerbi/scripts/build_plot_background.py
"""
import math
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_report_pages import PLOT_IMAGE, PLOT_SIZE, RESOURCES, X_RANGE, Y_RANGE  # noqa: E402

CHROME = "/usr/bin/google-chrome"
SCALE = 2


def svg() -> str:
    w, h = PLOT_SIZE
    (x0, x1), (y0, y1) = X_RANGE, Y_RANGE

    def px(x, y):
        return (x - x0) / (x1 - x0) * w, (y1 - y) / (y1 - y0) * h

    left, bottom = px(x0, 0.4 - x0), px(0.4 - y0, y0)  # where x + y = 40% leaves the plot
    zone = [left, bottom, (w, h), (w, 0), (0, 0)]
    points = " ".join(f"{x:.2f},{y:.2f}" for x, y in zone)
    angle = math.atan2(bottom[1] - left[1], bottom[0] - left[0])
    lx, ly = px(0.49, -0.09)
    lx, ly = lx + 12 * math.sin(angle), ly - 12 * math.cos(angle)  # 12 px off the line, inside the zone
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<polygon points="{points}" fill="#0D9488" fill-opacity="0.07"/>
<line x1="{left[0]:.2f}" y1="{left[1]:.2f}" x2="{bottom[0]:.2f}" y2="{bottom[1]:.2f}" stroke="#0D9488" stroke-width="2" stroke-dasharray="7 5"/>
<text x="{lx:.2f}" y="{ly:.2f}" transform="rotate({math.degrees(angle):.3f} {lx:.2f} {ly:.2f})" font-family="'Segoe UI', Selawik, sans-serif" font-size="12" font-weight="700" fill="#0F766E">Rule of 40 (x + y = 40%)</text>
</svg>"""


def main() -> int:
    out = RESOURCES / PLOT_IMAGE
    w, h = PLOT_SIZE
    page = f"<html><body style='margin:0;background:transparent;overflow:hidden'>{svg()}</body></html>"
    with tempfile.TemporaryDirectory(dir=RESOURCES.parents[2]) as tmp:
        src = Path(tmp) / "plot.html"
        src.write_text(page, encoding="utf-8")
        subprocess.run([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                        "--default-background-color=00000000", f"--force-device-scale-factor={SCALE}",
                        f"--window-size={w},{h}", f"--screenshot={out}", src.as_uri()],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    size = struct.unpack(">II", out.read_bytes()[16:24])
    if size != (w * SCALE, h * SCALE):
        print(f"FAIL {out.name} is {size}")
        return 1
    print(f"Wrote {out.name} {size[0]}x{size[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
