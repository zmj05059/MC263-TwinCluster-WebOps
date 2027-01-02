# 服务端模组清单与中文功能作用说明（Minecraft 26.3 Fabric · 20270102 双子服架构 · 工业主服 60 个 / 互通共生服 37 个）

家庭 Linux 服务器（`mc-edge-host`）采用 **Velocity 前端智能网关 (`:25565` TCP + Geyser 2.13.0 `:19132` RakNet UDP & NetherNet TCP + `:19133` WebRTC UDP) + 重工业核电主服 (`industrial :25567`, 60 模组) + 全版本/零模组/手机基岩同图互通服 (`crossplay :25566`, 37 纯服务端模组)** 双子服架构：
- **完整整合包 / 非关键模组差异 / 临时热注入电脑玩家**：直连进入 `industrial` 游玩核电、机械动力、CC 电脑中控、百万矿石仓储与自定义 NPC（Velocity `McEdgeTwinRouter` 已开启 `AvailableCommandsPacket` 零拷贝透传，彻底杜绝模组自定义 Brigadier 指令参数解码回退），随时输入 `/hub` 无缝切至 `crossplay` 与手机/原版朋友同图联机，输入 `/ind` 返回工业服。
- **跨游戏版本（1.12~1.21.x / 26.1~26.4）或未走启动器热注入的纯原版/缺核心模组电脑玩家**：由 `McEdgeTwinRouter` 在握手阶段智能识别并**自动无感切换进入 `crossplay` 互通服**，绝不掉线报错。
- **手机/平板基岩版玩家**：无需安装任何模组，填入地址直连进入 `crossplay` 互通服与电脑玩家同图生存。

| 分类 | 模组文件名 (JAR) | 中文名称 | 部署范围与服务端具体职责说明 |
| :--- | :--- | :--- | :--- |
| **防崩护甲** | `mc-edge-crashguard-26.3.jar` | **MC Edge 服务端防崩与防断连护甲** | **双子服通用 (`environment: server`)**：纯服务端加载（残缺/第三方客户端零依赖），在 `preLaunch` 阶段补齐 `EnhancedQuarries` / `MCPitanLib` 在 MC 26.3 Mojmap 缺失的全部 12 类反射映射（彻底根治右键测试采石场/蓝图库方块崩服断连），并提供网络包异常隔离、故障方块实体自愈隔离与幽灵登录会话自动清理 4 重 Mixin 防护。 |
| **国内皮肤** | `fabrictailor-2.11.0.jar` | **FabricTailor 服务端全员皮肤引擎** | **双子服通用（已注入完整 `zh_cn` 中文）**：解决中国大陆网络环境下离线/混合联机全员皮肤同步显示，默认向全体玩家开放 `/skin set`（支持正版 ID、国内直连 URL 贴图、本地上传皮肤），与客户端 `CustomSkinLoader`（LittleSkin 国内 CDN 首选）完美互补。 |
| **指令桥接** | `mc-edge-proxycmds-26.3.jar` | **双子服网关指令树补全桥** | **双子服通用**：配合 Velocity 网关模组指令树零拷贝透传机制，在双后端原生注册 `/hub`、`/crossplay`、`/hutu`、`/ind`、`/industrial`、`/gongye`、`/twin`、`/cluster` 语法高亮与 Tab 自动补全，实际切服由前端 Velocity 零延迟拦截执行。 |
| **史诗地形** | `Terralith_26.3_v2.6.5+26.3.jar` | **Terralith 史诗主世界群系** | **双子服通用**：纯服务端利用原版方块重构近百种高山、峡谷、火山与浮空森林群系，客户端零负担。 |
| **史诗地形** | `Incendium_26.3_v5.5.4+26.3.jar` | **Incendium 下界生态大修** | **双子服通用**：纯服务端新增 8 大下界群系与高难度下界城堡/Boss 遗迹结构。 |
| **史诗地形** | `lithostitched-2.0.6-fabric-26.3.jar` | **Lithostitched 世界生成扩展库** | **双子服通用**：世界生成结构拼图与群系注入性能优化底层库。 |
| **冒险遗迹** | `dungeons-and-taverns-6.2.0.jar` | **地牢与酒馆史诗遗迹** | **双子服通用**：纯原版方块生成翻新要塞、远古城市与野外酒馆塔楼（手机端与原版端直接可见）。 |
| **冒险遗迹** | `Structory_26.1_v1.3.15.jar` | **Structory 季节聚落与废墟** | **双子服通用**：纯服务端自然融入林间小屋、船墓、山顶瞭望塔等景观遗迹。 |
| **工业核心** | `create-fly-26.3-6.0.9-2.jar` | **机械动力 26.3** (Create Fly) | **仅工业主服**：服务端应力网络、流体、传送带、列车调度与动态结构物理同步核心。 |
| **工业核心** | `Steam_Rails-1.7.3.4-fly-mc26.3.jar` | **机械动力：汽鸣铁道** | **仅工业主服**：服务端窄轨/单轨铁路、链条传动与染色流体管逻辑。 |
| **工业核心** | `TechReborn-6.2.1.jar` | **科技复兴** (TechReborn) | **仅工业主服**：服务端矿物世界生成、EU 电网机器与裂变/聚变核反应堆发电模拟。 |
| **工业核心** | `alaindustrial-fabric-26.3-0.1.239.jar` | **Ala 高压蒸汽与沸水反应堆** | **仅工业主服**：服务端沸水核反应堆热力学、高压蒸汽管网传输模拟。 |
| **采石物流** | `EnhancedQuarries-fabric-1.7.4.jar` | **增强型 BC 采石场** | **仅工业主服**：服务端采石场自动区块挖掘、流体抽取与 EU 耗电运算。 |
| **采石物流** | `logistics-0.8.13+mc26.3.fabric.jar` | **现代透明物流管道** | **仅工业主服**：服务端管道智能物品路由、提取与容器交互逻辑。 |
| **核电仓储** | `cc-tweaked-26.3-fabric-1.122.0.jar` | **CC: Tweaked 核电中控电脑** | **仅工业主服**：服务端 Lua 电脑虚拟机、红石/外设总线与核电监控大屏同步。 |
| **核电仓储** | `toms_storage_fabric-26.3-2.12.2.jar` | **Tom 简易百万矿石整合仓储** | **仅工业主服**：大容量多箱/抽屉网络统一检索与合成终端服务端同步。 |
| **核电仓储** | `StorageDrawers-fabric-26.3.0.1.jar` | **Storage Drawers 储物抽屉** | **仅工业主服**：大宗矿物抽屉网络与抽屉控制器服务端高速存取逻辑。 |
| **自定义NPC** | `easy_npc-fabric-26.3-7.23.0.jar` (+`config_ui`/`bundle`) | **Easy NPC 自定义角色套件 (3 JAR)** | **仅工业主服**：服务端 NPC 实体持久化、对话剧情树、商店交易与指令触发动作。 |
| **圈地防熊** | `flan-26.3-1.12.9-fabric.jar` | **Flan 纯服务端领地与子地皮** | **双子服通用**：金锄头 2D/3D 圈地、主城商业街子地皮划分、防越界破坏（手机基岩版与原版直用）。 |
| **圈地防熊** | `open-parties-and-claims-fabric-26.3-0.34.1.jar` | **OPAC 组队与区块圈地** | **仅工业主服（客户端可选）**：配合客户端 Xaero 地图实现可视化区块领地与好友组队权限共享；未装客户端亦可直连工业服。 |
| **圈地防熊** | `ledger-1.3.25.jar` | **Ledger 方块与容器查账回滚** | **双子服通用**：记录所有方块破坏放置与箱子存取流水，支持 `/ledger inspect` 查账与区域一键无损回滚。 |
| **全息商店** | `universal_shops-1.16.0+26.3.jar` (+`polymer-bundled`) | **Universal Shops 原版化全息商店** | **双子服通用**：纯服务端实现全息悬浮展示箱子商店，支持以物易物与系统收购（手机与电脑通用）。 |
| **分级指令** | `essential_commands-0.42.0-mc26.3.jar` | **Essential Commands 核心传送指令** | **双子服通用**：提供 `/home`、`/sethome`、`/tpa`、`/tpaccept`、`/spawn`、`/back`、`/warp`、`/rtp` 等全套经典指令。 |
| **权限引擎** | `LuckPerms-Fabric-5.5.85.jar` + `fabric-permissions-api-0.7.0.jar` | **LuckPerms 四级权限引擎** | **双子服通用**：严格锁定 26.3 `SharedSuggestionProvider` ABI 兼容版本 `0.7.0`，划分 `default`、`vip`、`moderator`、`admin` 四级指令权限与回家配额。 |
| **多世界门** | `Multiworld-Fabric-bundle.jar` (+`iCommon-Fabric-bundle.jar`) | **Multiworld 动态多世界引擎** | **双子服通用**：单服务端内在线创建/挂载独立存档地图（商业地皮界、资源刷矿界、外部导入存档）。 |
| **多世界门** | `CustomPortals-4.1.0+26.3.jar` (+`yet_another_config_lib_v3`) | **Custom Portals 自定义传送门** | **仅工业主服**：任意方块搭门框 + 染色符文配对跨基地/跨世界物理传送门。 |
| **跨版互联** | `ViaFabric-0.4.22+188-26.x.jar` | **ViaFabric 跨版本协议桥** | **双子服通用**：赋能服务端接收不同 Minecraft Java 版本客户端的协议转换接入。 |
| **跨版互联** | `ViaVersion-5.13.3-SNAPSHOT.jar` | **ViaVersion 向上兼容协议库** | **双子服通用**：支持更新协议号（如 26.4+）的客户端平滑握手进服。 |
| **跨版互联** | `ViaBackwards-5.13.2.jar` | **ViaBackwards 向下兼容协议库** | **双子服通用**：支持 1.20.x / 1.21.x / 26.1 / 26.2 等旧版客户端向下转换进 `crossplay` 同图游玩。 |
| **跨版互联** | `ViaRewind-4.2.1.jar` | **ViaRewind 远古跨版本兼容库** | **双子服通用**：将向下兼容协议范围进一步延伸至更早期经典 Java 版本。 |
| **跨端群组** | `FabricProxy-Lite-2.12.0.jar` | **Velocity 现代转发鉴权桥** | **双子服通用**：校验前端 Velocity 网关 `modern` 转发密钥并原生承接 Floodgate Xbox 基岩版 `.玩家名` 免正版身份（配合 LuckPerms `allow-invalid-usernames = true`）。 |
| **多核性能** | `c2me-fabric-mc26.3-0.4.2-alpha.0.116.jar` | **C2ME 多线程区块引擎** | **双子服通用**：将区块生成、IO 读写与噪声计算并行分发至 Xeon 多核线程，消除跑图卡服。 |
| **多核性能** | `lithium-fabric-0.26.3+mc26.3.jar` | **锂 · 服务端游戏逻辑加速** | **双子服通用**：优化生物 AI 寻路、漏斗传输、方块刻与物理碰撞性能，保障 20 TPS 满帧。 |
| **多核性能** | `ScalableLux-fabric-mc26.3-0.3.0-alpha.0.6-all.jar` | **ScalableLux 多线程光照引擎** | **双子服通用**：极大加速区块生成与大范围采石场挖掘时的天空/方块光照重算。 |
| **多核性能** | `ferritecore-9.0.0-fabric.jar` | **铁氧体磁芯 · 内存压缩** | **双子服通用**：大幅压缩双 JVM 常驻方块状态表内存占用。 |
| **多核性能** | `servercore-fabric-1.5.20+26.3.jar` | **ServerCore 服务端动态调优** | **双子服通用**：动态优化实体激活距离与刷怪周期，大型自动化基地依然稳定 20 TPS。 |
| **多核性能** | `alternate-current-mc26.3-1.9.0.jar` | **Alternate Current 红石加速** | **双子服通用**：非递归算法重写红石线更新，消除高频红石卡顿。 |
| **多核性能** | `Clumps-fabric-26.3-26.3.2.jar` | **经验球智能聚拢** (Clumps) | **双子服通用**：将散落经验球合并为单个高额经验球，杜绝实体堆积。 |
| **多核性能** | `krypton-0.3.2.jar` | **Krypton 网络协议栈加速** | **双子服通用**：原生 `libdeflate` + OpenSSL Netty 管线加速，降低区块封包延迟。 |
| **运维监控** | `spark-1.10.187-fabric.jar` + `vtps-2.8.4.3.jar` | **Spark 剖析器 & vTPS 监控** | **双子服通用**：提供 `/spark tps` 火焰图剖析与游戏内 Tab 栏实时 TPS/MSPT 播报。 |
| **运维建造** | `Chunky-Fabric-1.5.66.jar` + `worldedit-mod-7.4.6.jar` | **Chunky 预生成 & 创世神建筑** | **双子服通用**：后台静默预生成半径区块 + 管理员批量地形建筑编辑。 |
| **双端协同** | `RoughlyEnoughItems-26.3.825.jar` + `Jade` + `appleskin` | **REI 配方 / Jade 储量 / 饱和度同步** | **仅工业主服（客户端可选）**（`voicechat-fabric-2.6.27+26.3.jar` 3D 语音在工业服 `:24454` 与互通服 `:24455` 双端均启用，客户端未装亦可进工业服）。 |
| **前置运行库** | `fabric-api-0.170.0+26.3.jar` / `fabric-language-kotlin` / `ForgeConfigAPIPort` / `architectury` / `cloth-config` / `RebornCore` / `mcpitanlib` | **26.3 核心运行库矩阵** | 按需装载于工业服与互通服，全部通过 `fabric.mod.json` 与 `javap` 字节码级零缺失、零冲突校验。 |
