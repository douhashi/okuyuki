# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numpy==2.2.6", "opencv-python-headless==4.12.0.88"]
# ///
"""Enlarges part of an image and draws a grid with pixel coordinates over it. Use it to read the lines of the eyes, eyebrows and mouth, or the bone positions, by eye and turn them into numbers.

Usage: ningyo run tools/sculpt/grid.py <image> <output.png> <left,top,right,bottom> [zoom (default 3)] [scale,x,y]
Use the last argument to work in the coordinates of another image. Grid coordinate = image coordinate × scale + (x, y). The area is also given in grid coordinates.
"""

import sys

import cv2
import numpy as np

STEP = 50  # spacing of the grid (pixels)


def main(source, out, area, zoom=3, onto="1,0,0"):
    x0, y0, x1, y1 = (int(q) for q in area.split(","))
    zoom = float(zoom)
    scale, dx, dy = (float(q) for q in onto.split(","))
    im = cv2.imread(source)
    if im is None:
        sys.exit(f"cannot read {source}")
    k = zoom * scale
    size = round((x1 - x0) * zoom), round((y1 - y0) * zoom)
    im = cv2.warpAffine(im, np.float32([[k, 0, (dx - x0) * zoom], [0, k, (dy - y0) * zoom]]), size, flags=cv2.INTER_CUBIC)
    for start, end, down in ((x0, x1, False), (y0, y1, True)):
        for q in range((start // STEP + 1) * STEP, end, STEP):
            p = round((q - start) * zoom)
            cv2.line(im, (0, p) if down else (p, 0), (size[0], p) if down else (p, size[1]), (0, 160, 0), 1)
            cv2.putText(im, str(q), (2, p - 3) if down else (p + 3, 13), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 255), 1)
    cv2.imwrite(out, im)


if __name__ == "__main__":
    main(*sys.argv[1:6])
