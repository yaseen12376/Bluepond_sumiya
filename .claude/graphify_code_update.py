"""graphify incremental update for code-only changes, following the skill's references/update.md runbook and
SKILL.md Steps 4, 4.5, 5, 6 and 9. Run it from the repo root (Git Bash) after each build:

    PY="$(sed 's/^\xEF\xBB\xBF//' graphify-out/.graphify_python)"; "$PY" -I .claude/graphify_code_update.py

Unlike the CLI `graphify update .`, this merges the changed code into the existing graph, so the PRD's semantic
nodes are kept (the CLI dropped them: 278 PRD nodes became 37 on 7 Nov 2026). Community names carry over from the
previous graph by node overlap, with no LLM call. It stops if a doc, image or paper changed: those need the skill's
semantic pass (/graphify . --update).
"""
import json
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from graphify.analyze import god_nodes, suggest_questions, surprising_connections
from graphify.build import build_from_json, build_merge
from graphify.cli import _stamped_manifest_files
from graphify.cluster import cluster, score_all
from graphify.detect import detect_incremental, save_manifest
from graphify.diagnostics import diagnose_extraction, format_diagnostic_report
from graphify.export import to_json
from graphify.extract import collect_files, extract
from graphify.report import generate

ROOT = "."
OUT = Path("graphify-out")


def main() -> None:
    # 1. What changed since the manifest
    inc = detect_incremental(Path(ROOT))
    (OUT / ".graphify_incremental.json").write_text(json.dumps(inc, ensure_ascii=False), encoding="utf-8")
    new_files = inc.get("new_files", {})
    deleted = list(inc.get("deleted_files", []))
    changed = {t: fl for t, fl in new_files.items() if fl}
    print("changed:", {t: len(fl) for t, fl in changed.items()}, "| deleted:", len(deleted))
    for t, fl in changed.items():
        for f in fl:
            print(f"   {t}: {f}")
    for f in deleted:
        print(f"   deleted: {f}")
    if not changed and not deleted:
        print("No files changed since last run. Nothing to update.")
        return
    if set(changed) - {"code"}:
        sys.exit(f"Non-code changes need the semantic pass (/graphify . --update): {set(changed) - {'code'}}")

    corpus = inc.get("files", {})
    detection = {"files": corpus, "total_files": sum(len(v) for v in corpus.values()), "total_words": inc.get("total_words", 0),
                 "skipped_sensitive": inc.get("skipped_sensitive", []), "needs_graph": True}
    (OUT / ".graphify_detect.json").write_text(json.dumps({**detection, "files": new_files, "all_files": corpus,
                                                           "total_files": inc.get("new_total", 0)}, ensure_ascii=False), encoding="utf-8")

    # 2. Step 3A: AST on the changed code files only (sequential: no spawn workers on Windows)
    code_files: list[Path] = []
    for f in new_files.get("code", []):
        p = Path(f)
        code_files.extend(collect_files(p) if p.is_dir() else [p])
    ast = extract(code_files, cache_root=Path(ROOT), parallel=False) if code_files else {"nodes": [], "edges": []}
    new_extraction = {"nodes": ast["nodes"], "edges": ast["edges"], "hyperedges": [], "input_tokens": 0, "output_tokens": 0}
    print(f"AST: {len(new_extraction['nodes'])} nodes, {len(new_extraction['edges'])} edges from {len(code_files)} file(s)")

    # 3. Merge into the existing graph: replaces the changed files' nodes, prunes deleted files, keeps everything else
    shutil.copy(OUT / "graph.json", OUT / ".graphify_old.json")
    G = build_merge([new_extraction], graph_path=OUT / "graph.json", prune_sources=deleted or None, root=ROOT, directed=False)
    merged = {
        "nodes": [{"id": n, **d} for n, d in G.nodes(data=True)],
        "edges": [{**{k: v for k, v in d.items() if k not in ("_src", "_tgt", "source", "target")},
                   "source": d.get("_src", u), "target": d.get("_tgt", v)} for u, v, d in G.edges(data=True)],
        "hyperedges": list(G.graph.get("hyperedges", [])), "input_tokens": 0, "output_tokens": 0}
    (OUT / ".graphify_extract.json").write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
    print(f"Merged: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")

    # 4. Step 4: build, cluster, analyze
    G = build_from_json(merged, root=ROOT, directed=False)
    if G.number_of_nodes() == 0:
        sys.exit("ERROR: graph is empty")
    communities = cluster(G)
    cohesion = score_all(G, communities)
    gods = god_nodes(G)
    surprises = surprising_connections(G, communities)

    # 4.5: health check (read-only)
    summary = diagnose_extraction(merged, directed=False, root=ROOT)
    print(format_diagnostic_report(summary))

    # 5. Step 5: names. Reuse the old community's name when it holds at least half of the new community's nodes.
    old = json.loads((OUT / ".graphify_old.json").read_text(encoding="utf-8"))
    old_comm = {n["id"]: n.get("community") for n in old["nodes"]}
    old_names = json.loads((OUT / ".graphify_labels.json").read_text(encoding="utf-8"))
    labels: dict[int, str] = {}
    seen: Counter = Counter()
    carried = 0
    for cid, members in sorted(communities.items(), key=lambda kv: -len(kv[1])):
        hub = max(members, key=G.degree)
        hub_label = G.nodes[hub].get("label") or hub
        votes = Counter(old_comm.get(m) for m in members if old_comm.get(m) is not None)
        best, hits = votes.most_common(1)[0] if votes else (None, 0)
        name = old_names.get(str(best)) if best is not None and hits * 2 >= len(members) else None
        carried += bool(name)
        name = name or str(hub_label)
        seen[name] += 1
        labels[cid] = name if seen[name] == 1 else f"{name} · {hub_label}"
    print(f"Communities: {len(communities)} ({carried} names carried over, {len(communities) - carried} named by hub)")

    questions = suggest_questions(G, communities, labels)
    wrote = to_json(G, communities, str(OUT / "graph.json"), community_labels=labels)
    if not wrote:
        n_old = len(old["nodes"])
        if deleted and G.number_of_nodes() < n_old:
            print(f"Shrink guard: {n_old} -> {G.number_of_nodes()} nodes because {len(deleted)} file(s) were deleted; writing with force.")
            wrote = to_json(G, communities, str(OUT / "graph.json"), force=True, community_labels=labels)
        if not wrote:
            sys.exit("ERROR: refused to shrink graph.json (#479). Old graph left in place.")
    report = generate(G, communities, cohesion, labels, gods, surprises, detection, {"input": 0, "output": 0}, ROOT,
                      suggested_questions=questions)
    (OUT / "GRAPH_REPORT.md").write_text(report, encoding="utf-8")
    (OUT / ".graphify_labels.json").write_text(json.dumps({str(k): v for k, v in labels.items()}, ensure_ascii=False), encoding="utf-8")

    # Manifest (runbook) so the next --update diffs against today's state
    mf = _stamped_manifest_files(corpus, new_extraction, Path(ROOT))
    dispatched = {f for t, fl in new_files.items() if t in ("document", "paper", "image") for f in fl}
    cleared = dispatched - {f for fl in mf.values() for f in fl}
    save_manifest(mf, root=Path(ROOT), scan_corpus={f for fl in corpus.values() for f in fl}, clear_semantic=cleared or None)

    # 6. HTML
    r = subprocess.run([sys.executable, "-m", "graphify", "export", "html"], capture_output=True, text=True)
    print("export html:", r.returncode, (r.stdout or r.stderr).strip().splitlines()[-1:] if (r.stdout or r.stderr) else "")

    # 9. Cost tracker and clean-up
    cost_path = OUT / "cost.json"
    cost = json.loads(cost_path.read_text(encoding="utf-8")) if cost_path.exists() else {"runs": [], "total_input_tokens": 0, "total_output_tokens": 0}
    cost["runs"].append({"date": datetime.now(timezone.utc).isoformat(), "input_tokens": 0, "output_tokens": 0,
                         "files": inc.get("new_total", 0)})
    cost_path.write_text(json.dumps(cost, indent=2, ensure_ascii=False), encoding="utf-8")
    for f in (".graphify_detect.json", ".graphify_extract.json", ".graphify_ast.json", ".graphify_semantic.json",
              ".graphify_analysis.json", ".graphify_incremental.json", ".graphify_old.json", ".needs_update"):
        (OUT / f).unlink(missing_ok=True)
    final = json.loads((OUT / "graph.json").read_text(encoding="utf-8"))
    prd = sum(1 for n in final["nodes"] if "prd" in (n.get("source_file") or "").replace("\\", "/"))
    print(f"Done: {len(final['nodes'])} nodes ({prd} from the PRD), {len(communities)} communities; cost runs: {len(cost['runs'])}")


if __name__ == "__main__":
    main()
