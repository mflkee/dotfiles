# Dotfiles Rules

- This repository is the source of truth for files managed by chezmoi.
- Never edit live files under `~/.config`, `~/.tmux.conf`, `~/.zshrc`, or similar paths directly when a matching source file exists here.
- Prefer editing files in this repo directly, or use `chezmoi edit <target> --apply`.
- The chezmoi source repo is `/home/mflkee/dotfiles` (`chezmoi source-path`).

## Изменения на одной машине → весь флот

- Всё, что делаем на машине, должно приезжать на другие машины через этот репо, а не жить только в live-системе:
  - пользовательские конфиги/скрипты/скиллы → `dot_config/`, `dot_local/` (chezmoi);
  - пакеты → `run_onchange_install-*.sh.tmpl` (idempotent, `--needed`) + списки в `run_once_after_install-*-packages.sh.tmpl`;
  - системные файлы `/etc/...`, лимиты, systemd-юниты → `run_onchange_*.sh.tmpl` (идемпотентно, с проверкой `sudo -n`/TTY, без падения в non-interactive dsync apply);
  - хост-специфика → только через `.chezmoidata/machines.yaml` и шаблоны `{{ ... }}`, не хардкодом в общих файлах.
- После правок: `chezmoi apply` (локально), `git add/commit`, `git push` в `mflkee/dotfiles`; `dsync push`
  анонсирует состояние, хаб подтягивает репо на остальные машины (`post_pull = chezmoi apply --force`).
- Проверка после раскатки: `dsync status` → `dotfiles: pull ok` у машин; на машинах с niri/Noctalia
  изменения конфигов требуют перезагрузки конфига (niri: `niri msg action load-config-file`,
  systemd user: `systemctl --user daemon-reload` + restart нужного юнита).
- Если для системного шага нужен пароль sudo, на машине без NOPASSWD скрипт печатает команду/пропускается
  при dsync apply; применить интерактивно: `chezmoi apply --sudo` или вручную указанную команду.

# Infrastructure

## Centralized Obsidian on archlinux-server
- **Server**: `archlinux-server` (Netbird IP: `100.89.126.211`)
- **Vault**: `~/obs_main` — synced across machines via **Syncthing** (folder `nzf3f-a9q4c`, sendreceive), NOT git push
- **REST API**: `http://100.89.59.195:27123` (via archlinux-mkair) and `https://100.89.59.195:27124`
- **MCP Endpoints**: `/second-brain-mcp/` (obsidian-second-brain)
- **API Key**: Stored in `OBSIDIAN_API_KEY` env var

### How to edit the vault
```bash
# On any machine — just edit; Syncthing propagates to all machines automatically.
# Optionally snapshot locally for versioning (NOT pushed anywhere):
cd ~/obs_main && git add -A && git commit -m "description"
```

## dsync v2 (Rust, replaces old Python v1)
- **Hub**: `archlinux-server:42069` (QUIC), systemd user unit `dsync-hub.service`, `loginctl enable-linger mflkee` enabled. Data: `~/.local/share/dsync-hub/machines.json`
- **Clients**: `~/.local/bin/dsync`, config `~/.config/dsync/dsync/config.toml` (chezmoi template), 15-min `dsync.timer` на desktop/mkair/notebook/mkair-server-tmn
- **Flow**: client pushes state → hub stores → hub SSH-pulls `dotfiles` + `dsync` на все машины (`git pull --rebase --autostash` — незакоммиченная работа не теряется) + runs `post_pull` (dotfiles: `chezmoi apply`, dsync: rebuild бинаря)
- **`~/projects` — НЕ Syncthing (отменено 2026-09-24)**: Syncthing-папка `projects` удалена со всех машин (синк `.git` файлами — анти-паттерн, рвал `.git`). Теперь **каждая машина сама** работает с репо через **git+GitHub** (`git@github.com:mflkee/…`); dsync только **анонсирует состояния** (`[auto_projects] sync = false`: ветка, dirty, ahead/behind — смотрится в `dsync tui` → Projects), НО не разворачивает и не автокоммитит их. Пулятся только явные `[projects.*]` = `dotfiles`, `dsync`, `awgq`, `passstore`. Дисциплина: git-операции по репо — в один момент на одной машине, при совместной работе — pull/merge через GitHub.
- **`passstore`** (с 2026-10-13): gopass-хранилище секретов, `~/.password-store` → `mflkee/passstore` (private). Раскатывается **без archlinux-server** (список `machines`): там приёмник бэкапов, а в хранилище лежит приватный ключ их расшифровки. Хаб раскатывает только проекты из своей копии конфига, поэтому проект описан на всех машинах, а ограничение задаёт `machines`; после правки списка хаб надо перезапустить. Детали — vault `servers/secret-store.md`.
- **Machine names**: desktop, notebook, archlinux-mkair, archlinux-server, mkair-server-tmn. Hostname mapping: archlinux-desktop→desktop, archlinux-notebook→notebook, archlinux-mkair→archlinux-mkair, archlinux-server→archlinux-server, mkair-server-tmn→mkair-server-tmn (имя = hostname). Notebook SSH-pull by IP `100.89.198.212`, mkair-server-tmn — `100.89.18.223`.
- **Доступ к репо на клиентах**: `dotfiles` и `dsync` публичные → хаб клонит их по https, ключ не нужен. `awgq` приватный → на `mkair-server-tmn` заведён read-only deploy-key `~/.ssh/id_ed25519_github` (только репо awgq). `passstore` на tmn не раскатывается.
- **Source**: `~/projects/dsync`; build: `cargo build --release`, deploy binary to `~/.local/bin/dsync` (client) / `dsync-hub` (server)
- **Note**: binary is a single ~18MB ELF with rustls (no cert verification)
- **Секреты**: per-machine токен хаба — sidecar `~/.config/dsync/dsync/tokens.toml` (0600, chezmoi-ignored, в git не попадает). Новой машине его надо завести вручную (`[hub_connect] token = "…"` из `[hub] tokens` на сервере), иначе хаб отвергнет запросы и машина будет «offline».

### Dotfiles: no `chezmoi edit` needed (auto-capture)
- Любую правку живого файла (~/.zshrc, ~/.config/...) или исходника в
  `~/dotfiles` можно делать напрямую (nvim, bash, sed) — `dsync` сам забирает
  её в репозиторий при каждом `dsync push` (сравнение sha256 по
  `~/.local/share/dsync/capture-state.json`, погнал `chezmoi re-add`; правки
  исходников применяются локально через `chezmoi apply --force`).
- nvim-хук `~/.config/nvim/lua/custom/plugins/dsync-capture.lua` делает это
  мгновенно на каждое `:w` (вызов `dsync capture <path>`). Отключить:
  `let g:dsync_capture_enabled = v:false`.
- Не захватываются: файлы с исходником `.tmpl` (правь шаблон), сгенерированные
  темы/`.desktop`, `~/Pictures`, вложенные git-репо и не-managed файлы.
- **Грабли (2026-11-03): автозахват + генерируемые файлы = застрявший rebase.**
  `~/.config/starship.toml` и `~/.config/niri/noctalia.kdl` пишет сама Noctalia
  под локальную палитру, но оба лежат в chezmoi как обычные файлы. Машины
  перегенерируют их по-разному → `dsync push` коммитит это в репо → на
  `git pull --rebase` конфликтуют строки цветов. 01.11.2026 так встал rebase на
  mkair: `dotfiles: pull FAILED (unmerged files)` **двое суток**, а поскольку
  `chezmoi apply` у dsync живёт в `post_pull`, на машину не приезжало вообще
  ничего (ни плагины, ни скрипты, ни аккаунты) — при живом хабе и живом GitHub.
  Лечение: `[capture] exclude` в `dot_config/dsync/dsync/config.toml.tmpl`.
  Диагностика застревания: `dsync status` → `dotfiles: pull FAILED (exit=128)`,
  затем `cd ~/dotfiles && git status` (ищи `interactive rebase in progress`).
  Чинится: `git rebase --abort` (или разрешить конфликт → `git add` →
  `git rebase --continue`), после чего hub сам догонит за один цикл.

### Синхронизация состояния: tmux + сессии opencode
- Управляется секцией `[state]` в конфиге (chezmoi-шаблон) и работает
  автоматически в `dsync push`/`pull`/`watch` — через хаб (сообщения
  `state_push`/`state_pull`, хранилище `~/.local/share/dsync-hub/state/`).
- **tmux**: у каждой машины **свой** элемент состояния (ключ = имя машины),
  синхронизируется последний снапшот tmux-resurrect
  (`~/.local/share/tmux/resurrect/`). Машина пишет и применяет только свою
  раскладку; `tmux_restore = false` в конфиге флота — восстановление вручную
  `prefix + Ctrl-r`.
- **Грабли (разобрано 2026-11-21): общий tmux-элемент = «моросит tmux».**
  Раньше все машины писали один элемент с ключом `latest`, а хаб сравнивал
  версии по хешу содержимого как по времени: побеждала раскладка с численно
  большим хешем, независимо от свежести. Каждый push `mkair-server-tmn` с
  новым хешем перезаписывал элемент, ноутбук его забирал, клал в свой
  resurrect-каталог, переставлял `last`-симлинк и (при `tmux_restore = true`)
  запускал `tmux-resurrect restore` в живом tmux: удалённые/перемещённые окна
  возвращались, фокус прыгал в чужую сессию, а `continuum` при старте поднимал
  чужую раскладку. Теперь ключ элемента — имя машины, чужие снапшоты не
  применяются, а хаб отдаёт машине её собственный (бэкап на случай
  переустановки). Хаб также отбрасывает старые пуши с ключом `latest`.
- **Грабли (разобрано 2026-10-01)**: `tmux-continuum` в `.tmux.conf` обязан
  объявляться ПОСЛЕ `tmux-dotbar`. Загрузчик dotbar в конце перезаписывает
  `status-right`/`status-left` и затирает интерполяцию `#(continuum_save.sh)`,
  без которой автосейв continuum молча не работает: каталог
  `~/.local/share/tmux/resurrect/` не создаётся, и после ребута tmux пишет
  «Tmux resurrect file not found!». Проверка: `tmux show-options -g status-right`
  должен содержать `continuum_save.sh`.
- **dsync**: `collect_tmux` сам создаёт каталог снапшотов и сравнивает хеш
  раскладки через `has_exact` (точное равенство). Раньше сравнение было `>=`
  по числовому хешу — новый хеш меньше старого «залипал» в индексе, и tmux
  больше не пушился (хаб не получал снапшот вообще).
- **opencode**: синхронизируются сессии по всем `[projects.*]` (можно сузить:
  `[state.opencode] projects = ["~/projects/…"]`). На машине-источнике —
  `session list --format json` → `session export` изменившихся; на других —
  `session import`. Экспорт идёт с `--standalone` (в V2 экспорт через общий
  сервис недетерминированно обрезается — баг CLI).
  `projects = []` — **канал выключен целиком** (ни экспорта, ни применения).
- Локальный индекс `~/.local/share/dsync/state.json`: `seq`, `items`,
  `failures`, `dead`. Пулл идёт **страницами** (`max_bytes`/`next_seq`/
  `has_more`) и только по нужным каналам; уже применённое пропускается, поэтому
  ретрай не дёргает `tmux-resurrect restore` повторно. Сбойный элемент после
  `[state] retry_limit` (3) попыток уходит в **dead-letter** и не блокирует
  канал: `dsync state list`, `dsync state retry [channel:key]`.
- **opencode нужен V2** (`@opencode/cli` → `~/.opencode/bin/opencode`), иначе
  сессии не синкаются (tmux при этом работает). `dsync doctor` это проверяет.
- **Пуллы хаба change-driven** (`[hub] pull_only_on_change`, `deployed.json`):
  SSH-пулл и `post_pull` выполняются только когда `commit_hash` проекта
  изменился; офлайн-машины (`last_push` старше `offline_skip_after_secs` = 45 мин)
  не дёргаются вовсе, сетевые ошибки не ретраятся. Видно в логе хаба:
  `pull plan from desktop: 2 started, 9 unchanged, 0 offline`.
- **Самообновление**: `[projects.dsync] post_pull = scripts/post-pull.sh` —
  собирает бинарь, обновляет клиент и (на машине с хабом) планирует
  `systemctl --user restart dsync-hub` через `systemd-run --on-active=3`.
- Диагностика: `dsync status` (версия хаба + локальный state: seq/applied/
  failing/dead-letter), `dsync status --json`, `dsync doctor` (дрейф версий,
  размер стейт-стора, tmp-мусор, opencode V1/V2).
- **ENOSPC 28.10.2026**: хаб ловил `No space left on device` при атомарной
  записи → сотни нулевых `*.tmp-*` в `~/.local/share/dsync-hub`. Теперь хаб
  чистит такие файлы при старте; если снова появятся — проверить `df -h /home`.

### How to access Obsidian from any machine
- `obsidian-memory` MCP — reads vault files locally (via Syncthing)
- `obsidian-second-brain` MCP — points to `archlinux-mkair:27123` (running Obsidian with plugins)

## UPS / ИБП на mkair-server-tmn (NUT)
- **Сервер**: `mkair-server-tmn` (Netbird IP: `100.89.18.223`)
- **ИБП**: APC Smart-UPS 1500 (FW 653.19.I), подключён по USB (vendor `051d`, product `0002`)
- **ПО**: NUT 2.8.5 (`pacman -S nut`)
- **Скрипт завершения**: `/usr/local/bin/graceful-shutdown` — останавливает Docker-контейнеры (SIGTERM, 60с), sync, `systemctl poweroff`
- **Логика**: питание пропало → ИБП на батарее → 10 минут (OFFDURATION 600) → graceful-shutdown → poweroff

### Конфиги NUT
| Файл | Описание |
|------|----------|
| `/etc/nut/nut.conf` | `MODE=standalone` |
| `/etc/nut/ups.conf` | `[apc-ups]`, driver=`usbhid-ups`, port=`auto` |
| `/etc/nut/upsmon.conf` | `MONITOR apc-ups@localhost 1 monuser nutmon master`, `OFFDURATION 600`, `SHUTDOWNCMD "/usr/local/bin/graceful-shutdown"` |
| `/etc/nut/upsd.conf` | `LISTEN 127.0.0.1 3493` |
| `/etc/nut/upsd.users` | пользователь `monuser` |
| `/etc/udev/rules.d/99-nut-usbups.rules` | доступ к USB для группы `nut` |

### Сервисы (systemd)
```
nut-driver@apc-ups.service   enabled + active
nut-server.service           enabled + active
nut-monitor.service          enabled + active
```

### Проверка
```bash
ssh mkair-server-tmn "upsc apc-ups"           # статус ИБП
ssh mkair-server-tmn "upsc apc-ups ups.status"  # OL = от сети, OB = батарея
ssh mkair-server-tmn "upsc apc-ups battery.charge"  # процент заряда
ssh mkair-server-tmn "journalctl -u nut-monitor -f"  # лог upsmon
```

## Запись экрана / скриншоты (niri)
- **Основной путь записи** (с 2026-10-16; свой скрипт `screenrec-toggle.sh` удалён — был «визуально странный»):
  - **`Alt+Z`** — оверлей **gpu-screen-recorder-ui** (ShadowPlay-style). Пакет `gpu-screen-recorder-ui`,
    автозапуск `~/.config/autostart/gpu-screen-recorder-ui.desktop` → юнит
    `app-gpu\x2dscreen\x2drecorder\x2dui@autostart.service`, демон `gsr-ui launch-daemon`.
    Источники: монитор, `region`, **`portal`** (= диалог выбора окна/монитора), камеры; плюс replay-буфер,
    качество, хоткеи, настройки. Клавиши ловит сам через evdev (`/dev/input`, пользователь в группе `input`),
    поддержка композитора не нужна; работает через XWayland (`xwayland-satellite`).
    CLI (для биндов): `gsr-ui-cli toggle-show|toggle-record|toggle-record-window|toggle-record-region|
    toggle-pause|toggle-replay|replay-save|take-screenshot{,-region,-window}|status`.
    **Грабли**: портал ScreenCast демон проверяет только на старте — если он стартовал до установки
    `xdg-desktop-portal-gnome`, захват окна не работает; лечится
    `systemctl --user restart "app-gpu\x2dscreen\x2drecorder\x2dui@autostart.service"`.
  - **Виджет Noctalia «Screen Recorder»** — официальный плагин `screen-recorder` (v1.3.7, включён, стоит
    в правом блоке бара: `bar.widgets.right[].id = plugin:screen-recorder`): левый клик — старт/стоп,
    правый — настройки (`videoSource=portal` по умолчанию, fps, кодек, качество, аудио, replay,
    `restorePortalSession`, папка вывода), плюс виджет в Control Center. IPC:
    `noctalia msg plugin <author/plugin:entry> plugin:screen-recorder <event>`
    (toggle/start/stop/toggleReplay/saveReplay). **Не держать одновременно с gsr-ui**: оба запускают свой
    `gpu-screen-recorder`.
- **Запись отдельного ОКНА (например, окна VM)**: на Wayland и gsr, и плагин умеют это только через портал
  (`-w portal`), нужен `xdg-desktop-portal-gnome` (niri отдаёт окна в диалог портала; в
  `~/.config/xdg-desktop-portal/portals.conf` — `default=gnome` + gtk для Access/Notification/FileChooser).
  Поток приходит по PipeWire, размер кадра = размер окна.
  **Грабли (2026-10-16)**: gsr запрашивает `types=7` (монитор+окно+виртуальный), а niri реализует только
  `RecordMonitor`/`RecordWindow` (нет `RecordVirtual`), и «Virtual Monitor» в диалоге выбирается
  автоматически, т.к. niri отдаёт DisplayConfig без актуальной конфигурации
  (`Monitor 'Built-in display' has no configuration which is-current!`). При выборе этого пункта Start
  падает: `Unknown method 'RecordVirtual'`. Окно надо выбирать в разделе «Окна»/«Windows».
  Повторно то же окно без диалога: включить `restorePortalSession` / `-restore-portal-session yes` —
  gsr переиспользует restore-token `~/.config/gpu-screen-recorder/restore_token` (окно сопоставляется
  по app-id+title). Проверка в логе: `pipewire negotiation finished`.
- **Альтернативы с выбором источника**: `kooha` (extra, GTK4/libadwaita + портал, движок GStreamer),
  `gpu-screen-recorder-gtk` (AUR, GTK-фронтенд к тому же gsr), OBS Studio (`Mod+Shift+O`).
- **Возможные плюшки**: виджеты бара Noctalia `PrivacyWidget` (индикатор screen-sharing/mic/camera) и
  `CustomButtonWidget`; niri window-rule `match is-window-cast-target=true` с красным focus-ring
  (подсветка записываемого окна); пакет `gpu-screen-recorder-notification` (`gsr-notify`).
- **Куда пишет**: видео → `~/Videos/` (у Noctalia-плагина — папка из его настроек), replay-клипы;
  OBS Studio (32.2.2) установлен. Скриншоты: `Mod+Shift+S` — область в файл+буфер
  (`~/.config/scripts/screenshot_region_clipboard.sh`); у Noctalia свои — `noctalia msg screenshot-region`,
  `screenshot-fullscreen`, `screenshot-annotate`.

## Крышка ноутбука (archlinux-notebook)
- **Поведение**: крышка закрыта + зарядка (или внешний монитор) → система работает, встроенная
  матрица гаснет; крышка закрыта + батарея → сон (logind).
- **logind**: `/etc/systemd/logind.conf.d/10-lid.conf` — `HandleLidSwitch=suspend`,
  `HandleLidSwitchExternalPower=ignore`, `HandleLidSwitchDocked=ignore`. Файл в dotfiles НЕ лежит
  (ставится руками с sudo).
  **Применять только `sudo systemctl reload systemd-logind`** — юнит `Type=notify-reload`, reload =
  SIGHUP, logind просто перечитывает конфиг (сессии/seat не трогает).
  **`restart` НЕЛЬЗЯ**: 2026-10-12 после `systemctl restart systemd-logind` живая сессия niri
  (запуск через lemurs) потеряла seat/DRM и сложилась в чёрный экран с TTY; при жёстком сбросе
  ext4 потеряла незафлашенный конфиг (файл остался 0 байт — проверять размер после установки!).
- **Матрица**: user-сервис `lid-display.service` (`~/.local/bin/lid-display`, оба файла в dotfiles,
  `WantedBy=graphical-session.target`). Слушает D-Bus logind (`LidClosed` + `PrepareForSleep`) и
  дёргает `niri msg output <выход> off/on`; внутренний выход ищет сам (`eDP*/LVDS*/DSI*`).
  Опции в юните: `LID_OUTPUT=eDP-1`, `LID_LOCK=1` (блокировать сессию при закрытии крышки — по
  умолчанию нет).
- **Грабли**: udev-правилом не сделать — `SW_LID` не генерирует uevent (в input core его нет),
  крышку обрабатывает только logind. `LidClosed` эмитится всегда, независимо от `HandleLidSwitch`;
  `OnExternalPower` изменений не эмитит, поэтому питание читается в момент события.
- Проверка: `systemctl --user status lid-display`, `journalctl --user -u lid-display -f`,
  `busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager LidClosed`;
  после reload у logind должно быть `HandleLidSwitch=suspend`, `HandleLidSwitchExternalPower=ignore`,
  `HandleLidSwitchDocked=ignore` (в журнале — `systemd-logind: Config file reloaded.`).

## Крышка нетбука debian-server (камера-коробка, 2026-11-18)
- **Железо**: HP Mini 110-3100 (Atom + NM10), Debian 12 i386, headless. Стоит как камера-сервер,
  крышку закрывают — машина должна продолжать писать.
- `/etc/systemd/logind.conf.d/10-lid.conf`: `HandleLidSwitch=ignore`,
  `HandleLidSwitchExternalPower=ignore`, `HandleLidSwitchDocked=ignore` (по умолчанию был `suspend`).
- **Грабли (важно, отличается от archlinux):** на systemd **252** (Debian 12) у `systemd-logind`
  нет `ExecReload` → `systemctl reload systemd-logind` отвечает
  `Job type reload is not applicable`. Применять так: **`systemctl kill -s HUP systemd-logind`** —
  logind сам перечитывает конфиг, сессии не рвутся (обошлось без restart, который здесь не нужен).
  На archlinux (systemd 254+) работает обычный `reload` (см. раздел про archlinux-notebook выше).
- Проверка применённого: `busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
  org.freedesktop.login1.Manager HandleLidSwitch HandleLidSwitchExternalPower HandleLidSwitchDocked`
  → три `s "ignore"`.
- **Подсветка матрицы**: `/usr/local/bin/lid-backlight` + `lid-backlight.service` (root, автозапуск):
  опрашивает `/proc/acpi/button/lid/LID/state` каждые 2 с, при `closed` пишет `0` в
  `/sys/class/backlight/acpi_video0/brightness`, при `open` возвращает прежнюю яркость
  (`logger -t lid-backlight`). Закрытый LCD с включённой подсветкой = лишний нагрев и свет.
  udev-правилом не сделать: `SW_LID` uevent не генерирует.
- **Батарея BAT0 мертва** (`capacity 0`, `Not charging`): любой чих по питанию = мгновенное
  выключение (это и был инцидент 18.11). Заменить батарейку HP Mini 110 или поставить UPS —
  для этой коробки батарея и есть её UPS.
- **Автозапуск после включения (проверено ребутом 18.11, 14:26):** всё стартует без логина —
  `camera.service`, `camera-upload.timer`, `camera-stall-guard.timer`, `netbird`, `ssh`,
  `lid-backlight.service` (`systemctl is-enabled` → `enabled`). `~1.5 мин` от подачи питания до записи.
  `camera-upload.service` дополнительно получил `ExecStartPre=/usr/local/lib/antix-camera/wait-clock.sh`
  и `After/Wants=time-sync.target`: после обрыва питания RTC уезжает в дефолт, и без этого сегменты
  уехали бы в `Камера/2026/04/28`.
- **Консоль**: автологин на tty1 — `/etc/systemd/system/getty@tty1.service.d/autologin.conf`
  (`agetty --autologin mflkee`), из `~/.profile` вызывается `/usr/local/bin/camera-status`
  (время, uptime, `camera.service`, спул, последняя загрузка, netbird, ссылка HLS).
  Проверка: `loginctl list-sessions` → `mflkee seat0 tty1`.

## NetBird MCP (machine management)
- Opencode has a built-in NetBird MCP tool (`netbird` MCP server).
- Requires `NETBIRD_API_KEY` env var (personal access token from NetBird dashboard).
- Available tools: `list-peers`, `get-peer`, `get-peer-by-ip`, `rename-peer`.
- **Secrets**: `NETBIRD_API_KEY` stored in `~/.config/zsh/secrets.zsh` (encrypted via chezmoi+age).
  Source before starting opencode: `source ~/.config/zsh/secrets.zsh`

## AmneziaWG / awgq (терминальный VPN-клиент)
- **`awgq`** — Python CLI/TUI (`~/projects/awgq`, symlink `~/.local/bin/awgq -> ~/projects/awgq/awgq.sh`, venv в `~/projects/awgq/.venv`). Раскатывается через dsync на весь флот; mesh = **NetBird**, `wt0`/table `7120` (Tailscale удалён со всех машин).
- Конфиги VPN: `/etc/amnezia/amneziawg/configs/` (активный — симлинк `/etc/amnezia/amneziawg/wg0.conf`). Конфиг awgq: `~/.config/awgq/config.yaml` (в chezmoi).
- **Команды**: `awgq on/off/toggle/restart` (systemd `awg-quick@wg0.service` + netbird-fix), `awgq config <имя>`, `awgq status`, `awgq netbird fix`, `awgq tui`. zsh-обёртка: `~/.config/zsh/functions/awg.zsh`.
- **Скорость/грабли (2026-10-06)**: `awgq on/off` — ~1 c (`VPNManager.wait_ready()` ждёт «юнит active + IPv4 на iface» вместо `sleep(2/5)`; `netbird status` (~1.4 c) в `status()` заменён чтением IP с интерфейса). В `netbird_manager.fix_routes()` **нельзя удалять ip-правила по одному префу**: `awg-quick` занимает низкие pref (`99/100`), которые пересекаются с legacy-списком `old_rule_prefs` (там есть `100`) — иначе сносится VPN-правило `suppress_prefixlength`, юнит остаётся `active`, а трафик идёт мимо wg0. Есть guard `_is_vpn_rule()`. Проверка: `ip route get 8.8.8.8` → `dev wg0 table 51820`, `ip route get 100.89.126.211` → `dev wt0 table 7120`.
- **Веб-панель** `awgq web` (Next.js + shadcn, `~/projects/awgq/web`): локальный сервер на `http://127.0.0.1:3131` — тумблер VPN, проверки (IP/гео/YouTube/ping/DNS/скорость), конфиги (добавить/переключить/удалить), автопоиск рабочего конфига с автоотключением. `awgq web` (= `up`) один раз спросит sudo, поставит правило `/etc/sudoers.d/awgq` (passwordless `ln -sf`/`cp`/`rm` строго в каталоге конфигов + `ip`/`systemctl`), поднимет сервер и включит systemd-user сервис `awgq-web.service` в автозапуск. Режимы: `up | run | install-service | down | status | logs`.
- **Раскатка на флот**: репозиторий `awgq` — явный проект dsync (`[projects.awgq]`), хаб клонит/пулит его на все машины; `post_pull = scripts/awgq-post-pull.sh` (создаёт venv, symlink `~/.local/bin/awgq`, ставит web-зависимости). После первого pull на машине — `awgq web up` (один раз).
- **Критично**: один конфиг = один ключ = **одно активное устройство одновременно** (у провайдера лимит до 5 устройств, но шарение одного ключа ведёт к «качелям»/лагам по всей сети). Для каждого устройства — свой конфиг/ключ. После разбора 2026-09-24: VPN на ноутах выключен (`disabled`), дом работает на Keenetic.
- **Пакеты**: `amneziawg-linux` (модуль ядра), `amneziawg-tools` (`awg-quick`), `amneziawg-go` (userspace, опционально). Нужен `openresolv` (иначе `resolvconf: command not found`).

## dsync web panel

- Локальная панель флота: `~/projects/dsync/web` (Next.js + BFF над `dsync`),
  `http://127.0.0.1:3133` (3131/3132 заняты awgq-web).
- Автозапуск: user-юнит `dsync-web.service` (в dotfiles), включается
  `run_onchange_after_enable-dsync-web.sh` на archlinux-notebook; linger уже
  включён. Логи: `journalctl --user -u dsync-web`.
- После обновления исходников панели: `cd ~/projects/dsync/web && pnpm build`
  и `systemctl --user restart dsync-web`.

## netbird-guard — самовосстановление mesh-интерфейса

- **Симптом (2026-11-27)**: `netbird status` показывает `Connected` и NetBird IP,
  но `ip -4 addr show wt0` пуст. При включённом AmneziaWG (full) маршрут к
  `100.89.0.0/16` уходит в `wg0`, и хаб/машины «недоступны» (SSH/ping таймаут),
  хотя сервер жив. `netbird up` отвечает `Already connected` и не помогает —
  нужен полный `netbird down && netbird up` (без sudo, сокет демона доступен
  пользователю), затем при необходимости `awgq netbird fix`.
- **Автоматика**: `~/.local/bin/netbird-guard` + user-таймер
  `netbird-guard.timer` (каждые 2 минуты, `OnBootSec=1min`; linger включён).
  Скрипт: нет IPv4 на `wt0` → `netbird down/up`, ждёт адрес до 30 с, проверяет
  `ip route get 100.89.126.211`; если маршрут не через `wt0` — запускает
  `awgq netbird fix`. Логи: `journalctl --user -u netbird-guard`.
- Файлы в chezmoi: `dot_local/bin/executable_netbird-guard`,
  `dot_config/systemd/user/netbird-guard.{service,timer}`; таймер включается
  автоматически `run_onchange_after_enable-netbird-guard.sh` при `chezmoi apply`
  (там, где есть `netbird`). Ручная проверка:
  `systemctl --user enable --now netbird-guard.timer`.
- Проверка: `systemctl --user list-timers netbird-guard.timer`,
  `ip -4 -o addr show dev wt0`, `awgq status` → `Mesh (NETBIRD): ON`.

## polkit-агент (иначе pkexec = exit 127)
- **Симптом**: GUI-установщик (`ArtCraft Launcher`, обновляторы, монтирование) падает с
  `the system installer stopped with error 127 (usually refused permission or no polkit authentication agent)`.
  Это код возврата **pkexec**: агента авторизации в сессии нет. Проверка: `pkexec /usr/bin/true` →
  `Error creating textual authentication agent … exit=127`.
- **Фикс на флоте**: `~/.local/bin/polkit-agent-ensure`, вызывается из
  `~/.config/niri/config.kdl` (`spawn-sh-at-startup`). Логика: есть Noctalia → выставляет
  `shell.polkit_agent = true` (её встроенный агент; состояние в `~/.local/state/noctalia/settings.toml`,
  машина-локальное, переживает ребут); нет Noctalia (mkair-server-tmn) → поднимает
  `polkit-gnome-authentication-agent-1`. Проверка: `journalctl --user -u noctalia-shell | grep -i polkit`
  → `registered Polkit authentication agent`, либо `pkexec /usr/bin/id -u` → `0`.
- **Ручное включение**: `noctalia msg config-set shell.polkit_agent true`
  (ночью/по ssh нужны `XDG_RUNTIME_DIR`, `WAYLAND_DISPLAY`, `NIRI_SOCKET` из сессии).

## ArtCraft (Storyteller) — репозиторий, приложения, дефолты
- **Репозиторий**: pacman-репо `artcraft` (`getartcraft.com`), ключ `2B76741B…B9D7C3ED`,
  `/etc/pacman.d/artcraft.conf`, `Include` в `pacman.conf`. Настраивается идемпотентно:
  `artcraft-setup` (повторный запуск ничего не дублирует; `--no-sync`, `--install-all`, `--install pkg…`).
- **Набор**: 18 пакетов — launcher, `ai.artcraft.app`, anicraft, cadcraft, craft-anything, deckcraft,
  designcraft, effectcraft, figcraft, filmcraft, gridcraft, lightcraft, materialcraft, pdfcraft,
  photocraft, soundcraft, texturecraft, vectorcraft, wordcraft (≈1.45 ГБ загрузки / ≈3.9 ГБ на диске).
  Ставятся системно (`/usr/share/applications`), MimeType уже в пакетах.
- **Дефолты**: `~/.config/scripts/craft-defaults.sh` (`--dry-run`/`--check`). Craft забирает только
  **рабочие** форматы: PSD/Krita/OpenRaster/paintnet→PhotoCraft, RAW+HEIC→LightCraft,
  svg/ai/eps→VectorCraft, docx/odt/rtf/tex→WordCraft, pptx→DeckCraft, xlsx/csv→GridCraft,
  dxf/dwg→CadCraft, 3D→TextureCraft, fla/xfl→AniCraft, свои сессии (x-*craft)→одноимённые.
  **Просмотр обычных файлов — простым просмотрщикам** (массив `SIMPLE` в скрипте):
  png/jpeg/gif/webp/tiff/bmp/avif/qoi→**imv**, pdf→**zathura**, видео и аудио→**mpv**.
  `text/plain`/`text/html`/`text/markdown` не перехватываются (KEEP-цепочка: nvim → readest → nvim).
  Когда просмотрщик не установлен, скрипт пишет `! … не установлен` и оставляет выбор как есть.
  **Второе место, где живут ассоциации — `~/.config/yazi/yazi.toml`** (`[open] prepend_rules`):
  у yazi свои правила, xdg-mime он не спрашивает. Там тоже imv/zathura/mpv (`openers` `imv`,
  `zathura`, `mpv`); правки держать синхронно со скриптом, иначе «в терминале открывается просмотрщик,
  а в yazi — PhotoCraft».
- **Грабли**: `xdg-mime query default` без записи в `mimeapps.list` отдаёт «первое рекомендованное»
  из `mimeinfo.cache` — это не выбор пользователя; скрипт учитывает (проверяет пин в `mimeapps.list`).
- **Состояние флота**: desktop, mkair-server-tmn — репо + все 18 + дефолты; server — только репо
  (headless); mkair, notebook — скрипты и hook уже развёрнуты, установка ждёт sudo-пароль.
- **Нативный Wayland (niri)**: под XWayland у Craft не открываются системные диалоги — в WordCraft
  «молчит» File → Export → PDF. Флотский фикс — `~/.config/environment.d/50-craft-wayland.conf`
  (в chezmoi: `FILMCRAFT_WAYLAND`, `LIGHTCRAFT_WAYLAND`, `DECKCRAFT_WAYLAND`, `SOUNDCRAFT_WAYLAND`,
  `CADCRAFT_WAYLAND`, `WORDCRAFT_WAYLAND` = 1); применяется после перелогина. WordCraft имеет ещё
  свой переключатель `displayServer: wayland`. Детали и статус машин — vault
  `servers/craft-apps-wayland.md`.

