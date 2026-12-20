# Машины, сеть и MCP

> Глобальные инструкции OpenCode (V2). V2 грузит **только `AGENTS.md`**; поле `instructions` в
> `opencode.json` не разворачивается и в модель не попадает.

## Сеть и топология

Полная актуальная карта — **Obsidian vault `obs_main/🖥 servers/mesh-map.md`** (всегда читать её, не подразумевать).
Кратко: ssh / dsync / Obsidian-REST / Syncthing-файлы ходят по оверлею **NetBird**
(Tailscale удалён со всех машин). У всех Syncthing-устройств `address=dynamic`,
listen `0.0.0.0:22000`, GUI только `127.0.0.1:8384`.
Hub = archlinux-server (Syncthing-хаб + dsync QUIC UDP `0.0.0.0:42069`); dsync-клиенты
подключаются по NetBird `100.89.126.211:42069`.

## Текущие машины

| Имя | SSH | IP NetBird | В Syncthing? |
|-----|-----|-----------|--------------|
| archlinux-mkair | `ssh mkair` | 100.89.59.195 | да (MWBTMTZ) |
| archlinux-server (hub) | `ssh server` | 100.89.126.211 | да (QX6QAG5) |
| desktop | `ssh desktop` | 100.89.12.158 | да (3WAB5DG) |
| notebook | `ssh notebook` | 100.89.198.212 | да (SAAGLVR) |
| debian-server | `ssh debian-server` | 100.89.177.156 | нет (камера) |
| mkair-server-tmn | `ssh mkair-server-tmn` | 100.89.18.223 | нет (UPS) |

> `antix1` — историческое имя; peer удалён 2026-09-26, машина переустановлена в `debian-server`.
> Алиас `ssh antix1` в ssh-config оставлен для совместимости и ведёт на `debian-server`.
> Статусы «online/offline» — снимок; живое состояние смотреть через MCP `netbird` / `sync-ops`.

## MCP-серверы

Источник истины — `~/.config/opencode/opencode.json` (`mcp.servers`), а не эта таблица.

| Имя | Тип | Зачем |
|-----|-----|-------|
| `obsidian` | local | Чтение/запись vault |
| `github` | local | Репозитории |
| `netbird` | local | Управление пирами NetBird |
| `sync-ops` | local | Syncthing (`st-*`) + dsync (`dsync-*`, `overview`). Источник: `scripts/sync-ops-mcp.js` |
| `gmail` | local | Почта для скилла `finance-manager` (`~/Documents/finance_manager/mcp/gmail-mcp.js`) |
| `duckdb` | local | SQL-анализ (`mcp-server-duckdb`, `/tmp/opencode/data/analysis.duckdb`) |
| `playwright` | local | Браузерная автоматизация (headless chromium) |
| `context7` | remote | Актуальная дока библиотек/фреймворков (`https://mcp.context7.com/mcp`) |
| `blender` | local | **disabled по умолчанию** — управление живым Blender (`uvx mcp-for-blender`, аддон `blender_mcp.py`, сокет 9876). Включать через `/mcps`, когда Blender запущен |
| `zen` | remote | **включён по умолчанию** — Zen-браузер (`http://127.0.0.1:8877/mcp`). Источник: `~/projects/zen-mcp` (MV2-расширение + systemd user `zen-mcp.service`). Нужен запущенный Zen с расширением; на машинах без Zen сервер просто отвечает ошибкой подключения — выключать через `/mcps` |
| `shadcn` | local | **disabled по умолчанию** — `npx -y shadcn@latest mcp`. Требует `components.json` в cwd; включать проектным конфигом (см. ниже) |

### Включить shadcn в проекте

У большинства проектов `components.json` лежит во вложенной папке (`frontend/`, `web/`), поэтому
один глобальный `--cwd` не подходит. Положи `<проект>/opencode.json`:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "shadcn": {
        "type": "local",
        "command": ["npx", "-y", "shadcn@latest", "mcp", "--cwd", "frontend"]
      }
    }
  }
}
```

## dsync

- `dsync status` — здоровье машин и hub-состояние
- `dsync push` — запушить проекты на hub; `dsync pull` — стянуть с hub
- Syncthing смотреть через MCP `sync-ops` (тулы `st-*`), а не через dsync
- Secrets: `source ~/.config/zsh/secrets.zsh` перед opencode

## Маппинг машин ↔ Obsidian

| Машина | Заметка |
|--------|---------|
| archlinux-server | `🖥 servers/archlinux-server/index.md` |
| archlinux-mkair | `🖥 servers/archlinux-mkair/index.md` |
| archlinux-notebook | `🖥 servers/archlinux-notebook/index.md` |
| archlinux-desktop | `🖥 servers/archlinux-desktop/index.md` |
| debian-server | `🖥 servers/debian-server/index.md` |
| mkair-server-tmn | `🖥 servers/mkair-server-tmn/index.md` |

## mkair-server-tmn — ИБП (NUT)

- ИБП: APC Smart-UPS 1500 по USB
- NUT 2.8.5, драйвер `usbhid-ups`
- Graceful shutdown через `/usr/local/bin/graceful-shutdown` (Docker stop → sync → poweroff)
- Задержка до shutdown: 10 мин (OFFDURATION 600)
- Проверка: `ssh mkair-server-tmn "upsc apc-ups"`

## Общие правила генерации контента
- Исключить длинные тире
- Отвечать по делу, без лишней воды

## Правки на одной машине должны уезжать на весь флот

- Пользовательские конфиги, скрипты, скиллы, юниты: только через `~/dotfiles`
  (chezmoi source of truth), затем `chezmoi apply`, `git add/commit/push`,
  `dsync push`; хаб подтянет `dotfiles` на остальные машины (`post_pull`).
- Системные изменения (`/etc`, systemd-юниты, лимиты, пакеты): оформлять
  идемпотентными `run_onchange_*.sh.tmpl` в `~/dotfiles` (с проверкой sudo,
  без падения в non-interactive dsync) и/или списками пакетов в
  `run_once_after_install-*-packages.sh.tmpl`; хост-специфику прятать за
  `.chezmoidata/machines.yaml` и шаблоны, не хардкодить в общих файлах.
- Проверка раскатки: `dsync status` (у машин `dotfiles: pull ok`) и
  `git -C ~/dotfiles status`; для niri после правок конфига:
  `niri msg action load-config-file`, для user-юнитов: `daemon-reload` +
  restart нужного юнита.
