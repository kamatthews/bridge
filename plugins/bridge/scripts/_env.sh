# Sourced by the launchers: sets DIR, PY and PYTHONPATH for this platform.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY=python3
case "$OSTYPE" in
  msys*|cygwin*|win32*)
    # On Windows "python3" is often a Microsoft Store stub that prints a notice and runs nothing.
    if ! python3 -c "" >/dev/null 2>&1 </dev/null; then
      if python -c "" >/dev/null 2>&1 </dev/null; then PY=python; else PY="py -3"; fi
    fi
    # Python here is a Windows program, so it needs a Windows path and ";" between entries.
    DIR="$(cygpath -w "$DIR")"
    export PYTHONPATH="$DIR${PYTHONPATH:+;$PYTHONPATH}"
    ;;
  *)
    export PYTHONPATH="$DIR${PYTHONPATH:+:$PYTHONPATH}"
    ;;
esac
