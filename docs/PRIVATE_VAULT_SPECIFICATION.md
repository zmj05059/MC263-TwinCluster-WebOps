# 公开 GitHub 仓库与本地未公开私密文件 (`_private_vault`) 隔离规范

本项目在架构上严格区分 **「可公开开源的通用工程底座（Public GitHub Repo）」** 与 **「仅维护者本人可见的生产私密资产（Local `_private_vault/`）」**。

## 1. 隔离边界与 `.gitignore` 防护机制

仓库根目录 `.gitignore` 强制排除以下所有敏感路径与文件后缀：
- `_private_vault/`（本地私密保险箱总目录）
- `updater_keys_server.json`、`client_auth_keys.json`、`mirror_keys.json`（真实 RSA-2048 生产公私钥与镜像同步令牌；仅追踪脱敏模板 `*.example.json`）
- `*.pem`、`*.key`、`forwarding.secret`、`accounts.json`、`*.private.*`、`*.env.private`、`*.toml.private`

同时，公开仓库中的所有脚本均将生产环境的真实公网 IP、内网 IP 与穿透域名脱敏为 RFC 5737 / RFC 2606 标准示例地址（`203.0.113.10`、`frp-node1.example.com`、`mc.example.com`），彻底防止公网扫描器针对家庭宽带与云服务器发起端口探测或流量攻击。

## 2. 如何从脱敏公开仓库一键初始化新环境或挂载本地私密配置

### 场景 A：全新搭建一套独立环境
```bash
# 1. 一键生成全新的主备双 RSA-2048 客户端认证密钥对 + 发布者签名密钥对
python3 client/tools/generate_rsa_keypairs.py --out-dir ./_generated_keys

# 2. 将生成的 3 份密钥分发至对应位置
cp ./_generated_keys/updater_keys_server.json server/webops/updater_keys_server.json
cp ./_generated_keys/client_auth_keys.json    client/updater/client_auth_keys.json
cp ./_generated_keys/mirror_keys.json         server/ecs_mirror/mirror_keys.json
```

### 场景 B：维护者本机恢复生产私密配置
直接从本地保留的 `_private_vault/` 复制回对应工作路径即可：
```bash
cp _private_vault/updater_keys_server.json server/webops/updater_keys_server.json
cp _private_vault/client_auth_keys.json    client/updater/client_auth_keys.json
cp _private_vault/mirror_keys.json         server/ecs_mirror/mirror_keys.json
cp _private_vault/servers.private.dat      client/instances/26.3/minecraft/servers.dat
```
