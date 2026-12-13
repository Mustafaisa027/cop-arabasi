#!/bin/bash
# sudo ./ai.sh [ai_yuz.py options]   stop with TERM or q, never kill -9
source /opt/t3-edgeai-env >/dev/null
export DISPLAY=${DISPLAY:-:0} XAUTHORITY=${XAUTHORITY:-/home/gemstone/.Xauthority}
exec python3 /home/gemstone/robot-kol/ai_yuz.py "$@"
