# 客户端模组清单与中文功能作用说明（Minecraft 26.3 Fabric · 20270102 版 · 共 44 个模组 + 4 层高清汉化美化材质栈）

本客户端遵循 **「轻客户端、重服务端、高容错双层校验」** 生产级原则：
- **所有纯服务端地形/建筑/治理模组**（如 `Terralith`、`Incendium`、`Flan`、`Universal Shops`、`Ledger`、`Multiworld`、`ViaVersion`、`FabricTailor`、`c2me`）均剥离至家庭 Linux 双子服运算，客户端零负担。
- **双层容错与无侵入临时热注入机制**：
  - **关键核心文件 (`critical`，共 21 个核心玩法/前置模组 + 3 个核心基线配置)**：进重工业核电主服 (`industrial`) 防崩溃必需。若残缺旧客户端平时直接点击启动（未手动运行更新脚本），启动器 `PreLaunchCommand` 将通过 `-Dfabric.addMods=@../ephemeral_runtime_mods.txt` 从外部缓存**无侵入临时内存挂载**所缺关键模组，退出游戏后 `minecraft/mods/` 目录 100% 原样零改动；若双击根目录 `【一键同步服务器最新模组与配置】在线热更新.bat`，则执行全量 SHA-256 关键基线修复与残损/重复旧版 JAR 自动归档隔离。
  - **体验增强可选文件 (`optional`，共 22 个渲染/HUD/辅助/服务端兼容模组 + 说明文档)**：即使客户端自行增删或版本不一致，**依然可 100% 直连进入 `industrial` 重工业主服**，绝不因非关键文件差异被拦截降级。

---

## 一、核心工业科技、蒸汽动力与铁路自动化模块（4 个 · `critical`）

| 模组文件名 (JAR) | 中文名称 | 具体功能与玩法作用说明 |
| :--- | :--- | :--- |
| `create-fly-26.3-6.0.9-2.jar` | **机械动力 26.3 移植版** (Create Fly) | 整合包机械自动化核心：提供水车、风车、蒸汽引擎、齿轮传动杆、传送带、动力臂、粉碎轮、流体管道、动态移动结构与列车组装系统。 |
| `Steam_Rails-1.7.3.4-fly-mc26.3.jar` | **机械动力：汽鸣铁道与齿轮扩展** (Steam 'n' Rails) | 机械动力专属扩展：新增窄轨/宽轨铁路系统、单轨吊厢、链条传动、工业铁桁架、16 色互不串流染色流体管与辉光传送带。 |
| `TechReborn-6.2.1.jar` | **科技复兴** (TechReborn) | 经典 1.7.10《工业时代2 (IC2)》与《格雷科技》精神正统续作：包含橡胶树、打粉机、电炉、太阳能/风力/水力发电、量子装甲、**裂变核反应堆**与**聚变核反应堆**重工业电力体系。 |
| `alaindustrial-fabric-26.3-0.1.239.jar` | **Ala 高压蒸汽与沸水核反应堆工业** (Ala Industrial) | 硬核热核与蒸汽发电扩展：新增沸水核反应堆立柱、强化耐热高压蒸汽管道、真实压力蒸汽羽流喷射特效与工业嘶鸣音效。 |

---

## 二、经典 BC 采石场与可视化透明物流管道模块（2 个 · `critical`）

| 模组文件名 (JAR) | 中文名称 | 具体功能与玩法作用说明 |
| :--- | :--- | :--- |
| `EnhancedQuarries-fabric-1.7.4.jar` | **增强型 BC 采石场与建造机** (Enhanced Quarries) | 经典 1.7.10 BuildCraft 红黄黑施工框线采石场正统复刻：包含自动挖矿采石场 (Quarry)、填充机、建造机与水泵，**可直接插上科技复兴电缆用 EU 电力驱动**。 |
| `logistics-0.8.13+mc26.3.fabric.jar` | **现代透明物流管道** (Logistics / BC Pipes) | 复刻看得见物品在透明管道内高速流动的经典物流体验：含提取管、加速管、单向管、分类过滤路由管与真空吸入管，无缝衔接采石场与工业机器。 |

---

## 三、中国国内网络多源皮肤与显卡帧率渲染加速模块（9 个 · 渲染类为 `optional`）

| 模组文件名 (JAR) | 中文名称 | 具体功能与玩法作用说明 |
| :--- | :--- | :--- |
| `CustomSkinLoader_Universal-15.2.jar` | **国内多源高可用皮肤加载器** (CustomSkinLoader) | **中国大陆免代理直连皮肤核心**：已预置 `CustomSkinLoader.json` 将国内高速 **LittleSkin CDN (`https://littleskin.cn/csl/`)** 设为第一顺位，依次回退 Mojang 正版、ElyBy 与本地离线皮肤；配合服务端 `FabricTailor` (`/skin set`) 实现离线/正版全员高清皮肤与披风显示。 |
| `sodium-fabric-0.9.2+mc26.3.jar` | **钠 · 现代渲染引擎** (Sodium) | 彻底重写原版区块地形 OpenGL 渲染管线，大幅提升帧率并降低 CPU/GPU 渲染耗时（已针对 Intel / AMD 核显与 NVIDIA 独显做稳定性调优）。 |
| `iris-fabric-1.11.7+mc26.3.jar` | **Iris 光影加载器** (Iris Shaders) | 与 Sodium 深度协同的高性能光影引擎，支持一键按 `K` 开关光影及读取 `shaderpacks/*.zip.txt` 个性化参数配置。 |
| `ImmediatelyFast-Fabric-1.17.1+26.3.jar` | **立即加速 · 实体与UI批处理** (ImmediatelyFast) | 大幅加速机器动态结构、掉落物、背包 GUI 界面、文字与小地图的即时渲染批次合并，显著提升复杂工业基地内的最低帧。 |
| `entityculling-fabric-1.11.3-mc26.3.jar` | **实体视线遮挡剔除** (EntityCulling) | 利用后台多线程路径追踪，自动跳过墙壁/山体背后看不见的生物、矿车与机器方块实体渲染，保护显卡算力。 |
| `moreculling-fabric-26.3-1.9.0.jar` | **更多方块面剔除** (MoreCulling) | 剔除告示牌背面文字、展示框 LOD 与多余不可见方块面（已配置立体高清树叶免剔除白名单，杜绝跨平台灰白树叶贴图异常）。 |
| `lithium-fabric-0.26.3-mc26.3.jar` | **锂 · 游戏物理与逻辑加速** (Lithium) | 在完全不改变原版特性的前提下，全面优化客户端物理碰撞箱、方块状态查询与流体/AI 运算效率。 |
| `ferritecore-9.0.0-fabric.jar` | **铁氧体磁芯 · 内存压缩** (FerriteCore) | 消除方块状态与材质模型加载时的重复内存对象，为客户端节省约 400MB~800MB 内存占用，消除 GC 卡顿。 |
| `fallingleaves-2.0.8+26.3.jar` | **落叶纷飞自然粒子** (Falling Leaves) | 为各类森林树木增添随微风缓缓飘落的超轻量级自然落叶环境粒子，营造生动的山林氛围。 |

---

## 四、联机实时网络延迟监测与近距离语音交互模块（4 个 · `optional`）

| 模组文件名 (JAR) | 中文名称 | 具体功能与玩法作用说明 |
| :--- | :--- | :--- |
| `realtime-net-hud-1.1.0-mc26.3.jar` | **1Hz 极简实时网络延迟微标** (自研定制 v1.1) | 每秒主动探测真实毫秒级 RTT 与网络抖动并同步至 Tab 列表；左上角采用超低占屏微胶囊显示。默认按 **`-` 键**开关显示，按 **`=` 键**切换极简/详细诊断模式（可在按键绑定菜单自由改键）。 |
| `ping-display-26.3.jar` | **Tab 玩家列表毫秒级数字延迟** (Ping Display) | 将按下 `Tab` 键时原版模糊的 5 格绿条替换为直观的精确彩色数字毫秒值（如 `45ms`）。 |
| `fast-ip-ping-v1.0.13-mc26.3.jar` | **多人列表极速并发测速** (Fast IP Ping) | 打开多人游戏界面时，跳过原版缓慢的逆向 DNS 反查阻塞，瞬间并发测出 5 条联机线路的在线状态与延迟。 |
| `voicechat-fabric-2.6.27+26.3.jar` | **简单近距离语音聊天** (Simple Voice Chat) | 联机游戏内原生 3D 空间方位语音通话（离得近声音大、离得远声音小），按 `V` 键呼出语音设置面板（走 UDP 24454 端口）。 |

---

## 五、合成配方、小地图、输入法防误触与日常便捷辅助模块（7 个 · `optional`）

| 模组文件名 (JAR) | 中文名称 | 具体功能与玩法作用说明 |
| :--- | :--- | :--- |
| `RoughlyEnoughItems-26.3.825.jar` | **REI 物品管理器与合成表查询** (Roughly Enough Items) | 打开背包右侧直接检索所有工业机器、齿轮与管道的合成配方、打粉/熔炼用途（鼠标悬停物品按 `R` 查合成、按 `U` 查用途，双端同步兼容）。 |
| `Jade-mc26.3-Fabric-26.3.5.jar` | **Jade 方块与机器状态信息浮窗** (Jade) | 准星对准方块或机器时，在屏幕顶部直观显示方块名称、挖掘工具、科技复兴储电盒电量、流体罐液位与箱子内容预览。 |
| `appleskin-fabric-mc26.3-3.0.10.jar` | **苹果皮 · 饱食度与饱和度可视化** (AppleSkin) | 在饥饿条上直观显示金色的隐藏饱和度护盾以及手持食物可恢复的饱食度数值。 |
| `xaerominimap-fabric-26.3-26.6.2.jar` | **Xaero 高清小地图与路径点** (Xaero's Minimap) | 右上角实时显示周边地形、洞穴与生物雷达；支持按 `B` 新建基地/矿洞路径点、死亡自动记录坐标点。 |
| `IMBlocker-7.3.3-fabric-26.1+.jar` | **中文输入法智能防误触** (IMBlocker) | 走路、战斗、操作移动时**自动禁用中文输入法候选框**（彻底解决按 `WASD` 弹出拼音卡住人物）；打开聊天框、告示牌或 REI 搜索框时**自动唤醒中文输入**。 |
| `InventoryProfilesNext-fabric-26.3-2.3.8.jar` | **IPN 一键背包整理与自动补货** (Inventory Profiles Next) | 支持按 `R` / 按钮一键分类整理背包与箱子、工具耐久耗尽前自动从背包替换同款工具、快捷锁定常用物品槽位。 |
| `xplus-autofish-2.0.0-fabric-mc26.3.jar` | **自动钓鱼辅助** (Autofish) | 休闲挂机钓鱼时自动检测浮漂咬钩并收杆重抛。 |

---

## 六、底层 API 与多模组共享前置运行库（8 个 · 核心前置为 `critical`）

| 模组文件名 (JAR) | 中文名称 | 具体功能与依赖方说明 |
| :--- | :--- | :--- |
| `fabric-api-0.170.0+26.3.jar` | **Fabric 核心官方 API** (`critical`) | 几乎全部 Fabric 模组赖以注册按键、方块、网络包与渲染事件的官方标准接口库。 |
| `fabric-language-kotlin-1.14.2+kotlin.2.4.21.jar` | **Kotlin 语言运行库** (`critical`) | 为 `IMBlocker`、`InventoryProfilesNext (IPN)` 等使用 Kotlin 编写的模组提供运行时支持。 |
| `architectury-fabric-22.0.5.jar` | **Architectury 跨平台抽象库** (`critical`) | `RoughlyEnoughItems (REI)` 等跨加载器大型模组的必需核心前置库。 |
| `cloth-config-26.3.158.jar` | **Cloth Config 图形配置界面库** (`critical`) | 为 `REI`、`MoreCulling`、`AppleSkin` 等模组生成统一美观的游戏内配置界面与配置文件解析器。 |
| `ForgeConfigAPIPort-v26.3.1-mc26.3.x-Fabric.jar` | **Forge TOML 配置兼容接口** (`critical`) | 为 `Create Fly` 与 `Steam 'n' Rails` 提供多层级服务端/客户端 `.toml` 配置文件读写能力。 |
| `RebornCore-6.2.1.jar` | **复兴核心前置库** (`critical`) | `TechReborn (科技复兴)` 与 `Enhanced Quarries (BC采石场)` 的共享电力（EU 能源网）、GUI 与机器底层框架。 |
| `mcpitanlib-4.0.9-26.3-fabric.jar` | **Pitan76 模组公共前置库** (`critical`) | `Enhanced Quarries (增强型 BC 采石场)` 必需的跨版本注册表与方块实体前置库。 |
| `libIPN-fabric-26.3-6.9.0.jar` | **libIPN 界面与配置基础库** (`optional`) | `InventoryProfilesNext (一键背包整理)` 专用的底层 UI 控件与配置持久化库。 |

---

## 七、核电电脑中控、百万矿石仓储、自定义 NPC、圈地联动与自定义传送门（9 个）

| 模组文件名 (JAR) | 中文名称 | 具体功能与玩法作用说明 |
| :--- | :--- | :--- |
| `cc-tweaked-26.3-fabric-1.122.0.jar` | **CC: Tweaked 电脑与核电大屏总控** (`critical`) | 经典 ComputerCraft 正统续作：提供可编程电脑、无线调制解调器、多方块巨型彩色监视器与自动挖矿海龟，可实时监控核反应堆与列车时刻表。 |
| `toms_storage_fabric-26.3-2.12.2.jar` | **Tom 简易整合仓储终端** (`critical`) | 将全基地数百个箱子与抽屉串联为统一的图形化合成检索终端，并支持无线存储终端远程存取百万矿石。 |
| `StorageDrawers-fabric-26.3.0.1.jar` | **储物抽屉** (Storage Drawers, `critical`) | 工业大宗物资可视化分类抽屉墙：正面直观显示矿物图标与储量，支持抽屉控制器一键存入整包采石场矿石。 |
| `easy_npc-fabric-26.3-7.23.0.jar` | **Easy NPC 自定义角色核心** (`critical`) | 新一代自定义 NPC 核心：支持在主城与基地放置商人、守卫、引导员，自定义皮肤、姿态、语音气泡与交互事件。 |
| `easy_npc_config_ui-fabric-26.3-7.23.0.jar` | **Easy NPC 可视化图形编辑器** (`critical`) | 游戏内全图形化中文 NPC 捏人与多分支对话树、商店交易绑定、点击触发传送指令配置界面。 |
| `easy_npc_bundle-fabric-26.3-7.23.0.jar` | **Easy NPC 完整套件联动包** (`critical`) | 串联 Easy NPC 核心与图形配置界面的官方聚合模块。 |
| `open-parties-and-claims-fabric-26.3-0.34.1.jar` | **OPAC 组队与小地图区块圈地** (`optional`) | 与客户端已内置的 Xaero 小地图原生联动：打开地图即可可视化框选领地区块、组建工业合作小队共享机器与箱子权限（客户端未装也不影响进工业服）。 |
| `CustomPortals-4.1.0+26.3.jar` | **自定义材质跨世界传送门** (`critical`) | 支持使用任意原版或工业方块搭建传送门框，使用彩色传送符文点火配对，实现跨基地与跨独立世界物理传送。 |
| `yet_another_config_lib_v3-3.9.12+26.3-fabric.jar` | **YACL v3 现代配置界面库** (`critical`) | Custom Portals 等现代 Fabric 模组必需的高性能配置与渲染前置库。 |
| `mc-edge-clientguard-26.3.jar` | **MC Edge 客户端兼容防断连护盾** (`optional`) | 仅客户端可选加载 (`environment: client`)，配合服务端 `mc-edge-crashguard` 提供实验测试方块与异常网络包安全兜底，第三方或残缺客户端无需安装亦可 100% 进服。 |

---

## 八、四层置顶视觉美化、全模组精校汉化与护眼字体材质包栈（`resourcepacks/`）

1. `【舒服细致64x-保留清晰原版字体】Soartex高清材质包.zip`：负责全游戏建筑方块、机器环境与自然山水的柔和细腻 64x 高清纹理。
2. `【置顶东亚时尚角色生物美化包】舒服细致叠加皮肤替换.zip`：叠加于 Soartex 之上，将全部 9 套宽臂/细臂默认角色皮肤与僵尸、尸壳、溺尸、骷髅、流浪者、凋灵骷髅替换符合中国大陆与台湾审美的 256x 高清时尚角色与清爽卡通化生物贴图。
3. `【置顶母语精校汉化包】全模组方块物品与视频设置完整中文.zip`：覆盖 39 个命名空间、2,610 条词条，实现创造物品栏、REI 配方、小地图圈地、物流管道、采石场、机械动力思索与钠/Iris 视频设置界面的 100% 母语级中文显示。
4. `【置顶护眼字体包】强制保留原版清晰中文字体.zip`：处于最高优先级，确保在开启任何高清材质包时均强制锁定清晰锐利的原版中文矢量/点阵混排字体。
