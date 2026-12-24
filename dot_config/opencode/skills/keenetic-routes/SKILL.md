---
name: Keenetic Routes
description: |
  Use when working with Keenetic / Netcraze routers and VPN static routes from
  the keneetic-antifilter repository: pull fresh routes, inspect routers,
  update the antifilter route table on the active VPN interface, roll back
  from a backup. Triggers on: кинетик, keenetic, кинетик-маршруты, маршруты
  для впн, antifilter, antifilter routes, all-ipv4, mflkee38, mflkee-home,
  mkair роутер, netcraze, обнови маршруты на роутере, keenetic routes,
  static routes keenetic, Wireguard маршруты.
---

# Keenetic Routes

Обновление статических IPv4-маршрутов на роутерах Keenetic для VPN
(репозиторий `shlima/keneetic-antifilter`, файлы `routes/all-ipv4-*.bat`).

## Источники правды

- **Роутеры, KeenDNS, модели, VPN-интерфейсы:** заметка vault
  `🖥 servers/routers/index.md` и карточки роутеров рядом. Не выдумывать
  адреса/KeenDNS — при расхождении обновить заметку.
- **Живое состояние:** RCI самого роутера (`/rci/show/version`,
  `/rci/show/interface`, `/rci/ip/route`).
- **Маршруты:** локальный клон `~/tools/keneetic-antifilter`
  (`git pull --ff-only`, файлы `routes/all-ipv4-*.bat`).
- **Пароли:** gopass `router/<имя>` (см. заметки); временно можно
  `KEENETIC_ROUTER_PASSWORD=...`. В git/vault пароли не писать.

## Инструмент

`keenetic-routes` (`~/.local/bin/keenetic-routes`, исходник в dotfiles
`dot_local/bin/executable_keenetic-routes`) — Python 3 stdlib, работает
напрямую через Keenetic RCI (без GUI/десктопа).

```bash
keenetic-routes list                      # таблица роутеров из конфига
keenetic-routes status mflkee38           # модель, VPN up, число маршрутов
keenetic-routes update mflkee38 --dry-run # план без изменений
keenetic-routes update mflkee38           # git pull + обновление на активном VPN
keenetic-routes update mflkee-home --no-pull
keenetic-routes restore mflkee38 ~/.local/state/keenetic-routes/mflkee38-*.json
```

Алиасы: `mflkee38` / `giga` — Keenetic Giga (`mflkee.keenetic.link`);
`mflkee-home` / `home` / `hero` — Hero 4G (`mflkee-home.crazedns.ru`);
`mkair` / `office` — офисный Speedster (`mkair.crazedns.ru`);
`netcraze-17` — Netcraze Speedster (`netcraze-17.crazedns.ru`).

## Что делает `update`

1. `git -C ~/tools/keneetic-antifilter pull --ff-only` (если нет
   `--no-pull`; при отсутствии клона клонирует репо).
2. Парсит все `routes/all-ipv4-*.bat` (лимит Keenetic — 1024 строки на файл;
   репо режет сам), считает уникальные маршруты и сервисы.
3. Аутентифицируется в RCI (challenge → `md5`/`sha256`), читает
   `/rci/ip/route` и `/rci/show/interface`.
4. Определяет **активный VPN-интерфейс**:
   - явно `--interface`, иначе
   - по большинству существующих маршрутов с комментариями из репо, иначе
   - единственный `up`-интерфейс типа Wireguard/OpenVPN/L2TP/…;
     при неоднозначности останавливается и просит `--interface`.
5. Сохраняет полный бэкап `/rci/ip/route` в
   `~/.local/state/keenetic-routes/<router>-<timestamp>.json` (0600).
6. Удаляет **только маршруты целевого интерфейса** (batch
   `{"ip":{"route":{"index":...,"no":true}}}`), не трогая другие интерфейсы.
7. Импортирует все `.bat` через `ip/route/import` (FUI-загрузка файла:
   `POST /fui` multipart `port` + `Filedata`), затем
   `system.configuration.save`.
8. Сверяет фактические маршруты на интерфейсе с уникальным набором из файлов
   (учитывая, что `/32` Keenetic хранит как `host`, а дубли в `.bat`
   схлопывает; например 716 строк → 703 уникальных). При расхождении —
   ошибка и команда отката из бэкапа.

`--dry-run` показывает роутер, интерфейс, текущее/ожидаемое количество и
бэкап, но ничего не меняет.

## Грабли (проверено 2026-12-24)

- **Статические маршруты Keenetic — это `/rci/ip/route`**, а не
  `/rci/ip/static` (последний пуст). Чтение: `GET /rci/ip/route` или
  `show.sc.ip.route`; запись — batch `POST /rci/` с
  `[{"ip":{"route":{...}}}, {"system":{"configuration":{"save":{}}}}]`.
- **Импорт:**

  ```text
  POST /rci/ip/route/import  {"interface":"Wireguard0","save":""}
    → {"port":{"port":"..."}, "continued":true}
  POST /fui  multipart: port=<port>, Filedata=@file
  GET  /rci/ip/route/import  (poll, пока не придёт status/404)
  ```

  Ответ: `routes imported: N.`; после импорта полезно явно сохранить конфиг.
- **Дубли в `.bat`:** в `all-ipv4-aa.bat` бывают повторяющиеся `network/mask`
  (например youtube); роутер их схлопывает. Проверять надо уникальные
  `network/mask` + `host`, а не строки.
- **`mflkee.keenetic.link`:** локальный DNS отдаёт только AAAA, IPv4 нет.
  Скрипт сам спрашивает DoH (`cloudflare-dns.com`/`dns.google`) и
  подставляет IPv4, сохраняя SNI/Host как `mflkee.keenetic.link`.
- **`192.168.1.1` у всех свой:** домашний Hero 4G, офисный mkair Speedster и
  Giga (в другой сети) используют одинаковый LAN IP. Не путать: ориентир —
  KeenDNS/контейнер Zen, а для локального доступа `--url http://192.168.1.1`.
- **Несколько VPN up (офис mkair):** там одновременно L2TP0 и Wireguard0;
  антифильтр-маршруты исторически на Wireguard0. Автовыбор идёт по
  большинству антифильтр-маршрутов; сомневаешься — `--dry-run` и/или
  `--interface`.
- **Веб-панель/пароли:** они лежат в Zen (saved logins) и gopass; если
  `gopass` не разблокирован (pinentry), `status/update` упадут с подсказкой.
  Не блокировать сессию pinentry: либо разблокировать gopass в терминале,
  либо разово `KEENETIC_ROUTER_PASSWORD`.

## Безопасность и отчёт

- Всегда сначала `status` (read-only) и `--dry-run`, затем `update`.
- Мутацию подтверждать у пользователя, если он не попросил явно
  «обнови маршруты».
- После обновления сообщить: роутер, интерфейс VPN, сколько маршрутов было /
  стало, расхождения, путь бэкапа. Обновить заметку роутера, если изменились
  VPN-интерфейс/количество/состояние.
- Откат: `keenetic-routes restore <router> <backup.json>`.
