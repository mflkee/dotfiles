#!/bin/sh
# Открыть файл(ы) в Obsidian через URI obsidian://open?path=...
# Вызывается из yazi (опенер `obsidian`), аргументы — пути из %s.
# Путь обязан лежать внутри зарегистрированного vault (~/obs_main).
set -eu

uris=$(python3 - "$@" <<'PY'
import os, sys, urllib.parse

for path in sys.argv[1:]:
    print("obsidian://open?path=" + urllib.parse.quote(os.path.realpath(path), safe="/"))
PY
)

printf '%s\n' "$uris" | while IFS= read -r uri; do
	[ -n "$uri" ] || continue
	xdg-open "$uri" >/dev/null 2>&1 || true
done
