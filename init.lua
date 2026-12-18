--[[
  pelican_bike -- 鹈鹕骑自行车 / Pelican on a Bicycle
  A rideable pelican riding a vintage bicycle for Luanti.
  No hard dependencies: compatible with the official subgames
  (Minetest Game, Development Test) and with mod collections.
]]

local MODNAME = minetest.get_current_modname()
local MODPATH = minetest.get_modpath(MODNAME)
local S = minetest.get_translator(MODNAME)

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

minetest.log("action", "[" .. MODNAME .. "] loaded: pelican on a bicycle is ready to ride.")