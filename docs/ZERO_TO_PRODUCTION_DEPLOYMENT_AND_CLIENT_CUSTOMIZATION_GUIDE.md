# 从零开始构建生产级 Minecraft 26.3 双子服群组、WebOps 控制中心与客户端定制/热更新长期运维总手册（`v2026.12.21`）

> [!IMPORTANT]
> 本手册是本项目的**长期生产运维与二次定制权威基线文档**，完整覆盖两部分核心能力：
> 1. **服务端从零开始（0 -> 1）构建至当前 `v2026.12.21` 生产级高可用状态的全流程实操命令与架构原理解析**；
> 2. **PC 客户端整合包的模组增删改、字节码 ABI 兼容性预检、`servers.dat` 线路定制、光影调优、通过三通道双公私钥热更新向朋友一键推送变更，以及重新封装便携整合包的标准方法**。

---

## 目录

- [第一章：整体架构设计与多端高容错互通原理](#第一章整体架构设计与多端高容错互通原理)
- [第二章：Linux 主机从零初始化（存储、JDK 25、16GB 黄金内存模型与防火墙）](#第二章linux-主机从零初始化存储jdk-2516gb-黄金内存模型与防火墙)
- [第三章：从零构建 Velocity 智能网关 + 双子服群组 + 四级权限体系](#第三章从零构建-velocity-智能网关--双子服群组--四级权限体系)
- [第四章：三大外网穿透通道（樱花首选 + 阿里云次选 + 原生 IPv6）与基岩 NetherNet 部署](#第四章三大外网穿透通道樱花首选--阿里云次选--原生-ipv6与基岩-nethernet-部署)
- [第五章：WebOps `v2026.12.21` 管理后端、三大传送门多世界模块与阿里云热更新镜像站部署](#第五章webops-v20261221-管理后端三大传送门多世界模块与阿里云热更新镜像站部署)
- [第六章：PC 客户端修改定制、模组升级与朋友一键热更新推送全流程指南](#第六章pc-客户端修改定制模组升级与朋友一键热更新推送全流程指南)
- [第七章：公开仓库与本地未公开私密保险箱 (`_private_vault`) 协同维护规范](#第七章公开仓库与本地未公开私密保险箱-_private_vault-协同维护规范)
- [第八章：生产级故障排查与血泪避坑实录（Playbook）](#第八章生产级故障排查与血泪避坑实录playbook)

---

## 第一章：整体架构设计与多端高容错互通原理

### 1.1 为什么不把所有玩家强行塞进同一个重模组单服？

在 Minecraft `26.3` 中，`Create`（机械动力）、`TechReborn`（科技复兴）、`AlaIndustrial`（沸水核反应堆）、`CC: Tweaked`（电脑中控）、`Easy NPC`、`Storage Drawers` 等内容模组注册了大量自定义方块、流体、网络通道与 GUI 实体：
- **硬性限制**：原版 Java 客户端、旧版未同步模组的客户端、跨游戏版本客户端（如 `1.20.4` / `1.21.4`）以及手机基岩版客户端缺少上述客户端注册表，直连重模组单服时必然在 `Configuration` 握手阶段被踢出。
- **双子服群组破局方案**：在单台 16GB 家庭 Linux 主机内部署 **1 个 Velocity 智能代理网关 + 2 个后端 Fabric 26.3 实例**：

| 服务单元 | 监听地址与端口 | 内存与 GC 策略 | 装载模组规模 | 核心职责与接入客群 |
| :--- | :--- | :--- | :--- | :--- |
| **`mc-velocity.service`** | `:::25565` (TCP)<br/>`:::19132` (TCP+UDP) | `-Xms256M -Xmx512M`<br/>`G1GC` | `Geyser-Velocity` + `Floodgate` + **`McEdgeTwinRouter`** | **唯一对外统一入口**：承接樱花、阿里云、IPv6 全部流量；执行四类客户端智能分流、缺模组无感降级、`/hub` 与 `/ind` 秒切及跨服聊天桥接。 |
| **`mc-fabric.service`**<br/>(`industrial`) | `127.0.0.1:25567`<br/>RCON `127.0.0.1:25575`<br/>语音 `:::24454/udp` | `-Xms4G -Xmx6G`<br/>`ZGC` | **59 个服务端模组** | **重工业核电主服**：完整运行核电中控、机械动力铁路、采石场、百万矿石仓储、自定义 NPC、OPAC 组队领地与自定义传送门。 |
| **`mc-crossplay.service`**<br/>(`crossplay`) | `127.0.0.1:25566`<br/>RCON `127.0.0.1:25576`<br/>语音 `:::24455/udp` | `-Xms1536M -Xmx2560M`<br/>`G1GC` | **37 个纯服务端模组** | **全版本/零模组/手机基岩互通服**：0 客户端模组要求！同样拥有史诗地形遗迹、金锄头圈地、全息商店、查账回滚、四级传送指令与多世界。 |
| **`mc-webops.service`** | `:::8443` (HTTPS)<br/>`:::18480` (TLS/HTTP) | Python 3 原生守护 | 标准库 + OpenSSL 验签 | **可视化运维与热更新源站**：管理双子服生命周期、多世界三大传送门场景、四级玩家权限及主备双 RSA-2048 客户端签名热更新。 |

### 1.2 自研 `McEdgeTwinRouter` 四级客户端容错路由矩阵

当任意客户端连接统一网关 `:25565`（或手机端连接 `:19132`）时，`McEdgeTwinRouter` 按以下优先级执行零报错分流：

1. **手机/平板基岩版玩家（Floodgate UUID / `.` 前缀）**：首次选服直接进入 `crossplay`；若误输 `/ind`，给出中文温馨提示并请电脑端好友输入 `/hub` 前来同图游玩。
2. **跨游戏版本 PC Java 客户端（协议号 `!= 777`，如 `1.12.x ~ 1.21.11`、`26.1`、`26.2`、`26.4+`）**：首次选服**0 延迟直达 `crossplay`**，由后端 `ViaFabric + ViaVersion + ViaBackwards + ViaRewind` 完成跨协议实时转译，彻底规避 `industrial` 模组注册表踢出。
3. **纯原版 (`brand == "vanilla"`) 或缺少/未更新模组的 `26.3` PC 客户端**：
   - 若已识别 `vanilla` 品牌，直达 `crossplay`；
   - 若为旧版/残缺 Fabric 客户端（`brand == "fabric"` 但缺少 `20261221` 新增模组），尝试握手 `industrial` 被拒瞬间，**`onKicked` 事件在网关层直接拦截踢出包并执行 `RedirectPlayer.create(crossplay)`**——玩家客户端不会断开连接，而是无感平滑载入 `crossplay` 互通世界，并在进服 1.2 秒后收到中文提示（告知运行目录内一键热更新脚本即可解锁 `/ind` 重工业服）！
4. **完整 `20261221` 43 模组 PC 客户端**：默认进入 `industrial`，且**完全兼容切入 `crossplay`**（输入 `/hub` 即可带着完整客户端进入 `crossplay` 与手机端、原版端、跨版本端好友在同一张地图并肩作战！）。

---

## 第二章：Linux 主机从零初始化（存储、JDK 25、16GB 黄金内存模型与防火墙）

适用系统：**openEuler 24.03 LTS / Rocky Linux 9 / AlmaLinux 9 / Ubuntu 24.04 LTS (x86_64，推荐 4 核 + 16GB 物理内存)**。

### 2.1 安装系统基础组件与挂载冷备/日志机械硬盘

```bash
# openEuler / RHEL 系
sudo dnf install -y tmux tar openssl lm_sensors curl python3 procps-ng util-linux ntfs-3g cronie git
sudo systemctl enable --now crond

# 若配备第二块机械硬盘（例如 /dev/sdb5）用于 7 天滚动日志仓库、地图回收站与每日冷备：
sudo mkdir -p /mnt/mc_backup
sudo mount -t ntfs-3g -o defaults,umask=000 /dev/sdb5 /mnt/mc_backup
# 写入 /etc/fstab（务必加 nofail 防止硬盘离线阻塞开机）
echo "/dev/sdb5 /mnt/mc_backup ntfs-3g defaults,umask=000,nofail 0 0" | sudo tee -a /etc/fstab
```

### 2.2 部署 OpenJDK 25 与 16GB 宿主机双 JVM 内存避坑准则

Minecraft `26.3` 要求 **Java 25** 运行时：

```bash
sudo mkdir -p /opt/jdk-25
curl -fSL --retry 4 -o /tmp/jdk25.tar.gz \
  "https://api.adoptium.net/v3/binary/latest/25/ga/linux/x64/jdk/hotspot/normal/eclipse"
sudo tar -xzf /tmp/jdk25.tar.gz -C /opt/jdk-25 --strip-components=1
sudo ln -sfn /opt/jdk-25 /usr/local/java25
/usr/local/java25/bin/java -version
```

> [!WARNING]
> **16GB Linux 主机 ZGC `/dev/shm` 共享内存关键避坑说明**：
> Java 25 的 `-XX:+UseZGC` 会在 Linux `/dev/shm` 中执行多视图地址映射（导致 `free -m` 中 `shared` 指标显示接近堆上限，而 `/dev/shm` 默认上限为物理内存的 50% ≈ 7.7GB）。
> 因此在 16GB 机器上同时运行三套 JVM 时，**严禁将两套 Fabric 服务端同时设为 ZGC 或总 ZGC 堆超过 7GB**！经实机压测验证的黄金配比为：
> - `industrial`（重工业服）：`-Xms4G -Xmx6G -XX:+UseZGC`
> - `crossplay`（互通服）：`-Xms1536M -Xmx2560M -XX:+UseG1GC -XX:MaxGCPauseMillis=50`
> - `velocity`（前端网关）：`-Xms256M -Xmx512M -XX:+UseG1GC`
> 三服务满载并发运行时，宿主机仍保有 **> 6,000 MB 可用物理内存 (`available`) 且 `Swap = 0 MB`**！

### 2.3 放行双栈防火墙端口

```bash
for p in 25565/tcp 19132/tcp 19132/udp 24454/udp 24455/udp 8443/tcp 18480/tcp; do
  sudo firewall-cmd --add-port="${p}"
  sudo firewall-cmd --permanent --add-port="${p}"
done
```

- `25565/tcp`：PC Java 统一联机入口（Velocity）；
- `19132/tcp` + `19132/udp`：**缺一不可！** 现代基岩版 `26.x` 采用 **NetherNet (WebRTC)** 传输协议，其中 `19132/tcp` 承载 HTTP 信令握手，`19132/udp` 承载媒体游戏数据流；
- `24454/udp` & `24455/udp`：`Simple Voice Chat` 3D 近距离语音端口（工业服与互通服各自独立绑定，严禁冲突）；
- `8443/tcp`：WebOps HTTPS 运维管理后台；
- `18480/tcp`：朋友客户端 RSA-2048 签名热更新专属监听端口（单端口同时支持 TLS 与 HTTP 自动嗅探）。

---

## 第三章：从零构建 Velocity 智能网关 + 双子服群组 + 四级权限体系

### 3.1 方式一：使用仓库全自动一键部署脚本（推荐）

克隆本仓库后，首先运行确定性模组拉取工具（自动按 SHA-256 从 Modrinth 官方源拉取全部服务端模组与运行库），随后一键执行 `deploy.sh`：

```bash
git clone https://github.com/zmj05059/MC263-TwinCluster-WebOps.git
cd MC263-TwinCluster-WebOps

# 1. 自动下载并校验 industrial (59 JARs) + crossplay (37 JARs) + Velocity/Geyser/Floodgate 组件
python3 server/releases/fetch_server_mods.py

# 2. 生成主备双 RSA-2048 热更新公私钥对（若已有 _private_vault 生产密钥可直接拷入 /etc/mc-webops/）
python3 client/tools/generate_rsa_keypairs.py --out-dir ./_generated_keys
sudo mkdir -p /etc/mc-webops
sudo cp ./_generated_keys/updater_keys_server.json /etc/mc-webops/updater_keys_server.json
sudo chmod 600 /etc/mc-webops/updater_keys_server.json

# 3. 一键完成用户创建、双子服软链、Velocity 密钥同步、systemd 自愈服务注册与点火启动
sudo bash server/deploy.sh mc.yourdomain.example
```

### 3.2 方式二：手工从零分步构建核心环节拆解

若您希望手工定制或二次开发每一个底层组件：

#### 步骤 1：编译自研 Velocity 路由插件 `McEdgeTwinRouter.java`
源码位于 `server/velocity/router-src/src/main/java/me/mjiang/edgerouter/McEdgeTwinRouter.java`，无需 Maven/Gradle 外网复杂依赖，直接使用 JDK 25 `javac` 即可秒级编译：

```bash
python3 server/velocity/build_router.py
# 产物自动输出至 server/velocity/plugins/mc-edge-router-20261221.jar
```

#### 步骤 2：配置 `forwarding.secret` 与双服 `FabricProxy-Lite.toml`
Velocity 开启 `player-info-forwarding-mode = "modern"` 后，后端两套 Fabric 服务端必须设置为 `online-mode=false`、`server-ip=127.0.0.1`（禁止外部绕过网关直连后端端口！），并在各自的 `config/FabricProxy-Lite.toml` 中填入与 `/home/mcserver/velocity/forwarding.secret` 完全一致的密钥字符串，同时将 `/home/mcserver/velocity/plugins/floodgate/key.pem` 拷贝至双服 `config/floodgate/key.pem`。

#### 步骤 3：注入 `LuckPerms` 四级指令权限矩阵（Lv.0 ~ Lv.4）
双服启动后，通过 RCON 或控制台为 `default`（普通玩家，3 个家）、`vip`（核心好友，8 个家 + `/back` + `/rtp` + `/enderchest`）、`moderator`（协管，查账回滚 + 传送巡查）、`admin`（服主，多世界与全局管理）注入分级权限节点：

```bash
# 示例：配置普通玩家默认组 (Lv.0 default) 与核心好友组 (Lv.1 vip)
lp creategroup vip
lp group default permission set essentialcommands.tpa true
lp group default permission set essentialcommands.tpaccept true
lp group default permission set essentialcommands.home.tp true
lp group default permission set essentialcommands.home.set true
lp group default permission set essentialcommands.spawn.tp true
lp group default permission set essentialcommands.warp.tp true
lp group default permission set flan.command.help true
lp group default permission set flan.command.menu true
lp group default meta set essentialcommands.home_limit 3

lp group vip parent add default
lp group vip permission set essentialcommands.back true
lp group vip permission set essentialcommands.rtp true
lp group vip permission set essentialcommands.enderchest true
lp group vip meta set essentialcommands.home_limit 8
```
> 亦可在 WebOps 控制台 **「地图管理 -> 模块 B -> 玩家四级指令权限分配」** 中输入玩家 ID 一键可视化升降级！

---

## 第四章：三大外网穿透通道（樱花首选 + 阿里云次选 + 原生 IPv6）与基岩 NetherNet 部署

### 4.1 樱花穿透 (SakuraFrp) 5 隧道高可用矩阵（PC 首选 #1）

在家庭 Linux 主机 `/etc/natfrp/natfrp.env`（参考 `server/systemd/natfrp.example.env`）中同时挂载 5 条隧道：

1. **Java 游戏主线 TCP（PC `servers.dat` ★首选 1）**：外部端口 -> `127.0.0.1:25565`
2. **Java 游戏备线 TCP（异地多线节点 ★备选 3）**：外部端口 -> `127.0.0.1:25565`
3. **手机基岩版 NetherNet 信令 TCP**：外部端口 -> `127.0.0.1:19132` (TCP)
4. **手机基岩版 NetherNet 媒体流 UDP**：外部端口 -> `127.0.0.1:19132` (UDP)
5. **朋友客户端热更新下载桥 TCP（更新通道 1）**：外部端口 -> `127.0.0.1:18480` (TCP)

> [!TIP]
> **大陆穿透节点 HTTP/SNI 拦截绕过设计**：国内部分穿透节点会自动阻断明文 HTTP 或未备案域名 SNI 的 HTTPS 请求。因此本项目在 WebOps `:18480` 实现了 **`socket.MSG_PEEK` 首字节协议嗅探（`0x16` 自动走 TLS，否则走 HTTP）**，且客户端 `sync_client_updates.ps1` 自动将樱花节点域名通过 `223.5.5.5` 解析为原生 IPv4 地址建立无域名 SNI 的加密 TLS 隧道，同时在应用层执行 2048 位 RSA 签名与 SHA-256 双重校验，兼顾 100% 穿透成功率与零信任安全性！

### 4.2 阿里云 ECS 三网 BGP 中继（PC 次选 #2）

1. **阿里云服务端 (`/etc/mc-ecs-relay/frps.toml`)**：参考 `server/ecs_mirror/frps.example.toml`，在 `allowPorts` 中放行 `25565`（Java TCP）、`24454`（3D 语音 UDP）与 `19132`（基岩版 TCP+UDP），并在阿里云安全组同步放行上述端口及 `18480/tcp`（客户端热更新备用镜像站）。
2. **家庭主机客户端 (`/etc/mc-ecs-relay/frpc.toml`)**：参考 `server/systemd/frpc.example.toml`，配置 `mc263_ecs_game_tcp`、`mc263_ecs_voice_udp`、`mc263_ecs_bedrock_tcp`、`mc263_ecs_bedrock_udp` 四条转发规则，由 `mc-ecs-frpc.service` 守护自动重连。

### 4.3 Geyser 基岩版多线路 NetherNet 广播配置

在 `/home/mcserver/velocity/plugins/Geyser-Velocity/config.yml` 中，务必将三条外网通道的 UDP 媒体地址写入 `advertise-addresses`，确保手机玩家无论从阿里云、IPv6 还是樱花接入都能成功建立 WebRTC P2P/Relay 媒体流：

```yaml
bedrock:
  address: "::"
  port: 19132
  transport: nethernet
  advertise-addresses:
    - "<樱花节点域名>:<樱花UDP端口>"
    - "<阿里云公网IP>:19132"
    - "<家庭IPv6动态域名>:19132"
```

---

## 第五章：WebOps `v2026.12.21` 管理后端、三大传送门多世界模块与阿里云热更新镜像站部署

### 5.1 阿里云 ECS 独立签名热更新备用镜像站 (`:18480`)

当家庭宽带短暂断网维护时，朋友客户端热更新脚本会自动故障转移至第 3 通道——阿里云 ECS 镜像站：

```bash
# 在阿里云 ECS 上执行：
sudo mkdir -p /opt/mc-ecs-mirror /var/lib/mc-ecs-mirror
sudo cp server/ecs_mirror/mc_ecs_update_mirror.py /opt/mc-ecs-mirror/
sudo cp _generated_keys/mirror_keys.json /opt/mc-ecs-mirror/mirror_keys.json
sudo chmod 600 /opt/mc-ecs-mirror/mirror_keys.json
sudo cp server/ecs_mirror/mc-ecs-update-mirror.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mc-ecs-update-mirror.service
```

在家庭主机 `/etc/mc-webops/config.json` 中配置 `"ecs_mirror_url": "http://<阿里云IP>:18480"` 后，每次在 WebOps 点击发布客户端更新时，家庭主机将**自动把最新签名清单 `manifest.json` 与增量模组/配置文件实时推送到阿里云镜像站**！

### 5.2 WebOps 地图管理页两大功能模块划分

登录 `https://<家庭域名或TailscaleIP>:8443` 进入 **「地图管理」** 页签，界面按职责划分为两个互不干扰的独立模块：
- **模块 A：主服根地图库与新种子世界生成器**：用于在切换整个服务器根存档、上传完整存档压缩包、归档至 7 天 HDD 回收站或按新种子重建根地图时使用。
- **模块 B：在线多世界、三大自定义传送门玩法场景与双子服/四级权限编排中心**（**主地图保持在线运行、零停机热维护！**）：
  - **场景一（在线挂载独立世界）**：基于 `Multiworld` 一键在线新建主城商业地皮界 (`myserver:market_plots`)、每月重置刷矿资源界 (`myserver:mining_resource`) 或创意平坦测试界，无需重启主服；
  - **场景二（自定义传送门配对与四级权限）**：管理 `Custom Portals` 染色符文物理传送门向导，并为在线/离线玩家实时分配 `default / vip / moderator / admin` 四级权限；
  - **场景三（双子服互通调度）**：一键查看/启停 `mc-velocity` 与 `mc-crossplay`，向双服同步广播公告。

---

## 第六章：PC 客户端修改定制、模组升级与朋友一键热更新推送全流程指南

> [!TIP]
> 本章解决长期运维中最核心的问题：**以后当我们想给服务器和客户端增加新模组（如太空探索 `Stellaris`、拔刀剑 `SlashBlade`、暮色森林 `Twilight Forest` 发布了稳定 26.3 版）、升级现有模组、修改服务器列表或调整光影配置时，应该如何标准化修改并让朋友一键同步？**

### 6.1 第一步：严格遵循「三端模组职责分类准则」

在准备添加任何新模组 JAR 前，先判断其类型并放入对应目录：

1. **双端内容模组（新增方块、机器、武器、实体、维度、GUI，如 `Easy NPC`、`CC: Tweaked`、`拔刀剑`、`星系`）**：
   - 必须同时放入：**① 工业主服 `/home/mcserver/releases/fabric_26.3/mods/`** + **② 热更新分发池 `/home/mcserver/client_updates/staging/files/instances/26.3/minecraft/mods/`**（以及本地整合包 `instances/26.3/minecraft/mods/`）。
   - **严禁放入 `crossplay_26.3/mods/`**！保持 `crossplay` 纯服务端无客户端模组依赖，才能让手机基岩版与未更新模组的朋友永远能保底进服同图游玩。
2. **纯客户端视觉/辅助模组（如光影、粒子特效、按键提示、UI 美化）**：
   - 仅放入客户端 `instances/26.3/minecraft/mods/` 及热更新分发池，**不要放入任何服务端**（否则专有客户端类会导致服务端启动报错）。
3. **纯服务端治理/地形/协议模组（如 `Flan`、`Ledger`、`Universal Shops`、`Terralith`、`ViaVersion`）**：
   - 同时放入 `fabric_26.3/mods/` 与 `crossplay_26.3/mods/`，朋友客户端零改动即可享受新功能。

### 6.2 第二步：上线前必跑「模组依赖树与字节码 ABI 预检工具」（防止崩溃停机！）

每次向客户端或服务端增删模组后，**切勿直接重启生产服**，先运行本仓库内置的静态兼容性核验脚本：

```bash
# 校验客户端模组目录
python3 client/tools/verify_mod_compatibility.py --mods-dir "D:/666/PrismLauncher-20261225/instances/26.3/minecraft/mods" --side client

# 校验服务端工业服与互通服模组目录
python3 client/tools/verify_mod_compatibility.py --mods-dir "D:/666/mc_edge_server_deploy/releases/fabric_26.3/mods" --side server
```

该工具会自动执行三项生产级检查：
1. 递归解析全部 JAR 及嵌套 JiJ (`META-INF/jars/*.jar`) 的 `fabric.mod.json`，确保 **0 缺失前置 (`depends`)、0 硬冲突 (`breaks` / `conflicts`)**；
2. 拦截误混入服务端的 `environment: "client"` 纯客户端模组；
3. 检查高危跨小版本 ABI 陷阱（例如拦截针对 `26.4` 编译的 `fabric-permissions-api-0.7.2.jar`，强制锁定与 `26.3` `LuckPerms 5.5.85` / `Flan 1.12.9` 匹配的 `0.7.0`！）。

> **稳定性第一铁律**：若某款新模组尚未发布稳定的 `26.3` 构建或预检存在冲突，请将其记入观察清单暂缓上线，绝不带病合入主服；待稳定版发布后通过下方 6.4 节热更新推送给朋友即可。

### 6.3 第三步：修改客户端多人游戏服务器列表 (`servers.dat`) 与配置

如需调整客户端打开「多人游戏」时看到的默认服务器列表顺序、名称或新增穿透节点，编辑并运行 `client/tools/generate_servers_dat.py`：

```bash
python3 client/tools/generate_servers_dat.py \
  --out "D:/666/PrismLauncher-20261225/instances/26.3/minecraft/servers.dat"
```

默认按生产规范生成 5 条高可用线路：**#1 樱花穿透首选 -> #2 阿里云 BGP 次选 -> #3 樱花异地备选 -> #4 家庭公网 IPv6 直连 -> #5 Tailscale 运维内网**。

### 6.4 第四步：通过 WebOps 向朋友客户端一键推送热更新（免重发整合包！）

完成模组或配置文件（`mods/*.jar`、`servers.dat`、`shaderpacks/*`、`config/*`）修改并通过测试后：

1. **上传变更文件至服务端热更新暂存池**：
   - 将更新后的文件放入家庭主机 `/home/mcserver/client_updates/staging/files/instances/26.3/minecraft/...`（或在 WebOps **「客户端热更新推送」** 页签直接上传/同步当前客户端清单）。
2. **在 WebOps 一键签发并同步阿里云镜像**：
   - 打开 WebOps -> **「客户端热更新推送 (`#tab-updater`)」** -> 填写版本号（如 `20261225.1`）与更新说明（如 `新增暮色森林 26.3 稳定版模组`）-> 点击 **「生成 RSA-2048 签名清单并发布」**。
   - WebOps 会自动计算全部托管文件的 SHA-256，使用发布者私钥 (`publisher_20261221`) 对清单执行 RSA-2048 签名，并自动同步至阿里云 ECS `:18480` 备用镜像站。
3. **朋友电脑一键同步**：
   - 朋友只需关闭正在运行的 Minecraft 游戏窗口（保留目录），双击整合包根目录下的 **`【一键同步服务器最新模组与配置】在线热更新.bat`**；
   - 脚本自动读取本地 `updater/client_auth_keys.json` 私钥生成防重放签名头 -> 按 **樱花 IPv4 IP-TLS -> 家庭原生 IPv6 -> 阿里云 ECS 镜像** 顺序自动择优连接 -> 校验服务端发布者 RSA-2048 签名 -> **仅增量下载新增/变更的 JAR（自动将淘汰旧版模组移入 `disabled_mods/updater_backup_*` 无损备份，绝不误删玩家个人光影或截图！）**。

### 6.5 第五步：主备双公私钥应急轮换（当默认主密钥需要弃用时）

若某份旧分享链接外泄、需要废止默认主公私钥（`primary_20261221`）而仅允许受信任客户端继续拉取更新：
1. 登录 WebOps -> **「客户端热更新推送 -> 公私钥安全状态」** -> 将 **默认主密钥 (`primary_20261221`)** 切换为 **「已弃用 (Deprecated)」**；
2. WebOps 会同步通知阿里云镜像站禁用主密钥；
3. 朋友电脑再次双击热更新脚本时，脚本检测到主密钥返回 `403 KEY_DEPRECATED`，**会在 0.2 秒内自动启用内置的备用公私钥 (`backup_20261221`) 重新签名握手并完成更新**，全程零人工干预！
4. 如需彻底重生整套全新密钥对，运行 `python3 client/tools/generate_rsa_keypairs.py` 并替换服务端 `/etc/mc-webops/updater_keys_server.json`、阿里云 `/opt/mc-ecs-mirror/mirror_keys.json` 与新整合包 `updater/client_auth_keys.json`。

### 6.6 第六步：为新加入的朋友重新打包完整便携整合包 (`pack_for_friends.ps1`)

当有全新朋友加入、需要一份开箱即用的完整整合包 ZIP 时，在本地整合包目录运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\666\PrismLauncher-20261225\pack_for_friends.ps1"
```

打包脚本会自动执行三项隐私与可用性固化：
- **强制剔除 `accounts.json`**（100% 杜绝泄露打包者个人的微软正版登录 Token）、个人单机存档 `saves/*` 与历史运行日志；
- **固化离线元数据无穷大时间戳与内置 JDK 25 相对路径**，朋友解压到任意盘符无需装 Java、无需挂代理即可秒进游戏；
- **内置最新 `servers.dat`、`updater/client_auth_keys.json` 与 `【一键同步服务器最新模组与配置】在线热更新.bat`**，按当天日期输出 `MC26.3-PrismLauncher12-Portable-YYYYMMDD.zip`。

---

## 第七章：公开仓库与本地未公开私密保险箱 (`_private_vault`) 协同维护规范

为确保本项目既能在 GitHub **公开仓库 (`Public`)** 完整展示架构源码、供随时跨设备拉取复现，又**绝对不泄露**任何家庭主机 IP/密码、穿透 Token 与客户端热更新 RSA 私钥，工程采用双层隔离结构：

| 文件类别 | 公开 GitHub 仓库路径（已脱敏，可安全公开） | 本地私密保险箱路径（`.gitignore` 严格排除，仅自己可见） |
| :--- | :--- | :--- |
| 主机 SSH、隧道 ID 与密码总台账 | `docs/PRIVATE_VAULT_SPECIFICATION.md`（结构说明） | `_private_vault/00_PRIVATE_CREDENTIALS_AND_TOPOLOGY.md` |
| WebOps 服务端热更新密钥库 | `server/webops/updater_keys_server.example.json` | `_private_vault/updater_keys_server.json` |
| 朋友客户端主备双私钥文件 | `client/updater/client_auth_keys.example.json` | `_private_vault/client_auth_keys.json` |
| 阿里云镜像站验签密钥文件 | `server/ecs_mirror/mirror_keys.example.json` | `_private_vault/mirror_keys.json` |
| 樱花穿透 Token 与 5 隧道参数 | `server/systemd/natfrp.example.env` | `_private_vault/natfrp.env.private` |
| 阿里云 `frps` / `frpc` 鉴权配置 | `server/ecs_mirror/frps.example.toml` / `frpc.example.toml` | `_private_vault/frps.toml.private` / `frpc.toml.private` |
| 真实五线多人服务器列表文件 | `client/tools/generate_servers_dat.py` | `_private_vault/servers.private.dat` |

**提交 Git 更新前的黄金安全自检命令**：
```bash
git status
# 确认输出中绝不包含 _private_vault/、*keys*.json (非 example) 或 *.private 文件后再执行 git push！
```

---

## 第八章：生产级故障排查与血泪避坑实录（Playbook）

1. **现象：玩家进服瞬间提示 `无法将您连接至 crossplay，请稍后再试` 且服务端日志报 `java.lang.AbstractMethodError: ... FabricPermissionsApiV0Listener ... onPermissionCheck(CommandSourceStack, String)`**
   - **根因**：`mods/` 目录误放入了针对 Minecraft `26.4` 编译的 `fabric-permissions-api-0.7.2.jar`（其接口参数改为了 `CommandSourceStack`），覆盖了 `26.3` 版 `LuckPerms 5.5.85` 与 `Flan 1.12.9` 编译依赖的 `fabric-permissions-api-0.7.0.jar`（接口参数为 `SharedSuggestionProvider`）。
   - **解决**：删除 `fabric-permissions-api-0.7.2.jar`，固定使用 `fabric-permissions-api-0.7.0.jar`（本项目 `fetch_server_mods.py` 与 `verify_mod_compatibility.py` 已永久锁定并拦截该问题）。

2. **现象：Minecraft 服务端捕获主线程异常写完 `crash-reports` 后，进程退出码为 `0`，导致配置了 `Restart=on-failure` 的 systemd 服务停机不自愈**
   - **解决**：`mc-fabric.service`、`mc-crossplay.service`、`mc-velocity.service` 统一配置为 `Restart=always` + `RestartSec=6`。当管理员在 WebOps 点击「停止」调用 `systemctl stop` 时，systemd 知晓为主动停止，不会误拉起；而任何 JVM 内部崩溃退出（无论退出码是 `0` 还是 `1`）均在 6 秒内自动重启恢复！

3. **现象：双子服同机启动后其中一个服不断重启，日志报 `Address already in use` (UDP `24454`)**
   - **根因**：`Simple Voice Chat` 默认均监听 `24454/udp`。
   - **解决**：保持 `industrial` 使用 `24454/udp`，将 `crossplay/config/voicechat/voicechat-server.properties` 中的 `port` 设为 `24455`。

4. **现象：手机基岩版 `26.x` 能刷出服务器人数延迟，但点击进服卡在「正在连接」超时**
   - **根因**：现代基岩版默认升级为 `NetherNet (WebRTC)` 传输，除了 `19132/udp` 媒体端口外，还必须放行并穿透 **`19132/tcp` 信令端口**，且 `Geyser-Velocity/config.yml` 的 `advertise-addresses` 必须包含当前外网入口的 `域名或IP:UDP端口`。

---

## 第九章：2026.12.25 生产级核心深化（模组指令树零拷贝透传、国内皮肤、关键文件强校验与无侵入运行时热注入）

### 9.1 Velocity 模组自定义 Brigadier 指令树零拷贝透传原理（彻底解决进 `industrial` 秒回退 `crossplay`）

- **故障根因定位**：Minecraft `26.3` 进入 `PLAY` 阶段的首个数据包批中，后端 `industrial` 会下发 `ClientboundCommandsPacket`（Velocity 内部映射为 `AvailableCommandsPacket`）。Velocity 原生 `ArgumentPropertyRegistry` 仅认识原版 Brigadier 参数类型，遇到 `Create`、`CC: Tweaked`、`Easy NPC` 注册的自定义模组 `ArgumentType` 时立即抛出 `QuietRuntimeException: A packet did not decode successfully (invalid data)`。若 `velocity.toml` 开启了 `failover-on-unexpected-server-disconnect = true` 且 `onKicked` 未限制握手阶段，Velocity 就会在玩家刚看到工业服欢迎语 0.1 秒后误将其回退至 `crossplay` 并打印错误的“缺模组降级”提示，输入 `/ind` 也会再次触发同一解码异常。
- **生产级零拷贝修复方案**：
  1. `McEdgeTwinRouter.enableModdedPlayPacketRawPassthrough()` 在网关启动时通过反射将 `StateRegistry.PLAY` (`CLIENTBOUND`) `packetIdToSupplier` 中的 `AvailableCommandsPacket`、`ClientboundSoundEntityPacket`、`ClientboundStopSoundPacket`、`ClientboundPostEffectsPacket` 解码构造器移除，使 `MinecraftDecoder.tryDecode` 自动走 `packet == null` 零拷贝原样 `ByteBuf` 直通分支（无需依赖停更在旧版本的 `CrossStitch`）；
  2. 双后端部署仅 2KB 的纯服务端桥接模组 `mc-edge-proxycmds-26.3.jar`（源码位于 `server/velocity/proxycmds-src/`），原生向后端指令树注入 `/hub`、`/crossplay`、`/hutu`、`/ind`、`/industrial`、`/gongye`、`/twin`、`/cluster` 节点，客户端享受完整语法高亮与 Tab 自动补全，实际执行仍由前端 Velocity 网关零延迟拦截处理；
  3. `velocity.toml` 强制设定 `failover-on-unexpected-server-disconnect = false`，且 `McEdgeTwinRouter.onKicked` 严格校验 `if (!event.kickedDuringServerConnect()) return;`，确保只有真正的握手期缺核心注册表模组才会触发无感降级。

### 9.2 中国大陆网络环境双端免代理皮肤加载方案（`CustomSkinLoader` + `FabricTailor`）

1. **客户端 (`CustomSkinLoader_Universal-15.2.jar` + `instances/26.3/minecraft/CustomSkinLoader/CustomSkinLoader.json`)**：
   - 第一顺位直连国内高速 **LittleSkin Yggdrasil/CSL CDN (`https://littleskin.cn/csl/`)**（国内实测 ~200ms 免代理直通）；
   - 第二至四顺位自动回退 `Mojang` 官方 API、`ElyBy` 与 `LocalSkin` 本地离线皮肤目录。
2. **双服务端 (`fabrictailor-2.11.0.jar`)**：
   - 同时安装于 `industrial` 与 `crossplay`，并向 `LuckPerms` `default` 默认组授予 `fabrictailor.command.skin`、`fabrictailor.set_skin`、`fabrictailor.set_skin_vanilla`；
   - 任何正版或离线玩家进服后均可直接输入 `/skin set <正版玩家名>` 或 `/skin set URL <国内图床PNG直链>` 实时换肤并向全服所有在线玩家同步广播。

### 9.3 `critical` / `optional` 双层模组容忍度与无侵入运行时关键模组临时热注入

WebOps `mc_webops_ext_20261221.py` 在生成签名清单 `manifest.json` 时，自动将所有客户端托管文件划分为两级：
- **`critical`（24 项关键核心基线）**：包含 `industrial` 服务端要求强制注册表/网络通道同步的 21 个核心工业与前置模组 + `mmc-pack.json` + `servers.dat` + `CustomSkinLoader.json`；
- **`optional`（24 项可选体验增强）**：包含客户端光影/渲染加速/小地图/输入法/自动钓鱼，以及服务端允许客户端缺省的 `REI`、`Jade`、`AppleSkin`、`OPAC`、`Simple Voice Chat` 等。**缺少或修改任意 `optional` 文件的残缺客户端依然可 100% 直连进入 `industrial` 重工业主服！**

针对**缺少 `critical` 关键文件、且未主动运行热更新脚本**直接启动游戏的残缺客户端：
- `instances/26.3/instance.cfg` 挂载了：
  - `PreLaunchCommand`: `updater/ephemeral_launch_guard.ps1`
  - `PostExitCommand`: `updater/ephemeral_cleanup.ps1`
  - `JvmArgs`: `-Dfabric.addMods=@../ephemeral_runtime_mods.txt`
- **工作流**：点击「启动」瞬间，`ephemeral_launch_guard.ps1` 静默校验本地 `critical` 集合；若发现缺失或旧版本不兼容的关键模组，仅将其拉取至外部隔离缓存 `updater/ephemeral_blob_cache/` 并把路径写入 `instances/26.3/ephemeral_runtime_mods.txt`（若本地存在低版本同 `mod_id` 冲突包，仅在游戏运行期间临时移入 `ephemeral_parked/` 并在退出游戏瞬间由 `ephemeral_cleanup.ps1` 原路归位）。**全程不向 `instances/26.3/minecraft/mods/` 永久写入任何新文件，100% 保护玩家原有本地环境！**

### 9.4 久未更新 / 重度残缺旧整合包的 24/24 关键文件强校验精准收敛（`sync_client_updates.ps1`）

当玩家主动双击根目录 `【一键同步服务器最新模组与配置】在线热更新.bat` 时，更新引擎执行五步确定性基线收敛：
1. **损坏包扫描**：自动检测 `mods/*.jar` 中 ZIP 头损坏或无法读取 `fabric.mod.json` 的半截残损文件并移入 `updater/archived_mods/<时间戳>/`；
2. **跨文件名同 `mod_id` 旧版本去重**：解析全部本地 JAR 内置 `fabric.mod.json` 的 `id`，精准淘汰文件名不同但 `mod_id` 相同的历史旧版模组（彻底杜绝 Fabric Loader 双版本冲突崩溃）；
3. **远古未追踪残留模组归档**：清理不在当前发行清单内且非个人配置的历史废弃模组 JAR；
4. **全量增量拉取与核心配置校准**：通过三通道 + 主备双 RSA-2048 验签同步全部 48 项核心与体验文件（含 `mmc-pack.json`、`servers.dat`、`CustomSkinLoader.json`）；
5. **终态 24/24 SHA-256 门禁**：逐一复核全部 24 项 `critical` 关键核心文件磁盘 SHA-256，达标 100% 方输出升级成功。
