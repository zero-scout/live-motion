"""Render a paper boat without an image model, source art or API keys."""
import argparse
import math
from pathlib import Path
import sys

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render import export_custom


def draw(phase):
    t = math.tau * phase
    w, h = 360, 480
    frame = np.full((h, w, 3), (212, 234, 250), np.uint8)
    cv2.circle(frame, (243, 146), 66, (87, 172, 249), -1, cv2.LINE_AA)
    x = np.arange(w)
    colors = [(176, 186, 119), (162, 150, 62), (127, 103, 33), (84, 64, 15)]
    for i, color in enumerate(colors):
        y = 232 + 51*i + 11*np.sin(x/46 + t + i*1.4)
        if i == 2:
            # Rock the hull with the local slope. The next wave covers its keel.
            k = round(160 + 29*math.sin(t))
            slope = (y[k+2] - y[k-2])/4
            def fold(points, tint):
                p = np.array(points, float)
                p[:, 1] += slope * p[:, 0]
                cv2.fillConvexPoly(frame, np.rint(p + [k, y[k]]).astype(np.int32),
                                   tint, lineType=cv2.LINE_AA)
            fold([(-75, -36), (73, -24), (38, 6), (-40, 6)], (51, 69, 213))
            fold([(-32, -28), (0, -72), (34, -27)], (222, 248, 255))
            fold([(0, -72), (34, -27), (10, -25)], (149, 200, 241))
            fold([(-40, 6), (73, -24), (38, 6)], (42, 40, 149))
        surface = np.column_stack([x, y.round()]).astype(np.int32)
        shape = np.vstack([surface, [[w, h], [0, h]]]).astype(np.int32)
        cv2.fillPoly(frame, [shape], color, lineType=cv2.LINE_AA)
        cv2.polylines(frame, [surface], False, (215, 240, 246), 2, cv2.LINE_AA)
    return frame


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="New directory for this run")
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=False)
    export_custom(args.destination, draw, duration=2, fps=60, motion_photo=True)
