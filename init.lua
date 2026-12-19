--[[
  pelican_bike -- 鹈鹕骑自行车 / Pelican on a Bicycle
  A rideable pelican riding a vintage bicycle for Luanti.
  No hard dependencies: compatible with the official subgames
  (Minetest Game, Development Test) and with mod collections.
]]

local MODNAME = minetest.get_current_modname()
local MODPATH = minetest.get_modpath(MODNAME)
local S = minetest.get_translator(MODNAME)

local VERSION = "1.4.1"
local EXPECTED_B3D_BYTES = 1040676
local ENTITY = MODNAME .. ":pelican_bike"

-- ------------------------------------------------------------- entity -----

local bike_def = dofile(MODPATH .. "/entity.lua")
minetest.register_entity(ENTITY, bike_def)

-- ------------------------------------------------------------- helpers ----

local function cell_is_free(p)
	local n = minetest.get_node(p)
	if n.name == "ignore" then
		return false
	end
	local def = minetest.registered_nodes[n.name]
	if def and def.walkable then
		return false
	end
	if minetest.get_item_group(n.name, "liquid") > 0 then
		return false
	end
	return true
end

-- Is there room for the bike (2 blocks high) with its feet at pos?
local function room_for_bike(pos)
	local c = {
		x = math.floor(pos.x + 0.5),
		y = math.floor(pos.y + 0.5),
		z = math.floor(pos.z + 0.5),
	}
	if not cell_is_free(c) then
		return false
	end
	c.y = c.y + 1
	return cell_is_free(c)
end

local function spawn_bike(pos, yaw)
	local obj = minetest.add_entity(pos, ENTITY)
	if obj then
		obj:set_yaw(yaw or 0)
	end
	return obj
end

local function try_spawn_at(itemstack, pos, yaw, placer)
	if not room_for_bike(pos) then
		return itemstack, false
	end
	local obj = spawn_bike(pos, yaw)
	if not obj then
		return itemstack, false
	end
	if placer and placer:is_player() then
		local pname = placer:get_player_name()
		if not minetest.is_creative_enabled(pname) then
			itemstack:take_item()
		end
	end
	return itemstack, true
end

-- --------------------------------------------------------------- item -----

minetest.register_craftitem(ENTITY, {
	description = S("Pelican Bicycle") .. "\n" ..
		S("Place it on the ground, then right-click to ride.") .. "\n" ..
		S("W/S pedal, A/D steer, Space rings the bell and hops, Shift gets off."),
	inventory_image = "pelican_bike_item.png",
	wield_image = "pelican_bike_item.png",
	wield_scale = { x = 0.72, y = 0.72, z = 0.72 },
	range = 5,
	stack_max = 1,

	on_place = function(itemstack, placer, pointed_thing)
		if not placer or not placer:is_player() then
			return itemstack
		end
		if pointed_thing.type ~= "node" then
			return itemstack
		end
		local above = pointed_thing.above
		-- point at a block side/floor: above is an empty node cell whose floor
		-- is the top surface of the clicked block
		local pos = { x = above.x, y = above.y - 0.5 + 0.02, z = above.z }
		try_spawn_at(itemstack, pos, placer:get_look_horizontal(), placer)
		return itemstack
	end,

	on_use = function(itemstack, user, pointed_thing)
		-- click into the air: spawn the bike right in front of the player
		if not user or not user:is_player() then
			return itemstack
		end
		if pointed_thing and pointed_thing.type == "node" then
			return itemstack -- on_place handles this
		end
		local ppos = user:get_pos()
		if not ppos then
			return itemstack
		end
		local yaw = user:get_look_horizontal()
		local fx, fz = -math.sin(yaw), math.cos(yaw)
		local pos = { x = ppos.x + fx * 1.7, y = ppos.y + 0.05, z = ppos.z + fz * 1.7 }
		try_spawn_at(itemstack, pos, yaw, user)
		return itemstack
	end,
})

-- ------------------------------------------------------------- recipe -----

-- Crafted from vanilla Minetest Game materials when they exist.
--    .  wool  .        <- the pelican
--   steel steel steel
--   steel   .   steel  <- two wheels
if minetest.registered_items["default:steel_ingot"] and minetest.registered_items["wool:white"] then
	minetest.register_craft({
		output = ENTITY,
		recipe = {
			{ "",                  "wool:white",          "" },
			{ "default:steel_ingot", "default:steel_ingot", "default:steel_ingot" },
			{ "default:steel_ingot", "",                  "default:steel_ingot" },
		},
	})
end

-- --------------------------------------------------------- housekeeping ---

-- If a player somehow got stuck with a hidden model (e.g. crashed while riding),
-- restore a normal appearance when they join.
minetest.register_on_joinplayer(function(player)
	if not player then
		return
	end
	local ok, props = pcall(player.get_properties, player)
	if ok and props and props.visual_size and (props.visual_size.x or 1) == 0 then
		player:set_properties({ visual_size = { x = 1, y = 2, z = 1 } })
		player:set_eye_offset({ x = 0, y = 0, z = 0 }, { x = 0, y = 0, z = 0 }, { x = 0, y = 0, z = 0 })
	end
end)

-- ---------------------------------------------------- touch control pad ----

-- Shows / hides the big-button touch pad (formspec overlay) for the bike the
-- player is driving.  On phones the pad is opened automatically on mounting.
minetest.register_chatcommand("pelican_pad", {
	params = "",
	description = S("Show or hide the touch button pad of the Pelican Bicycle you are riding"),
	func = function(name)
		local player = minetest.get_player_by_name(name)
		local e = bike_def.get_driver_bike and bike_def.get_driver_bike(name) or nil
		if not player or not e or not e.object or e.object:get_luaentity() ~= e then
			return false, S("Ride the Pelican Bicycle first, then use /pelican_pad to show or hide its touch buttons.")
		end
		local shown = e:toggle_pad(player)
		return true, shown and S("Touch buttons: shown") or S("Touch buttons: hidden")
	end,
})

-- --------------------------------------------------- diagnostic API -------
-- Read-only helpers for other mods and for on-device troubleshooting.
--   local pb = pelican_bike            -- global table (also minetest.pelican_bike)
--   pb.version                         -- mod version string
--   pb.get_bikes()                     -- list of loaded bike luaentities
--   pb.get_driver_bike(player_name)    -- the bike a player is riding, or nil
--   pb.describe(bike)                  -- table with anim / speed / offsets state
--   pb.resend_animation(bike)          -- re-send current animation to clients
-- In chat: /pelican_debug [resend] prints the state of the bike you ride (or
-- the nearest one) and, with "resend", forces the client animation to restart.

local function b3d_bytes()
	local f = io.open(MODPATH .. "/models/pelican_bike.b3d", "rb")
	if not f then
		return nil
	end
	local sz = f:seek("end")
	f:close()
	return sz
end

local function all_bikes()
	local out = {}
	local refs = minetest.object_refs or minetest.luaentities or {}
	for _, obj in pairs(refs) do
		if obj and obj.get_luaentity then
			local ok, ent = pcall(obj.get_luaentity, obj)
			if ok and type(ent) == "table" and ent.name == ENTITY then
				out[#out + 1] = ent
			end
		end
	end
	return out
end

local function nearest_bike(player)
	local pp = player:get_pos()
	if not pp then
		return nil
	end
	local best, bestd = nil, 12
	for _, e in ipairs(all_bikes()) do
		local p = e.object and e.object:get_pos()
		if p then
			local dx, dy, dz = p.x - pp.x, p.y - pp.y, p.z - pp.z
			local d = math.sqrt(dx * dx + dy * dy + dz * dz)
			if d < bestd then
				best, bestd = e, d
			end
		end
	end
	return best
end

local function describe_bike(e)
	local obj = e.object
	local out = {
		version = VERSION,
		pos = obj:get_pos(),
		yaw = obj:get_yaw(),
		speed = e.speed,
		driver = e.driver,
		anim_mode = e.anim_mode,
		anim_fps = e.anim_fps,
		ring_until = e.ring_until,
		ring_queue = e.ring_queue,
		next_show = e.next_show,
		clock = e.clock,
		pad_open = e.pad and e.pad.open or false,
		b3d_bytes = b3d_bytes(),
	}
	if obj.get_animation then
		local ok, a = pcall(obj.get_animation, obj)
		if ok then
			out.server_animation = a
		end
	end
	return out
end

local pelican_bike_api = {
	version = VERSION,
	entity = ENTITY,
	get_bikes = all_bikes,
	get_driver_bike = function(name)
		return bike_def.get_driver_bike and bike_def.get_driver_bike(name) or nil
	end,
	describe = describe_bike,
	resend_animation = function(e)
		if e and e.resend_anim then
			e:resend_anim()
			return true
		end
		return false
	end,
}
_G.pelican_bike = pelican_bike_api
if minetest then
	pcall(function()
		minetest.pelican_bike = pelican_bike_api
	end)
end

minetest.register_chatcommand("pelican_debug", {
	params = "[resend]",
	description = S("Print the animation/driving state of the Pelican Bicycle you ride (or the nearest one); 'resend' restarts the client animation"),
	func = function(name, param)
		local player = minetest.get_player_by_name(name)
		local e = player and (bike_def.get_driver_bike and bike_def.get_driver_bike(name) or nil)
		if not e and player then
			e = nearest_bike(player)
		end
		if not e or not e.object then
			return false, S("No Pelican Bicycle nearby. Place one or ride it first.")
		end
		local d = describe_bike(e)
		local ver = minetest.get_version and minetest.get_version() or {}
		local sa = d.server_animation
		local rng = sa and sa.frame_range and (("%.0f..%.0f"):format(sa.frame_range.x, sa.frame_range.y)) or "?"
		local lines = {
			("[pelican_bike] debug: mod v%s, engine %s"):format(d.version, ver.string or "?"),
			("model b3d: %s bytes (expected %d)"):format(tostring(d.b3d_bytes), EXPECTED_B3D_BYTES),
			("anim: mode=%s fps=%s | server sent: range=%s fps=%s loop=%s"):format(tostring(d.anim_mode), tostring(d.anim_fps), rng, sa and tostring(sa.frame_speed) or "?", sa and tostring(sa.frame_loop) or "?"),
			("speed=%.1f km/h, yaw=%.2f, driver=%s, pad=%s"):format(math.abs(d.speed or 0) * 3.6, d.yaw or 0, tostring(d.driver), tostring(d.pad_open)),
			("timers: clock=%.2f ring_until=%.2f queue=%s next_show=%.2f"):format(d.clock or 0, d.ring_until or 0, tostring(d.ring_queue), d.next_show or 0),
		}
		if param and param:find("resend", 1, true) then
			local ok = pelican_bike_api.resend_animation(e)
			lines[#lines + 1] = ok and "animation re-sent to clients" or "animation resend unavailable"
		end
		local text = table.concat(lines, "\n")
		minetest.chat_send_player(name, text)
		minetest.log("action", "[" .. MODNAME .. "] debug by " .. name .. ": " .. table.concat(lines, " | "))
		return true, ""
	end,
})

minetest.log("action", "[" .. MODNAME .. "] loaded: pelican on a bicycle is ready to ride. (v" .. VERSION .. ", model bytes " .. tostring(b3d_bytes()) .. ")")