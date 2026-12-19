--[[
  pelican_bike -- entity definition (returned as a table)

  A rideable pelican riding a bicycle.  Works on its own: it only uses core
  Luanti APIs, so it runs on the official subgames (Minetest Game, Development
  Test) without depending on any third-party mod.

  Animation timeline baked into models/pelican_bike.b3d (single B3D track):
      [ 0..32] idle   frames  0..32   loop, neutral at both ends
      [32..80] ride   frames 32..80   loop, 1 crank rev + 2 wheel revs (48 keys)
      [80..98] ring   frames 80..98   one-shot "ding ding" hop, neutral at both ends
]]

local S = minetest.get_translator("pelican_bike")

-- Luanti 5.11+ lets S("template @1", value) fill numbered placeholders after the
-- client has translated the template.  If the running engine rejects extra
-- arguments (older clients), fall back to filling them in by hand.
local TRANSLATE_ARGS = (function()
	local ok, probe = pcall(S, "@1", "x")
	return ok and type(probe) == "string" and probe:find("x", 1, true) ~= nil
		and probe:find("@1", 1, true) == nil
end)()
local function T(str, ...)
	if TRANSLATE_ARGS then
		return S(str, ...)
	end
	local args = { ... }
	return (S(str):gsub("@(%d)", function(d)
		local v = args[tonumber(d)]
		return v ~= nil and tostring(v) or ("@" .. d)
	end))
end

-- ------------------------------------------------------------ tunables ----

local IDLE_RANGE = { x = 0, y = 32 }
local RIDE_RANGE = { x = 32, y = 80 }
local RING_RANGE = { x = 80, y = 98 }
local IDLE_FPS = 10
local RING_FPS = 36
local RING_TIME = (RING_RANGE.y - RING_RANGE.x) / RING_FPS -- 0.5 s

-- One ride loop = 1 crank revolution = 2 wheel revolutions.
local WHEEL_RADIUS = 0.34
local RIDE_DISTANCE = 2 * (2 * math.pi * WHEEL_RADIUS)      -- metres per loop (~4.27 m)
local RIDE_FPS_PER_MS = (RIDE_RANGE.y - RIDE_RANGE.x) / RIDE_DISTANCE -- fps per (m/s) ~ 3.75

local MAX_SPEED = tonumber(minetest.settings:get("pelican_bike_max_speed")) or 6.5
local REVERSE_SPEED = 1.5
local ACCEL = 5.4
local BRAKE = 8.0
local COAST = 1.1
local TURN_RATE = 2.8
local HOP_VELOCITY = 5.0
local HOP_COOLDOWN = 0.65
-- Lua entities do NOT get gravity from the engine unless a downward
-- acceleration is set, which is why the bike used to hover in mid-air.
local GRAVITY = tonumber(minetest.settings:get("movement_gravity")) or 9.81
local MOUNT_GRACE = 0.35    -- seconds after mounting before [Shift] can dismount
local PARTICLES = minetest.settings:get_bool("pelican_bike_particles", true)

-- On-screen touch control pad.  Luanti has no API for a mod to add native touch
-- buttons, so the pad is drawn as a transparent formspec overlay with big
-- clickable buttons; its input is merged into the normal driving controls.
local PAD_FORMNAME = "pelican_bike:pad"
local TOUCH_PAD = minetest.settings:get_bool("pelican_bike_touch_pad", false)
local STEER_TAP = 1.2        -- seconds one tap on a turn button keeps steering
local STEER_TAP_MAX = 3.0    -- repeated taps extend the turn up to this cap
local SHOWCASE_EVERY = 6.5   -- standing/parked pelican shows the wing-flap pose this often
local pad_bikes = {}         -- driver name -> live luaentity driving a bike

-- ------------------------------------------------------------- helpers ----

local hud_by_player = {}

local function zero_eye()
	return { x = 0, y = 0, z = 0 }
end

local function remove_hud(player)
	local name = player:get_player_name()
	local h = hud_by_player[name]
	if h then
		hud_by_player[name] = nil
		if h.speed then player:hud_remove(h.speed) end
		if h.hint then player:hud_remove(h.hint) end
		if h.hint2 then player:hud_remove(h.hint2) end
	end
end

-- Does this client use on-screen touch controls? (Android and similar; 5.9+)
local function has_touch_controls(player)
	if not minetest.get_player_window_information then
		return false
	end
	local ok, info = pcall(minetest.get_player_window_information, player:get_player_name())
	return ok and info and info.touch_controls == true
end

local function update_hud(player, speed)
	local name = player:get_player_name()
	local h = hud_by_player[name]
	if not h then
		h = {}
		local touch = has_touch_controls(player)
		-- On a phone the hint becomes two short lines that match the on-screen
		-- touch buttons, and the speed readout moves up to make room for them.
		local base_y = touch and 0.68 or 0.855
		h.speed = player:hud_add({
			hud_elem_type = "text", type = "text",
			position = { x = 0.5, y = base_y }, offset = { x = 0, y = 0 },
			alignment = { x = 0, y = 0 },
			number = 0xFFE7A0, size = { x = 1, y = 1 }, style = 1,
			text = "",
		})
		h.hint = player:hud_add({
			hud_elem_type = "text", type = "text",
			position = { x = 0.5, y = base_y }, offset = { x = 0, y = 26 },
			alignment = { x = 0, y = 0 },
			number = 0xEAF2F6, size = { x = 1, y = 1 },
			text = touch
				and S("Joystick up/down: pedal / brake, left/right: steer; drag screen to look")
				or S("[W/S] pedal  [A/D] steer  [Space] bell + hop  [Shift] get off"),
		})
		if touch then
			h.hint2 = player:hud_add({
				hud_elem_type = "text", type = "text",
				position = { x = 0.5, y = base_y }, offset = { x = 0, y = 50 },
				alignment = { x = 0, y = 0 },
				number = 0xEAF2F6, size = { x = 1, y = 1 },
				text = S("Jump button: bell + hop    Sneak button: get off"),
			})
		end
		hud_by_player[name] = h
	end
	local txt = T("Speed: @1 km/h", math.floor(math.abs(speed) * 3.6 + 0.5))
	if h.last ~= txt then
		h.last = txt
		player:hud_change(h.speed, "text", txt)
	end
end

local function cell_of(x, y, z)
	return { x = math.floor(x + 0.5), y = math.floor(y + 0.5), z = math.floor(z + 0.5) }
end

local function node_blocked(pos)
	local n = minetest.get_node(pos)
	if n.name == "ignore" then
		return true
	end
	local def = minetest.registered_nodes[n.name]
	if not def then
		return false
	end
	return def.walkable or minetest.get_item_group(n.name, "liquid") > 0
end

-- Can a 1x2 player stand at p (feet position)?
local function spot_is_free(p)
	local c = cell_of(p.x, p.y, p.z)
	if node_blocked(c) then
		return false
	end
	c.y = c.y + 1
	return not node_blocked(c)
end

-- Put a player on the ground next to the bike (right side, left side, behind, on top).
local function place_player_near(self, player)
	local obj = self.object
	local pos = obj:get_pos()
	if not pos then
		return
	end
	local yaw = obj:get_yaw() or 0
	local fx, fz = -math.sin(yaw), math.cos(yaw)   -- forward
	local rx, rz = fz, -fx                         -- right-hand side (in xz plane)
	local base_y = pos.y + 0.06
	local candidates = {
		{ x = pos.x + rx * 1.05, y = base_y, z = pos.z + rz * 1.05 },
		{ x = pos.x - rx * 1.05, y = base_y, z = pos.z - rz * 1.05 },
		{ x = pos.x - fx * 1.2, y = base_y, z = pos.z - fz * 1.2 },
		{ x = pos.x + fx * 1.2, y = base_y, z = pos.z + fz * 1.2 },
		{ x = pos.x, y = pos.y + 1.1, z = pos.z },
	}
	for _, c in ipairs(candidates) do
		if spot_is_free(c) then
			player:set_pos(c)
			return
		end
	end
	player:set_pos({ x = pos.x, y = pos.y + 1.3, z = pos.z })
end

local function is_liquid(pos)
	local name = minetest.get_node({ x = pos.x, y = pos.y + 0.35, z = pos.z }).name
	return minetest.get_item_group(name, "liquid") > 0
end

-- ------------------------------------------------------------- entity -----

local bike = {
	initial_properties = {
		hp_max = 1,
		physical = true,
		collide_with_objects = false,
		collisionbox = { -0.5, 0.0, -0.92, 0.5, 1.72, 0.92 },
		selectionbox = { -0.58, 0.0, -0.98, 0.58, 1.76, 0.98 },
		pointable = true,
		visual = "mesh",
		mesh = "pelican_bike.b3d",
		textures = { "pelican_bike_entity.png" },
		visual_size = { x = 1, y = 1, z = 1 },
		backface_culling = false,
		stepheight = 1.05,
		automatic_face_movement_dir = false,
		makes_footstep_sound = false,
	},
}

function bike:on_activate(staticdata, dtime_s)
	self.driver = nil
	self.passengers = {}
	self.seats = {}
	self.speed = 0
	self.clock = 0
	self.jump_cooldown = 0
	self.ring_until = 0
	self.ring_queue = 0
	self.anim_mode = nil
	self.anim_fps = nil
	self.puff_timer = 0
	self.hud_timer = 0
	self.pad = nil
	if staticdata and staticdata ~= "" then
		self.speed = tonumber(staticdata) or 0
	end
	self.object:set_armor_groups({ immortal = 1 })
	if self.object.set_acceleration then
		self.object:set_acceleration({ x = 0, y = -GRAVITY, z = 0 })
	end
	self.air_vy = 0
	self.object:set_animation(IDLE_RANGE, IDLE_FPS, 0, true)
	self.anim_mode = "idle"
	self.anim_fps = IDLE_FPS
	self.next_show = self.clock + 3.5
end

function bike:get_staticdata()
	return ""
end

-- ------------------------------------------------------ touch control pad --

local function close_pad_formspec(name)
	if minetest.close_formspec then
		minetest.close_formspec(name, PAD_FORMNAME)
	else
		minetest.show_formspec(name, PAD_FORMNAME, "")
	end
end

function bike:pad_reset(owner)
	self.pad = {
		owner = owner, open = false, throttle = 0, steer = 0, steer_until = 0,
		want_jump = false, last_press = -99, shown_kmh = -1, shown_sig = "",
	}
end

function bike:pad_formspec()
	local pad = self.pad
	local now = self.clock or 0
	local kmh = math.floor(math.abs(self.speed or 0) * 3.6 + 0.5)
	local state
	if pad.throttle == 1 then
		state = S("pedalling")
	elseif pad.throttle == -1 then
		state = (self.speed or 0) > 0.2 and S("braking") or S("reversing")
	else
		state = S("coasting")
	end
	local left_on = pad.steer == 1 and now < pad.steer_until
	local right_on = pad.steer == -1 and now < pad.steer_until
	local L = {
		title = T("Pelican Bicycle  ·  @1 km/h  ·  @2", kmh, state),
		help = S("Pad open blocks touch look/joystick  ·  tap ✕ Hide, then use the left joystick to steer and drag the screen to look"),
		accel = pad.throttle == 1 and S("Pedalling…") or S("Pedal ▶"),
		brake = "■ " .. (pad.throttle == -1 and S("Braking") or S("Brake")),
		left = "◀ " .. (left_on and S("Turning") or S("Left")),
		right = (right_on and S("Turning") or S("Right")) .. " ▶",
		bell = S("Bell + hop"),
		off = S("Get off"),
		hide = S("✕ Hide"),
	}
	local e = minetest.formspec_escape
	-- Transparent background: only the buttons are drawn, the 3D view stays
	-- clear.  Everything hugs the edges/corners so the middle of the screen is
	-- never covered.
	-- no_prepend[] is essential: minetest_game's default mod installs a global
	-- formspec_prepend (bgcolor[#080808BB;true] + background9[gui_formbg.png])
	-- that otherwise paints an opaque dark panel behind every formspec.
	return table.concat({
		"formspec_version[3]",
		"size[16,9]",
		"no_prepend[]",
		"bgcolor[;neither]",
		"label[8,0.45;" .. e(L.title) .. "]",
		"label[8,0.95;" .. e(L.help) .. "]",
		-- steering cluster: bottom-left corner (thumb)
		"button[0.35,6.85;2.75,1.85;pb_left;" .. e(L.left) .. "]",
		"button[3.2,6.85;2.75,1.85;pb_right;" .. e(L.right) .. "]",
		-- small helpers along the bottom edge, between the clusters
		"button[5.9,7.55;3.4,1.15;pb_bell;" .. e(L.bell) .. "]",
		"button[9.45,7.55;2.2,1.15;pb_off;" .. e(L.off) .. "]",
		-- throttle cluster: bottom-right corner (thumb)
		"button[12.2,4.9;3.45,1.85;pb_accel;" .. e(L.accel) .. "]",
		"button[12.2,6.85;3.45,1.85;pb_brake;" .. e(L.brake) .. "]",
		-- hide button tucked in the top-right corner
		"button[13.5,0.2;2.15,0.85;pb_hide;" .. e(L.hide) .. "]",
	})
end

function bike:show_pad(player)
	if not player or not player:is_player() then
		return
	end
	local name = player:get_player_name()
	if self.driver ~= name then
		return
	end
	if not self.pad or self.pad.owner ~= name then
		self:pad_reset(name)
	end
	local pad = self.pad
	pad.open = true
	local now = self.clock or 0
	pad.shown_kmh = math.floor(math.abs(self.speed or 0) * 3.6 + 0.5)
	local left_on = pad.steer == 1 and now < pad.steer_until
	local right_on = pad.steer == -1 and now < pad.steer_until
	pad.shown_sig = tostring(pad.throttle) .. ":" .. tostring(left_on and 1 or (right_on and -1 or 0))
	-- The pad prints the speed itself: hide the text HUD and the hotbar behind it.
	remove_hud(player)
	if not pad.hidden_flags then
		local flags = player:hud_get_flags() or {}
		pad.hidden_flags = {
			hotbar = flags.hotbar, wielditem = flags.wielditem,
			healthbar = flags.healthbar, breathbar = flags.breathbar,
		}
		player:hud_set_flags({
			hotbar = false, wielditem = false,
			healthbar = false, breathbar = false,
		})
	end
	minetest.show_formspec(name, PAD_FORMNAME, self:pad_formspec())
end

function bike:hide_pad(player)
	if not self.pad then
		return
	end
	local pad = self.pad
	local name = player:get_player_name()
	pad.open = false
	pad.throttle = 0
	pad.steer = 0
	pad.steer_until = 0
	pad.want_jump = false
	close_pad_formspec(name)
	if pad.hidden_flags then
		player:hud_set_flags(pad.hidden_flags)
		pad.hidden_flags = nil
	end
	update_hud(player, self.speed or 0)
end

function bike:toggle_pad(player)
	if self.pad and self.pad.open then
		self:hide_pad(player)
		return false
	end
	self:show_pad(player)
	return self.pad ~= nil and self.pad.open == true
end

function bike:pad_receive(player, fields)
	local name = player:get_player_name()
	if self.driver ~= name or not self.pad or self.pad.owner ~= name then
		close_pad_formspec(name)
		return
	end
	local pad = self.pad
	local now = self.clock or 0
	pad.last_press = now
	if fields.pb_hide or fields.quit then
		self:hide_pad(player)
		return
	elseif fields.pb_off then
		self:eject(name, true)
		return
	elseif fields.pb_accel then
		pad.throttle = (pad.throttle == 1) and 0 or 1
	elseif fields.pb_brake then
		pad.throttle = (pad.throttle == -1) and 0 or -1
	elseif fields.pb_left or fields.pb_right then
		local dir = fields.pb_left and 1 or -1
		-- Forms accept click events only (no press-and-hold), so a tap starts a
		-- short turn; tapping the same button again extends it up to the cap.
		local base = now
		if pad.steer == dir and now < (pad.steer_until or 0) then
			base = pad.steer_until
		end
		pad.steer = dir
		pad.steer_until = math.min(base + STEER_TAP, now + STEER_TAP_MAX)
	elseif fields.pb_bell then
		pad.want_jump = true
	end
	if pad.open then
		self:show_pad(player)
	end
end

-- Restore a player to its normal, unseated appearance.
function bike:restore_player(player)
	local name = player:get_player_name()
	local info = self.seats and self.seats[name]
	if info then
		self.seats[name] = nil
	end
	if self.pad and self.pad.open and self.pad.owner == name then
		self.pad.open = false
		close_pad_formspec(name)
		if self.pad.hidden_flags then
			player:hud_set_flags(self.pad.hidden_flags)
			self.pad.hidden_flags = nil
		end
	end
	if pad_bikes[name] == self then
		pad_bikes[name] = nil
	end
	if info then
		player:set_properties({ visual_size = info.visual_size or { x = 1, y = 2, z = 1 } })
		player:set_eye_offset(info.eye1 or zero_eye(), info.eye2 or zero_eye(), info.eye3 or zero_eye())
	end
	remove_hud(player)
end

-- Seat a player.  role = "driver" (in the saddle, steers) or "passenger" (rear cushion).
function bike:seat(player, role)
	local name = player:get_player_name()
	if self.seats[name] then
		return false
	end
	local props = player:get_properties() or {}
	local e1, e2, e3 = player:get_eye_offset()
	self.seats[name] = {
		role = role,
		visual_size = props.visual_size or { x = 1, y = 2, z = 1 },
		eye1 = e1, eye2 = e2, eye3 = e3,
		since = self.clock,
	}
	-- The pelican is the star of the show: hide the player model while seated,
	-- and place the camera where the pelican's eyes are.
	player:set_properties({ visual_size = { x = 0, y = 0, z = 0 } })
	-- Attach offsets are in model units (1 unit = 1 dm = 0.1 node; the model is
	-- ~17 dm tall).  The player model itself is hidden; only its camera matters.
	if role == "driver" then
		self.driver = name
		-- Both set_attach offsets and set_eye_offset values are in 0.1-node
		-- units (same convention as minetest_game's carts: attach y=-4.5,
		-- eye offset y=-4).  Camera height = attach.y/10 + eye_height(1.625)
		-- + eye_offset.y/10 = 0 + 1.625 + 0.26 = 1.885 node, i.e. just above the
		-- pelican's head (head top ~1.67) and 0.25 node ahead of the bike origin
		-- (in front of the beak base).  Horizontal eye offset stays 0 so looking
		-- around never swings the camera into the mesh.
		player:set_attach(self.object, "", { x = 0, y = 0, z = 2.5 }, { x = 0, y = 0, z = 0 }, false)
		player:set_eye_offset({ x = 0, y = 2.6, z = 0 }, { x = 0, y = 4.5, z = 0.0 }, zero_eye())
		self.speed = self.speed or 0
		self:pad_reset(name)
		pad_bikes[name] = self
	else
		self.passengers[name] = true
		-- Behind the pelican, just clear of the tail feathers.
		player:set_attach(self.object, "", { x = 0, y = 0, z = -9 }, { x = 0, y = 0, z = 0 }, false)
		player:set_eye_offset({ x = 0, y = -0.5, z = 0 }, { x = 0, y = 4.5, z = 0.0 }, zero_eye())
	end
	self.jump_cooldown = math.max(self.jump_cooldown or 0, HOP_COOLDOWN)
	update_hud(player, self.speed or 0)
	if role == "driver" and TOUCH_PAD and has_touch_controls(player) then
		self:show_pad(player)
	end
	return true
end

-- Detach a seated player.  place=true moves them safely to the ground.
function bike:eject(name, place)
	local player = minetest.get_player_by_name(name)
	local info = self.seats and self.seats[name]
	if self.driver == name then
		self.driver = nil
		self.speed = 0
	end
	if self.passengers then
		self.passengers[name] = nil
	end
	if not info then
		return
	end
	if player then
		self:restore_player(player)
		player:set_detach()
		if place then
			place_player_near(self, player)
		end
	end
	if self.pad and self.pad.owner == name then
		self.pad.owner = nil
		self.pad.open = false
		self.pad.throttle = 0
		self.pad.steer = 0
		self.pad.steer_until = 0
		self.pad.want_jump = false
	end
end

function bike:seat_of(name)
	local info = self.seats and self.seats[name]
	return info and info.role or nil
end

function bike:ring_bell()
	self.ring_until = self.clock + RING_TIME
	self.ring_queue = 0
	self.next_show = self.clock + SHOWCASE_EVERY
	minetest.sound_play("pelican_bike_bell", { object = self.object, gain = 0.8, max_distance = 26 })
end

function bike.on_rightclick(self, clicker)
	if not clicker or not clicker:is_player() then
		return
	end
	local name = clicker:get_player_name()
	local role = self:seat_of(name)
	if role then
		-- clicking the bike while riding: hop off
		if self.clock - self.seats[name].since >= MOUNT_GRACE then
			self:eject(name, true)
		end
		return
	end
	-- if the player sits on another seat/vehicle, let go of it first
	if clicker:get_attach() then
		clicker:set_detach()
	end
	if not self.driver then
		self:seat(clicker, "driver")
	elseif not next(self.passengers) then
		self:seat(clicker, "passenger")
	end
end

function bike.on_detach_child(self, child)
	if not child or not child:is_player() then
		return
	end
	local name = child:get_player_name()
	if self.driver == name then
		self.driver = nil
		self.speed = 0
	end
	if self.passengers then
		self.passengers[name] = nil
	end
	if self.seats and self.seats[name] then
		self:restore_player(child)
	end
end

function bike.on_punch(self, puncher)
	-- The pelican is immortal and mildly offended.
	minetest.sound_play("pelican_bike_honk", { object = self.object, gain = 0.7, max_distance = 18 })
	if puncher and puncher:is_player() then
		local name = puncher:get_player_name()
		if self.driver == name and self.clock - self.seats[name].since >= MOUNT_GRACE then
			-- punching your own ride throws you off (handy when the bike is stuck)
			self:eject(name, true)
		end
	end
end

-- Re-send the current animation parameters to clients (used by the debug API).
function bike:resend_anim()
	local mode = self.anim_mode or "idle"
	if mode == "ride" then
		self:set_anim("ride", self.anim_fps or 8)
	else
		self:set_anim(mode)
	end
end

function bike:set_anim(mode, fps)
	local obj = self.object
	if mode == "ring" then
		obj:set_animation(RING_RANGE, RING_FPS, 0.05, false)
		self.anim_mode, self.anim_fps = "ring", RING_FPS
	elseif mode == "ride" then
		obj:set_animation(RIDE_RANGE, fps, 0.12, true)
		self.anim_mode, self.anim_fps = "ride", fps
	else
		obj:set_animation(IDLE_RANGE, IDLE_FPS, 0.15, true)
		self.anim_mode, self.anim_fps = "idle", IDLE_FPS
	end
end

function bike.on_step(self, dtime, moveresult)
	dtime = math.min(dtime, 0.25)
	self.clock = (self.clock or 0) + dtime
	self.jump_cooldown = math.max(0, (self.jump_cooldown or 0) - dtime)
	self.hud_timer = (self.hud_timer or 0) + dtime
	self.puff_timer = (self.puff_timer or 0) - dtime
	self.passengers = self.passengers or {}
	self.seats = self.seats or {}

	local obj = self.object
	local pos = obj:get_pos()
	if not pos then
		return
	end
	local vel = obj:get_velocity()
	local yaw = obj:get_yaw() or 0

	-- Validate who is still around (player left the game, was teleported, ...)
	if self.driver and not self.seats[self.driver] then
		self.driver = nil
		self.speed = 0
	end
	local driver = self.driver and minetest.get_player_by_name(self.driver) or nil
	if self.driver and not driver then
		if self.pad and self.pad.owner == self.driver then
			self.pad.open = false
			self.pad.hidden_flags = nil -- client is gone, nothing to restore
		end
		if pad_bikes[self.driver] == self then
			pad_bikes[self.driver] = nil
		end
		self.seats[self.driver] = nil
		self.driver = nil
		self.speed = 0
	end
	for pname in pairs(self.passengers) do
		local p = minetest.get_player_by_name(pname)
		if not p then
			self.passengers[pname] = nil
			self.seats[pname] = nil
		elseif not p:get_attach() then
			-- detached by the engine / another mod
			self.passengers[pname] = nil
			self:restore_player(p)
		end
	end

	-- Landing / ground state
	local touching = moveresult and moveresult.touching_ground
	if moveresult == nil then
		touching = node_blocked({ x = pos.x, y = pos.y - 0.12, z = pos.z })
	end
	local in_liquid = is_liquid(pos)
	-- Landing from a fall / hop: kick up a ring of dust.
	if touching and (self.air_vy or 0) < -4.0 and not in_liquid then
		local n = math.min(8, math.floor(math.abs(self.air_vy) * 0.8))
		for i = 1, n do
			local ang = (i / n) * math.pi * 2 + (self.clock or 0)
			minetest.add_particle({
				pos = { x = pos.x + math.cos(ang) * 0.35, y = pos.y + 0.08, z = pos.z + math.sin(ang) * 0.35 },
				velocity = { x = math.cos(ang) * 1.1, y = 0.6, z = math.sin(ang) * 1.1 },
				acceleration = { x = 0, y = -2.0, z = 0 },
				expirationtime = 0.5,
				size = 0.5,
				collisiondetection = false,
				vertical = false,
				texture = "pelican_bike_dust.png",
				glow = 0,
			})
		end
	end
	if not touching then
		self.air_vy = vel.y
	else
		self.air_vy = 0
	end

	-- Read controls
	local ctrl = { up = false, down = false, left = false, right = false, jump = false, sneak = false }
	local pad_on = false
	if driver then
		ctrl = driver:get_player_control()
		local pad = self.pad
		pad_on = (pad ~= nil and pad.open == true and pad.owner == self.driver)
		if pad_on and (ctrl.up or ctrl.down or ctrl.left or ctrl.right or ctrl.jump) then
			-- real keys / joystick are in use: leave the touch pad and drive manually
			self:hide_pad(driver)
			pad_on = false
		elseif pad_on then
			-- while the touch pad is up it is the only source of movement input
			ctrl = { up = false, down = false, left = false, right = false, jump = false, sneak = ctrl.sneak }
		end
		if self.driver == driver:get_player_name() then
			pad_bikes[self.driver] = self
		end
	end

	-- Dismount requests ([Shift] by driver or passenger)
	if driver and ctrl.sneak and self.clock - self.seats[self.driver].since >= MOUNT_GRACE then
		self:eject(self.driver, true)
		driver, ctrl = nil, { up = false, down = false, left = false, right = false, jump = false, sneak = false }
	end
	for pname in pairs(self.passengers) do
		local p = minetest.get_player_by_name(pname)
		local info = self.seats[pname]
		if p and info and p:get_player_control().sneak and self.clock - info.since >= MOUNT_GRACE then
			self:eject(pname, true)
		end
	end

	-- ---------------------------------------------------- speed & steering --
	local speed = self.speed or 0
	local max_speed = in_liquid and 1.6 or MAX_SPEED
	if driver then
		local throttle = (ctrl.up and 1 or 0) - (ctrl.down and 1 or 0)
		local steer = (ctrl.left and 1 or 0) - (ctrl.right and 1 or 0)
		local want_jump = ctrl.jump == true
		if pad_on and self.pad then
			local pad = self.pad
			throttle = pad.throttle or 0
			steer = (self.clock < (pad.steer_until or 0)) and (pad.steer or 0) or 0
			want_jump = pad.want_jump == true
			pad.want_jump = false
		end
		-- Only a fresh press hops: holding the jump button must not chain hops
		local jump_pressed = want_jump and not self.prev_jump
		self.prev_jump = want_jump
		local control = touching and 1.0 or 0.35
		if in_liquid then
			control = 0.6
		end
		if throttle > 0 then
			if speed < 0 then
				speed = math.min(0, speed + BRAKE * control * dtime)
			else
				local taper = 1.0 - 0.55 * math.max(0, speed) / max_speed
				speed = math.min(max_speed, speed + ACCEL * taper * control * dtime)
			end
		elseif throttle < 0 then
			if speed > 0 then
				speed = math.max(0, speed - BRAKE * control * dtime)
			else
				speed = math.max(-REVERSE_SPEED, speed - 2.2 * control * dtime)
			end
		else
			-- coasting
			local dec = (COAST + 0.22 * math.abs(speed)) * dtime
			if math.abs(speed) <= dec then
				speed = 0
			else
				speed = speed - (speed > 0 and dec or -dec)
			end
		end
		-- Chain the speed of the ride animation to the real wheel speed.
		-- (every frame of the ride loop is one 27 degree wheel step * 2 revs)
		-- Steering responds immediately (even at walking pace) and only eases
		-- off slightly at top speed so it never feels soggy.
		if steer ~= 0 then
			local sp = math.abs(speed)
			local rate = TURN_RATE * (0.55 + 0.45 * math.min(1.0, sp / 2.0))
			rate = rate * (1.0 - 0.15 * math.min(1.0, sp / MAX_SPEED))
			if speed < 0 then
				steer = -steer
			end
			yaw = yaw + steer * rate * dtime
			obj:set_yaw(yaw)
		end
		-- Jump + bell
		if jump_pressed and self.jump_cooldown <= 0 and touching and not in_liquid then
			vel.y = HOP_VELOCITY
			self.jump_cooldown = HOP_COOLDOWN
			self:ring_bell()
		end
		-- Buoyancy
		if in_liquid and vel.y < 0.8 then
			vel.y = math.min(0.8, vel.y + 14 * dtime)
		end
	else
		self.prev_jump = false
		-- park brake
		local dec = 3.5 * dtime
		if math.abs(speed) <= dec then
			speed = 0
		else
			speed = speed - (speed > 0 and dec or -dec)
		end
	end
	self.speed = speed

	local fx, fz = -math.sin(yaw), math.cos(yaw)
	local move = (driver or math.abs(speed) > 0.01)
	if move then
		obj:set_velocity({ x = fx * speed, y = vel.y, z = fz * speed })
	else
		-- let the engine settle vertical velocity (gravity / resting on the ground)
		obj:set_velocity({ x = 0, y = vel.y, z = 0 })
	end

	-- ---------------------------------------------------------- animation --
	-- Standing showcase: every few seconds a parked (or stationary) pelican
	-- strikes the bell pose -- both wings spread, beak open -- so the pose
	-- from the preview sheet is visible in-game without driving.
	-- A queued repeat makes the showcase flap twice (about one second).
	if self.clock >= (self.ring_until or 0) and (self.ring_queue or 0) > 0 then
		self.ring_queue = self.ring_queue - 1
		self.ring_until = self.clock + RING_TIME
	end
	if self.clock >= (self.next_show or 0) then
		self.next_show = self.clock + SHOWCASE_EVERY
		if math.abs(speed) <= 0.05 and self.clock >= (self.ring_until or 0) then
			self.ring_until = self.clock + RING_TIME
			self.ring_queue = 1
		end
	end
	local mode
	if self.clock < (self.ring_until or 0) then
		mode = "ring"
	elseif math.abs(speed) > 0.15 then
		mode = "ride"
	else
		mode = "idle"
	end
	if mode ~= self.anim_mode then
		if mode == "ride" then
			local fps = math.max(6, math.min(60, math.abs(speed) * RIDE_FPS_PER_MS))
			if speed < -0.2 then
				fps = -fps
			end
			self:set_anim("ride", fps)
		else
			self:set_anim(mode)
		end
	elseif mode == "ride" then
		local fps = math.max(6, math.min(60, math.abs(speed) * RIDE_FPS_PER_MS))
		if speed < -0.2 then
			fps = -fps
		end
		if math.abs(fps - (self.anim_fps or 0)) > 1.2 then
			if obj.set_animation_frame_speed then
				obj:set_animation_frame_speed(fps)
				self.anim_fps = fps
			else
				self:set_anim("ride", fps)
			end
		end
	end

	-- -------------------------------------------------------------- HUD ----
	if driver and not pad_on and self.hud_timer >= 0.15 then
		self.hud_timer = 0
		update_hud(driver, speed)
	end

	-- ------------------------------------------------ touch pad refresh ----
	if pad_on and driver and self.pad and self.pad.open then
		local pad = self.pad
		local kmh = math.floor(math.abs(speed) * 3.6 + 0.5)
		local steering = (self.clock < (pad.steer_until or 0)) and (pad.steer or 0) or 0
		local sig = tostring(pad.throttle) .. ":" .. tostring(steering)
		if (kmh ~= pad.shown_kmh or sig ~= pad.shown_sig) and self.clock - (pad.last_press or -99) > 0.4 then
			self:show_pad(driver)
		end
	end

	-- ------------------------------------------------------ dust puffs -----
	if PARTICLES and touching and math.abs(speed) > 3.2 and self.puff_timer <= 0 then
		self.puff_timer = 0.09
		local back = 0.62 + 0.32 * math.abs(speed) / MAX_SPEED
		local px = pos.x - fx * back + math.sin(self.clock * 17.3) * 0.12
		local pz = pos.z - fz * back + math.cos(self.clock * 13.1) * 0.12
		minetest.add_particle({
			pos = { x = px, y = pos.y + 0.08, z = pz },
			velocity = { x = -fx * speed * 0.12 + math.sin(self.clock * 23) * 0.25, y = 0.45,
				z = -fz * speed * 0.12 + math.cos(self.clock * 19) * 0.25 },
			acceleration = { x = 0, y = -0.4, z = 0 },
			expirationtime = 0.55,
			size = 0.55 + math.sin(self.clock * 11) * 0.12,
			collisiondetection = false,
			vertical = false,
			texture = "pelican_bike_dust.png",
			glow = 0,
		})
	end
end

-- Called by the /pelican_pad chat command in init.lua.
function bike.get_driver_bike(name)
	return pad_bikes[name]
end

minetest.register_on_player_receive_fields(function(player, formname, fields)
	if formname ~= PAD_FORMNAME then
		return false
	end
	local name = player:get_player_name()
	local self = pad_bikes[name]
	if not self or not self.object or self.object:get_luaentity() ~= self or self.driver ~= name then
		pad_bikes[name] = nil
		close_pad_formspec(name)
		return true
	end
	self:pad_receive(player, fields)
	return true
end)

return bike