# Pelican Bicycle · 鹈鹕骑自行车

给 **Luanti（原 Minetest）** 的一个“可骑乘的鹈鹕骑自行车”模组 —— 鹈鹕真的在蹬自行车，不是贴图。

[![preview](https://img.shields.io/badge/engine-Luanti%205.4%2B-1aa39b)](#兼容性)
![license](https://img.shields.io/badge/license-MIT-blue)

## 它是什么

一只白色鹈鹕骑着一辆复古青色自行车：前筐里装着两条鱼，后架上铺着棕色软垫，蹬车时腿会跟着曲柄做两段 IK 运动，车轮飞转；按空格按响车铃、大嘴一张、翅膀一展，整只鹈鹕蹦起来。它是**官方子游戏零硬依赖**的独立实体模组。

主要特性：

- **真正蹬车**：B3D 骨骼动画，曲柄每转一圈 = 车轮转两圈；动画速度按实际车速换算（`fps = 车速 × 3.75`）。
- **可骑乘**：右键上车，第一人称视角就在鹈鹕眼睛的位置（能看到自己的大嘴和前筐里的鱼）。
- **操控**：`W` 加速 / `S` 刹车与倒车 / `A` `D` 转向 / `空格` 按铃+蹦跳 / `Shift` 下车。HUD 实时显示时速。
- **后座乘客**：已有人驾驶时，第二名玩家右键可以坐到后架软垫上，一起兜风；按 `Shift` 下车。
- **小细节**：高速时后轮扬起尘土粒子、受击时鹈鹕生气地“嘎”一声、按铃与地面碰撞音效、昼夜正常受光。
- **兼容官方子游戏**：`depends` 为空，`optional_depends = default, wool`。
  - Minetest Game：自动开放合成配方（白色羊毛 + 5 个钢锭）。
  - Development Test / 其他子游戏：没有合成材料也能正常生成（刷怪物品可在创造物品栏找到）。
- **多人 / 专用服务器安全**：玩家掉线、被其他模组强制解绑时自动清理骑乘与外观状态；`on_joinplayer` 兜底恢复。

## 安装

把整个 `pelican_bike` 文件夹放进：

- 世界目录的 `worldmods/`（只对这个世界生效），或
- 子游戏目录的 `mods/`，或
- 全局模组目录 `mods/`（Linux 下为 `~/.minetest/mods/`，Windows 下为 `%APPDATA%\Minetest\mods\`）

然后在世界配置里启用它（`load_mod_pelican_bike = true`）。首次进入世界后模组自动加载，不需要任何其他模组。

## 怎样得到它

**生存模式合成**（Minetest Game）：

```
  .    羊毛(白)  .
 钢锭    钢锭   钢锭
 钢锭      .    钢锭
```

也就是 1 个 `wool:white` + 5 个 `default:steel_ingot`。

**创造模式**：在创造物品栏搜索 `pelican_bike`，或聊天框输入 `/giveme pelican_bike:pelican_bike`。

拿着物品对着地面右键放置；对空处右键会在身前 1.7 格处生成。生成后的自行车：

- 右键鹈鹕/自行车 → 上车（空位时）；再次右键或按 `Shift` → 下车。
- 已有人驾驶时右键 → 坐到后座。
- 左键（攻击）→ 只会听到鹈鹕“嘎”一声，它是不死的；自己骑在车上时左键自己 → 强制下车（卡住时的逃生方式）。

## 操作一览

| 按键 | 作用 |
|---|---|
| `W` / `↑` | 蹬车加速（最高 6.5 m/s ≈ 23 km/h，可在设置里改） |
| `S` / `↓` | 刹车，停住后继续按进入倒车（最慢 -1.5 m/s） |
| `A` / `←` / `D` / `→` | 转向（低速时转向变弱，倒车时方向相反） |
| `空格` | 按铃 + 蹦跳（落到地面才能再次触发，冷却 0.65 秒） |
| `Shift`（潜行键） | 下车 / 从后座下车 |
| 右键自己骑的车 | 下车 |

### 手机端（安卓 Luanti 触屏）

模组本身不能给客户端“新画”屏幕按钮（Luanti 没有这种模组接口），但它读取的是统一的移动控制 `get_player_control()`，所以直接用手机现有的虚拟按钮就能骑：

| 手机触屏 | 作用 |
|---|---|
| 虚拟摇杆 上 / 下 | 蹬车加速 / 刹车与倒车 |
| 虚拟摇杆 左 / 右 | 转向 |
| **Jump** 按钮 | 按铃 + 蹦跳 |
| **Sneak** 按钮 | 下车 |
| **Place/use** 按钮（点按） | 对着鹈鹕/自行车 → 上车、落座；也可用来放置物品 |
| **Dig/punch** 按钮 | 左键：鹈鹕“嘎”一声；骑着自己的车时 = 强制下车 |
| 相机按钮 | 切换第一/第三人称 |

### 手机端触控面板（大按钮）

Luanti 没有让模组“新增原生触屏按钮”的接口，所以模组用**透明 formspec 浮层**自己做了一套大按钮面板，在检测到触屏设备（`touch_controls = true`，安卓客户端 5.9+）上车时自动弹出：

| 面板按钮 | 行为 |
|---|---|
| **前进 ▶** | 点一下开始踩踏并保持（再点一下停止踩踏、滑行） |
| **■ 刹车 / 倒车** | 点一下刹车并保持，停住后继续倒车（再点一下松开） |
| **◀ 左转 / 右转 ▶** | 点一下自动转向约 0.6 秒后回正；按住节奏连点可延长（最长 1.8 秒）；点另一边立即改向 |
| **按铃 + 蹦跳** | 和空格一样：响铃、鹈鹕张嘴展翅蹦一下 |
| **下车** | 离开座位（等于 Shift） |
| **✕ 隐藏** | 收起面板，回到“虚拟摇杆 + 屏幕拖动视角”的普通骑行方式 |

面板顶部实时显示 `时速 · 状态（踩踏中 / 滑行中 / 刹车中 / 倒车中）`，按钮文字也会随开关状态变化。面板打开期间会自动隐藏原 HUD 文字、准星、快捷栏和手持物，避免与按钮重叠；关闭或下车后全部恢复。

- 手动开关：聊天框输入 `/pelican_pad`（需正在驾驶）。
- 设置项 `pelican_bike_touch_pad = false` 可关闭“上车自动弹出”。
- 面板打开时输入框被表单占用，视角不能拖动，适合直线巡航；想边走边转头看风景就点“✕ 隐藏”用虚拟摇杆骑。

检测到触屏控制（`touch_controls = true`，客户端 ≥ 5.9）时，HUD 会自动换成两行短提示（对应上面的触屏按钮），并把速度读数上移避免遮挡；桌面端仍显示键位提示。手机端建议关闭 `pelican_bike_particles` 或在设置里把 `pelican_bike_max_speed` 调低一点以省电。

> 相机说明：Luanti 的服务端接口无法转动本地玩家的视角，所以转向时请用鼠标/触屏配合把视线转过来 —— 和官方自带的船是同样的操作方式。另外视角默认停在鹈鹕眼睛的位置，按 F7 可以切换第三人称查看整只鹈鹕骑车的样子。

## 设置项（minetest.conf / 游戏内“设置 → 所有设置”）

| 设置 | 默认 | 说明 |
|---|---|---|
| `pelican_bike_max_speed` | `6.5` | 最高车速（m/s），范围 2 ~ 12 |
| `pelican_bike_particles` | `true` | 高速时是否在后轮扬起尘土 |
| `pelican_bike_touch_pad` | `true` | 触屏设备上车时自动弹出大按钮触控面板 |

## 兼容性

- 需要 **Luanti / Minetest 5.4.0 或更新版本**。
- 官方子游戏：**Minetest Game**（已验证）与 **Development Test**（已验证可加载、生成、骑乘）。
- 不依赖 `default` / `wool` / `player_api` 等任何模组；没有这些模组时只会少一条合成配方。
- 模型使用经典的 **B3D** 动画格式（不用较新的 glTF），从 0.4.x 时代以来的客户端都能显示并播放动画。
- 语言：内置简体中文、繁體中文翻译；未安装翻译时显示英文。

## 文件结构

```
pelican_bike/
├── mod.conf                 模组信息（无硬依赖）
├── settingtypes.txt         设置项定义
├── init.lua                 物品、放置/生成、合成配方、加入时清理
├── entity.lua               实体逻辑：骑乘、操控、物理、动画状态机、HUD、粒子
├── models/
│   └── pelican_bike.b3d     程序化生成的动画模型（约 1.0 MB，22k 顶点）
├── textures/
│   ├── pelican_bike_entity.png   256×256 材质图集（8×8 个 32px 贴图块）
│   ├── pelican_bike_item.png     物品栏图标（由模型软件渲染生成）
│   └── pelican_bike_dust.png     尘土粒子贴图
├── sounds/
│   ├── pelican_bike_bell.ogg     合成的自行车铃“叮铃铃”
│   └── pelican_bike_honk.ogg     合成的鹈鹕“嘎”
├── locale/                  英文原文模板、zh_CN、zh_TW
└── tools/                   可复现的资源生成脚本（Python 3 + numpy + Pillow + ffmpeg）
    ├── gen_textures.py      生成材质图集与粒子贴图
    ├── gen_model.py         生成几何、IK 动画与 B3D 文件
    ├── render_preview.py    离线软光栅预览 / 物品图标渲染
    └── gen_sounds.py        用 numpy 合成音效并调用 ffmpeg 转 Ogg Vorbis
```

### 模型与动画说明

- 单位：1 单位 = 1 分米；Luanti 对带动画的 B3D 模型按 10 单位 = 1 节点缩放，所以模型高约 1.7 格。
- 坐标：`+Z` 朝前，`+Y` 朝上，`+X` 朝右（与 Irrlicht / Luanti 一致）。
- 骨骼：`frame`（静态车架/车筐/鱼/车铃）、`wheel_front`、`wheel_rear`、`crank`、`body`、`head`、`pouch`、`wing_R/L`、`leg_R/L → knee_R/L`。
- 由于 B3D 在 Luanti 中只有一条时间轴，动画被切成首尾都是“中立姿态”的三段，靠 `set_animation({x=a,y=b})` 选取并循环：

  | 段 | 帧范围 | 说明 |
  |---|---|---|
  | idle | 0 – 24 | 呼吸起伏、左右张望、袋子轻晃（8 fps） |
  | ride | 24 – 40 | 曲柄 1 圈、车轮 2 圈、身体颠簸、翅膀半张（速度自适应 fps） |
  | ring | 40 – 52 | 蓄力 → 仰头张嘴、双翅高举扇动、身体上纵（24 fps，单次播放） |

- 所有部件通过 BONE 权重 1.0 刚性绑定到各自关节，在 Luanti 的蒙皮网格上做刚体动画。
- 重新生成资源：`cd pelican_bike && python3 tools/gen_textures.py && python3 tools/gen_model.py && python3 tools/gen_sounds.py && python3 tools/render_preview.py --icon textures/pelican_bike_item.png`（需要 `numpy`、`Pillow`、`ffmpeg`）。

## 排错

- **找不到物品 / 进游戏没反应**：确认世界配置里有 `load_mod_pelican_bike = true`，且没有把文件夹套了两层（路径应为 `mods/pelican_bike/mod.conf`）。
- **实体不可见或模型报错**：确认客户端版本 ≥ 5.4；模型文件 `models/pelican_bike.b3d` 与 `textures/pelican_bike_entity.png` 是否完整。
- **下车后人物模型不见了**：极少数情况下（如骑乘中服务器崩溃）玩家外观可能残留隐藏状态；重新进入世界时模组会自动恢复，也可以在聊天框让管理员执行 `minetest.get_player_by_name("名字"):set_properties({visual_size={x=1,y=2,z=1}})`。

## 许可

- 代码与生成的资源（模型、贴图、音效）均为本项目原创，以 **MIT License** 发布，可自由用于整合包、服务器与二次创作。