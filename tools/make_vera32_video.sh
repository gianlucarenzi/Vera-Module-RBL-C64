#!/bin/bash
# The frames of tools/vera32_video.py (f0001.png ...) as the presentation video
# of the VERA32 in the bottom case, with a caption for every step:
#   OUT.mp4   H.264, full size
#   OUT.gif   720 px wide, 12 frames/s
#   OUT.png   the last frame (the closed computer), as a poster
#
# Usage: tools/make_vera32_video.sh FRAMES_DIR OUT c64|xe
# Environment: FPS (24), VIDEO_SECONDS (35, as the frames were made),
#              CAPTIONS (1; 0: none), FONT (DejaVu Sans Bold)
set -e -o pipefail
FRAMES=${1:?usage: $0 FRAMES_DIR OUT c64|xe}
OUT=${2:?usage: $0 FRAMES_DIR OUT c64|xe}
MACHINE=${3:?usage: $0 FRAMES_DIR OUT c64|xe}
FPS=${FPS:-24}
VIDEO_SECONDS=${VIDEO_SECONDS:-35}
CAPTIONS=${CAPTIONS:-1}
FONT=${FONT:-/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf}
HERE=$(cd "$(dirname "$0")" && pwd)
N=$(ls "${FRAMES}"/f*.png | wc -l)
[ "${N}" -gt 0 ] || { echo "no frames in ${FRAMES}"; exit 1; }
mkdir -p "$(dirname "${OUT}")"
TMP=$(mktemp -d)
trap 'rm -rf "${TMP}"' EXIT

# a caption: white on a dark band, low in the frame, while its step is on
VF="null"
if [ "${CAPTIONS}" != "0" ]; then
	[ -f "${FONT}" ] || { echo "font ${FONT} missing (apt install fonts-dejavu-core)"; exit 1; }
	i=0
	while IFS=$'\t' read -r text a b; do
		i=$((i + 1))
		printf '%s' "${text}" > "${TMP}/c${i}.txt"
		VF="${VF},drawtext=fontfile=${FONT}:textfile=${TMP}/c${i}.txt:fontcolor=white:fontsize=h/24:box=1:boxcolor=black@0.55:boxborderw=h/80:x=(w-text_w)/2:y=h-h/8:enable='between(t,${a},${b})'"
	done < <(python3 "${HERE}/vera32_timeline.py" captions "${VIDEO_SECONDS}" "${MACHINE}")
fi
echo "${N} frames at ${FPS} fps"

ffmpeg -v error -y -framerate "${FPS}" -i "${FRAMES}/f%04d.png" -vf "${VF},format=yuv420p" \
	-c:v libx264 -preset slow -crf 18 -movflags +faststart "${OUT}.mp4"
ffmpeg -v error -y -framerate "${FPS}" -i "${FRAMES}/f%04d.png" \
	-vf "${VF},fps=12,scale=720:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=160[p];[b][p]paletteuse=dither=bayer:bayer_scale=3" \
	-loop 0 "${OUT}.gif"
cp "$(ls "${FRAMES}"/f*.png | tail -1)" "${OUT}.png"
echo "done: ${OUT}.{mp4,gif,png}"
