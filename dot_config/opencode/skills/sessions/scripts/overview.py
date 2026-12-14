#!/usr/bin/env python3
"""Сводка по сессиям OpenCode: tmux → папка → таб → статус.

Читает локальный API OpenCode V2 (общий background service) и состояние TUI
(tabs.json), сопоставляет запущенные TUI с tmux-панелями по tty.
"""
from __future__ import annotations

import argparse
import base64
import collections
import concurrent.futures
import datetime
import json
import os
import shlex
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HOME = Path.home()
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME") or (HOME / ".local/state")) / "opencode"
BASE_DIR = Path(__file__).resolve().parent

_API_URL = None
_API_HDR = None


def die(msg: str) -> None:
    print(f"Ошибка: {msg}", file=sys.stderr)
    raise SystemExit(1)


def init_api() -> None:
    global _API_URL, _API_HDR
    service = STATE_DIR / "service.json"
    if not service.exists():
        die("не найден service.json OpenCode V2. Проверь `opencode service status`.")
    try:
        data = json.loads(service.read_text())
        _API_URL = data["url"].rstrip("/")
        password = data["password"]
    except Exception as exc:
        die(f"не читается {service}: {exc}")
    token = base64.b64encode(f"opencode:{password}".encode()).decode()
    _API_HDR = {"Authorization": f"Basic {token}"}


def api_get(path: str, params: dict | None = None):
    url = _API_URL + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=_API_HDR)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def fetch_sessions() -> list[dict]:
    out: list[dict] = []
    cursor = None
    while True:
        params = {"limit": 50, "parentID": "null", "archived": "false"}
        if cursor:
            params = {"cursor": cursor}
        data = api_get("/api/session", params)
        out.extend(data.get("data") or [])
        cursor = (data.get("cursor") or {}).get("next")
        if not cursor:
            break
    return out


def fetch_active() -> dict:
    try:
        data = api_get("/api/session/active")
    except Exception:
        return {}
    return data.get("data") or {}


def load_tabs() -> tuple[dict, dict]:
    path = STATE_DIR / "latest/tui/tabs.json"
    if not path.exists():
        return {}, {}
    try:
        data = json.loads(path.read_text())
    except Exception:
        return {}, {}
    cwd = data.get("cwd") or {}
    session_tab: dict[str, dict] = {}
    for directory, info in cwd.items():
        tabs = info.get("tabs") or []
        for idx, tab in enumerate(tabs):
            sid = tab.get("sessionID")
            if not sid:
                continue
            session_tab[sid] = {
                "cwd": directory,
                "index": idx + 1,
                "total": len(tabs),
                "title": tab.get("title") or "",
            }
    return cwd, session_tab


def tmux_panes() -> dict[str, dict]:
    fmt = "\t".join(
        [
            "#{session_name}",
            "#{window_index}",
            "#{window_name}",
            "#{pane_index}",
            "#{pane_tty}",
            "#{pane_current_command}",
            "#{pane_current_path}",
        ]
    )
    try:
        out = subprocess.check_output(
            ["tmux", "list-panes", "-a", "-F", fmt],
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return {}
    rows = []
    counts: collections.Counter = collections.Counter()
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 7:
            continue
        sess, win, wname, pane, tty, cmd, path = parts[:7]
        rows.append((sess, win, wname, pane, tty, cmd, path))
        counts[(sess, win)] += 1
    panes = {}
    for sess, win, wname, pane, tty, cmd, path in rows:
        label = f"{sess}:{win}"
        if counts[(sess, win)] > 1:
            label += f".{pane}"
        panes[tty] = {
            "label": label,
            "session": sess,
            "window": win,
            "window_name": wname,
            "pane": pane,
            "command": cmd,
            "path": path,
        }
    return panes


def running_tuis(panes: dict[str, dict]) -> list[dict]:
    found: dict[str, dict] = {}
    try:
        entries = os.listdir("/proc")
    except Exception:
        return []
    for pid in entries:
        if not pid.isdigit():
            continue
        try:
            comm = Path(f"/proc/{pid}/comm").read_text().strip()
            if not comm.startswith("opencode"):
                continue
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
            args = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
            if any(a in {"serve", "api", "acp"} for a in args):
                continue
            tty = os.readlink(f"/proc/{pid}/fd/0")
            if tty == "/dev/null":
                continue
            cwd = os.readlink(f"/proc/{pid}/cwd")
        except Exception:
            continue
        pane = panes.get(tty)
        key = tty
        item = {
            "pid": int(pid),
            "tty": tty,
            "cwd": cwd,
            "pane": pane,
            "args": args,
        }
        # один TUI на tty; при форке берём процесс с совпавшей tmux-панелью/меньшим pid
        prev = found.get(key)
        if prev is None or (item["pane"] and not prev["pane"]) or item["pid"] < prev["pid"]:
            found[key] = item
    return sorted(
        found.values(),
        key=lambda x: (x["pane"]["label"] if x["pane"] else "~", x["pid"]),
    )


def empty_token_usage(session: dict) -> bool:
    tok = session.get("tokens") or {}
    return (
        (tok.get("input", 0) or 0) == 0
        and (tok.get("output", 0) or 0) == 0
        and (tok.get("reasoning", 0) or 0) == 0
        and (session.get("cost", 0) or 0) == 0
    )


def classify(session: dict, active: dict) -> tuple[str, str]:
    sid = session["id"]
    active_info = active.get(sid)
    active_type = active_info.get("type") if isinstance(active_info, dict) else active_info
    outcome = session.get("outcome")
    if active_type:
        return "running", f"▶ выполняется ({active_type})"
    if empty_token_usage(session):
        return "empty", "∅ пустая"
    if outcome == "failed":
        return "failed", "✗ ошибка"
    if outcome == "interrupted":
        return "interrupted", "⏸ прервана"
    if outcome == "succeeded":
        return "succeeded", "✓ завершена"
    return "legacy", "✓ завершена (старая)"


def latest_message_info(session_id: str) -> tuple[str | None, str | None]:
    try:
        data = api_get(
            f"/api/session/{urllib.parse.quote(session_id, safe='')}/message",
            {"limit": 12},
        )
    except Exception:
        return None, None
    msgs = data.get("data") or []
    msgs = sorted(
        msgs,
        key=lambda m: (m.get("time") or {}).get("created", 0),
        reverse=True,
    )
    latest_type = None
    for msg in msgs:
        t = msg.get("type")
        if t and t != "idle":
            latest_type = t
            break
    snippet = None
    for msg in msgs:
        if msg.get("type") != "assistant":
            continue
        content = msg.get("content") or []
        texts = [c.get("text", "") for c in content if c.get("type") == "text"]
        texts = [t for t in texts if t and t.strip()]
        if texts:
            snippet = " ".join(texts[-1].split())[:180]
            break
    if snippet is None:
        for msg in msgs:
            if msg.get("type") == "user" and (msg.get("text") or "").strip():
                snippet = " ".join(msg["text"].split())[:180]
                break
    return latest_type, snippet


def fmt_time(ms: float | None) -> str:
    if not ms:
        return "—"
    return datetime.datetime.fromtimestamp(ms / 1000).strftime("%d.%m %H:%M")


def fmt_age(ms: float | None) -> str:
    if not ms:
        return "—"
    now_ms = datetime.datetime.now().timestamp() * 1000
    sec = max(0.0, (now_ms - ms) / 1000)
    if sec < 60:
        return f"{int(sec)}с"
    if sec < 3600:
        return f"{int(sec / 60)}м"
    if sec < 86400:
        return f"{int(sec / 3600)}ч"
    return f"{int(sec / 86400)}д"


def short(text: str | None, limit: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def disp_dir(path: str) -> str:
    home = str(HOME)
    if path == home:
        return "~"
    if path.startswith(home + "/"):
        return "~/" + path[len(home) + 1 :]
    return path


def resume_cmd(session: dict) -> str:
    return (
        f"opencode --session {session['id']} "
        f"{shlex.quote(session['location']['directory'])}"
    )


def delete_cmd(session: dict) -> str:
    return f"opencode session delete {session['id']}"


def build_context(sessions: list[dict], active: dict) -> dict:
    cwd_tabs, session_tab = load_tabs()
    panes = tmux_panes()
    tuis = running_tuis(panes)
    running_by_dir: dict[str, list[str]] = collections.defaultdict(list)
    for tui in tuis:
        if tui["pane"]:
            running_by_dir[tui["cwd"]].append(tui["pane"]["label"])
    return {
        "cwd_tabs": cwd_tabs,
        "session_tab": session_tab,
        "panes": panes,
        "tuis": tuis,
        "running_by_dir": running_by_dir,
        "active": active,
        "sessions": sessions,
    }


def breadcrumb(session: dict, ctx: dict) -> str:
    sid = session["id"]
    directory = session["location"]["directory"]
    tab = ctx["session_tab"].get(sid)
    pane_labels = ctx["running_by_dir"].get(tab["cwd"]) if tab else None
    if pane_labels:
        tmux_part = "tmux " + ", ".join(pane_labels)
    else:
        tmux_part = "tmux —"
    parts = [tmux_part, f"`{disp_dir(directory)}`"]
    if tab:
        parts.append(f"таб {tab['index']}/{tab['total']}")
    else:
        parts.append("таб —")
    parts.append(f"«{short(session.get('title') or '(без названия)', 70)}»")
    return " › ".join(parts)


def status_icon(status: str) -> str:
    return {
        "running": "▶",
        "failed": "✗",
        "interrupted": "⏸",
        "succeeded": "✓",
        "legacy": "✓",
        "empty": "∅",
    }.get(status, "•")


def build_report(args) -> dict:
    sessions = fetch_sessions()
    active = fetch_active()
    ctx = build_context(sessions, active)
    session_tab = ctx["session_tab"]
    cwd_tabs = ctx["cwd_tabs"]
    running_by_dir = ctx["running_by_dir"]
    active = ctx["active"]

    enriched = []
    for s in sessions:
        status, label = classify(s, active)
        enriched.append({"session": s, "status": status, "label": label})
    enriched.sort(key=lambda x: x["session"]["time"].get("updated", 0), reverse=True)

    counts = collections.Counter(x["status"] for x in enriched)
    dirs = {x["session"]["location"]["directory"] for x in enriched}

    attention = [x for x in enriched if x["status"] in {"running", "failed", "interrupted"}]
    recent_cutoff = (
        datetime.datetime.now().timestamp() * 1000 - args.days * 86400 * 1000
    )
    recent = [
        x
        for x in enriched
        if x["status"] in {"succeeded", "legacy"}
        and x["session"]["time"].get("updated", 0) >= recent_cutoff
    ]
    deletable = [x for x in enriched if x["status"] == "empty"]

    # сниппеты последнего сообщения только для показанных «требуют внимания»
    shown_attention = attention[: args.attention]
    snippets: dict[str, tuple[str | None, str | None]] = {}
    if not args.no_snippets and shown_attention:
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            futs = {
                pool.submit(latest_message_info, x["session"]["id"]): x["session"]["id"]
                for x in shown_attention
            }
            for fut in concurrent.futures.as_completed(futs):
                sid = futs[fut]
                try:
                    snippets[sid] = fut.result()
                except Exception:
                    snippets[sid] = (None, None)

    return {
        "ctx": ctx,
        "enriched": enriched,
        "counts": counts,
        "dirs": dirs,
        "attention": attention,
        "shown_attention": shown_attention,
        "recent": recent,
        "deletable": deletable,
        "snippets": snippets,
        "args": args,
    }


def emit_text(report: dict) -> None:
    ctx = report["ctx"]
    args = report["args"]
    deleted = report["deletable"]
    counts = report["counts"]
    sessions = report["enriched"]
    attention = report["attention"]
    shown_attention = report["shown_attention"]
    recent = report["recent"]
    snippets = report["snippets"]
    session_tab = ctx["session_tab"]
    cwd_tabs = ctx["cwd_tabs"]
    running_by_dir = ctx["running_by_dir"]
    active = ctx["active"]

    now_str = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    total = len(sessions)
    print(f"# Сессии OpenCode — {now_str}")
    print()
    parts = [f"всего {total} (без архивных) в {len(report['dirs'])} папках"]
    labels = [
        ("running", "выполняются"),
        ("failed", "ошибка"),
        ("interrupted", "прерваны"),
        ("succeeded", "завершены"),
        ("legacy", "завершены (старые)"),
        ("empty", "пустые"),
    ]
    parts.append(
        " · ".join(f"{name} {counts[key]}" for key, name in labels if counts[key])
    )
    print("— " + " · ".join(parts))
    print()

    # 1. Сейчас открыто в tmux → TUI
    print("## Сейчас открыто (tmux → папка → табы OpenCode)")
    tuis = ctx["tuis"]
    if not tuis:
        print("- запущенных TUI `opencode` в tmux не найдено")
    for tui in tuis:
        now_dir = tui["cwd"]
        pane = tui["pane"]
        pane_part = f"tmux `{pane['label']}`" if pane else "вне tmux"
        tabs = (cwd_tabs.get(now_dir) or {}).get("tabs") or []
        print(f"- {pane_part} › `{disp_dir(now_dir)}` › табы ({len(tabs)}):")
        if not tabs:
            print("  - (в tabs.json для этой папки табов нет)")
            continue
        for idx, tab in enumerate(tabs[: args.max_tabs]):
            sid = tab.get("sessionID")
            title = short(tab.get("title") or "(без названия)", 70)
            act = active.get(sid)
            act_type = act.get("type") if isinstance(act, dict) else act
            icon = "▶" if act_type else ""
            extra = f" · сейчас: {act_type}" if act_type else ""
            print(f"  - #{idx + 1} {icon} «{title}» · `{sid}`{extra}")
        if len(tabs) > args.max_tabs:
            print(f"  - … ещё {len(tabs) - args.max_tabs} таб(ов)")
    print()

    # 2. Требуют внимания / не закончено
    print(f"## Не закончено / требует внимания ({len(attention)})")
    if not shown_attention:
        print("- нет")
    for item in shown_attention:
        s = item["session"]
        sid = s["id"]
        t = s["time"]
        print(
            f"- {breadcrumb(s, ctx)} — {item['label']} · "
            f"{fmt_time(t.get('updated'))} ({fmt_age(t.get('updated'))}) · `{sid}`"
        )
        latest_type, snippet = snippets.get(sid, (None, None))
        if snippet:
            prefix = "последнее" if latest_type == "assistant" else f"последнее ({latest_type})"
            print(f"  - ↳ {prefix}: «{short(snippet, 160)}»")
        print(f"  - ↳ продолжить: `{resume_cmd(s)}`")
        tab = session_tab.get(sid)
        pane_labels = running_by_dir.get(tab["cwd"]) if tab else None
        if pane_labels:
            print(
                f"  - ↳ уже открыта в tmux `{pane_labels[0]}` — переключись на окно и нужный таб"
            )
    if len(attention) > len(shown_attention):
        print(
            f"- … ещё {len(attention) - len(shown_attention)} "
            f"(показать: `--attention {len(attention)}`)"
        )
    print()

    # 3. Завершённые за период — можно продолжить
    shown_recent = recent[: args.recent]
    print(
        f"## Завершены за {args.days} дн. — можно продолжить ({len(recent)})"
    )
    if not shown_recent:
        print("- нет")
    for item in shown_recent:
        s = item["session"]
        t = s["time"]
        print(
            f"- {breadcrumb(s, ctx)} — {item['label']} · "
            f"{fmt_time(t.get('updated'))} ({fmt_age(t.get('updated'))}) · `{s['id']}`"
        )
        print(f"  - ↳ продолжить: `{resume_cmd(s)}`")
    if len(recent) > len(shown_recent):
        print(
            f"- … ещё {len(recent) - len(shown_recent)} "
            f"(показать: `--recent {len(recent)}`)"
        )
    print()

    # 4. Кандидаты на удаление
    print(f"## Кандидаты на удаление — пустые ({len(deleted)})")
    if not deleted:
        print("- нет")
    for item in deleted[: args.deletable]:
        s = item["session"]
        t = s["time"]
        print(
            f"- {breadcrumb(s, ctx)} — пустая · "
            f"{fmt_time(t.get('updated'))} ({fmt_age(t.get('updated'))}) · `{s['id']}`"
        )
        print(f"  - ↳ удалить: `{delete_cmd(s)}`")
    if len(deleted) > args.deletable:
        print(
            f"- … ещё {len(deleted) - args.deletable} пустых "
            f"(показать: `--deletable {len(deleted)}`)"
        )
    print()
    print(
        "Легенда: tmux `сессия:окно` › папка запуска › таб в OpenCode › название. "
        "Статусы: ▶ выполняется, ✗ ошибка, ⏸ прервана, ✓ завершена, ∅ пустая."
    )
    print(
        "Удаление не автоматическое: команду `opencode session delete <id>` "
        "выполняй только после подтверждения. Продолжить можно командой "
        "`opencode --session <id> <папка>`."
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Сводка по сессиям OpenCode (tmux → папка → таб → статус)"
    )
    parser.add_argument("--days", type=int, default=14, help="окно для завершённых (дни)")
    parser.add_argument("--attention", type=int, default=15, help="сколько не законченных показать")
    parser.add_argument("--recent", type=int, default=10, help="сколько завершённых показать")
    parser.add_argument("--deletable", type=int, default=10, help="сколько пустых показать")
    parser.add_argument("--max-tabs", type=int, default=8, help="сколько табов показывать в блоке tmux")
    parser.add_argument("--no-snippets", action="store_true", help="не запрашивать последние сообщения")
    parser.add_argument("--json", action="store_true", help="вывести данные в JSON")
    args = parser.parse_args()

    init_api()
    report = build_report(args)
    if args.json:
        ctx = report["ctx"]
        data = {
            "generated": datetime.datetime.now().isoformat(),
            "counts": dict(report["counts"]),
            "tuis": [
                {
                    "pid": t["pid"],
                    "tty": t["tty"],
                    "cwd": t["cwd"],
                    "pane": t["pane"]["label"] if t["pane"] else None,
                }
                for t in ctx["tuis"]
            ],
            "sessions": [
                {
                    "id": x["session"]["id"],
                    "title": x["session"].get("title"),
                    "directory": x["session"]["location"]["directory"],
                    "status": x["status"],
                    "outcome": x["session"].get("outcome"),
                    "updated": x["session"]["time"].get("updated"),
                    "created": x["session"]["time"].get("created"),
                    "tokens": x["session"].get("tokens"),
                    "tab": ctx["session_tab"].get(x["session"]["id"]),
                    "tmux": ctx["running_by_dir"].get(x["session"]["location"]["directory"]),
                    "resume": resume_cmd(x["session"]),
                    "delete": delete_cmd(x["session"]),
                }
                for x in report["enriched"]
            ],
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        emit_text(report)


if __name__ == "__main__":
    main()
