#!/usr/bin/env bash
# Plan temporal-gathering-peach, 21 Nov 2026, main's code (HANDOFF entry 28): the long set end to end (the plan's gate:
# 27/27 parts, fields >= 0.9795) for today's setting and the two settings closest to adoption on the 12-document and
# tables sets (scripts/batch_decide_gpu.sh). Synthetic files only; under one machine-wide GPU lock:
#   python scripts/gpu_lock.py run --owner "<who>: long-set check" -- bash scripts/batch_decide_long_gpu.sh > data/probe/decide_long.log 2>&1
set -u
PY="${PY:-/c/Users/asus/Desktop/repos/projects(freelance type)/sumaiya_proj/backend/.venv/Scripts/python.exe}"
cd "$(dirname "$0")/.." || exit 9
export OLLAMA_URL=http://127.0.0.1:11434
gpu() { nvidia-smi --query-gpu=temperature.gpu,clocks.sm,power.draw,memory.used --format=csv,noheader; }
st() { echo "== $1 $(date +%T) gpu $(gpu)"; }
st "long e2e ollama q35 L32 (today)"; "$PY" -m app.eval --set long --e2e --tag I_long_q35_L32
# set the way :8000 would be configured (on 21 Nov the long set also learned --model: app.eval.__main__.models_of)
st "long e2e ollama vl only"; MODEL_TEXT=qwen3-vl:4b-instruct MODEL_VISION=qwen3-vl:4b-instruct "$PY" -m app.eval --set long --e2e --tag I_long_vl_only
st "long e2e llamacpp spec"; "$PY" scripts/eval_llamacpp.py --set long --e2e --tag I_long_llamacpp_spec
st done
