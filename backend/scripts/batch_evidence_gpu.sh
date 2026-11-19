#!/usr/bin/env bash
# Plan temporal-gathering-peach, GPU batch of 19 Nov 2026 (run under one machine-wide GPU lock):
#   python scripts/gpu_lock.py run --owner "evidence-c: GPU batch" -- bash scripts/batch_evidence_gpu.sh > data/probe/batch4.log 2>&1
# 1. photo-v4's gate: 151 claims about 8 openly licensed photos, with photo-v3's caption check on the same texts
# 2. Ollama baseline at 127.0.0.1 (no IPv6 wait), every text layer on the GPU
# 3. LFM3 1.7B for the text calls (images stay on qwen3.5:4b), same URL
# 4. llama-server run directly (CUDA backend loaded), without and with n-gram drafting
set -u
PY="${PY:-/c/Users/asus/Desktop/repos/projects(freelance type)/sumaiya_proj/backend/.venv/Scripts/python.exe}"
cd "$(dirname "$0")/.." || exit 9
export OLLAMA_URL=http://127.0.0.1:11434
echo "== photo claims v4+v3 $(date +%T)"; "$PY" -m app.eval.photo_claims --model qwen3-vl:4b-instruct --v3
echo "== ollama q35 L34 $(date +%T)"; NUM_GPU_TEXT=34 "$PY" -m app.eval --set short --tag F_q35_L34_127
echo "== ollama lfm3 text $(date +%T)"; "$PY" -m app.eval --set short --text-model lfm3:1.7b-q4_K_M --tag E_lfm3_text_127
echo "== llamacpp nospec $(date +%T)"; LLAMACPP_SPEC=none "$PY" scripts/eval_llamacpp.py --set short --tag D_llamacpp_nospec
echo "== llamacpp spec $(date +%T)"; "$PY" scripts/eval_llamacpp.py --set short --tag D_llamacpp_spec
echo "== done $(date +%T)"
