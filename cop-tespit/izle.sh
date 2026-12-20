#!/usr/bin/env bash
# Egitimi canli izler; yalnizca okur, egitimi etkilemez. Cikis: Ctrl+C
D=${1:-$(cd "$(dirname "$0")" && pwd)/kayit/egitim}; L=$D/egitim.log
trap 'echo; echo "Izleme kapandi, egitim surer."; exit 0' INT
while true; do
  clear; echo "COP TESPITI EGITIMI   $(date +%T)   (Ctrl+C yalnizca izlemeyi kapatir)"; echo
  if [ ! -s "$L" ]; then echo "Egitim henuz baslamadi, bekleniyor..."; sleep 3; continue; fi
  echo "ILERLEME"; grep 'Epoch(train)' "$L" | tail -6 | sed -E 's/.*(Epoch\(train\))/\1/; s/  +/  /g' | cut -c1-190
  echo; echo "DOGRULAMA (mAP@0.5, yuksek olan iyi)"; grep -oE 'Epoch\(val\) *\[[0-9]+\].*bbox_mAP_50: [0-9.-]+' "$L" | sed -E 's/Epoch\(val\) *\[([0-9]+)\].*bbox_mAP_50: ([0-9.-]+)/  epoch \1: \2/' | tail -8
  echo; echo "GPU"; tail -1 "$D/gpu.csv" 2>/dev/null | awk -F, '{print "  "$2" C   "$3" MB   kullanim %"$4"   (83 C olunca duraklar)"}'
  grep -E 'duraklatildi|devam:|guvenlik' "$L" | tail -2 | cut -c1-160
  grep -q 'EGITIM BITTI' "$L" && { echo; echo "EGITIM BITTI"; exit 0; }
  grep -qE '^[A-Za-z]*Error' "$L" && { echo; echo "HATA:"; grep -E '^[A-Za-z]*Error' "$L" | tail -2; }
  sleep 3
done
