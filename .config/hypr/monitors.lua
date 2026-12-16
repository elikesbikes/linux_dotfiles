-- Scale, resolution and arrangement are set from the monitor panel in the top
-- bar, as are refresh rate and rotation, and saved for each monitor in
-- ~/.local/state/omarchy/monitors/settings. This file is for what the panel
-- doesn't cover, and it loads after Omarchy's defaults. A choice made in the
-- panel still wins for that monitor, unless the panel's choices are switched
-- off below.
--
-- See https://wiki.hypr.land/Configuring/Basics/Monitors/
-- List current monitors and supported resolutions with: hyprctl monitors all

-- Ignore the monitor panel's saved choices, so this file alone sets every
-- monitor, such as to keep the same setup in your dotfiles across machines.
-- The panel's changes then last only until Hyprland reloads. With the panel
-- off, match a monitor by its description rather than the port it's in:
-- hl.monitor({ output = "desc:Dell Inc. DELL U2723QE", mode = "preferred", position = "auto", scale = 1.5 })
-- omarchy_monitor_panel_settings = false

-- Scale every monitor without a choice of its own (Omarchy picks "auto").
-- hl.monitor({ output = "", mode = "preferred", position = "auto", scale = 1.6 })

-- GTK and XWayland scale, a whole number (Omarchy sets 2 until a scale is
-- chosen in the panel, then follows the lowest monitor scale).
-- hl.env("GDK_SCALE", "1")

-- Keep a monitor off, such as the phantom output an Apple 6K XDR can show.
-- hl.monitor({ output = "DP-3", disabled = true })

-- Run a mode the panel doesn't offer: a resolution below 1080p or of another
-- shape, a fast rate at a resolution other than the current one, or a scale
-- outside its presets.
-- hl.monitor({ output = "DP-2", mode = "2560x1440@144", position = "auto", scale = 1.5 })

-- 10-bit color.
-- hl.monitor({ output = "DP-2", mode = "preferred", position = "auto", scale = 1, bitdepth = 10 })

-- Variable refresh rate (0 = off, 1 = always, 2 = fullscreen only, 3 = fullscreen games/video).
-- hl.config({ misc = { vrr = 2 } })

-- Kept from your earlier monitors.lua, which is saved as monitors.lua.bak.1797003250.
local omarchy_gdk_scale = 1
local omarchy_monitor_scale = 1.25

hl.env("GDK_SCALE", tostring(omarchy_gdk_scale))
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = omarchy_monitor_scale })

-- This file is shared by tars and case (~/.config/hypr links into the dotfiles repo on both), so
-- everything about a host's screens is under that host's name below.
local function read_hostname()
  local file = io.open("/etc/hostname", "r")
  if not file then
    return ""
  end

  local name = file:read("l") or ""
  file:close()
  return name
end

local host = read_hostname()

-- One global workspace numbering: the main screen has 1-8, the second screen has 9. Numbers never
-- change. (tars: ultrawide 1-8, Dell 9. case: laptop panel 1-8, any external monitor 9.)
--
-- Omarchy 4.5.0 (2026-11-08) gives every monitor its own block of workspaces (first screen 1-10, second
-- 11-20, see /usr/share/omarchy/default/hypr/monitor-workspaces.lua) and renumbers workspaces while a
-- monitor is off. The owner wants the old behavior (2026-11-09), which takes three overrides:
--   1. here: Omarchy's re-sorting is switched off. Its handlers (Hyprland start, config reload,
--      monitor added/removed) call o.workspaces.reconcile at event time, so a no-op stops them all.
--   2. bindings.lua: Super + 1-0 and the "move workspace to monitor" keys go back to plain Hyprland.
--   3. here: a click or scroll on the bar's workspace numbers only goes to that workspace (below).
-- After every Omarchy update, check that monitor-workspaces.lua still exposes o.workspaces.reconcile
-- and o.workspaces.focus, and that the bar's Workspaces.qml still calls o.workspaces.focus.
o.workspaces.reconcile = function() end

-- The stock bar widget runs o.workspaces.focus(slot, monitor) on a click. Omarchy's version first pulls
-- the workspace onto the monitor whose bar was clicked: 9 counts as the main screen's own there, so a
-- click on 9 in that bar took it off the second screen and left 11 in its place (2026-12-16,
-- linux_dotfiles#25). Here a workspace that exists is shown where it already is, and a new one opens on
-- the monitor whose bar was clicked, unless a rule below gives it to another.
o.workspaces.focus = function(slot, monitor_name)
  local fn = function()
    local monitor = monitor_name and hl.get_monitor(monitor_name) or hl.get_active_monitor()
    if not monitor then
      return
    end

    local id = o.workspaces.workspace_id(monitor, slot)
    if not hl.get_workspace(id) and not monitor.focused then
      hl.dispatch(hl.dsp.focus({ monitor = monitor.name }))
    end
    hl.dispatch(hl.dsp.focus({ workspace = tostring(id) }))
  end
  o.bind_expressions[fn] = "o.workspaces.focus(" .. slot .. (monitor_name and string.format(", %q", monitor_name) or "") .. ")"
  return fn
end

-- Set per host below: the monitor that owns workspace 9 (nil while it is not connected), whether an
-- empty workspace 9 is opened on it when it connects, and (case) how the rule for 9 is written.
local nine_monitor = function() return nil end
local open_empty_nine = false
local set_rule_nine = nil

if host == "tars" then
  -- Stacked layout: Dell U2719DX on top, Gigabyte G34WQC ultrawide on the bottom.
  -- Positions are in logical (post-scale) pixels at scale 1.25:
  --   DP-5 Dell      2560x1440 -> 2048x1152
  --   DP-3 Gigabyte  3440x1440 -> 2752x1152
  -- The Dell is centered horizontally over the wider ultrawide: (2752 - 2048) / 2 = 352.
  local dell = "desc:Dell Inc. DELL U2719DX JTFZ023"
  local ultrawide = "desc:GIGA-BYTE TECHNOLOGY CO. LTD. G34WQC A 23082B002289"

  -- Top: Dell U2719DX, default workspace 9
  hl.monitor({ output = dell, mode = "preferred", position = "352x0", scale = omarchy_monitor_scale })

  -- Bottom: Gigabyte G34WQC ultrawide
  hl.monitor({ output = ultrawide, mode = "preferred", position = "0x1152", scale = omarchy_monitor_scale })

  for workspace = 1, 8 do
    hl.workspace_rule({ workspace = tostring(workspace), monitor = ultrawide })
  end
  hl.workspace_rule({ workspace = "9", monitor = dell, default = true })

  local dell_description = dell:gsub("^desc:", "")

  nine_monitor = function()
    for _, monitor in ipairs(hl.get_monitors()) do
      if monitor.description == dell_description then
        return monitor
      end
    end

    return nil
  end
elseif host == "case" then
  -- ThinkPad: the laptop panel (eDP-1) has 1-8. Workspace 9 belongs to whichever external monitor is
  -- plugged in (2026-12-13), so it works at home (Dell P2722HE) and on any other screen. With no
  -- external monitor, 9 is an ordinary workspace on the panel.
  local panel = "eDP-1"

  for workspace = 1, 8 do
    hl.workspace_rule({ workspace = tostring(workspace), monitor = panel })
  end

  nine_monitor = function()
    local found = nil

    for _, monitor in ipairs(hl.get_monitors()) do
      if not monitor.name:match("^eDP") and not monitor.is_mirror and (not found or monitor.id < found.id) then
        found = monitor
      end
    end

    return found
  end

  -- The external monitor is not known ahead of time, so the rule for 9 is written when one is seen
  -- (hl.workspace_rule also works after the config has loaded; a later call replaces the earlier one).
  local function rule_nine()
    local monitor = nine_monitor()
    if monitor then
      hl.workspace_rule({ workspace = "9", monitor = monitor.name, default = true })
    end
  end

  -- A plugged-in monitor starts on whatever number Hyprland hands it, so 9 is opened there even
  -- when it has no windows yet.
  open_empty_nine = true

  -- On a config reload the monitors are already there; at login they may not be yet.
  pcall(rule_nine)
  hl.on("config.reloaded", rule_nine)
  set_rule_nine = rule_nine
end

-- Workspace 9 goes back to its monitor every time a monitor (re)connects (2026-11-20, linux_dotfiles#25).
--
-- With Omarchy's re-sorting off (above), nothing returns 9 after its monitor drops off: Hyprland parks
-- 9 on the main screen, and when the monitor comes back it opens an empty workspace there instead.
-- On tars this happens when both screens power-cycle (three times in one morning on 2026-11-20); on
-- case every time the external monitor is plugged in.
--
-- The check runs half a second after the event (timer timeout is in milliseconds), because screens
-- can come back one after the other and Hyprland is still placing workspaces in between. It is
-- safe to run any number of times: it does nothing when 9 is already showing on its monitor.
-- It does not undo a move made by hand (Super + Shift + Alt + arrows) until the next reconnect.
local function refocus(window, monitor_name)
  if window and hl.get_window("address:" .. window.address) then
    hl.dispatch(hl.dsp.focus({ window = "address:" .. window.address }))
  elseif monitor_name and hl.get_monitor(monitor_name) then
    hl.dispatch(hl.dsp.focus({ monitor = monitor_name }))
  end
end

local function return_nine()
  local monitor = nine_monitor()
  if not monitor then
    return
  end

  if set_rule_nine then
    set_rule_nine()
  end

  local nine = hl.get_workspace(9)
  local focused = hl.get_active_window()
  local focused_monitor = hl.get_active_monitor()
  local focused_name = focused_monitor and focused_monitor.name

  -- No workspace 9 (it has no windows): nothing to bring back. On case it is opened on the monitor,
  -- unless that monitor already shows a workspace with windows, which is left in view.
  if not nine or not nine.monitor then
    local showing = monitor.active_workspace
    if open_empty_nine and (not showing or (showing.windows or 0) == 0) then
      hl.dispatch(hl.dsp.focus({ monitor = monitor.name }))
      hl.dispatch(hl.dsp.focus({ workspace = "9" }))
      refocus(focused, focused_name)
    end
    return
  end

  local changed = false

  if nine.monitor.name ~= monitor.name then
    hl.dispatch(hl.dsp.workspace.move({ workspace = "9", monitor = monitor.name }))
    changed = true
  end

  -- Read both again: the move changes what each of them reports.
  monitor = nine_monitor()
  nine = hl.get_workspace(9)

  if monitor and nine and nine.monitor and nine.monitor.name == monitor.name
    and (not monitor.active_workspace or monitor.active_workspace.id ~= 9) then
    -- The workspace object itself: Hyprland 0.57.2 rejects the table form { workspace = name }
    -- ("expected a workspace object or selector", tested on case 2026-12-13).
    monitor:set_workspace(nine)
    changed = true
  end

  -- Moving a workspace can take the focus with it; give it back to the window that had it.
  if changed then
    refocus(focused, focused_name)
  end
end

hl.on("monitor.added", function()
  hl.timer(return_nine, { type = "oneshot", timeout = 500 })
end)

-- case: a login with the external monitor already plugged in fires no "monitor added" event.
if open_empty_nine then
  hl.on("hyprland.start", return_nine)
end
