# MC 26.3 Twin-Cluster & WebOps Control Center (`v2026.12.25`)

<p align="center">
  <strong>生产级 Minecraft 26.3 Fabric 双子服互通群组 · 模组指令树零拷贝透传网关 · 国内多源皮肤直连 · 关键文件强校验与残缺端无侵入运行时热注入平台</strong><br/>
  <em>Production-Grade Minecraft 26.3 Fabric Twin-Server Cluster · Zero-Copy Modded Brigadier Gateway · China Domestic Multi-Source Skin Engine · Key-File Integrity & Non-Intrusive Ephemeral Runtime Mod Injection</em>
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

### 1. 项目定位与核心能力矩阵（`v2026.12.25` 生产基线）

本项目是一套面向**长期稳定运行、零停机自愈、熟人多端无门槛联机、残缺旧客户端高容错保护与可持续热更新维护**的生产级 **Minecraft 26.3 (OpenJDK 25)** 服务端架构与客户端工程套件：

- **双子服同图互通架构（Velocity 4.4 智能网关 + 重工业主服 + 全兼容互通服）**：
  - **重工业核电主服 (`industrial`, `:25567`, 59 模组, ZGC 6GB)**：承载 `Create` 机械动力、`TechReborn` 科技复兴、`AlaIndustrial` 沸水核反应堆、`CC: Tweaked` 核电电脑中控室、`Tom's Simple Storage` + `Storage Drawers` 百万矿石智能仓储、`Easy NPC` 自定义角色、`Custom Portals` 自定义传送门等重度双端玩法。
  - **全版本/零模组/手机基岩互通共生服 (`crossplay`, `:25566`, 37 纯服务端模组, G1GC 2.5GB)**：**零客户端模组强制要求**，内置 `Terralith` / `Incendium` / `Dungeons & Taverns` / `Structory` 史诗原版化地形遗迹、`Flan` 金锄头圈地、`Universal Shops` 全息商店、`Ledger` 方块查账回滚、`Essential Commands` + `LuckPerms` 四级权限指令与 `Multiworld` 动态多世界。
- **Velocity 模组指令树零拷贝透传与五态精准容错路由（`McEdgeTwinRouter` + `mc-edge-proxycmds`）**：
  - **彻底根除 Velocity 原生 `AvailableCommandsPacket` 解码模组参数崩溃回退**：`McEdgeTwinRouter` 在网关初始化阶段动态解除 `PLAY` 阶段 `AvailableCommandsPacket` 等客户端下行包的硬编码原版解码器，使 `Create`、`CC: Tweaked`、`Easy NPC` 自定义 Brigadier `ArgumentType` 指令树**零拷贝原样透传**至客户端，并配合双后端 `mc-edge-proxycmds-26.3.jar` 提供 `/hub`、`/ind`、`/twin` 完整语法高亮与 Tab 补全。
  - **严格区分握手期缺模组与游戏内状态**：仅在 `Configuration/Login` 握手阶段 (`kickedDuringServerConnect() == true`) 触发缺核心模组无感降级 `crossplay`；跨版本电脑端 (`1.12 ~ 1.21.x / 26.1 ~ 26.4+`) 由 `ViaFabric + ViaVersion + ViaBackwards + ViaRewind` 直达 `crossplay`；手机/平板基岩版通过 `Geyser NetherNet (TCP+UDP :19132) + Floodgate` 零模组同图联机。
- **残缺客户端双层高容忍度 + 无侵入运行时关键模组临时热注入（零污染本地目录）**：
  - **非关键文件 (`optional`, 24 项) 100% 容忍直连**：朋友自行删改光影、小地图、HUD、自动钓鱼、输入法辅助，甚至缺少 `REI` / `Jade` / `OPAC` / `VoiceChat` 等可选协同模组时，**依然可 100% 正常直连 `industrial` 重工业主服**。
  - **关键防崩溃文件 (`critical`, 24 项) 无侵入运行时内存热挂载**：当使用旧版/残缺整合包的朋友**未主动双击更新脚本、直接点击启动游戏**时，启动器 `PreLaunchCommand` (`updater/ephemeral_launch_guard.ps1`) 自动比对远端签名清单，将缺失或版本不兼容的关键核心模组下载至隔离缓存 `updater/ephemeral_blob_cache/`，并通过 Fabric Loader 原生 `-Dfabric.addMods=@../ephemeral_runtime_mods.txt` **仅对本局 JVM 进程临时挂载**；退出游戏瞬间 `PostExitCommand` (`updater/ephemeral_cleanup.ps1`) 自动清空挂载列表，**玩家本地 `minecraft/mods/` 目录保持 100% 字节级原样不受影响**！
- **重度残缺 / 久未更新整合包 24/24 关键文件强校验精准修复（`sync_client_updates.ps1`）**：
  - 当玩家主动双击 `【一键同步服务器最新模组与配置】在线热更新.bat` 时，执行三通道（樱花 IP-TLS -> 家庭原生 IPv6 -> 阿里云 ECS `:18480` 镜像）+ 主备双 RSA-2048 自动容灾拉取：自动识别并隔离半截损坏 JAR、同 `mod_id` 跨文件名旧版重复 JAR 与远古废弃残留 JAR（安全归档至 `updater/archived_mods/`），同步修复 `mmc-pack.json`、`servers.dat`、`CustomSkinLoader.json` 等核心基线文件，并在结尾执行 **24/24 (100%) 关键核心文件 SHA-256 终态强校验门禁**。
- **中国大陆网络环境双端高可用皮肤加载体系（`CustomSkinLoader` + `FabricTailor`）**：
  - **客户端 (`CustomSkinLoader_Universal-15.2.jar`)**：预置 `CustomSkinLoader.json` 将中国大陆低延迟 **LittleSkin CDN (`https://littleskin.cn/csl/`)** 设为第一优先级，依次回退 Mojang 正版、ElyBy 与本地离线皮肤，国内免代理秒级加载皮肤与披风。
  - **双服务端 (`fabrictailor-2.11.0.jar`)**：工业服与互通服全员默认开放 `/skin set <正版名或国内URL>`，离线与混合联机好友全员可见彼此高清皮肤。

### 2. 系统拓扑架构图 (System Architecture)

```mermaid
flowchart TD
    subgraph Clients["多形态玩家终端 (Multi-Profile Clients)"]
        PCFull["💻 PC Java 26.3 整合包 (43 客户端模组)<br/>首选樱花 #1 / 次选阿里云 #2 · LittleSkin 国内皮肤"]
        PCPartial["🩹 残缺 / 久未更新旧整合包客户端<br/>未点更新脚本时自动无侵入临时热注入关键模组进工业服"]
        PCCompat["💻 PC 跨版本 (1.12~26.4) / 纯原版端<br/>智能无感路由至互通共生服"]
        Phone["📱 手机/平板基岩版 (Bedrock)<br/>零模组直连 NetherNet TCP+UDP 19132"]
        UpdaterCLI["🔄 主动双击一键热更新脚本<br/>主备双 RSA-2048 验签 · 24/24 关键基线强校验修复"]
    end

    subgraph EdgeNet["三通道高可用外网穿透与更新桥 (3-Channel HA Network)"]
        Sakura["🌸 樱花穿透高速多线 (#1 首选)<br/>Java TCP + 基岩 TCP/UDP + 热更新 IP-TLS"]
        Aliyun["☁️ 阿里云 ECS BGP (#2 次选)<br/>frps 游戏/语音/基岩中继 + :18480 独立热更新镜像"]
        IPv6["🌐 家庭原生公网 IPv6 直连<br/>:25565 / :19132 / :8443 / :18480"]
    end

    subgraph HomeHost["家庭 Linux 主机 (OpenJDK 25 · 16GB RAM · SSD + 320GB HDD)"]
        Vel["⚡ Velocity 4.4 零拷贝透传网关 (:25565 TCP)<br/>Geyser + Floodgate (:19132) + McEdgeTwinRouter"]
        Ind["🏭 重工业核电主服 industrial (127.0.0.1:25567)<br/>59 Mods · ZGC 6G · FabricTailor 皮肤 + 核电/机械动力/仓储/NPC"]
        Cross["🌍 全兼容互通共生服 crossplay (127.0.0.1:25566)<br/>37 Pure-Server Mods · G1GC 2.5G · Via全协议栈/圈地/全息商店"]
        WebOps["🛡️ WebOps (:8443 HTTPS + :18480 热更新源)<br/>多世界三大传送门场景台 + critical/optional 分级签发中心"]
    end

    PCFull & PCPartial --> Sakura & Aliyun & IPv6
    PCCompat & Phone --> Sakura & Aliyun & IPv6
    Sakura & Aliyun & IPv6 --> Vel

    Vel -->|"完整包 / 缺少可选模组 / 临时热注入直达 /ind"| Ind
    Vel -->|"基岩版 / 跨版本 / 纯原版无感进 /hub"| Cross
    Ind <-->|"/hub 与 /ind 零报错秒切 · 跨服聊天互通"| Cross

    UpdaterCLI -->|"通道1 樱花 / 通道2 IPv6"| WebOps
    UpdaterCLI -->|"通道3 灾备自动故障转移"| Aliyun
    WebOps -->|"发布新版本时实时同步签名包"| Aliyun
```

### 3. 仓库目录结构与公私分离形态 (Repository Layout & Public/Private Split)

> [!IMPORTANT]
> 本仓库为**公开（Public）开源工程形态**：所有代码、systemd 编排、Velocity 零拷贝透传路由源码、WebOps 前后端、确定性模组 SHA-256 锁定清单及脱敏配置模板（`*.example.*`）全部公开可复现；而生产环境的真实 SSH 凭证、隧道 Token、RCON 密码与 RSA-2048 私钥严格存放在本地受 `.gitignore` 保护的 `_private_vault/` 目录中，绝不上传公网。详见 [公私分离安全规范](docs/PRIVATE_VAULT_SPECIFICATION.md)。

```text
MC263-TwinCluster-WebOps/
├── README.md                                  # 中英文双语项目总览主页
├── .gitignore                                 # 严格拦截私钥、密码与 _private_vault/ 私密目录
├── _private_vault/                            # [仅本地保留 · 未公开] 真实密钥对、隧道凭证与生产主机台账
├── docs/
│   ├── ZERO_TO_PRODUCTION_DEPLOYMENT_AND_CLIENT_CUSTOMIZATION_GUIDE.md  # 从零构建服务端+客户端定制长期运维总手册
│   ├── MOBILE_BEDROCK_AND_CROSS_VERSION_GUIDE.md                        # 手机基岩版与跨版本/缺模组电脑同图联机指南
│   ├── SERVER_MODS_MANIFEST_CN.md                                       # 服务端 59/37 模组职责详表
│   ├── CLIENT_MODS_AND_SHADER_TUNING_CN.md                              # 客户端 43 模组、光影分级调优与待办观察池
│   └── PRIVATE_VAULT_SPECIFICATION.md                                   # 公开模板与本地未公开私密文件映射规范
├── server/
│   ├── deploy.sh                              # 从零一键构建双子服群组 + WebOps + 热更新台安装脚本
│   ├── bin/                                   # mc-ctl / mc-dual-backup.sh / mc-net-heal / mc-setup-https
│   ├── velocity/                              # Velocity 网关配置、McEdgeTwinRouter 与 McEdgeProxyCmds 完整源码
│   ├── webops/                                # WebOps 后端 (:8443 + :18480 分级签发) 与前端控制台
│   ├── ecs_mirror/                            # 阿里云 ECS (:18480) 独立签名备用镜像服务与 frps 模板
│   ├── systemd/                               # 全套高可用自愈 systemd 单元与 frpc/natfrp 脱敏模板
│   └── releases/                              # industrial (59 Mods) 与 crossplay (37 Mods) 确定性锁文件与拉取器
└── client/
    ├── 【一键同步服务器最新模组与配置】在线热更新.bat   # 主动全量修复与 24/24 关键基线同步入口
    ├── pack_for_friends.ps1                   # 免账号泄露纯净便携整合包一键构建脚本
    ├── updater/                               # 全量强校验修复器 + 无侵入运行时临时热注入/退场清理脚本
    ├── tools/                                 # RSA-2048 密钥对生成器、servers.dat 生成器、模组字节码兼容性校验器
    └── instances/26.3/                        # instance.example.cfg、CustomSkinLoader 国内配置、43 模组锁文件
```

---

## 🌐 English Overview

### 1. What Is This Project?

**MC 26.3 Twin-Cluster & WebOps (`v2026.12.25`)** is a production-hardened, self-healing **Minecraft 26.3 (Fabric / OpenJDK 25)** multiplayer infrastructure and client lifecycle toolkit engineered for zero-downtime operation, cross-platform accessibility, China domestic network reliability, and non-intrusive client hot-patching:

1. **Velocity Twin-Server Cluster with Zero-Copy Modded Brigadier Passthrough**:
   - **`industrial` (`127.0.0.1:25567`, 59 Mods, ZGC 6GB)**: Heavy tech & automation server (*Create*, *TechReborn*, *AlaIndustrial* nuclear reactors, *CC: Tweaked* reactor control rooms, *Tom's Simple Storage* + *Storage Drawers*, *Easy NPC*, *Custom Portals*, *FabricTailor*).
   - **`crossplay` (`127.0.0.1:25566`, 37 Pure Server-Side Mods, G1GC 2.5GB)**: Zero client mods required! Features *Terralith*, *Incendium*, *Dungeons & Taverns*, *Structory*, *Flan* claims, *Universal Shops*, *Ledger*, *Essential Commands*, 4-tier *LuckPerms*, *Multiworld*, and *ViaFabric + ViaVersion + ViaBackwards + ViaRewind*.
   - **`McEdgeTwinRouter` + `mc-edge-proxycmds-26.3.jar`**: Dynamically unregisters Velocity's vanilla-only `AvailableCommandsPacket` decoder in `StateRegistry.PLAY` (`CLIENTBOUND`) so modded Brigadier `ArgumentType` trees pass zero-copy to the client without `QuietRuntimeException` disconnects, while providing native `/hub`, `/ind`, and `/twin` Tab-completion on both backend servers.
2. **Two-Tier (`critical` vs `optional`) Client Tolerance & Non-Intrusive Ephemeral Runtime Injection**:
   - Clients with modified or missing **optional (`optional`)** mods/configs still connect straight into `industrial`.
   - When an outdated/incomplete modpack launches **without manually running the update script**, PrismLauncher's `PreLaunchCommand` (`ephemeral_launch_guard.ps1`) verifies the signed remote manifest, stages missing **`critical`** mods in an external cache (`updater/ephemeral_blob_cache/`), and mounts them ephemerally via Fabric Loader's `-Dfabric.addMods=@../ephemeral_runtime_mods.txt`. Upon game exit, `PostExitCommand` (`ephemeral_cleanup.ps1`) clears the mount list, leaving `minecraft/mods/` **100% byte-identical and untouched**.
3. **24/24 Key-File Integrity Reconciliation for Heavily Damaged / Ancient Modpacks (`sync_client_updates.ps1`)**:
   - Dual-keypair (Primary + automatic Backup failover) RSA-2048 authenticated pulls across 3 HA bridges (SakuraFrp IP-TLS -> Native IPv6 -> Aliyun ECS `:18480` mirror). Quarantines corrupted ZIPs, duplicate-`mod_id` older versions, and obsolete JARs while enforcing a 100% SHA-256 post-sync critical baseline gate.
4. **Mainland China Domestic Multi-Source Skin Loading (`CustomSkinLoader` + `FabricTailor`)**:
   - Client pre-configures **LittleSkin China CDN (`https://littleskin.cn/csl/`)** as primary fallback ahead of Mojang/ElyBy; both servers run `FabricTailor` granting `/skin set` to all players (`Lv.0 default`) for universal skin visibility without VPN/proxy.

### 2. Documentation Index

| Document | Description |
| :--- | :--- |
| **[Zero-to-Production Server & Client Operations Guide](docs/ZERO_TO_PRODUCTION_DEPLOYMENT_AND_CLIENT_CUSTOMIZATION_GUIDE.md)** | Complete step-by-step handbook: building the Linux server from scratch, Velocity modded command-tree passthrough, China skin setup, ephemeral runtime injection, key-file verification, and hot-update publishing. |
| **[Mobile Bedrock & Cross-Version PC Co-op Guide](docs/MOBILE_BEDROCK_AND_CROSS_VERSION_GUIDE.md)** | Connection tutorial for iOS/Android Bedrock players, cross-version Java players, and modded PC players on the same map. |
| **[Server Mods Manifest (59 / 37 Mods)](docs/SERVER_MODS_MANIFEST_CN.md)** | Full architectural breakdown of every JAR on `industrial` and `crossplay`. |
| **[Client Mods & GPU-Tiered Shader Guide (43 Mods)](docs/CLIENT_MODS_AND_SHADER_TUNING_CN.md)** | Client `critical`/`optional` mod tiers, China skin loader, Iris shader presets by GPU tier, and pending mod watchlist. |
| **[Public / Private Vault Security Specification](docs/PRIVATE_VAULT_SPECIFICATION.md)** | How sensitive production credentials and private RSA keys are isolated in `_private_vault/` while keeping the public repo 100% reproducible. |

---

## 📄 License

Released under the **MIT License** for project scripts, Velocity router plugin, proxy command bridge mod, WebOps console, and client hot-updater tooling. Third-party Minecraft mods remain under their respective upstream licenses via Modrinth.
