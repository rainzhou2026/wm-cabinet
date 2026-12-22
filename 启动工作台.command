#!/bin/zsh
cd "${0:A:h}"
python_bin="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python"
if [[ -x .venv/bin/python ]]; then python_bin=.venv/bin/python; elif [[ ! -x "$python_bin" ]]; then python_bin=python3; fi
if curl --silent --fail http://127.0.0.1:8765/ | grep -q 'wm-cabinet'; then
    open http://127.0.0.1:8765/
else
    exec "$python_bin" -B server.py --open
fi
