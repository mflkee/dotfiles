#!/bin/sh
# tmux-swapwin.sh — сдвинуть текущее окно (вкладку) на одну позицию
# внутри своей сессии, в вимовской логике: up = раньше (левее по статус-бару),
# down = позже (правее). С края сессии — no-op (без закольцовывания, как в vim).
#
# Использование: tmux-swapwin.sh up   <session> <window_id>
#                tmux-swapwin.sh down <session> <window_id>
#
# <window_id> (@N) — стабильный id, а не "session:index": индекс окна может
# измениться между нажатием и запуском скрипта (renumber-windows, параллельный
# swap), и команда упала бы с «can't find window».
#
# После swap-window фокус остаётся на старом НОМЕРЕ окна, а не на самой вкладке
# (swap обменивает содержимое позиций). Поэтому в конце select-window по @id —
# фокус уезжает вместе с перенесённой вкладкой.
dir="$1"
sess="$2"
wid="$3"

# Если аргументы не передали — берём контекст текущего клиента.
if [ -z "$wid" ] || [ -z "$sess" ]; then
    [ -n "$wid" ] || wid=$(tmux display-message -p '#{window_id}' 2>/dev/null)
    [ -n "$sess" ] || sess=$(tmux display-message -p '#{session_name}' 2>/dev/null)
fi
[ -n "$dir" ] && [ -n "$wid" ] && [ -n "$sess" ] || {
    echo "swapwin: usage: $0 up|down <session> <window_id>" >&2
    exit 1
}

# Параллельные запуски (быстрое повторное нажатие) сериализуем.
LOCK="${XDG_RUNTIME_DIR:-/tmp}/tmux-swapwin.$(id -u).lock"
if command -v flock >/dev/null 2>&1; then
    exec 9>"$LOCK" 2>/dev/null && { flock -w 3 9 || exit 0; }
fi

LOGDIR="${XDG_STATE_HOME:-$HOME/.local/state}/tmux"
LOG="$LOGDIR/swapwin.log"
log() {
    mkdir -p "$LOGDIR" 2>/dev/null
    printf '%s %s\n' "$(date '+%F %T')" "$*" >>"$LOG" 2>/dev/null
}

# Список окон сессии: «индекс id» по возрастанию индекса.
wins=$(tmux list-windows -t "$sess" -F '#{window_index} #{window_id}' 2>/dev/null | sort -n)
[ -n "$wins" ] || { log "FAIL no windows sess=$sess wid=$wid"; exit 1; }

# Целевая позиция — соседняя по отсортированному списку индексов.
case "$dir" in
    up)
        tgt=$(printf '%s\n' "$wins" | awk -v w="$wid" '$2==w{print prev; exit} {prev=$1}')
        ;;
    down)
        tgt=$(printf '%s\n' "$wins" | awk -v w="$wid" '$2==w{found=1; next} found{print $1; exit}')
        ;;
    *)
        log "FAIL bad dir=$dir"
        exit 1
        ;;
esac

# Край сессии: ничего не делаем (не закольцовываем).
[ -n "$tgt" ] || { log "edge $dir: $wid уже на краю ($sess)"; exit 0; }

cur=$(printf '%s\n' "$wins" | awk -v w="$wid" '$2==w{print $1; exit}')
err=$(tmux swap-window -s "$wid" -t "$sess:$tgt" 2>&1) || {
    log "FAIL swap $dir: wid=$wid cur=$cur tgt=$tgt: $err"
    exit 1
}
# Вернуть фокус на перенесённую вкладку (id стабилен).
tmux select-window -t "$wid" 2>/dev/null
log "ok $dir: $wid $cur -> $tgt ($sess)"
