"""Read benchmark coordinates from the supplied Figure 1. Never used to form a stock observation."""

import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "data/reference"
# Original embedded 1347×644 raster (PDF page 7, printed page 194).
# Dot centres in image pixels (nearest 0.5 px), counted from top left.
DOTS = np.array(
    [
        (256, 188),
        (299.5, 108.5),
        (343, 160),
        (386, 241),
        (429.5, 203),
        (473, 228.5),
        (516, 217),
        (559.5, 328.5),
        (602.5, 311),
        (645.5, 307.5),
        (689, 375),
        (733, 325.5),
        (776.5, 298.5),
        (820.5, 375),
        (864, 314),
        (908, 278.5),
        (951.5, 482.5),
        (995, 366),
        (1038.5, 439.5),
        (1082.5, 343),
    ]
)
# Calibrate using axis ticks, not the data.
x0 = 667.1
dx = (1104.3 - 230.2) / 200
y0 = 367.0
dy = (532.1 - 36.5) / 1.5


def extract():
    REF.mkdir(exist_ok=True, parents=True)
    tab = pd.DataFrame(DOTS, columns=["pixel_x", "pixel_y"])
    tab["paper_x"] = (tab.pixel_x - x0) / dx
    tab["paper_y"] = 2 + (y0 - tab.pixel_y) / dy
    tab.insert(0, "bin", np.arange(1, 21))
    tab.to_csv(REF / "figure1_points.csv", index=False, float_format="%.7f")
    pdf = next(ROOT.glob("指数基金*.pdf"))
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdfimages", "-f", "7", "-l", "7", "-png", str(pdf), tmp + "/p"], check=True)
        im = np.asarray(Image.open(tmp + "/p-001.png").convert("L"))
    assert im.shape == (644, 1347)
    coords = []
    for px in range(235, 1105):
        if abs(px - x0) < 4:
            continue
        col = im[60:500, px]
        ys = np.flatnonzero(col < 110)
        if not len(ys) or np.ptp(ys) > 5:
            continue
        y = 60 + np.average(ys, weights=255 - col[ys])
        coords.append(((px - x0) / dx, 2 + (y0 - y) / dy))
    raw = pd.DataFrame(coords, columns=["paper_x", "paper_y"])
    raw.to_csv(REF / "figure1_line_pixels.csv", index=False, float_format="%.7f")
    fits = []
    for side, m in [("left", raw.paper_x < 0), ("right", raw.paper_x > 0)]:
        x, y = raw.loc[m, ["paper_x", "paper_y"]].values.T
        for degree in range(1, 6):
            z = np.polyfit(x, y, degree)
            fits.append(
                {
                    "side": side,
                    "degree": degree,
                    "n": len(x),
                    "intercept": z[-1],
                    "rmse": np.sqrt(np.mean((np.polyval(z, x) - y) ** 2)),
                    "max_error": np.max(abs(np.polyval(z, x) - y)),
                }
            )
    fits = pd.DataFrame(fits)
    print(tab[["paper_x", "paper_y"]].round(3).T.to_string())
    print(fits.to_string(index=False))
    fits.to_csv(REF / "figure1_line_order.csv", index=False, float_format="%.8f")


if __name__ == "__main__":
    extract()
