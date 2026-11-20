#!/usr/bin/env bash
# Plan temporal-gathering-peach, steps 1b, 1c and 2, as run on 20 Nov 2026 on main's code (HANDOFF entry 28). Synthetic
# files only. First `python -m seed.generate_docs` and `python -m seed.generate_docs --set tables`, then, under one
# machine-wide GPU lock:
#   python scripts/gpu_lock.py run --owner "<who>: decision runs" -- bash scripts/batch_decide_gpu.sh > data/probe/decide.log 2>&1
# The 12-document and tables sets for six settings (today's runs first and last, so drift from heat shows), then the
# photo evals for LFM3-VL-2B against qwen3-vl. The pull downloads about 1.5 GB; entry 28 removed it again (`ollama rm`).
# The long set: scripts/batch_decide_long_gpu.sh.
set -u
PY="${PY:-/c/Users/asus/Desktop/repos/projects(freelance type)/sumaiya_proj/backend/.venv/Scripts/python.exe}"
cd "$(dirname "$0")/.." || exit 9
export OLLAMA_URL=http://127.0.0.1:11434
VL=qwen3-vl:4b-instruct
LFM=lfm3-vl:2b-q4_K_M
gpu() { nvidia-smi --query-gpu=temperature.gpu,clocks.sm,power.draw,memory.used --format=csv,noheader; }
st() { echo "== $1 $(date +%T) gpu $(gpu)"; }

st "pull $LFM"; ollama pull "$LFM" 2>&1 | tail -1

for SET in short tables; do
  st "$SET ollama q35 L32 (today)"; "$PY" -m app.eval --set $SET --tag I_${SET}_q35_L32
  st "$SET ollama q35 L34"; NUM_GPU_TEXT=34 "$PY" -m app.eval --set $SET --tag I_${SET}_q35_L34
  st "$SET llamacpp nospec"; LLAMACPP_SPEC=none "$PY" scripts/eval_llamacpp.py --set $SET --tag I_${SET}_llamacpp_nospec
  st "$SET llamacpp spec"; "$PY" scripts/eval_llamacpp.py --set $SET --tag I_${SET}_llamacpp_spec
  st "$SET ollama q35 L34 + vl images"; NUM_GPU_TEXT=34 "$PY" -m app.eval --set $SET --vision-model $VL --tag I_${SET}_q35_L34_vl
  st "$SET ollama vl only"; "$PY" -m app.eval --set $SET --model $VL --tag I_${SET}_vl_only
done
st "short ollama q35 L32 again"; "$PY" -m app.eval --set short --tag I_short_q35_L32_again

st "calibrate boxes"; "$PY" -m app.vision.calibrate --models "$VL,$LFM"
st "photo claims v4+v3 $LFM"; "$PY" -m app.eval.photo_claims --model "$LFM" --v3
st "photos $LFM"; "$PY" -m app.eval.photos --model "$LFM"
st "photos $VL"; "$PY" -m app.eval.photos --model "$VL"
st "figures $LFM"; "$PY" -m app.eval.figures --model "$LFM"
st "figures $VL"; "$PY" -m app.eval.figures --model "$VL"
st done
