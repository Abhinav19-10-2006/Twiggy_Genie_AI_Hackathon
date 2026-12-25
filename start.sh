#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
envdir=.twiggy312
is312() {
  [ -x "$1" ] && "$1" -c 'import sys; sys.exit(sys.version_info[:2] != (3,12))' >/dev/null 2>&1
}
if ! is312 "$envdir/bin/python"; then
  if [ -e "$envdir" ]; then
    echo "Existing .twiggy312 is incompatible. Move it aside and retry. It has not been modified." >&2
    exit 1
  fi
  py=''
  for candidate in "${TWIGGY_PYTHON:-}" "/opt/anaconda3/envs/twiggy/bin/python" "$HOME/miniconda3/envs/twiggy/bin/python" "$HOME/anaconda3/envs/twiggy/bin/python" "${CONDA_PREFIX:-}/bin/python" "$(command -v python3.12 || true)" "$(command -v python3 || true)"; do
    if is312 "$candidate"; then py=$candidate; break; fi
  done
  if [ -z "$py" ]; then
    echo "Python 3.12 required. Set TWIGGY_PYTHON to its executable and rerun." >&2
    exit 1
  fi
  "$py" -m venv "$envdir"
fi
python="$envdir/bin/python"
if ! "$python" - <<'PY'
from importlib.metadata import version,PackageNotFoundError
from pathlib import Path
for line in Path('requirements.txt').read_text().splitlines():
    if not line or line.startswith('#'):continue
    name,v=line.split('==')
    try:
        if version(name)!=v:raise SystemExit(1)
    except PackageNotFoundError:raise SystemExit(1)
PY
then
  "$python" -m pip install -r requirements.txt
fi
exec "$python" -m uvicorn app:app --host 127.0.0.1 --port "${PORT:-8000}" --no-access-log
