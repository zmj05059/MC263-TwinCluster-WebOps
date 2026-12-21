# MC 26.3 Twin-Cluster & WebOps Control Center (`v2026.12.21`)

<p align="center">
  <strong>生产级 Minecraft 26.3 Fabric 双子服互通群组 · 全版本/缺模组/手机基岩同图容错网关 · 三通道双公私钥客户端热更新与 WebOps 运维平台</strong><br/>
  <em>Production-Grade Minecraft 26.3 Fabric Twin-Server Cluster · Cross-Version / Missing-Mod / Mobile Bedrock Same-Map Gateway · 3-Bridge Dual-RSA-2048 Client Hot-Updater & WebOps Platform</em>
</p>

<p align="center">
  <a href="#-中文项目主页-chinese-overview">🇨🇳 中文介绍</a> •
  <a href="#-english-overview">🌐 English Overview</a> •
  <a href="docs/ZERO_TO_PRODUCTION_DEPLOYMENT_AND_CLIENT_CUSTOMIZATION_GUIDE.md">📘 从零构建与客户端定制总手册 (Zero-to-Prod Guide)</a> •
  <a href="docs/MOBILE_BEDROCK_AND_CROSS_VERSION_GUIDE.md">📱 手机基岩与跨版本联机指南</a> •
  <a href="docs/PRIVATE_VAULT_SPECIFICATION.md">🔐 公私分离安全规范</a>
</p>

---

## 🇨🇳 中文项目主页 (Chinese Overview)

### 1. 项目定位与核心解决痛点

本项目是一套面向**长期稳定运行、零停机自愈、熟人多端无门槛联机与可持续热更新维护**的生产级 **Minecraft 26.3 (OpenJDK 25)** 服务端架构与客户端工程套件（构建基线：`20261221`）：

- **双子服同图互通架构（Velocity 智能网关 + 重工业主服 + 全兼容互通服）**：
  - **重工业核电主服 (`industrial`, `:25567`, 57 模组, ZGC 6GB)**：承载 `Create` 机械动力、`TechReborn` 科技复兴、`AlaIndustrial` 沸水核反应堆、`CC: Tweaked` 核电电脑中控室、`Tom's Simple Storage` + `Storage Drawers` 百万矿石智能仓储、`Easy NPC` 自定义角色等重度双端玩法。
  - **全版本/零模组/手机基岩互通共生服 (`crossplay`, `:25566`, 35 纯服务端模组, G1GC 2.5GB)**：**零客户端模组强制要求**，内置 `Terralith` / `Incendium` / `Dungeons & Taverns` / `Structory` 史诗原版化地形遗迹、`Flan` 金锄头圈地、`Universal Shops` 全息商店、`Ledger` 方块查账回滚、`Essential Commands` + `LuckPerms` 四级权限指令与 `Multiworld` 动态多世界。
- **四端无门槛高容错接入（自研 `McEdgeTwinRouter` 智能兼容路由插件）**：
  1. **完整 `20261221` 整合包电脑端**：默认进入 `industrial` 工业主服，游戏内随时输入 `/hub` 一键切至 `crossplay` 与手机/轻量化电脑好友同图生存，输入 `/ind` 秒回工业主服，双服聊天实时互通。
  2. **未更新模组 / 缺模组 / 纯原版 (Vanilla) 电脑端**：连接统一端口时，网关自动识别或拦截缺模组握手失败事件，**毫秒级无感平滑降级至 `crossplay` 互通服**，绝不弹出报错踢出界面。
  3. **跨游戏版本电脑端（`1.12.x ~ 1.20.x ~ 1.21.x ~ 26.1 ~ 26.2 ~ 26.4+`）**：网关自动识别协议号差异并直连 `crossplay`，由 `ViaFabric + ViaVersion + ViaBackwards + ViaRewind` 全协议栈实时转译同图游玩。
  4. **手机 / 平板基岩版（iOS / Android Bedrock）**：基于 `Geyser-Velocity (NetherNet TCP+UDP :19132) + Floodgate`，无需正版 Java 账号、无需安装任何模组，填地址即刻进服与电脑好友同图游玩。
- **三网高可用外网穿透矩阵**：同时支持 **樱花穿透高速多线（PC 多人列表首选 #1）**、**阿里云 ECS 三网 BGP 中继（次选 #2，含语音 UDP 与基岩双协议）** 与 **家庭原生公网 IPv6 直连**。
- **三通道高可用 + 主备双 RSA-2048 非对称公私钥客户端一键热更新体系**：
  - 朋友无需在每次增删模组或调优配置后重新下载 ~900MB 整合包，仅需在客户端目录双击 `【一键同步服务器最新模组与配置】在线热更新.bat`。
  - **三通道自动择优容灾拉取**：① 家庭主机樱花 IPv4 穿透（支持 TLS/HTTP `MSG_PEEK` 双模自适应穿透） -> ② 家庭主机原生公网 IPv6 -> ③ **阿里云 ECS 独立签名更新备用镜像服务 (`:18480`)**。
  - **主备双公私钥认证与防篡改校验**：必须在持有合法客户端私钥的整合包目录内运行方可触发握手下载；当 WebOps 后台一键弃用默认主公私钥（`primary`）时，朋友客户端脚本**自动零配置无缝切换至备用公私钥（`backup`）**完成验签更新，同时校验发布者 RSA-2048 清单签名与每文件 SHA-256。
- **WebOps `v2026.12.21` 一体化 HTTPS 运维控制中心 (`:8443`)**：
  - 实时硬件遥测（CPU 温度、双 JVM 物理内存、7 天 HDD 日志与地图回收站自动治理、RCON 零刷屏心跳）；
  - **地图管理双模块清晰分区**：**模块 A（根地图与种子世界生成器）** + **模块 B（在线多世界、三大自定义传送门落地场景与双子服四级玩家权限编排中心）**；
  - **客户端热更新推送与主备密钥管理台 (`#tab-updater`)**：可视化扫描待分发模组/配置、自动生成 RSA-2048 签名版本并实时推送同步至阿里云备用镜像站。

### 2. 系统拓扑架构图 (System Architecture)

```mermaid
flowchart TD
    subgraph Clients["多形态玩家终端 (Multi-Profile Clients)"]
        PCFull["💻 PC Java 26.3 完整整合包<br/>(42 客户端模组 · 首选樱花 / 次选阿里云)"]
        PCCompat["💻 PC 跨版本 (1.12~26.4) / 缺模组 / 原版端<br/>(高容错兼容接入)"]
        Phone["📱 手机/平板基岩版 (Bedrock)<br/>(零模组直连 NetherNet TCP+UDP 19132)"]
        UpdaterCLI["🔄 朋友客户端一键热更新脚本<br/>(主/备双 RSA-2048 私钥签名鉴权)"]
    end

    subgraph EdgeNet["三通道高可用外网穿透与更新桥 (3-Channel HA Network)"]
        Sakura["🌸 樱花穿透高速多线 (#1 首选)<br/>Java TCP + 基岩 TCP/UDP + 热更新 IP-TLS"]
        Aliyun["☁️ 阿里云 ECS BGP (#2 次选)<br/>frps 游戏/语音/基岩中继 + :18480 独立热更新镜像"]
        IPv6["🌐 家庭原生公网 IPv6 直连<br/>:25565 / :19132 / :8443 / :18480"]
    end

    subgraph HomeHost["家庭 Linux 主机 (OpenJDK 25 · 16GB RAM · SSD + 320GB HDD)"]
        Vel["⚡ Velocity 4.4 智能网关 (:25565 TCP)<br/>Geyser + Floodgate (:19132) + McEdgeTwinRouter"]
        Ind["🏭 重工业核电主服 industrial (127.0.0.1:25567)<br/>57 Mods · ZGC 6G · 核电/机械动力/CC电脑/百万仓储/NPC"]
        Cross["🌍 全兼容互通共生服 crossplay (127.0.0.1:25566)<br/>35 Pure-Server Mods · G1GC 2.5G · Via全协议栈/圈地/全息商店"]
        WebOps["🛡️ WebOps v2026.12.21 (:8443 HTTPS + :18480 热更新源)<br/>多世界三大传送门场景台 + 热更新签发推送中心"]
    end

    PCFull --> Sakura & Aliyun & IPv6
    PCCompat --> Sakura & Aliyun & IPv6
    Phone --> Sakura & Aliyun & IPv6
    Sakura & Aliyun & IPv6 --> Vel

    Vel -->|"26.3 完整模组默认进 /ind"| Ind
    Vel -->|"基岩版 / 跨版本 / 缺模组无感自动进 /hub"| Cross
    Ind <-->|"/hub 与 /ind 秒切 · 跨服聊天互通"| Cross

    UpdaterCLI -->|"通道1 樱花 / 通道2 IPv6"| WebOps
    UpdaterCLI -->|"通道3 灾备自动故障转移"| Aliyun
    WebOps -->|"发布新版本时实时同步签名包"| Aliyun
```

### 3. 仓库目录结构与公私分离形态 (Repository Layout & Public/Private Split)

> [!IMPORTANT]
> 本仓库为**公开（Public）开源工程形态**：所有代码、systemd 编排、Velocity 路由插件源码、WebOps 前后端、确定性模组 SHA-256 锁定清单及脱敏配置模板（`*.example.*`）全部公开可复现；而生产环境的真实 SSH 凭证、隧道 Token、RCON 密码与 RSA-2048 私钥严格存放在本地受 `.gitignore` 保护的 `_private_vault/` 目录中，绝不上传公网。详见 [公私分离安全规范](docs/PRIVATE_VAULT_SPECIFICATION.md)。

```text
MC263-TwinCluster-WebOps/
├── README.md                                  # 中英文双语项目总览主页
├── .gitignore                                 # 严格拦截私钥、密码与 _private_vault/ 私密目录
├── _private_vault/                            # [仅本地保留 · 未公开] 真实密钥对、隧道凭证与生产主机台账
├── docs/
│   ├── ZERO_TO_PRODUCTION_DEPLOYMENT_AND_CLIENT_CUSTOMIZATION_GUIDE.md  # 从零构建服务端+客户端定制长期运维总手册
│   ├── MOBILE_BEDROCK_AND_CROSS_VERSION_GUIDE.md                        # 手机基岩版与跨版本/缺模组电脑同图联机指南
│   ├── SERVER_MODS_MANIFEST_CN.md                                       # 服务端 57/35 模组职责详表
│   ├── CLIENT_MODS_AND_SHADER_TUNING_CN.md                              # 客户端 42 模组、光影分级调优与待办观察池
│   └── PRIVATE_VAULT_SPECIFICATION.md                                   # 公开模板与本地未公开私密文件映射规范
├── server/
│   ├── deploy.sh                              # 从零一键构建双子服群组 + WebOps + 热更新台安装脚本
│   ├── bin/                                   # mc-ctl / mc-dual-backup.sh / mc-net-heal / mc-setup-https
│   ├── velocity/                              # Velocity 网关配置模板与 McEdgeTwinRouter Java 完整源码
│   ├── webops/                                # WebOps v2026.12.21 后端 (:8443 + :18480) 与前端控制台
│   ├── ecs_mirror/                            # 阿里云 ECS (:18480) 独立签名备用镜像服务与 frps 模板
│   ├── systemd/                               # 全套高可用自愈 systemd 单元与 frpc/natfrp 脱敏模板
│   └── releases/                              # industrial (57 Mods) 与 crossplay (35 Mods) 确定性锁文件与自动拉取器
└── client/
    ├── 【一键同步服务器最新模组与配置】在线热更新.bat   # 分发给朋友的一键热更新入口
    ├── pack_for_friends.ps1                   # 免账号泄露纯净便携整合包一键构建脚本
    ├── updater/                               # PowerShell 三通道双公私钥自动切换热更新核心引擎
    ├── tools/                                 # RSA-2048 密钥对生成器、servers.dat 生成器、模组字节码兼容性校验器
    └── instances/26.3/minecraft/              # 客户端 42 模组确定性锁文件、中文清单与按显卡分级光影指南
```

### 4. 三步快速上手 (Quick Start)

1. **生成专属主备双 RSA-2048 密钥对（或从本地 `_private_vault/` 恢复）**：
   ```bash
   python3 client/tools/generate_rsa_keypairs.py --out-dir ./_generated_keys
   ```
2. **在 Linux 主机从零拉起完整双子服群组与 WebOps 控制中心**：
   ```bash
   python3 server/releases/fetch_server_mods.py
   sudo bash server/deploy.sh mc.yourdomain.example
   ```
3. **构建客户端或向朋友推送增量模组/配置更新**：
   - 登录 `https://<服务器地址>:8443` -> 打开 **「客户端热更新推送」** 页签 -> 点击 **「扫描并发布签名热更新」**；
   - 朋友电脑双击 `【一键同步服务器最新模组与配置】在线热更新.bat` 即可通过三通道自动校验同步！

---

## 🌐 English Overview

### 1. What Is This Project?

**MC 26.3 Twin-Cluster & WebOps (`v2026.12.21`)** is a production-hardened, self-healing **Minecraft 26.3 (Fabric / OpenJDK 25)** multiplayer infrastructure and client lifecycle toolkit engineered for zero-downtime operation, cross-platform accessibility, and frictionless long-term maintenance:

1. **Velocity Twin-Server Cluster (`industrial` + `crossplay`)**:
   - **`industrial` (`127.0.0.1:25567`, 57 Mods, ZGC 6GB)**: Heavy modded tech & automation server featuring *Create*, *TechReborn*, *AlaIndustrial* boiling-water nuclear reactors, *CC: Tweaked* computerized reactor control rooms, *Tom's Simple Storage* + *Storage Drawers* million-ore logistics, and *Easy NPC*.
   - **`crossplay` (`127.0.0.1:25566`, 35 Pure Server-Side Mods, G1GC 2.5GB)**: Zero client mods required! Features *Terralith*, *Incendium*, *Dungeons & Taverns*, *Structory*, *Flan* land claims, *Universal Shops* (Polymer holographic shops), *Ledger* block/container rollback, *Essential Commands*, 4-tier *LuckPerms* permissions, and *Multiworld*.
2. **Universal Client Tolerance (`McEdgeTwinRouter` Velocity Plugin)**:
   - **Full `20261221` Modpack PC Clients** join `industrial` by default and switch live between `/hub` (`crossplay`) and `/ind` (`industrial`) with bidirectional cross-server chat.
   - **Missing-Mod / Outdated-Modpack / Pure Vanilla PC Clients** are never kicked to an error screen—Velocity intercepts missing-mod configuration kicks from `industrial` in-flight and **transparently redirects them into `crossplay`**.
   - **Cross-Version PC Java Clients (`1.12.x ~ 1.20.x ~ 1.21.x ~ 26.1 ~ 26.2 ~ 26.4+`)** are automatically detected by protocol version and routed directly to `crossplay` via *ViaFabric + ViaVersion + ViaBackwards + ViaRewind*.
   - **Mobile & Tablet Bedrock Players (iOS / Android)** connect directly via *Geyser-Velocity (NetherNet TCP+UDP `:19132`) + Floodgate* with zero mods and play on the exact same `crossplay` world alongside PC friends.
3. **3-Channel High-Availability Network Penetration**:
   - Simultaneous external access via **SakuraFrp Multi-Line (#1 Primary in PC multiplayer list)**, **Aliyun ECS BGP Relay (#2 Secondary, including UDP Simple Voice Chat & Bedrock NetherNet)**, and **Native Public IPv6**.
4. **3-Bridge Dual-Keypair (Primary + Backup RSA-2048) Client Hot-Updater**:
   - Friends update mods, shader presets, and `servers.dat` with one double-click (`sync_client_updates.ps1`) instead of re-downloading ~900MB modpack archives.
   - Authenticated with asymmetric RSA-2048 request signatures (`X-MC-KeyId`, `X-MC-Timestamp`, `X-MC-Nonce`, `X-MC-Signature`). If the **Primary keypair** is deprecated in WebOps, distributed clients **automatically fail over to the Backup keypair** without manual intervention, pulling verified SHA-256 + publisher-signed manifests across SakuraFrp IP-TLS, Native IPv6, or the standalone **Aliyun ECS `:18480` Update Mirror**.
5. **WebOps `v2026.12.21` Management Console (`:8443` HTTPS)**:
   - Live CPU thermal/RAM/TPS telemetry, 7-day HDD log & world recycle-bin lifecycle automation, **Live Multiworld & 3 Custom Portal Scenarios Orchestrator** (cleanly separated alongside the Root Map Seed Generator), and **One-Click Signed Client Update Publisher**.

### 2. Documentation Index

| Document | Description |
| :--- | :--- |
| **[Zero-to-Production Server & Client Operations Guide](docs/ZERO_TO_PRODUCTION_DEPLOYMENT_AND_CLIENT_CUSTOMIZATION_GUIDE.md)** | Complete step-by-step handbook: building the Linux server from scratch, Velocity + Twin Fabric servers, 3-channel NAT traversal, WebOps deployment, **how to modify/add client mods & configs**, ABI verification, and pushing hot-updates. |
| **[Mobile Bedrock & Cross-Version PC Co-op Guide](docs/MOBILE_BEDROCK_AND_CROSS_VERSION_GUIDE.md)** | Illustrated connection tutorial for iOS/Android Bedrock players, cross-version Java players, and full-modpack PC players playing on the same map. |
| **[Server Mods Manifest (57 / 35 Mods)](docs/SERVER_MODS_MANIFEST_CN.md)** | Full architectural breakdown of every JAR on `industrial` and `crossplay`. |
| **[Client Mods & GPU-Tiered Shader Guide (42 Mods)](docs/CLIENT_MODS_AND_SHADER_TUNING_CN.md)** | Client mod roles, Iris shader presets by GPU tier, and pending mod watchlist (*Stellaris*, *SlashBlade*, *Twilight Forest*). |
| **[Public / Private Vault Security Specification](docs/PRIVATE_VAULT_SPECIFICATION.md)** | How sensitive production credentials and private RSA keys are isolated in `_private_vault/` while keeping the public repo 100% reproducible. |

---

## 📄 License

Released under the **MIT License** for project scripts, Velocity router plugin, WebOps console, and client hot-updater tooling. Third-party Minecraft mods remain under their respective upstream licenses via Modrinth.
