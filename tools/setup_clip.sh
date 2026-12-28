#!/usr/bin/env bash
# One-time setup for tools/clip.py (real-speaker clips). Run tools/setup.sh first.
set -euo pipefail
cd "$(dirname "$0")"
python3 -c "import cv2, sherpa_onnx, yt_dlp, fontTools, brotli" 2>/dev/null || pip install -q --break-system-packages opencv-python-headless sherpa-onnx yt-dlp fonttools brotli
mkdir -p models/fonts
[ -s models/face_detection_yunet_2023mar.onnx ] || curl -fsSL -o models/face_detection_yunet_2023mar.onnx https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx
A=sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8
[ -s "models/$A/encoder.int8.onnx" ] || { curl -fsSL -o /tmp/$A.tar.bz2 https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$A.tar.bz2; tar xjf /tmp/$A.tar.bz2 -C models; rm -f /tmp/$A.tar.bz2; }
python3 - <<'PY'
from fontTools.ttLib import TTFont
f = TTFont("node_modules/@fontsource/inter/files/inter-latin-800-normal.woff2"); f.flavor = None
for r in f["name"].names:
    if r.nameID in (1, 16): r.string = "Inter"
    if r.nameID in (2, 17): r.string = "Bold"
f["OS/2"].usWeightClass = 700
f.save("models/fonts/Inter-Bold.ttf")
PY
echo "Clip setup done."
