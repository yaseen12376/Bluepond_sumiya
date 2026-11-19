"""Runner memory probe (19 Nov 2026, plan step 1a): does Ollama's model runner keep growing in RAM over a run?

    .venv/Scripts/python scripts/runner_probe.py [--calls 40] [--model qwen3.5:4b] [--label before]
                                                 [--shared-every 5] [--predict 320] [--keep]

On 14 Nov the runner of qwen3.5:4b held 13.8 GB of the laptop's 15.7 GB after about 30 extraction calls. llama-server
keeps a host-RAM prompt cache of up to 8 GB by default (`--cache-ram`), and Ollama sets no limit of its own. This sends
N calls the size of one extraction text group (vision/route.py: about 9,000 characters, ~3k prompt tokens). Each call
has different made-up estimate lines, so no claim document is read. The calls go through the app's own provider, so
num_ctx, GPU layers and the JSON schema match the job lane. After each call it records:
- the runner's private bytes and working set (llama-server.exe, or an `ollama.exe runner`);
- free RAM and page-file use;
- GPU memory in use (nvidia-smi), and every --shared-every calls the runner's shared GPU memory (spill check);
- the call's prompt and output speed and wall time.
The model is unloaded first, so every run starts with an empty cache, and again at the end unless --keep.
Holds the machine-wide GPU lock for the whole run. Writes data/probe/runner_<label>_<time>.jsonl, prints a table and
the last prompt-cache line of Ollama's server log (prompts kept, size and limit).
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

import psutil

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

from app import gpu_lock  # noqa: E402
from app.config import settings  # noqa: E402
from app.vision.providers.ollama import provider  # noqa: E402

MB = 2**20
ROOMS = ["Kitchen", "Living Room", "Hallway", "Bedroom 1", "Bedroom 2", "Bathroom", "Laundry", "Garage", "Dining Room",
         "Basement"]
ITEMS = [("Remove drywall - 1/2 in", "SF"), ("Drywall - hung, taped, floated, ready for paint", "SF"),
         ("Seal/prime then paint the walls (2 coats)", "SF"), ("Baseboard - 3 1/4 in", "LF"),
         ("Tear out wet insulation", "SF"), ("Carpet pad", "SF"), ("Carpet - 30 oz", "SY"), ("Vinyl plank flooring", "SF"),
         ("Air mover (per 24 hour period)", "EA"), ("Dehumidifier - large (per 24 hour period)", "EA"),
         ("Apply anti-microbial agent", "SF"), ("Contents manipulation", "HR"), ("Cabinetry - lower (base) units", "LF"),
         ("Countertop - laminate", "SF"), ("Door casing - detach & reset", "EA"), ("Clean floor - heavy", "SF"),
         ("Mask and prep for paint", "LF"), ("Moisture readings and mapping", "HR")]
SYSTEM = ("You extract fields and table rows from an insurance repair estimate. Answer JSON only, with values copied "
          "exactly as printed. Leave a value empty when it is not printed.")
ROW = {"type": "object", "properties": {k: {"type": "string"} for k in ("description", "quantity", "unit", "unit_price",
                                                                         "total")},
       "required": ["description", "quantity", "unit", "unit_price", "total"]}
SCHEMA = {"type": "object", "properties": {"estimate_id": {"type": "string"}, "estimate_date": {"type": "string"},
                                           "rcv": {"type": "string"},
                                           "rows": {"type": "array", "maxItems": 8, "items": ROW}},
          "required": ["estimate_id", "estimate_date", "rcv", "rows"]}
CACHE_STATE = re.compile(r"cache state: (\d+) prompts, ([\d.]+) MiB \(limits: ([\d.]+) MiB")
SIZE_LIMIT = re.compile(r"prompt cache is enabled, size limit: (\d+) MiB|prompt cache is disabled")
EVICTED = re.compile(r"removing oldest entry \(size = ([\d.]+) MiB\)")


def page_text(i: int, chars: int = 9000) -> str:
    """Made-up estimate lines in the text layer's ' | ' layout, different for every call."""
    r = random.Random(1000 + i)
    lines = [f"ESTIMATE {r.randint(100000, 999999)}-{i:02d}  Date: 2026-{r.randint(1, 10):02d}-{r.randint(1, 28):02d}",
             "Line | Description | Qty | Unit | Unit price | RCV | Depreciation | ACV"]
    n, total = 0, 0.0
    while sum(len(x) + 1 for x in lines) < chars:
        if n % 12 == 0:
            lines.append(f"ROOM: {r.choice(ROOMS)}  {r.randint(8, 24)} ft x {r.randint(8, 20)} ft x 8 ft")
        desc, unit = r.choice(ITEMS)
        qty, price = round(r.uniform(1, 400), 2), round(r.uniform(0.4, 95), 2)
        rcv = round(qty * price, 2)
        dep = round(rcv * r.choice([0, 0, 0.1, 0.2, 0.35]), 2)
        total += rcv
        n += 1
        lines.append(f"{n} | {desc} | {qty:,.2f} | {unit} | {price:,.2f} | {rcv:,.2f} | ({dep:,.2f}) | {rcv - dep:,.2f}")
    lines.append(f"Total RCV | {total:,.2f}")
    return "\n".join(lines)


def runner_proc() -> psutil.Process | None:
    """The model runner with the most private memory (Ollama starts one per loaded model)."""
    best, size = None, -1
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            name = (p.info["name"] or "").lower()
            cmd = " ".join(p.info["cmdline"] or []).lower()
            if name in ("llama-server.exe", "ollama_llama_server.exe") or (name == "ollama.exe" and " runner" in cmd):
                m = p.memory_info()
                priv = getattr(m, "private", m.rss)
                if priv > size:
                    best, size = p, priv
        except (psutil.Error, OSError):
            continue
    return best


def gpu_used_mb() -> int | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout
        return int(out.strip().splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def gpu_proc_mb(pid: int) -> tuple[int | None, int | None]:
    """(dedicated, shared) GPU memory of one process, from Windows' GPU Process Memory counters. Shared memory in use
    by the runner means part of the model spilled out of the card into system RAM (many times slower)."""
    c = f"\\GPU Process Memory(pid_{pid}_*)"
    ps = (f"$s = (Get-Counter -Counter '{c}\\Dedicated Usage','{c}\\Shared Usage' -ErrorAction SilentlyContinue)"
          ".CounterSamples; "
          "$d = ($s | Where-Object { $_.Path -like '*dedicated usage' } | Measure-Object CookedValue -Sum).Sum; "
          "$h = ($s | Where-Object { $_.Path -like '*shared usage' } | Measure-Object CookedValue -Sum).Sum; "
          "Write-Output ([string][int64]$d + ' ' + [string][int64]$h)")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                             text=True, timeout=40).stdout.split()
        return int(out[0]) // MB, int(out[1]) // MB
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None, None


def server_log(since: float) -> dict:
    """The runner's prompt-cache lines in Ollama's server log written since `since`: the size limit it was started with,
    the last cache state, and how many entries it evicted."""
    log = Path(os.environ.get("LOCALAPPDATA", "")) / "Ollama" / "server.log"
    try:
        if log.stat().st_mtime < since:
            return {}
        text = log.read_text(encoding="utf-8", errors="replace")[-3_000_000:]
    except OSError:
        return {}
    out: dict = {}
    limits = SIZE_LIMIT.findall(text)
    if limits:
        out["size_limit_mib"] = int(limits[-1]) if limits[-1] else 0
    states = CACHE_STATE.findall(text)
    if states:
        n, mib, lim = states[-1]
        out.update(cache_prompts=int(n), cache_mib=round(float(mib), 1), cache_limit_mib=round(float(lim)))
        out["cache_peak_mib"] = round(max(float(s[1]) for s in states), 1)
    out["evicted"] = len(EVICTED.findall(text))
    return out


def med(xs: list) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--calls", type=int, default=40)
    ap.add_argument("--model", default=settings.model_text)
    ap.add_argument("--label", default="run")
    ap.add_argument("--shared-every", type=int, default=5, help="read the runner's shared GPU memory every N calls")
    ap.add_argument("--predict", type=int, default=320, help="num_predict per call")
    ap.add_argument("--keep", action="store_true", help="leave the model loaded at the end")
    a = ap.parse_args(argv)
    out_dir = settings.data_dir / "probe"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"runner_{a.label}_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"
    rows: list[dict] = []
    with gpu_lock.hold(f"runner probe ({a.label}, {a.model})"):
        provider._unload([a.model])  # an empty prompt cache to start from
        vm0, sw0 = psutil.virtual_memory(), psutil.swap_memory()
        base = {"free_ram_mb": vm0.available // MB, "pagefile_mb": sw0.used // MB, "ram_total_mb": vm0.total // MB}
        print(f"before: free RAM {base['free_ram_mb']} of {base['ram_total_mb']} MB, page file in use "
              f"{base['pagefile_mb']} MB", flush=True)
        t0 = time.time()
        for i in range(1, a.calls + 1):
            _, meta = provider.chat_json(model=a.model, system=SYSTEM, prompt=page_text(i), schema=SCHEMA, task="probe",
                                         num_predict=a.predict)
            p = runner_proc()
            mi = p.memory_info() if p else None
            vm, sw = psutil.virtual_memory(), psutil.swap_memory()
            pt, pe = meta.get("prompt_tokens"), meta.get("prompt_eval_s")
            row = {"call": i, "prompt_tokens": pt, "output_tokens": meta.get("output_tokens"),
                   "latency_s": meta.get("latency_s"), "load_s": meta.get("load_s"),
                   "prompt_tok_s": round(pt / pe, 1) if pt and pe else None, "tok_s": meta.get("tok_s"),
                   "num_gpu": (meta.get("options") or {}).get("num_gpu"), "runner_pid": p.pid if p else None,
                   "runner_private_mb": getattr(mi, "private", mi.rss) // MB if mi else None,
                   "runner_wset_mb": mi.rss // MB if mi else None,
                   "free_ram_mb": vm.available // MB, "pagefile_mb": sw.used // MB, "gpu_used_mb": gpu_used_mb()}
            if p and a.shared_every and (i == 1 or i % a.shared_every == 0 or i == a.calls):
                row["runner_gpu_dedicated_mb"], row["runner_gpu_shared_mb"] = gpu_proc_mb(p.pid)
            rows.append(row)
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{i:>3}  {row['latency_s']:>5}s  prompt {row['prompt_tok_s']} tok/s  out {row['tok_s']} tok/s  "
                  f"runner {row['runner_private_mb']} MB private / {row['runner_wset_mb']} MB in RAM  "
                  f"free RAM {row['free_ram_mb']} MB  page file {row['pagefile_mb']} MB"
                  + (f"  GPU shared {row.get('runner_gpu_shared_mb')} MB" if "runner_gpu_shared_mb" in row else ""),
                  flush=True)
        wall = round(time.time() - t0, 1)
        log = server_log(t0)
        if not a.keep:
            provider._unload([a.model])

    ten = max(1, min(10, len(rows) // 4))
    summary = {
        "label": a.label, "model": a.model, "calls": len(rows), "wall_s": wall, "num_gpu": rows[0]["num_gpu"],
        "runner_private_peak_mb": max(r["runner_private_mb"] or 0 for r in rows),
        "runner_wset_peak_mb": max(r["runner_wset_mb"] or 0 for r in rows),
        "free_ram_before_mb": base["free_ram_mb"], "free_ram_min_mb": min(r["free_ram_mb"] for r in rows),
        "pagefile_before_mb": base["pagefile_mb"], "pagefile_peak_mb": max(r["pagefile_mb"] for r in rows),
        "gpu_shared_peak_mb": max((r.get("runner_gpu_shared_mb") or 0) for r in rows),
        f"latency_first{ten}_s": med([r["latency_s"] for r in rows[:ten]]),
        f"latency_last{ten}_s": med([r["latency_s"] for r in rows[-ten:]]),
        f"tok_s_first{ten}": med([r["tok_s"] for r in rows[:ten]]),
        f"tok_s_last{ten}": med([r["tok_s"] for r in rows[-ten:]]),
        f"prompt_tok_s_first{ten}": med([r["prompt_tok_s"] for r in rows[:ten]]),
        f"prompt_tok_s_last{ten}": med([r["prompt_tok_s"] for r in rows[-ten:]]), **log}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"summary": summary}) + "\n")
    print("\n| Call | Wall s | Out tok/s | Runner private MB | Runner in RAM MB | Free RAM MB | Page file MB |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        if r["call"] in (1, len(rows)) or r["call"] % 5 == 0:
            print(f"| {r['call']} | {r['latency_s']} | {r['tok_s']} | {r['runner_private_mb']:,} | {r['runner_wset_mb']:,} "
                  f"| {r['free_ram_mb']:,} | {r['pagefile_mb']:,} |")
    print("\n" + json.dumps(summary, indent=1))
    print(f"\nwrote {path}")


if __name__ == "__main__":
    main()
