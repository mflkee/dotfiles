--!nonstrict
-- mflkee/keep-awake: кнопка «Не спать» в баре Noctalia.
--
-- Левый клик - переключение режима, правый - краткая сводка, IPC:
--   noctalia msg plugin mflkee/keep-awake:guard focused toggle|on|off|refresh

local COLOR_ON = "primary"
local COLOR_OFF = "on_surface_variant"

local function setting(key, fallback)
  local value = noctalia.getConfig(key)
  if value == nil then
    return fallback
  end
  return value
end

local SHOW_LABEL = setting("show_label", true) ~= false
local REFRESH_MS = math.max(1000, (tonumber(setting("refresh_seconds", 2)) or 2) * 1000)

local CTL = noctalia.expandPath("~/.local/bin/keep-awake-ctl")
if not noctalia.fileExists(CTL) then
  CTL = "keep-awake-ctl"
end

local state = "unknown" -- on | off | busy
local busy = false

local render

render = function()
  if state == "busy" then
    barWidget.setGlyph("loader")
    barWidget.setColor(COLOR_ON)
    barWidget.setGlyphColor(COLOR_ON)
    barWidget.setText("")
  elseif state == "on" then
    barWidget.setGlyph("coffee")
    barWidget.setColor(COLOR_ON)
    barWidget.setGlyphColor(COLOR_ON)
    barWidget.setText(SHOW_LABEL and noctalia.tr("status.on_label") or "")
  else
    barWidget.setGlyph("coffee-off")
    barWidget.setColor(COLOR_OFF)
    barWidget.setGlyphColor(COLOR_OFF)
    barWidget.setText("")
  end

  local isOn = (state == "on")
  barWidget.setTooltip({
    { key = noctalia.tr("tooltip.title"), value = isOn and noctalia.tr("status.on") or noctalia.tr("status.off") },
    { key = noctalia.tr("tooltip.sleep"), value = isOn and noctalia.tr("state.blocked") or noctalia.tr("state.allowed") },
    { key = noctalia.tr("tooltip.idle_lock"), value = isOn and noctalia.tr("state.paused") or noctalia.tr("state.active") },
    { key = noctalia.tr("tooltip.manual_lock"), value = noctalia.tr("state.available") },
    { key = noctalia.tr("tooltip.click"), value = noctalia.tr("tooltip.click_action") },
  })
end

local poll
poll = function()
  if busy then
    return
  end
  noctalia.runAsync(CTL .. " status", function(result)
    if busy then
      return
    end
    local out = (result and result.stdout) or ""
    state = out:find("on", 1, true) and "on" or "off"
    render()
  end)
end

local function isOnStateText()
  if state == "on" then
    return noctalia.tr("notify.on")
  end
  return noctalia.tr("notify.off")
end

local function setPower(on)
  if busy then
    return
  end
  busy = true
  state = "busy"
  render()
  local action = on and "on" or "off"
  noctalia.runAsync(CTL .. " " .. action, function(result)
    busy = false
    local out = (result and result.stdout) or ""
    state = out:find("on", 1, true) and "on" or "off"
    render()
    noctalia.notify(noctalia.tr("notify.title"), isOnStateText())
  end)
end

function toggle()
  setPower(state ~= "on")
end

noctalia.setUpdateInterval(REFRESH_MS)

function update()
  poll()
end

function onClick()
  toggle()
end

function onRightClick()
  poll()
  noctalia.notify(noctalia.tr("notify.title"), isOnStateText())
end

function onIpc(event, _payload)
  if event == "toggle" then
    toggle()
  elseif event == "on" then
    setPower(true)
  elseif event == "off" then
    setPower(false)
  elseif event == "refresh" then
    poll()
  end
end

render()
poll()
