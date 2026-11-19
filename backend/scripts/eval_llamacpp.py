"""The extraction eval with llama-server run directly in place of Ollama (plan step 1c): the same harness, prompts and
weights, so the A/B measures the runtime only. Takes app.eval's options.

  python scripts/eval_llamacpp.py --set short --tag D_llamacpp
  LLAMACPP_SPEC=none python scripts/eval_llamacpp.py --set short --tag D_llamacpp_nospec"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.vision.providers import llamacpp  # noqa: E402
from app.vision.providers.ollama import provider  # noqa: E402


def main(argv=None) -> None:
    provider.chat_json = llamacpp.chat_json  # every task calls this one shared provider instance
    from app.eval.__main__ import main as eval_main

    try:
        eval_main(argv if argv is not None else sys.argv[1:])
    finally:
        print("LLAMACPP_STARTS", llamacpp.server.started_s, flush=True)
        llamacpp.server.stop()


if __name__ == "__main__":
    main()
