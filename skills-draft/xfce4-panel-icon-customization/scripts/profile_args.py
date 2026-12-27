import subprocess, re, sys

# Usage: python3 -I profile_args.py <image> <crop_x> <crop_w> <crop_y> <crop_h> [bg_r,bg_g,bg_b]
# Prints column runs of non-background pixels inside the given crop, with the
# gap between consecutive runs.
#
# <crop_x> is an x within the image, not a screen x, unless the image was
# captured at full screen width starting at x=0 (which is what panel_ab.sh
# does). Profile a full-width strip and pass screen x directly.
#
# The background default is the XFCE dark panel. On another theme, sample the
# panel's own background pixel and pass it:
#   convert strip.png -crop 1x1+900+20 +repage txt:-

if len(sys.argv) < 6:
    print(__doc__)
    sys.exit(2)

img = sys.argv[1]
cx, cw, cy, ch = (int(v) for v in sys.argv[2:6])
bg = tuple(int(v) for v in sys.argv[6].split(",")) if len(sys.argv) > 6 else (46, 46, 51)

proc = subprocess.run(
    ["convert", img, "-crop", "%dx%d+%d+%d" % (cw, ch, cx, cy), "+repage",
     "-depth", "8", "txt:-"],
    capture_output=True, text=True)
if proc.returncode != 0:
    sys.stderr.write("convert failed (exit %d): %s\n" % (proc.returncode, proc.stderr.strip()))
    sys.exit(1)
out = proc.stdout

pts = {}
for line in out.splitlines()[1:]:
    m = re.match(r"^(\d+),(\d+): \((\d+),(\d+),(\d+)", line)
    if not m:
        continue
    x, y, r, g, b = (int(m.group(i)) for i in range(1, 6))
    if abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2]) > 60:
        pts.setdefault(x + cx, []).append(y + cy)

xs = sorted(pts)
runs = []
cur = None
for x in xs:
    if cur and x == cur[1] + 1:
        cur[1] = x
    else:
        if cur:
            runs.append(cur)
        cur = [x, x]
if cur:
    runs.append(cur)

print("%s  crop x%d w%d y%d h%d  bg %s" % (img, cx, cw, cy, ch, bg))
prev_end = None
for a, b in runs:
    ys = []
    for x in range(a, b + 1):
        ys.extend(pts[x])
    gap = "" if prev_end is None else "   gap %d" % (a - prev_end - 1)
    print("  x %d-%d  w %d   y %d-%d  h %d%s" %
          (a, b, b - a + 1, min(ys), max(ys), max(ys) - min(ys) + 1, gap))
    prev_end = b
