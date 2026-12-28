#!/usr/bin/env python3
"""Edit a real on-camera clip into an HFLIC Reel (1080x1920). Original speaker video and audio only: no AI voice, no avatars.

  python3 tools/clip.py transcribe SOURCE.mp4 OUT.json [--start S --end E]   word-timed transcript (source seconds)
  python3 tools/clip.py render SPEC.json OUT_DIR [--stills]                  reel.mp4 + cover.jpg (or a stills sheet only)

Run tools/setup.sh, then tools/setup_clip.sh, once first.

SPEC.json:
{
  "source": {"file": "/path/source.mp4", "page_url": "https://...", "event": "Senate Banking Committee hearing",
             "date": "2026-12-03", "license": "us-gov|cc-by|cc-by-sa|cc0|public-domain|permission",
             "license_evidence": "what the source page says", "credit": "U.S. Senate Banking Committee",
             "permission_id": "only for license=permission: an id in playbook/clip-permissions.json"},
  "speaker": {"name": "...", "role": "..."},
  "hook": "headline shown for the whole clip", "highlight": "part of the hook in the brand gradient",
  "segments": [[start, end], ...],          source seconds, kept in order. Tighten pauses; never change the meaning.
  "crops": [null, 0.4],                     optional, one per segment: 0 to 1 horizontal center instead of face tracking
  "fixes": {"in video": "Nvidia"},          optional transcript spelling corrections
  "context": [{"at": 4.0, "for": 5.0, "text": "one sourced fact"}],   output seconds, shown under the video
  "takeaway": "end card line", "follow": "Follow @hflic.hebron for real money and tech clips.",
  "sources": [{"title": "", "publisher": "", "url": "", "date": ""}]
}
"""
import argparse, html, json, os, re, subprocess, sys
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.environ.get("HFLIC_FONTS", os.path.join(HERE, "node_modules", "@fontsource"))
MODELS = os.environ.get("HFLIC_MODELS", os.path.join(HERE, "models"))
ASR = os.path.join(MODELS, "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8")
W, H, FPS = 1080, 1920, 30
VY, VS = 430, 1080                      # the video is a 1080x1080 square starting at y=430
END = 2.4                               # silent end card, seconds
LABEL = {"us-gov": "U.S. government video", "cc-by": "CC BY, edited", "cc-by-sa": "CC BY-SA, edited", "cc0": "CC0", "public-domain": "public domain",
         "permission": "used with permission"}
OPEN = {"us-gov", "cc-by", "cc-by-sa", "cc0", "public-domain"}
PLATFORMS = ("youtube.com", "youtu.be", "tiktok.com", "instagram.com", "x.com", "twitter.com", "spotify.com",
             "podcasts.apple.com", "facebook.com")


def run(*cmd):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if p.returncode:
        sys.exit("FAILED: " + " ".join(map(str, cmd))[:400] + "\n" + p.stderr[-2500:])
    return p.stdout


def probe(f):
    j = json.loads(run("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", f))
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    if not any(s["codec_type"] == "audio" for s in j["streams"]):
        sys.exit("The source has no audio track.")
    return int(v["width"]), int(v["height"]), float(j["format"]["duration"])


def check_rights(spec):
    s = spec["source"]
    for k in ("page_url", "license", "license_evidence", "credit", "date", "event"):
        if not s.get(k):
            sys.exit(f"RIGHTS: source.{k} is missing. No clip is made without it.")
    lic, host = s["license"], (urlparse(s["page_url"]).hostname or "").lower()
    if lic == "permission":
        rows = json.load(open(os.path.join(HERE, "..", "playbook", "clip-permissions.json")))["permissions"]
        if not any(r["id"] == s.get("permission_id") and r.get("granted") is True for r in rows):
            sys.exit("RIGHTS: no granted entry with this permission_id in playbook/clip-permissions.json.")
    elif lic not in OPEN:
        sys.exit(f"RIGHTS: license {lic!r} doesn't allow reuse.")
    elif any(host == p or host.endswith("." + p) for p in PLATFORMS):
        sys.exit("RIGHTS: platform uploads need a granted permission entry.")
    elif lic == "us-gov" and not host.endswith((".gov", ".mil")):
        sys.exit("RIGHTS: us-gov footage must come from a .gov or .mil page.")


def transcribe(src, start=0.0, end=None):
    import numpy as np, sherpa_onnx
    if end is None:
        end = probe(src)[2]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-i", src, "-t", str(end - start), "-vn", "-ac", "1",
                          "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, dtype=np.float32)
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=f"{ASR}/encoder.int8.onnx", decoder=f"{ASR}/decoder.int8.onnx", joiner=f"{ASR}/joiner.int8.onnx",
        tokens=f"{ASR}/tokens.txt", num_threads=2, model_type="nemo_transducer")
    words, pos, step = [], 0, 24 * 16000
    while pos < len(a):
        stop = min(len(a), pos + step)
        if stop < len(a):               # cut at the quietest point of the last 4 seconds
            tail = a[stop - 64000:stop]
            e = np.convolve(tail ** 2, np.ones(3200), "valid")
            stop = stop - 64000 + int(np.argmin(e)) + 1600
        st = rec.create_stream()
        st.accept_waveform(16000, a[pos:stop])
        rec.decode_stream(st)
        t0 = start + pos / 16000
        for tok, ts in zip(st.result.tokens, st.result.timestamps):
            if tok.startswith((" ", "\u2581")) or not words:
                words.append({"w": tok.strip(" \u2581"), "t0": round(t0 + ts, 3)})
            else:
                words[-1]["w"] += tok
            words[-1]["t1"] = round(t0 + ts + 0.12, 3)
        pos = stop
    words = [w for w in words if w["w"]]
    for x, y in zip(words, words[1:]):
        x["t1"] = round(max(x["t1"], min(y["t0"], x["t1"] + 0.35)), 3)
    return words


def shots(src, a, b, crop):
    """Split a segment at camera cuts and pick one steady crop center per shot, from the largest face."""
    import cv2
    det = cv2.FaceDetectorYN.create(os.path.join(MODELS, "face_detection_yunet_2023mar.onnx"), "", (320, 180), 0.6)
    cap, out, prev, cur = cv2.VideoCapture(src), [], None, None
    t = a
    while t < b:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, f = cap.read()
        if not ok:
            break
        h, w = f.shape[:2]
        s = cv2.resize(f, (640, round(640 * h / w)))
        hist = cv2.calcHist([s], [0, 1, 2], None, [8, 8, 8], [0, 256] * 3)
        cv2.normalize(hist, hist)
        if prev is None or cv2.compareHist(prev, hist, cv2.HISTCMP_CORREL) < 0.6:
            cur = {"t": t, "xs": [], "seen": 0, "n": 0}
            out.append(cur)
        prev = hist
        det.setInputSize((s.shape[1], s.shape[0]))
        faces = det.detect(s)[1]
        cur["n"] += 1
        if faces is not None:
            big = max(faces, key=lambda r: r[2] * r[3])
            cur["xs"].append(float((big[0] + big[2] / 2) / 640))
            cur["seen"] += 1
        t += 0.25
    res = []
    for i, c in enumerate(out):
        e = out[i + 1]["t"] if i + 1 < len(out) else b
        x = crop if crop is not None else (sorted(c["xs"])[len(c["xs"]) // 2] if c["xs"] else 0.5)
        res.append((c["t"], e, x, c["seen"] / max(1, c["n"])))
    return res


CSS = """*{box-sizing:border-box;margin:0;padding:0}body{width:1080px;height:1920px;font-family:Inter;color:#F4F6F9;position:relative;overflow:hidden}
.bg{position:absolute;inset:0;background:radial-gradient(900px 700px at 15% 0,#101B30,#07090F 70%)}.grad{background:linear-gradient(90deg,#74AA80,#558CA7);-webkit-background-clip:text;color:transparent}
.top{position:absolute;top:118px;left:60px;right:60px;display:flex;justify-content:space-between;font-size:27px;font-weight:600;color:#8FA3B8}.top b{color:#74AA80}
h1{position:absolute;left:60px;right:60px;top:170px;height:240px;display:flex;align-items:center;font:400 76px/1.06 'DM Serif Display'}
.name{position:absolute;left:40px;top:466px;background:#07090Fdd;border-left:8px solid #74AA80;padding:14px 24px;font-size:36px;font-weight:700}.name span{display:block;font-size:26px;font-weight:500;color:#B9C6D4;margin-top:2px}
.ctx{position:absolute;left:60px;right:60px;top:1524px;font-size:35px;line-height:1.28;font-weight:600;color:#DCE5EE;border-left:6px solid #558CA7;padding-left:22px}
.card{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:center;padding:0 80px}.card h2{font:400 92px/1.08 'DM Serif Display'}.card p{margin-top:44px;font-size:42px;line-height:1.35;font-weight:600;color:#B9C6D4}.card small{margin-top:70px;font-size:28px;line-height:1.4;color:#8FA3B8}"""


def overlays(spec, out):
    from playwright.sync_api import sync_playwright
    s, sp, e = spec["source"], spec["speaker"], html.escape
    faces = "".join(f"@font-face{{font-family:'{n}';font-weight:{w};src:url('file://{FONTS}/{p}/files/{p}-latin-{w}-normal.woff2')}}"
                    for n, p, ws in (("Inter", "inter", (500, 600, 700)), ("DM Serif Display", "dm-serif-display", (400,))) for w in ws)
    hook, hl = e(spec["hook"]), e(spec.get("highlight", ""))
    if hl:
        hook = hook.replace(hl, f"<span class=grad>{hl}</span>", 1)
    d = s["date"].split("-")
    mon = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    date = f"{mon[int(d[1]) - 1]} {int(d[2])}, {d[0]}"
    pages = {
        "back": f"<div class=bg></div><div class=top><b>@hflic.hebron</b><span>{e(date)}</span></div><h1 id=h><div>{hook}</div></h1>",
        "name": f"<div class=name>{e(sp['name'])}<span>{e(sp['role'])}</span></div>",
        "end": f"<div class=bg></div><div class=card><h2>{e(spec['takeaway'])}</h2><p>{e(spec.get('follow') or 'Follow @hflic.hebron for real money and tech clips.')}</p>"
               f"<small>Clip: {e(s['event'])}, {e(date)}. Credit: {e(s['credit'])} ({LABEL[s['license']]}).<br>Education only, not financial advice.</small></div>"}
    for i, c in enumerate(spec.get("context", [])):
        pages[f"ctx{i}"] = f"<div class=ctx id=c>{e(c['text'])}</div>"
    with sync_playwright() as p:
        for exe in (None, "/usr/bin/google-chrome", "/usr/bin/chromium"):
            try:
                b = p.chromium.launch(executable_path=exe, args=["--no-sandbox"]) if exe else p.chromium.launch(args=["--no-sandbox"])
                break
            except Exception as err:
                last = err
        else:
            raise last
        pg = b.new_page(viewport={"width": W, "height": H})
        for k, body in pages.items():
            f = os.path.join(out, f"_{k}.html")
            open(f, "w").write(f"<meta charset=utf-8><style>{faces}{CSS}</style><body>{body}")
            pg.goto("file://" + os.path.abspath(f))
            pg.evaluate("document.fonts.ready")
            if k == "back":
                pg.evaluate("()=>{const h=document.getElementById('h'),d=h.firstChild;let s=76;while(d.scrollHeight>236&&s>44){s-=2;h.style.fontSize=s+'px'}}")
                if pg.evaluate("document.getElementById('h').firstChild.scrollHeight") > 240:
                    sys.exit("The hook is too long for the header. Shorten it.")
            if k.startswith("ctx") and pg.evaluate("document.getElementById('c').scrollHeight") > 96:
                sys.exit(f"Context line is too long (2 lines max): {k}")
            pg.screenshot(path=os.path.join(out, f"_{k}.png"), omit_background=True)
        b.close()


def captions(words, path):
    def ts(t):
        t = max(0, t)
        return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"
    groups, g = [], []
    for w in words:
        if g and (len(g) >= 5 or sum(len(x["w"]) + 1 for x in g) + len(w["w"]) > 21 or w["t0"] - g[-1]["t1"] > 0.6 or re.search(r"[.?!]$", g[-1]["w"])):
            groups.append(g)
            g = []
        g.append(w)
    if g:
        groups.append(g)
    L = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "", "[V4+ Styles]",
         "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
         "Style: C,Inter,78,&H00FFFFFF,&H00FFFFFF,&H000F0907,&H80000000,-1,0,0,0,100,100,0,0,1,6,2,2,60,60,450,1", "",
         "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for gi, g in enumerate(groups):
        nxt = groups[gi + 1][0]["t0"] if gi + 1 < len(groups) else g[-1]["t1"] + 0.4
        for i, w in enumerate(g):
            a, b = w["t0"], g[i + 1]["t0"] if i + 1 < len(g) else min(nxt, g[-1]["t1"] + 0.5)
            txt = " ".join((r"{\c&H8FD39A&}" + x["w"] + r"{\c&HFFFFFF&}") if j == i else x["w"] for j, x in enumerate(g))
            L.append(f"Dialogue: 0,{ts(a)},{ts(b)},C,,0,0,0,,{txt}")
    open(path, "w").write("\n".join(L) + "\n")


def render(spec, out, stills):
    check_rights(spec)
    os.makedirs(out, exist_ok=True)
    src = spec["source"]["file"]
    sw, sh, sd = probe(src)
    segs = spec["segments"]
    total = sum(b - a for a, b in segs)
    if any(b <= a or b > sd + 0.05 for a, b in segs):
        sys.exit("A segment is outside the source.")
    if not 12 <= total <= 75:
        sys.exit(f"The clip is {total:.1f}s. Keep it between 12 and 75.")
    side = min(sw, sh)
    words, xs, t = [], [], 0.0
    crops = spec.get("crops") or [None] * len(segs)
    for (a, b), c in zip(segs, crops):
        for w in transcribe(src, a, b):
            words.append({"w": w["w"], "t0": w["t0"] - a + t, "t1": min(w["t1"], b) - a + t})
        for s0, s1, x, seen in shots(src, a, b, c):
            px = int(min(max(x * sw - side / 2, 0), sw - side))
            xs.append((t + s1 - a, px))
            print(f"  shot {t + s0 - a:6.2f}-{t + s1 - a:6.2f}s  crop x={px}  face on screen {seen:.0%}" + ("   LOOK AT THIS SHOT" if seen < 0.6 else ""))
        t += b - a
    for k, v in (spec.get("fixes") or {}).items():      # single- or multi-word corrections, keeping the timing
        ks = k.split()
        for i in range(len(words) - len(ks) + 1):
            if [re.sub(r"[^\w$%'-]", "", w["w"]).lower() for w in words[i:i + len(ks)]] == [x.lower() for x in ks]:
                tail = re.search(r"[.,?!;:]*$", words[i + len(ks) - 1]["w"]).group()
                words[i].update(w=v + tail, t1=words[i + len(ks) - 1]["t1"])
                for w in words[i + 1:i + len(ks)]:
                    w["w"] = ""
    words = [w for w in words if w["w"]]
    print("TRANSCRIPT:", " ".join(w["w"] for w in words))
    overlays(spec, out)
    captions(words, os.path.join(out, "_c.ass"))
    expr = str(xs[-1][1])
    for end, px in reversed(xs[:-1]):
        expr = f"if(lt(t\\,{end:.3f})\\,{px}\\,{expr})"
    n = len(segs)
    inp = []
    for a, b in segs:
        inp += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src]
    imgs = ["back", "name"] + [f"ctx{i}" for i in range(len(spec.get("context", [])))]
    for k in imgs:
        inp += ["-loop", "1", "-framerate", FPS, "-t", f"{total:.3f}", "-i", os.path.join(out, f"_{k}.png")]
    f = "".join(f"[{i}:v:0]fps={FPS},setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{i}];[{i}:a:0]aresample=48000,afade=t=in:d=0.02,afade=t=out:st={b - a - 0.03:.3f}:d=0.03,asetpts=PTS-STARTPTS[a{i}];"
                for i, (a, b) in enumerate(segs))
    f += "".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac];"
    f += f"[vc]crop={side}:{side}:x='{expr}':y=0,scale={VS}:{VS}:flags=lanczos[sq];[{n}:v][sq]overlay=0:{VY}:shortest=1[b0];"
    f += f"[b0][{n + 1}:v]overlay=0:0:enable='lt(t,6)'[b1];"
    k = 1
    for i, c in enumerate(spec.get("context", [])):
        f += f"[b{k}][{n + 2 + i}:v]overlay=0:0:enable='between(t,{c['at']},{c['at'] + c['for']})'[b{k + 1}];"
        k += 1
    f += f"[b{k}]ass={os.path.join(out, '_c.ass')}:fontsdir={os.path.join(MODELS, 'fonts')},format=yuv420p[v];[ac]loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000[a]"
    main = os.path.join(out, "_main.mp4")
    enc = ["-c:v", "libx264", "-preset", "veryfast" if stills else "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", FPS, "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]
    run("ffmpeg", "-y", "-v", "error", *inp, "-filter_complex", f, "-map", "[v]", "-map", "[a]", *enc, "-t", f"{total:.3f}", main)
    if stills:
        pics = []
        for i in range(8):
            p = os.path.join(out, f"_s{i}.jpg")
            run("ffmpeg", "-y", "-v", "error", "-ss", f"{total * (i + 0.4) / 8:.2f}", "-i", main, "-frames:v", "1", "-vf", "scale=360:-1", p)
            pics.append(p)
        import cv2
        import numpy as np
        im = [cv2.resize(cv2.imread(p), (360, 640)) for p in pics + [os.path.join(out, "_end.png")]] + [np.zeros((640, 360, 3), np.uint8)]
        cv2.imwrite(os.path.join(out, "stills-sheet.jpg"), np.vstack([np.hstack(im[:5]), np.hstack(im[5:])]))
        print("Look at", os.path.join(out, "stills-sheet.jpg"))
        return
    end = os.path.join(out, "_end.mp4")
    run("ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", FPS, "-t", END, "-i", os.path.join(out, "_end.png"), "-f", "lavfi", "-t", END,
        "-i", "anullsrc=r=48000:cl=stereo", *enc, "-shortest", end)
    reel = os.path.join(out, "reel.mp4")
    run("ffmpeg", "-y", "-v", "error", "-i", main, "-i", end, "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]",
        "-map", "[v]", "-map", "[a]", *enc, "-movflags", "+faststart", reel)
    run("ffmpeg", "-y", "-v", "error", "-ss", f"{min(2.0, total / 3):.2f}", "-i", main, "-frames:v", "1", "-q:v", "3", os.path.join(out, "cover.jpg"))
    json.dump({"transcript": " ".join(w["w"] for w in words), "seconds": round(total + END, 2)}, open(os.path.join(out, "transcript.json"), "w"), indent=1)
    print("Wrote", reel, probe(reel))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("transcribe"); p.add_argument("src"); p.add_argument("out"); p.add_argument("--start", type=float, default=0); p.add_argument("--end", type=float)
    p = sub.add_parser("render"); p.add_argument("spec"); p.add_argument("out"); p.add_argument("--stills", action="store_true")
    a = ap.parse_args()
    if a.cmd == "transcribe":
        w = transcribe(a.src, a.start, a.end)
        json.dump(w, open(a.out, "w"))
        line, t0 = [], None
        for x in w:
            t0 = x["t0"] if t0 is None else t0
            line.append(x["w"])
            if re.search(r"[.?!]$", x["w"]) or len(line) > 24:
                print(f"{t0:9.2f}  {' '.join(line)}")
                line, t0 = [], None
        if line:
            print(f"{t0:9.2f}  {' '.join(line)}")
    else:
        render(json.load(open(a.spec)), a.out, a.stills)
