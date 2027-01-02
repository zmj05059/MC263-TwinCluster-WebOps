# 从零开始构建生产级 Minecraft 26.3 双子服群组、WebOps `v2027.01.02` 控制中心与客户端定制/热更新长期运维总手册（`20270102` 权威合并版）

> [!IMPORTANT]
> 本手册已将 `D:\666` 下历次版本（`v2.0 ~ v2.4`、`20261221`、`20261225`、`20270102`）的全部架构文档、排障实录、光影显存调优指南、手机基岩版多协议互通规范与客户端封装 SOP **完整合并为单一权威总手册**。
> - **当前本地便携客户端构建基线**：`PrismLauncher-20270102`
> - **最近两版保留客户端分发包**：`MC26.3-PrismLauncher12-Portable-20270102.zip`（最新）与 `MC26.3-PrismLauncher12-Portable-20261225.zip`（上一版备份）
> - **最近两版保留服务端部署包**：`mc_edge_server_bundle_20270102.tar.gz`（最新）与 `mc_edge_server_bundle_20261225.tar.gz`（上一版备份）
> - **联机与日常运维速查手册**：`MC26.3_家庭双子服联机使用与Web运维速查手册_20270102.md`

---

## 目录

1. [第一章：整体双子服群组架构与五态高容错路由原理](#第一章整体双子服群组架构与五态高容错路由原理)
2. [第二章：Linux 主机从零初始化（存储、JDK 25、16GB 黄金内存模型与防火墙）](#第二章linux-主机从零初始化存储jdk-2516gb-黄金内存模型与防火墙)
3. [第三章：Velocity 零拷贝透传网关、双服防崩护甲 (`McEdgeCrashGuard`) 与四级权限部署](#第三章velocity-零拷贝透传网关双服防崩护甲-mcedgecrashguard-与四级权限部署)
4. [第四章：手机基岩版 (`1.26.71+` 安卓/iOS) 双协议三通道高可用互通方案 (`Geyser 2.13.0`)](#第四章手机基岩版-12671-安卓ios-双协议三通道高可用互通方案-geyser-2130)
5. [第五章：WebOps `v2027.01.02` 控制中心（同频在线人数占比、双服独立地图归属池与在线建筑修改工坊）](#第五章webops-v20270102-控制中心同频在线人数占比双服独立地图归属池与在线建筑修改工坊)
6. [第六章：PC 客户端四层材质汉化美化栈、8 套分级光影、模组定制与三通道签名热更新](#第六章pc-客户端四层材质汉化美化栈8-套分级光影模组定制与三通道签名热更新)
7. [第七章：100% 本地零外部下载便携包封装 SOP（一键脚本 + 手动五步法）与公私分离规范](#第七章100-本地零外部下载便携包封装-sop一键脚本--手动五步法与公私分离规范)
8. [第八章：生产级故障根因复盘与永久避坑实录（Playbook 全集）](#第八章生产级故障根因复盘与永久避坑实录playbook-全集)

---

## 第一章：整体双子服群组架构与五态高容错路由原理

### 1.1 双子服群组进程与端口矩阵

在单台 16GB 家庭 Linux 主机（`openEuler 24.03 SP3` / `Xeon E3-1231 v3` / `128GB SSD + 320GB HDD`）内部署 **1 个 Velocity 4.4 智能代理网关 + 2 个后端 Fabric 26.3 实例 + 1 个 WebOps 运维与热更新源站**：

| 服务单元 | 监听地址与端口 | 内存与 GC 策略 | 装载组件规模 | 核心职责与接入客群 |
| :--- | :--- | :--- | :--- | :--- |
| **`mc-velocity.service`** | `:::25565` (Java TCP)<br/>`:::19132` (RakNet UDP + NetherNet TCP)<br/>`:::19133` (NetherNet WebRTC UDP) | `-Xms256M -Xmx512M`<br/>`G1GC` | `Geyser 2.13.0` + `Floodgate` + **`McEdgeTwinRouter v2027.01.02`** | **唯一对外统一入口**：承接樱花、阿里云 BGP、原生 IPv6 全部 PC 与手机流量；执行五态智能分流、模组指令树零拷贝透传、`/hub` 与 `/ind` 秒切及跨服聊天桥接。 |
| **`mc-fabric.service`**<br/>(`industrial`) | `127.0.0.1:25567`<br/>RCON `127.0.0.1:25575`<br/>语音 `:::24454/udp` | `-Xms4G -Xmx6G`<br/>`ZGC` | **60 个服务端模组**<br/>*(含 `mc-edge-crashguard`)* | **重工业核电主服**：完整运行核电中控、机械动力铁路、BC 采石场、透明物流管道、百万矿石仓储、自定义 NPC、OPAC 组队圈地与自定义传送门。 |
| **`mc-crossplay.service`**<br/>(`crossplay`) | `127.0.0.1:25566`<br/>RCON `127.0.0.1:25576`<br/>语音 `:::24455/udp` | `-Xms1536M -Xmx2560M`<br/>`G1GC` | **37 个纯服务端模组**<br/>*(含 `mc-edge-crashguard`)* | **全版本/零模组/手机基岩互通共生服**：**0 客户端模组要求**！同样拥有 `Terralith` 史诗地形遗迹、金锄头圈地、全息箱子商店、查账回滚、四级传送指令与多世界。 |
| **`mc-webops.service`** | `:::8443` (受信任 HTTPS)<br/>`:::18480` (TLS/HTTP 嗅探) | Python 3 原生双栈多线程 | 零外部第三方库依赖 | **可视化运维与热更新源站**：20s 同频多线延迟与双服人数占比遥测、双服独立地图归属池、运行地图在线建筑修改工坊及主备双 RSA-2048 签名热更新。 |

### 1.2 `McEdgeTwinRouter v2027.01.02` 五态精准容错分流机制

1. **手机/平板基岩版玩家（Floodgate UUID / `.` 前缀角色名）**：首次握手 0 延迟直达 `crossplay`；若误输 `/ind`，返回清晰中文提示并引导电脑好友输入 `/hub` 前来同图游玩，**绝不误触发工业服连接或崩服**。
2. **跨游戏版本 PC Java 客户端（协议号 `!= 775`，如 `1.12.x ~ 1.21.11`、`26.1 ~ 26.4+`）**：直达 `crossplay`，由 `ViaFabric + ViaVersion + ViaBackwards + ViaRewind` 实时协议转译。
3. **纯原版 (`brand == "vanilla"`) 或未装核心工业模组的第三方客户端**：
   - `vanilla` 品牌直达 `crossplay`；
   - 残缺第三方 Fabric 客户端在握手期 (`kickedDuringServerConnect() == true`) 若因缺少核心模组注册表被 `industrial` 拒绝，网关自动无感平滑重定向至 `crossplay`，**全程不断连、不闪退**。
4. **完整整合包 / 仅缺可选模组 (`optional`) / 临时热注入客户端**：
   - 直连进入 `industrial` 并记入 `knownModdedPlayers` 状态记忆表；
   - **智能区分「服务端重启维护」与「客户端缺模组」**：若 `industrial` 恰逢换图或重启导致暂不可达，玩家暂驻 `crossplay` 时收到明确的「工业主服正在重启，就绪后自动提醒」通知，并在后台每 14 秒自动探活——一旦 `industrial` 恢复监听，立即向玩家推送可点击的绿色 **`[/ind 点击一键返回工业主服]`** 快捷按钮！

---

## 第二章：Linux 主机从零初始化（存储、JDK 25、16GB 黄金内存模型与防火墙）

### 2.1 基础软件包、TCP BBR 拥塞控制与 320GB 机械硬盘挂载

```bash
sudo dnf install -y tmux tar openssl lm_sensors curl python3 procps-ng util-linux ntfs-3g cronie git
sudo systemctl enable --now crond

# 开启 Linux 内核 TCP BBR + fq 公平队列，消除跨网跑图区块突发丢包卡顿
cat <<'EOF' | sudo tee /etc/sysctl.d/99-mc-bbr.conf
net.core.default_qdisc = fq
net.ipv4.tcp_congestion_control = bbr
EOF
sudo sysctl --system

# 挂载 320GB 机械硬盘用于 7 天滚动日志仓库、地图回收站与双盘冷备（务必加 nofail）
sudo mkdir -p /mnt/mc_backup
echo "/dev/sdb5 /mnt/mc_backup ntfs-3g defaults,umask=000,nofail 0 0" | sudo tee -a /etc/fstab
sudo mount -a
```

### 2.2 OpenJDK 25 部署与 16GB 宿主机 `/dev/shm` ZGC 黄金内存配比

```bash
sudo mkdir -p /opt/jdk-25
curl -fSL --retry 4 -o /tmp/jdk25.tar.gz \
  "https://api.adoptium.net/v3/binary/latest/25/ga/linux/x64/jdk/hotspot/normal/eclipse"
sudo tar -xzf /tmp/jdk25.tar.gz -C /opt/jdk-25 --strip-components=1
sudo ln -sfn /opt/jdk-25 /usr/local/java25
```

> [!WARNING]
> **16GB 主机内存铁律**：JDK 25 分代 `ZGC` 会在 `/dev/shm`（默认上限 ≈ 50% 物理内存 = 7.7GB）创建多视图映射。因此：
> - 仅 `industrial` 主服启用 `-Xms4G -Xmx6G -XX:+UseZGC`；
> - `crossplay` 互通服使用 `-Xms1536M -Xmx2560M -XX:+UseG1GC -XX:MaxGCPauseMillis=50`；
> - `velocity` 网关使用 `-Xms256M -Xmx512M -XX:+UseG1GC`。
> 三服务满载并发时宿主机仍保有 **> 6GB 可用物理内存且 Swap = 0**！

### 2.3 双栈防火墙端口放行清单（含 Geyser 2.13.0 双协议端口）

```bash
for p in 25565/tcp 19132/tcp 19132/udp 19133/udp 24454/udp 24455/udp 8443/tcp 18480/tcp; do
  sudo firewall-cmd --permanent --add-port="${p}"
done
sudo firewall-cmd --reload
```

- `25565/tcp`：PC Java 统一联机端口；
- `19132/udp`：**基岩版 RakNet 经典高速 UDP 协议端口**（兼容全部穿透隧道与移动运营商 NAT）；
- `19132/tcp` + `19133/udp`：**基岩版 NetherNet (HTTP 信令 TCP `:19132` + WebRTC 媒体流 UDP `:19133`)**；
- `24454/udp`（工业服）& `24455/udp`（互通服）：3D 近距离语音；
- `8443/tcp`：WebOps 受信任 HTTPS 运维面板；`18480/tcp`：三通道客户端签名热更新端口。

---

## 第三章：Velocity 零拷贝透传网关、双服防崩护甲 (`McEdgeCrashGuard`) 与四级权限部署

### 3.1 `mc-edge-crashguard-26.3.jar`：彻底根治测试方块崩服与残缺端异常断连

源码位于 `crashguard-src`，声明 `"environment": "server"`（**纯服务端加载，任何第三方或残缺客户端无需安装此模组即可 100% 通过握手校验**），同时部署于 `industrial` 与 `crossplay`：

1. **`PreLaunchEntrypoint` 补齐 MC 26.3 Mojmap 反射映射表（根治右键测试方块崩服）**：
   - **根因**：MC 26.3 全面采用无混淆 Mojmap 类名，而 `EnhancedQuarries 1.7.4`（如实验测试方块 `ExperimentalQuarryTypeA`、`NormalLibraryTile`、`BlueprintUtil`、`WrenchItem`）调用 `MCPitanLib` 的 `LittleIntermediaryFallback` 时缺少 `Level`、`BlockPos`、`BlockState`、`CompoundTag`、`NbtIo` 等 12 个类与 10 个字段、4 个方法的映射，导致玩家放置或右键测试采石场/蓝图库方块瞬间触发服务端主线程 `NoClassDefFoundError / RuntimeException` 崩溃停服，所有在线玩家掉线并被转移至 `crossplay`！
   - **根治**：`CrashGuardPreLaunch` 在服务端启动 `preLaunch` 阶段直接将全部 12 类 + 10 字段 + 4 方法精确注入 `MappingRegistry`，实测日志输出 `[McEdgeCrashGuard:server] Patched LittleIntermediaryFallback MappingRegistry (+12 classes, +10 fields, +4 methods for MC 26.3 Mojmap)`，测试方块彻底零报错正常工作！
2. **四重服务端运行期防崩与防断连 Mixin 护甲**：
   - `PacketHandleGuardMixin`：拦截 `PacketUtils.ensureRunningOnSameThread` 中任意单玩家畸形交互/测试方块交互抛出的未捕获异常，仅向该玩家发送红色提示消息并吞掉致命崩溃，**绝不踢出玩家、绝不拖垮整服**；
   - `LevelBlockEntityGuardMixin`：包裹 `Level.tickBlockEntities`，若某个损坏模组方块实体连续 5 tick 抛出异常，自动隔离移除该故障 `BlockEntity` 并记录坐标，保障 20 TPS 永不崩服；
   - `ConnectionDecodeGuardMixin`：容忍残缺/第三方客户端发来的未知 CustomPayload 扩展包；
   - `PlayerListGhostGuardMixin`：在 `PlayerList.placeNewPlayer` 入口自动清理任何因半途异常残留的已断连幽灵 `ServerPlayer` 会话，彻底杜绝二次重连卡 30 秒 `Took too long to log in`。

### 3.2 `LuckPerms` 允许基岩版 `.` 前缀角色名（必配项！）

在 `/home/mcserver/releases/fabric_26.3/config/luckperms/luckperms.conf` 与 `/home/mcserver/crossplay/config/luckperms/luckperms.conf` 中必须确保：
```ini
allow-invalid-usernames = true
```
> 若保持默认 `false`，LuckPerms 会在 Floodgate 手机玩家（如 `.PlayerName`）进入 `placeNewPlayer` 半途拒绝加载并踢出连接！同时，`crossplay/mods/` 仅保留 `FabricProxy-Lite-2.12.0.jar` 承接 Velocity `modern` 转发即可，无需重复放置 `Floodgate-Fabric` 避免双重转发冲突。

---

## 第四章：手机基岩版 (`1.26.71+` 安卓/iOS) 双协议三通道高可用互通方案 (`Geyser 2.13.0`)

### 4.1 此前安卓 `1.26.71.1` 三通道连接失败与 IPv6 读图掉线的三大根因

1. **协议单一限制**：旧版 Geyser 配置为 `transport: nethernet`（`webrtc-port: 0`），完全关闭了经典的 **RakNet UDP (`:19132`)** 监听，导致使用标准 RakNet 协议发包的客户端及纯 UDP 穿透隧道（樱花枣庄 `:26209`）全部超时无响应；同时樱花节点对高位 TCP 端口 `:25215` 拦截明文域名 HTTP 头返回 `501 Not Implemented`。
2. **强制内置资源包与 MTU 分片丢包（读图阶段断连元凶）**：旧配置开启了 `enable-integrated-pack: true`、`force-resource-packs: true`、`forward-player-ping: true` 且 `mtu: 1400`。在家庭 PPPoE IPv6 链路或 FRP 隧道封装下，进入“正在加载资源/生成世界”突发传输阶段极易触发大于 PMTU 的分片丢包与心跳超时踢出。
3. **LuckPerms `.` 前缀拦截**：见 3.2 节，已通过 `allow-invalid-usernames = true` + `PlayerListGhostGuardMixin` 彻底根除。

### 4.2 生产级 `Geyser 2.13.0` 双协议 (`transport: both`) 黄金配置

已升级至 `Geyser-Velocity 2.13.0-b1363`（原生支持 Bedrock `1.26.71` 协议号 `2259`），核心配置（`/home/mcserver/velocity/plugins/Geyser-Velocity/config.yml`）：

```yaml
bedrock:
  address: '::'
  port: 19132              # RakNet 走 19132/udp；内置 NetherNet 信令走 19132/tcp
  webrtc-port: 19133       # NetherNet WebRTC 游戏媒体流独立走 19133/udp（避免与 RakNet 抢端口）
  transport: both          # 同时接收 RakNet 与 NetherNet 双协议客户端！
  signaling:
    mode: builtin
    advertise-addresses:
      - "203.0.113.10:19133"
      - "mc.example.com:19133"
gameplay:
  cooldown-type: disabled
  force-resource-packs: false
  enable-integrated-pack: false
  forward-player-ping: false
advanced:
  bedrock:
    mtu: 1200              # 完美适配移动 4G/5G、PPPoE IPv6 与 FRP UDP 隧道零分片
```

同步在阿里云 `/etc/mc-ecs-relay/frps.toml` 放行 `allowPorts = 19132..19133`，并在家庭主机 `/etc/mc-ecs-relay/frpc.toml` 映射 `19132/tcp`、`19132/udp`、`19133/udp`。经真实 RakNet `Unconnected Ping (0x01 -> 0x1c)` 与 NetherNet TCP 信令双料实测，**三条手机通道 100% 满速响应（延迟 41ms ~ 51ms）**：
- **手机通道 1（安卓/iOS 全网通首选 · 阿里云三网 BGP 双协议）**：服务器地址 `203.0.113.10`，端口 `19132`
- **手机通道 2（安卓/iOS 樱花枣庄多线 · RakNet 高速直通）**：服务器地址 `frp-node1.example.com`（或 `198.51.100.20`），端口 `26209`
- **手机通道 3（手机 4G/5G 或 IPv6 Wi-Fi 原生直连 · 双协议）**：服务器地址 `mc.example.com`，端口 `19132`

---

## 第五章：WebOps `v2027.01.02` 控制中心（同频在线人数占比、双服独立地图归属池与在线建筑修改工坊）

源码位于 `webops`（部署于家庭主机 `/opt/mc-webops/`）：

1. **顶部服务器延迟栏 + 左侧工具栏同频在线人数、人数占比与子服在线玩家缩放栏**：
   - 后台 `route_sample_seconds` 与 `telemetry_sample_seconds` 统一对齐为 **20 秒同频并发采样**（5 条外网线路 RTT 并发探测耗时 `<1.5s`，通过 `mc_local_status_ping` 静默读取双服在线名单，**0 RCON 日志刷屏**）；
   - **顶部延迟栏 (`#topRouteStrip`)**：在首枚胶囊实时展示 `👥 在线 X/30 (Y% · 工业A|互通B)`，点击可直接展开左侧玩家名单；
   - **左侧工具栏 (`#leftDrawer`)**：保留 `在线玩家 & 人数占比` 卡片，点击卡片即可平滑展开/收起下方的**双子服实时在线玩家缩放栏**（分别列出 `⚙️ 工业核电主服` 与 `📱💻 互通共生服` 的人数占比及带 `💻/📱` 图标的在线玩家标签）。
2. **双子服独立地图管理卡 + 「游戏地图归属」智能指派库 + 同种/交叉使用自动热备纯净重生**：
   - **纯 Python 零依赖 MC 26.3 NBT 种子解析器**：自动从 `<world>/level.dat` 与 MC 26.3 新版 `<world>/data/minecraft/world_gen_settings.dat` 中提取真实 64 位地形种子；
   - **双服独立承载与防误删硬锁**：顶部并列展示 `工业核电主服 (shared/world)` 与 `互通共生服 (crossplay/world)` 独立管理卡（各自展示当前地图、真实种子、体积、在线人数与独立不断线热备份按钮），两服当前承载的地图均强制锁定禁止移入回收站；
   - **统一「游戏地图归属」池与防串档机制**：所有在线种子新建或本地上传（`.zip` / `.tar.gz`）的地图统一汇总在**游戏地图归属**树中，支持一键 `👉 归属工业服` 或 `👉 归属互通服`。**一旦检测到双服使用相同种子，或将另一子服使用过的存档交叉指派，后端自动先对原地图执行不断线热备份归档，再按该种子创建全新隔离目录重新生成干净地图**，彻底杜绝模组区块串档损坏！
3. **精简易用的模块 B（运行期副世界挂载、传送门快捷模板与在线玩家下拉授权）**：
   - 保留向 `industrial` 或 `crossplay` 挂载 `Multiworld` 独立副世界功能，新增 `🏪 商业地皮界`、`⛏️ 采矿资源界`、`🎨 创造试验界` 与三大传送门**一键填入胶囊模板**，以及基于实时在线玩家名单的 `<datalist>` 自动补全授权。
4. **热备份与冷备份缩进折叠树**：
   - `🔥 全部热备份归档总表`、`❄️ Root 隔离冷备份总表` 与 `🗑️ 机械盘 7 天回收站` 全部升级为默认折叠的紧凑 `<details>` 摘要栏，展开后按 `[所属子服 · 地图归属族]` 呈 `├─ / └─` 缩进分组树展示，大幅压缩页面纵向占用。
5. **底部模块 C：「🏗️ 所运行地图的在线建筑与地形修改工坊」**：
   - 无需停服，选定正在运行的 `industrial` 或 `crossplay` 及维度，可**一键读取任意在线玩家脚下实时坐标**，支持四大在线修改模式：
     - **一键生成预设建筑/基建**：`13×13 出生点迎宾石砖广场与海晶灯柱`、`21×21 工业核电厂房平整深板岩地基`、`R=8 全景防怪玻璃生态穹顶`、`9×9 跨服传送门石质亭台`；
     - **区域方块填充 / 中空厂房外壳 / 立体外框 / 一键清空空气**（支持最高 `65,536` 格选区自动按 `28,000` 格安全分片写入 + 自动临时 `forceload` 区块）；
     - **区域内指定方块批量替换**与**在线建筑结构复制迁移 (`clone`)**；
     - 默认勾选**修改前自动创建不断线保护热备份**，并记录完整在线修改审计流水，随时可一键回档！

---

## 第六章：PC 客户端四层材质汉化美化栈、8 套分级光影、模组定制与三通道签名热更新

### 6.1 四层置顶资源包加载栈（全模组精校中文 + 东亚时尚角色生物美化 + Soartex 64x + 原版清晰字体）

客户端 `options.txt` 与热更新脚本已固化自下而上的 4 层黄金叠加顺序：
1. `【舒服细致64x-保留清晰原版字体】Soartex高清材质包.zip`：负责全游戏方块、机器与自然环境的 64x 高清细腻材质（已修复跨平台 32 位 RGBA 树叶贴图并剔除西文字体干扰）。
2. `【置顶东亚时尚角色生物美化包】舒服细致叠加皮肤替换.zip`：叠加于 Soartex 之上，保留全部建筑方块材质不变，仅将 **9 套默认主角皮肤（宽臂 `wide/` + 细臂 `slim/` + 传统 `steve/alex`）** 与 Soartex 中灰暗惊悚的人形生物（`zombie`、`husk`、`drowned`、`skeleton`、`stray`、`wither_skeleton`）替换为符合中国大陆与台湾审美的 **256x 高清青春时尚穿搭角色与清爽卡通化人形生物贴图**。
3. `【置顶母语精校汉化包】全模组方块物品与视频设置完整中文.zip`：覆盖 **39 个模组命名空间、2,610 条精准中文词条**（0 占位符误差），彻底汉化创造模式物品栏、REI 配方、OPAC 小地图领地、透明物流管道、BC 采石场、Easy NPC、机械动力思索及 **钠 (Sodium) / Iris / MoreCulling / 落叶纷飞 视频设置界面**；服务端 `Universal Shops` 与 `FabricTailor` 亦已同步内嵌 `zh_cn.json`。
4. `【置顶护眼字体包】强制保留原版清晰中文字体.zip`：位于最顶层，强制锁定清晰锐利的原版中英文字体渲染。

### 6.2 预置 8 套中文分级光影与笔记本 2GB 显存流畅秘诀

所有光影存放于 `shaderpacks`（详细参数见同目录 `光影参数按显卡分级自定义调优指南.md`）：
- **2GB 显存轻薄本 / 外接 4K 屏黄金法则**：在「选项 -> 视频设置」将**全屏分辨率**设为 `1920x1080@60`，配合 `【笔记本超轻-单独清透水面】`、`【笔记本超轻-天气晨光霞光】` 或 `【笔记本定制1~3档】MakeUp极速光影` 即可在同开 64x 高清材质时丝滑不爆显存；
- **RTX 3060 及以上独显**：推荐开启 `【30系显卡主流旗舰】Complementary真实水波光影.zip` 或 `【30系显卡电影云海霞光】Bliss动态体积云光影.zip`。

### 6.3 后续新增/升级模组与三通道签名热更新标准流程

1. **三端职责分类**：双端内容模组同时放入 `industrial` 与客户端热更新池（**绝不放入 `crossplay`**）；纯客户端视觉模组仅放客户端；纯服务端治理模组双服同放。
2. **字节码与依赖预检**：上线前运行 `verify_mod_compatibility.py` 校验 `0` 缺失前置、`0` 跨小版本 ABI 冲突（如严格锁定 `fabric-permissions-api-0.7.0.jar`）。
3. **一键签发推送**：在 WebOps **「📡 客户端热更新推送」** 上传新模组/材质包/配置并点击 **「生成签名清单并推送至三通道」**（自动同步樱花 IP-TLS `:34616`、家庭原生 IPv6 `:18480` 与阿里云 ECS 镜像 `:18480`）。
4. **朋友端无感升级**：
   - 双击 `【一键同步服务器最新模组与配置】在线热更新.bat` 即可完成 100% SHA-256 增量同步，并**自动无损在现有 `options.txt` 中挂载激活最新汉化包与东亚角色美化包**（不覆盖玩家个人键位与视距设置）；
   - 未点更新脚本直接启动的旧客户端，由 `ephemeral_launch_guard.ps1` 自动将缺失 `critical` 模组拉取至外部缓存并通过 `-Dfabric.addMods` 临时内存挂载，退出即还原，零污染本地 `mods/`！

---

## 第七章：100% 本地零外部下载便携包封装 SOP（一键脚本 + 手动五步法）与公私分离规范

### 7.1 一键构建纯净朋友分享包（自动剔除个人 `accounts.json`）

在更新完客户端基线后，运行 `pack_for_friends.ps1`（或双击根目录 `【打包给朋友前点我】生成纯净分发压缩包.bat`）：
- 自动剔除 **`accounts.json`**（100% 保护个人微软正版登录凭证）、`saves/`、`screenshots/`、`logs/`、`xaero/` 个人记录与 `disabled_mods/`；
- 自动将 `JavaPath` 归一化为便携相对路径 `java/java-runtime-epsilon/bin/javaw.exe`，并将 `metacache` 所有条目固化为 `eternal=true`，朋友解压至任意盘符免装 Java、免挂代理 5 秒直启！
- **本地归档保留策略**：`D:\666` 下仅保留**最近两个版本**的客户端整合包 `.zip` 与服务端部署包 `.tar.gz`（当前为 `20261225` 与 `20270102`），避免历史旧包占用数十 GB 固态空间。

### 7.2 公开 GitHub 仓库与本地私密保险箱 (`_private_vault`) 隔离铁律

公开仓库 `MC263-TwinCluster-WebOps-20261221`（远端 `https://github.com/zmj05059/MC263-TwinCluster-WebOps`）严格遵循**零敏感信息上云规范**：
- 所有真实公网 IP、个人域名、SSH/RCON 密码、樱花与 FRP 隧道 Token 及 RSA-2048 热更新私钥均仅存于 `.gitignore` 排除的本地 `_private_vault/` 目录；
- 每次提交前必须通过自动化全库脱敏扫描（`0` 真实 IP、`0` 个人域名、`0` 私钥与 Token 泄露），且 GitHub Releases 仅保留最新脱敏部署源码包，及时清理历史旧版上传包。

---

## 第八章：生产级故障根因复盘与永久避坑实录（Playbook 全集）

| 编号 | 历史故障现象 | 精确根因 | 永久生效的生产级解决方案 |
| :---: | :--- | :--- | :--- |
| **1** | 放置/右键测试采石场或蓝图库方块瞬间全服掉线并跳到互通服 | `EnhancedQuarries 1.7.4` 在 MC 26.3 Mojmap 下缺少 `MCPitanLib` 12 个类反射映射，抛未捕获异常致 `industrial` 崩服退出 | 双服部署 `mc-edge-crashguard-26.3.jar`：`preLaunch` 补齐全部 12 类+10 字段+4 方法映射，并加装数据包/方块实体 4 重防崩 Mixin |
| **2** | 安卓 `1.26.71.1` 三通道连不上、IPv6 卡加载世界界面掉线 | Geyser 仅开 `nethernet` 禁用了 RakNet；内置强制资源包 + `MTU 1400` 分片丢包；LuckPerms 拒绝 `.` 前缀名并留幽灵会话 | 升级 `Geyser 2.13.0` 开启 `transport: both`（`:19132` RakNet UDP + 信令 TCP，`:19133` WebRTC UDP），`mtu: 1200`，关闭内置强制包，双服 LuckPerms 设 `allow-invalid-usernames = true` |
| **3** | 完整客户端进工业服 0.1 秒后被弹回互通服且 `/ind` 循环失败 | Velocity 原生解码器无法解析模组自定义 Brigadier 命令参数抛 `QuietRuntimeException` | `McEdgeTwinRouter` 动态解除 `PLAY` 阶段 44 项下行包解码器实现零拷贝直通，配合 `mc-edge-proxycmds-26.3.jar` 提供原生指令补全 |
| **4** | Windows 打包上传 Linux 解压后 SSH 公钥免密突然失效 | `tar -C dir .` 顶层 `.` 为 `0777`，覆盖 `/root` 权限触发 `sshd StrictModes` 拒绝公钥 | Python `tarfile` 固定带顶层目录且权限 `0755`；`mc-net-heal` 每 45 秒巡检自愈 `/root` (`0700`) 与 `.ssh` (`0700`) |
| **5** | WebOps `:8443` 运行一段时间后假死打不开 | 主监听线程同步执行无超时 SSL 握手被半开连接阻塞 | `DualStackThreadedHTTPServer` 主线程纯 TCP `accept(backlog=128)`，工作线程 `12s` 超时 TLS 握手 + `mc-ha-watchdog.timer` 45s 自愈 |
| **6** | 服务端空服 60 秒后 RCON 超时、机器与跑图停摆 | MC 26.3 新增默认 `pause-when-empty-seconds=60` 休眠主线程 | 双服 `server.properties` 永久锁定 `pause-when-empty-seconds=-1` |
| **7** | 笔记本开启 Mihomo/Clash 代理时无法解析家庭纯 IPv6 域名 | Mihomo 默认 `dns.ipv6: false` 过滤 `AAAA` 记录 | Mihomo 开启 `dns.ipv6: true`、`fake-ip-filter: ["+.example.com"]` 与 `DOMAIN-SUFFIX,example.com,DIRECT`（或走 Tailscale `:8443`） |
| **8** | 双服安装 `fabric-permissions-api-0.7.2` 后进服报 `AbstractMethodError` | `0.7.2` 面向 MC 26.4 编译，破坏了 26.3 `LuckPerms 5.5.85` / `Flan` 接口签名 | 永久锁定 `fabric-permissions-api-0.7.0.jar` |
