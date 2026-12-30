#!/usr/bin/env bash
# Örnek rapordaki iki temsili videoyu ve kapaklarını `site/kanit` içine yeniden üretir.
# Model çalıştırmaz. Sahne: site/kanit-sahne.html. Google Chrome ve ffmpeg gerekir.
# Chrome başka yerdeyse: CHROME=/yol/chrome scripts/example_videos.sh
set -euo pipefail
cd "$(dirname "$0")/.."
chrome=${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}
target=site/kanit
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$target"

shoot() { # çıktı, harf sayısı, dosya
  # Pencere yüksek açılır, çünkü Chrome kendi çubuğunun payını düşer. Fazlası aşağıda kesilir.
  "$chrome" --headless --disable-gpu --hide-scrollbars --no-first-run --user-data-dir="$work/chrome-$1" \
    --force-device-scale-factor=2 --window-size=540,600 --screenshot="$3" \
    "file://$PWD/site/kanit-sahne.html#$1,$2" >/dev/null 2>&1
}

make() { # çıktı
  local output=$1 count seconds frames="$work/$1.txt"
  for count in 0 1 2 3 4 5 6; do
    shoot "$output" "$count" "$work/$output-$count.png"
    case $count in 0) seconds=1.2 ;; 6) seconds=4 ;; *) seconds=0.28 ;; esac
    printf "file '%s'\nduration %s\n" "$work/$output-$count.png" "$seconds" >>"$frames"
  done
  ffmpeg -nostdin -y -loglevel error -f concat -safe 0 -i "$frames" -t 6.6 \
    -vf "crop=1080:720:0:0,fps=25,tpad=stop_mode=clone:stop_duration=4,format=yuv420p" \
    -c:v libx264 -preset veryslow -tune animation -crf 20 \
    -map_metadata -1 -fflags +bitexact -flags:v +bitexact -movflags +faststart "$target/$output-cikti.mp4"
  ffmpeg -nostdin -y -loglevel error -i "$work/$output-6.png" -frames:v 1 -update 1 \
    -vf "crop=1080:720:0:0,split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse=dither=none" \
    -map_metadata -1 -fflags +bitexact "$target/$output-cikti.png"
}

make 1 & first=$!
make 2 & second=$!
wait "$first"
wait "$second"
ls -l "$target"
