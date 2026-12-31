# mflkee/keep-awake — кнопка запрета автоблокировки и сна в баре Noctalia v5 (значок замка)

Иконка в баре: **открытый замок** (яркий, цвет primary) = режим включён (ноутбук сам не блокируется и не спит), **закрытый замок** (приглушённый) = выключен. Никакого кофе в иконке, чтобы не путать со штатным переключателем caffeine Noctalia.

Переключатель режима «Не спать» для ноутбука под учебный стенд АСУТП (VM с SoftPLC, которым мешают сон/блокировки ноутбука):

- **Включено (яркая кофейная чашка + «Не спать»)**:
  - `swayidle.service` остановлен → нет автоблокировки экрана через `gtklock` через 10 минут простоя и нет блокировки хуком `before-sleep`;
  - запущен transient systemd user-сервис `keep-awake-inhibit.service` с `systemd-inhibit --what=sleep:handle-lid-switch --mode=block` → ноутбук не уходит в системный сон ни от таймера, ни при закрытии крышки (даже на батарее).
  - Ручная блокировка экрана (кнопка в меню `session` или хоткей `gtklock-lock`) **остаётся рабочей** в обоих режимах.
- **Выключено (приглушённая `coffee-off`)**: обычное управление питанием, `swayidle.service` снова запущен (блокировка через 10 минут), ингибитор сна снят.

## Управление

- Левый клик по иконке — переключить режим.
- Правый клик — всплывающее уведомление с текущим режимом.
- IPC из командной строки:
  ```bash
  noctalia msg plugin mflkee/keep-awake:guard focused toggle
  noctalia msg plugin mflkee/keep-awake:guard focused on
  noctalia msg plugin mflkee/keep-awake:guard focused off
  ```
- Скрипт-хелпер напрямую: `~/.local/bin/keep-awake-ctl {on|off|toggle|status}`.

## Хранение в dotfiles

Живут в `dot_local/share/noctalia/plugins/keep-awake/` и `dot_local/bin/executable_keep-awake-ctl`. После перезагрузки ноутбука режим сбрасывается в OFF (transient unit исчезает, `swayidle.service` включён по автозапуску).
