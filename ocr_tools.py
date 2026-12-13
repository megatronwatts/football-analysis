"""Tools to build and test the scoreboard digit templates (scoreboard_ocr.py).

    python ocr_tools.py harvest        # cut glyphs from input_videos/reference/sb_full, cluster per kind, write montages
    python ocr_tools.py build c=LABELS s=LABELS
                                       # one label per cluster in montage order ('x' = junk / mixed, skipped)
    python ocr_tools.py run            # read every crop and write output_videos/ocr_readings.json

Each montage row shows a cluster: 5 typical members, then 5 of its LEAST typical members, so a mixed
cluster (e.g. 3s hiding among 0s) is visible on the right-hand side and can be marked 'x'.
"""
import glob
import json
import os
import sys

import cv2
import numpy as np

import scoreboard_ocr as so

CROPS = "input_videos/reference/sb_full"     # 400x90 crops of the top-left of 1280x720 frames, one per 2 s
WORK = "output_videos/ocr_work"
KINDS = {"c": (so.CLOCK_BOX, True, None), "s": (so.HOME_BOX, False, so.AWAY_BOX)}


def as_frame(crop):
    f = np.zeros((720, 1280, 3), np.uint8)
    f[:crop.shape[0], :crop.shape[1]] = crop
    return f


def crop_files():
    return sorted(glob.glob(os.path.join(CROPS, "*.jpg")))


def unit(g):
    v = g.reshape(-1) - g.mean()
    return v / (np.linalg.norm(v) + 1e-6)


def cluster(gl, thresh):
    vecs = np.array([unit(g) for g in gl])
    centers, members = [], []
    for i, v in enumerate(vecs):
        if centers:
            s = np.array(centers) @ v
            j = int(s.argmax())
            if s[j] >= thresh:
                members[j].append(i)
                continue
        centers.append(v)
        members.append([i])
    order = sorted(range(len(members)), key=lambda k: -len(members[k]))
    out = []
    for k in order:
        mem = np.array(members[k])
        sims = vecs[mem] @ centers[k]
        out.append(mem[np.argsort(-sims)])     # most typical first, least typical last
    return out


def tile(g):
    return np.pad(cv2.resize((g * 255).astype(np.uint8), None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST),
                  2, constant_values=80)


def harvest(thresh=0.92):
    store = {"c": [], "s": []}
    vis = 0
    for fn in crop_files():
        fr = as_frame(cv2.imread(fn))
        if not so.hud_visible(fr):
            continue
        vis += 1
        store["c"] += so.cut(fr, so.CLOCK_BOX, True)
        store["s"] += so.cut(fr, so.HOME_BOX, False) + so.cut(fr, so.AWAY_BOX, False)
    print(f"visible crops {vis}")
    os.makedirs(WORK, exist_ok=True)
    for f in glob.glob(os.path.join(WORK, "clusters_*.png")):
        os.remove(f)
    save = {}
    for kind, gl in store.items():
        cl = cluster(gl, thresh)
        save[f"{kind}_glyphs"] = np.array(gl)
        save[f"{kind}_members"] = np.array(cl, dtype=object)
        rows = []
        for rank, mem in enumerate(cl):
            pick = list(mem[:5]) + list(mem[-5:]) if len(mem) > 10 else list(mem)
            tiles = [tile(gl[i]) for i in pick]
            tiles += [np.full_like(tiles[0], 30)] * (10 - len(tiles))
            lab = np.zeros((tiles[0].shape[0], 100), np.uint8)
            cv2.putText(lab, f"{rank}:{len(mem)}", (2, 45), 0, 0.55, 255, 1)
            rows.append(np.hstack([lab] + tiles[:5] + [np.full((tiles[0].shape[0], 12), 255, np.uint8)] + tiles[5:]))
        for p in range(0, len(rows), 25):
            cv2.imwrite(os.path.join(WORK, f"clusters_{kind}_{p // 25}.png"), np.vstack(rows[p:p + 25]))
        print(f"{kind}: {len(gl)} glyphs, {len(cl)} clusters")
    np.savez_compressed(os.path.join(WORK, "clusters.npz"), **save)


def build(args):
    d = np.load(os.path.join(WORK, "clusters.npz"), allow_pickle=True)
    out_g, out_l, out_k = [], [], []
    for a in args:
        kind, labels = a.split("=", 1)
        labels = labels.replace(" ", "")
        g, members = d[f"{kind}_glyphs"], d[f"{kind}_members"]
        assert len(labels) == len(members), f"{kind}: {len(labels)} labels for {len(members)} clusters"
        for lab, mem in zip(labels, members):
            if lab == "x":
                continue
            pick = mem[np.unique(np.linspace(0, len(mem) - 1, min(len(mem), 12)).astype(int))]
            for i in pick:
                out_g.append(g[i]); out_l.append(lab); out_k.append(kind)
    np.savez_compressed(so.TEMPLATES, glyphs=np.array(out_g, np.float32), labels=np.array(out_l), kinds=np.array(out_k))
    for k in ("c", "s"):
        print(k, sorted(set(l for l, kk in zip(out_l, out_k) if kk == k)), sum(kk == k for kk in out_k), "templates")


def run():
    r = so.ScoreboardReader()
    out = []
    for fn in crop_files():
        n = int(os.path.basename(fn)[2:7])
        res = r.read(as_frame(cv2.imread(fn)))
        out.append({"t": (n - 1) * 2, "file": os.path.basename(fn), **res})
    with open("output_videos/ocr_readings.json", "w") as f:
        json.dump(out, f, indent=1)
    print(f"{len(out)} readings, visible {sum(o['visible'] for o in out)}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "harvest"
    if cmd == "harvest":
        harvest()
    elif cmd == "run":
        run()
    else:
        build(sys.argv[2:])
