# MC 26.3 Twin-Cluster & WebOps Control Center (`v2027.01.02`)

<p align="center">
  <strong>生产级 Minecraft 26.3 Fabric 双子服互通群组 · 服务端防崩护甲 (`McEdgeCrashGuard`) · 安卓/iOS 双协议三通道基岩互通 (`Geyser 2.13.0`) · WebOps 双服地图归属池与在线建筑修改工坊 · 2,610 词条全模组母语汉化与东亚时尚角色美化平台</strong><br/>
  <em>Production-Grade Minecraft 26.3 Fabric Twin-Server Cluster · Server Anti-Crash Armor · Dual-Protocol (RakNet + NetherNet) Mobile Bedrock Gateway · Dual-Server Map Ownership Pool & Live In-Game Structure Workshop · Full `zh_cn` Mod/Shader Localization & East Asian Character Aesthetic Overlay</em>
</p>

<p align="center">
  <a href="#-中文项目主页-chinese-overview">🇨🇳 中文介绍</a> •
  <a href="#-english-overview">🌐 English Overview</a> •
  <a href="docs/ZERO_TO_PRODUCTION_DEPLOYMENT_AND_CLIENT_CUSTOMIZATION_GUIDE.md">📘 从零构建与客户端定制总手册 (Zero-to-Prod Guide)</a> •
  <a href="docs/USAGE_AND_WEBOPS_GUIDE.md">📗 多端联机使用与 WebOps 运维速查手册</a> •
  <a href="docs/PRIVATE_VAULT_SPECIFICATION.md">🔐 公私分离安全规范</a>
</p>

---

## 🇨🇳 中文项目主页 (Chinese Overview)

### 1. `v2027.01.02` 核心能力与生产级升级矩阵

本项目是一套面向**长期稳定运行、零停机自愈、电脑/安卓/iOS 无门槛同图联机、残缺第三方客户端高容错保护与三通道签名热更新**的生产级 **Minecraft 26.3 (OpenJDK 25)** 服务端与客户端全栈工程套件：

- **双子服同图互通群组（Velocity 4.4 零拷贝透传网关 + 重工业核电主服 + 全兼容互通共生服）**：
  - **重工业核电主服 (`industrial`, `127.0.0.1:25567`, 60 模组, ZGC 6GB)**：完整承载 `Create` 机械动力与汽鸣铁道、`TechReborn` 科技复兴、`AlaIndustrial` 高压沸水核反应堆、`Enhanced Quarries` + `Logistics` 透明物流管道、`CC: Tweaked` 核电中控电脑、`Tom's Simple Storage` + `Storage Drawers` 百万矿石仓储、`Easy NPC` 与 `Custom Portals`。
  - **全版本/零模组/手机基岩互通共生服 (`crossplay`, `127.0.0.1:25566`, 37 纯服务端模组, G1GC 2.5GB)**：**0 客户端模组要求**，内置 `Terralith` / `Incendium` / `Dungeons & Taverns` / `Structory` 原版化史诗地形遗迹、`Flan` 金锄头圈地、`Universal Shops` 全息商店（已内嵌中文）、`Ledger` 防熊查账回滚、`Essential Commands` + `LuckPerms` 四级权限与 `Multiworld` 动态多世界。
- **服务端防崩防断连护甲 (`mc-edge-crashguard-26.3.jar`) + 智能五态路由 (`McEdgeTwinRouter v2027.01.02`)**：
  - **彻底根治模组测试方块崩服与误跳互通服**：`mc-edge-crashguard` (`environment: server`，第三方与残缺客户端零依赖) 在 `preLaunch` 阶段自动向 `MCPitanLib` 注入 MC 26.3 Mojmap 缺失的 12 个核心类 + 10 字段 + 4 方法反射映射（根治放置/右键实验采石场与蓝图库方块崩服），并搭载网络包异常隔离、故障方块实体自愈隔离与幽灵登录会话清理 4 重 Mixin 护甲。
  - **智能区分「服务端重启维护」与「客户端缺模组」**：网关记忆已验证模组玩家身份，若 `industrial` 正在换图或重启，自动提示维护状态并在恢复后每 14 秒主动推送可点击的 `[/ind 一键返回工业主服]` 绿色按钮。
- **安卓 (`1.26.71.1+`) & iOS 官方基岩版双协议三通道高可用直连 (`Geyser 2.13.0`)**：
  - 启用 `transport: both` 双协议并发监听：**RakNet UDP (`:19132/udp`)** + **NetherNet (`:19132/tcp` 信令 + `:19133/udp` WebRTC 媒体流)**，优化 `mtu: 1200` 并关闭强制内置资源包分片阻塞，配合双服 LuckPerms `allow-invalid-usernames = true`，实现阿里云 BGP、樱花多线 UDP 与家庭原生 IPv6 三通道毫秒级进服不掉线。
- **WebOps `v2027.01.02` 可视化运维控制中心（`:8443` 受信任 HTTPS）**：
  - **20 秒同频多线延迟与双服在线人数占比遥测**：顶部延迟条与左侧工具栏同步显示总人数与占比，点击左侧人数卡片可展开**双子服实时在线玩家缩放栏**（区分 `💻` Java 与 `📱` 基岩玩家）。
  - **双服独立地图管理 + 「游戏地图归属」智能池 + 同种/交叉使用自动热备纯净重生**：纯 Python 解析 MC 26.3 `world_gen_settings.dat` 真实 64 位种子；新建与上传存档统一汇总于**游戏地图归属**池，当检测到双服使用**相同种子**或**跨服交叉指派**地图时，自动先对原地图执行不断线热备份，再按该种子创建干净隔离目录全新生图。
  - **紧凑缩进折叠备份树 + 底部「🏗️ 所运行地图的在线建筑与地形修改工坊」**：免停服一键读取在线玩家脚下坐标，支持在线生成迎宾广场/21×21 核电厂房平整地基/生态玻璃穹顶/传送门亭台、大体积分片填充、批量替换与建筑复制（默认执行前自动创建热备份保护快照）。
- **四层客户端高清材质栈（2,610 词条全模组与视频设置中文汉化 + 东亚时尚角色与人形生物 256x 美化）**：
  - 在保留 `Soartex 64x` 舒服细致建筑材质与顶层原版清晰字体的基础上，新增 `【置顶母语精校汉化包】`（39 个命名空间、2,610 条词条，含创造物品栏、REI、思索、小地图圈地及 Sodium/Iris 视频设置完整中文）与 `【置顶东亚时尚角色生物美化包】`（替换全部 9 套宽/细臂默认角色与僵尸/尸壳/溺尸/骷髅族系为清爽东亚时尚风格），并通过三通道 RSA-2048 签名热更新自动无损挂载激活。

### 2. 系统拓扑架构图 (System Architecture)

```mermaid
flowchart TD
    subgraph Clients["多形态玩家终端 (Multi-Profile Clients)"]
        PCFull["💻 PC Java 26.3 整合包 (44 模组 + 4层汉化美化材质栈)<br/>首选樱花 #1 / 次选阿里云 #2 · LittleSkin 国内皮肤"]
        PCPartial["🩹 残缺 / 第三方 / 旧版客户端<br/>可选模组100%容忍 · 缺核心模组自动无侵入内存热注入或无感进互通服"]
        Phone["📱 安卓 1.26.71+ / iOS 基岩版<br/>RakNet UDP :19132 + NetherNet (:19132 TCP / :19133 UDP) 三通道直连"]
        UpdaterCLI["🔄 一键签名热更新同步器<br/>主备双 RSA-2048 验签 · 自动无损激活新汉化包与角色美化包"]
    end

    subgraph EdgeNet["三通道高可用外网穿透与更新桥 (3-Channel HA Network)"]
        Sakura["🌸 樱花穿透高速多线<br/>Java TCP + 基岩 RakNet UDP + 热更新 IP-TLS"]
        Aliyun["☁️ 阿里云 ECS 三网 BGP<br/>frps 游戏/语音/双协议基岩(19132-19133) + :18480 热更新镜像"]
        IPv6["🌐 家庭原生公网 IPv6 直连<br/>:25565 / :19132 / :19133 / :8443 / :18480"]
    end

    subgraph HomeHost["家庭 Linux 主机 (OpenJDK 25 · 16GB RAM · SSD + 320GB HDD)"]
        Vel["⚡ Velocity 4.4 零拷贝透传网关 (:25565)<br/>Geyser 2.13.0 (transport: both) + Floodgate + McEdgeTwinRouter v2027.01.02"]
        Ind["🏭 重工业核电主服 industrial (127.0.0.1:25567)<br/>60 Mods · ZGC 6G · McEdgeCrashGuard 防崩护甲 + 核电/机械动力/仓储/NPC"]
        Cross["🌍 全兼容互通共生服 crossplay (127.0.0.1:25566)<br/>37 Pure-Server Mods · G1GC 2.5G · McEdgeCrashGuard + Via全协议栈/圈地/商店"]
        WebOps["🛡️ WebOps v2027.01.02 (:8443 HTTPS + :18480 热更新源)<br/>同频人数占比 + 双服地图归属池(同种防串档) + 运行地图在线建筑修改工坊"]
    end

    PCFull & PCPartial & Phone --> Sakura & Aliyun & IPv6 --> Vel
    Vel -->|"完整包 / 缺少可选模组 / 临时热注入直达 /ind"| Ind
    Vel -->|"基岩版 / 跨版本 / 纯原版无感进 /hub"| Cross
    Ind <-->|"/hub 与 /ind 零报错秒切 · 跨服聊天互通"| Cross
    UpdaterCLI -->|"三通道自动容灾拉取"| WebOps & Aliyun
    WebOps -->|"发布时实时推送签名包"| Aliyun
```

### 3. 仓库目录结构与公私分离形态 (Repository Layout)

> [!IMPORTANT]
> 本仓库严格遵循**公私完全分离（Zero-Secret Public Repo）**规范：所有生产级源码、防崩 Mixin 护甲、WebOps 前后端、汉化与角色美化资源包及脱敏配置模板（`*.example.*`）全部开源可复现；真实公网 IP、域名、隧道 Token、RCON 密码与 RSA-2048 私钥仅存于 `.gitignore` 排除的本地 `_private_vault/` 目录。详见 [公私分离安全规范](docs/PRIVATE_VAULT_SPECIFICATION.md)。

```text
MC263-TwinCluster-WebOps/
├── README.md                                  # 中英文双语项目主页 (v2027.01.02)
├── .gitignore                                 # 严格排除私钥、个人凭证与 _private_vault/
├── docs/
│   ├── ZERO_TO_PRODUCTION_DEPLOYMENT_AND_CLIENT_CUSTOMIZATION_GUIDE.md  # 从零构建双子服+客户端定制长期运维权威总手册
│   ├── USAGE_AND_WEBOPS_GUIDE.md                                        # 家庭双子服多端联机使用与 WebOps 运维速查手册
│   ├── MOBILE_BEDROCK_AND_CROSS_VERSION_GUIDE.md                        # 安卓/iOS 基岩版双协议三通道与跨版本联机指南
│   ├── SERVER_MODS_MANIFEST_CN.md                                       # 服务端 60/37 模组职责详表
│   ├── CLIENT_MODS_AND_SHADER_TUNING_CN.md                              # 客户端 44 模组、4层汉化美化材质栈与光影调优说明
│   └── PRIVATE_VAULT_SPECIFICATION.md                                   # 公开脱敏模板与本地私密保险箱映射规范
├── server/
│   ├── deploy.sh                              # 从零一键构建双子服群组 + WebOps + 热更新源安装脚本
│   ├── crashguard-src/                        # McEdgeCrashGuard (服务端防崩护甲) + ClientGuard 完整 Java/Mixin 源码
│   ├── velocity/                              # Velocity 配置、Geyser 2.13.0 双协议模板、McEdgeTwinRouter v2027.01.02 源码
│   ├── webops/                                # WebOps v2027.01.02 后端与前端控制台 (双服地图归属池 + 在线建筑修改工坊)
│   ├── ecs_mirror/                            # 阿里云 ECS (:18480) 独立签名镜像服务与 frps (19132-19133) 模板
│   ├── systemd/                               # 自愈 systemd 服务单元与 frpc / natfrp 脱敏模板
│   └── releases/                              # industrial (60 Mods) 与 crossplay (37 Mods) 锁文件与拉取器
└── client/
    ├── 【一键同步服务器最新模组与配置】在线热更新.bat   # 三通道 RSA-2048 验签全量修复与新材质包自动激活入口
    ├── pack_for_friends.ps1                   # 自动剥离 accounts.json 的纯净便携整合包构建脚本
    ├── updater/                               # 强校验同步器 + 无侵入运行时临时热注入/退场清理脚本
    ├── tools/                                 # RSA-2048 密钥生成器、servers.dat 生成器、字节码 ABI 兼容性校验器
    └── instances/26.3/                        # CustomSkinLoader 国内配置、置顶母语汉化包、置顶东亚角色生物美化包
```

---

## 🌐 English Overview

### 1. What's New in `v2027.01.02`?

**MC 26.3 Twin-Cluster & WebOps (`v2027.01.02`)** is a production-hardened, self-healing **Minecraft 26.3 (Fabric / OpenJDK 25)** multiplayer infrastructure and client lifecycle suite:

1. **Server-Side Anti-Crash & Anti-Disconnect Armor (`mc-edge-crashguard-26.3.jar`) + `McEdgeTwinRouter v2027.01.02`**:
   - Pure server-side (`"environment": "server"`) so incomplete or third-party clients require zero extra client mods.
   - Patches all 12 missing MC 26.3 Mojmap class/field/method reflection entries into `MCPitanLib`'s `LittleIntermediaryFallback` during `preLaunch` (permanently curing server crashes when placing/right-clicking `EnhancedQuarries` experimental/library blocks), backed by 4 runtime Mixin guards for packet handling, ticking block entities, custom payloads, and ghost login cleanup.
   - Velocity router distinguishes backend server maintenance/restarts from missing client mods and auto-notifies players with a clickable `[/ind]` return button within 14s of recovery.
2. **Dual-Protocol (`RakNet` + `NetherNet`) 3-Channel Mobile Bedrock Connectivity (`Geyser 2.13.0`)**:
   - Runs `transport: both` (`:19132/udp` RakNet + `:19132/tcp` built-in signaling + `:19133/udp` WebRTC media) with `mtu: 1200`, non-forced integrated packs, and `LuckPerms` dot-prefix username support (`allow-invalid-usernames = true`) for rock-solid Android `1.26.71.1+` & iOS connections across BGP IPv4, FRP UDP, and native IPv6.
3. **WebOps `v2027.01.02` Control Center**:
   - **Synchronized 20s Route Latency & Player Occupancy Sampling**: Displays live player count & occupancy ratio in both the top latency strip and left sidebar with an expandable per-subserver live player drawer.
   - **Dual-Server Independent World Cards + Map Ownership Pool (`游戏地图归属`)**: Pure-Python MC 26.3 `world_gen_settings.dat` 64-bit NBT seed extraction; automatic non-stop hot backup + clean isolated world regeneration whenever both servers share the **same seed** or **cross-use** a map.
   - **Compact Collapsible Indented Backup Trees & Live Running-Map Structure/Terrain Workshop**: Fetch live player coordinates over RCON, spawn preset plazas/21×21 industrial pads/glass domes/portal pavilions, or execute chunk-forceloaded sub-box fills, block replacements, and structure clones with automatic pre-edit hot-backup protection.
4. **Full `zh_cn` Localization Pack (2,610 Keys / 39 Namespaces) & 256x East Asian Character/Humanoid Aesthetic Overlay**:
   - Layered cleanly above `Soartex 64x` and below the crisp vanilla CJK font lock pack, translating every unlocalized mod block, item, Ponder scene, minimap claim UI, and Sodium/Iris video setting while replacing all 9 default skins (`wide` + `slim`) and humanoid mobs with fashionable East Asian visuals.

### 2. Documentation Index

| Document | Description |
| :--- | :--- |
| **[Zero-to-Production Deployment & Client Customization Guide](docs/ZERO_TO_PRODUCTION_DEPLOYMENT_AND_CLIENT_CUSTOMIZATION_GUIDE.md)** | Authoritative end-to-end manual consolidating zero-to-one Linux deployment, CrashGuard, Geyser 2.13.0 dual-protocol tuning, WebOps v2027.01.02, client localization/aesthetic packs, and troubleshooting playbooks. |
| **[Usage & WebOps Quick-Reference Guide](docs/USAGE_AND_WEBOPS_GUIDE.md)** | Quick connection guide for PC Java & Android/iOS Bedrock players, 1-click hot update, in-game commands, and WebOps daily workflows. |
| **[Server Mods Manifest (60 / 37 Mods)](docs/SERVER_MODS_MANIFEST_CN.md)** | Architectural breakdown of all JARs on `industrial` and `crossplay`. |
| **[Client Mods, 4-Layer Resource Pack Stack & Shader Guide](docs/CLIENT_MODS_AND_SHADER_TUNING_CN.md)** | Client `critical`/`optional` tiers, 4-layer localization/skin/font pack stack, and GPU-tiered Iris shader presets. |
| **[Public / Private Vault Security Specification](docs/PRIVATE_VAULT_SPECIFICATION.md)** | How sensitive production credentials and private RSA keys stay isolated in `_private_vault/`. |

---

## 📄 License

Released under the **MIT License** for project scripts, CrashGuard armor, Velocity router plugin, proxy command bridge mod, WebOps console, localization/aesthetic overlays, and client hot-updater tooling. Third-party Minecraft mods remain under their respective upstream licenses.
