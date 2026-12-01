#!/usr/bin/env python3
"""
Gera todas as imagens do perfil (pasta assets/).

    python3 scripts/build.py

Lê perfil.toml, busca os números no GitHub (se houver GITHUB_TOKEN)
e escreve: greeting-*.svg, typing.svg, terminal-card.svg, stats.svg, activity.svg.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gen_card  # noqa: E402
import gen_greeting  # noqa: E402
import gen_social  # noqa: E402
import gen_stats  # noqa: E402
import gen_techicons  # noqa: E402
import gen_titles  # noqa: E402
import gen_typing  # noqa: E402
import github_data  # noqa: E402
from svgkit import load_config  # noqa: E402


def main() -> int:
    cfg = load_config()
    data = github_data.load(cfg.get("usuario", ""))
    gen_greeting.generate(cfg)
    gen_titles.generate(cfg)
    gen_typing.generate(cfg)
    gen_card.generate(cfg, data)
    gen_stats.generate(cfg, data)
    gen_techicons.generate(cfg)
    gen_social.generate(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
