# EpCube Cloud — Home Assistant Custom Integration

一个将自家储能设备（Energy Storage System / BESS）通过云端接入 Home Assistant 的自定义集成。

> **中文说明**：本集成遵循 Home Assistant 官方脚手架（`ludeeus/integration_blueprint`）的现代实现模式，采用「云端轮询 + 指令下发」架构，用于对接你自建的云服务器（"My Server"），再由该服务器中转到你家的储能设备。完整的数据流向如下：

```
下行（控制）：HA App → HA Cloud → Home Assistant → My Server → 储能设备
上行（遥测）：储能设备 → My Server → Home Assistant → HA Cloud → HA App
```

本集成只负责 **Home Assistant ⇄ My Server** 这一段，采用 **OAuth2 授权码模式（Authorization Code + PKCE，公有客户端）** 获取并自动刷新 token，再以 `Authorization: Bearer <access_token>` 调用 REST 接口。你的服务器需要实现配套的 OAuth2 端点与 REST 接口（见 [docs/API.md](docs/API.md)）。

## Features

- ✅ **OAuth2 授权码模式（PKCE 公有客户端）**：client_id 固定 `homeassistant`、免 secret，添加集成时直接跳转授权，token 自动刷新
- ✅ 基于 UI 的配置向导（Config Flow），授权后自动拉取设备列表并选择设备
- ✅ `DataUpdateCoordinator` 统一管理遥测数据，避免每个实体各自轮询
- ✅ 动态实体：字段由服务端下发（电网/负载/太阳能/EV 功率、电池 SOC、在线状态等），新增指标无需改集成
- ✅ 断连 / 设备离线时实体自动变为 `unavailable`
- ✅ token 失效自动触发重新授权（Reauth），轮询间隔可在选项流中调整
- ✅ 中英双语本地化，设备自动注册到设备注册表
- ✅ 附 HACS 清单、hassfest/HACS 校验 CI 与诊断支持

## Requirements

- Home Assistant **2025.1.0** 或更高版本（依赖最新 OAuth2 辅助库）
- 一个已实现 [docs/API.md](docs/API.md) 所定义 OAuth2 端点与接口的云服务器（My Server）

## Installation

### 方式一：HACS（推荐）

1. 确保已安装 [HACS](https://hacs.xyz/)。
2. HACS → Integrations → 右上角菜单 → Custom repositories。
3. 填入本仓库地址，类别选择 **Integration**，添加。
4. 在 HACS 中搜索 **EpCube Cloud** 并安装。
5. 重启 Home Assistant。

### 方式二：手动安装

将 `custom_components/epcube` 目录复制到 Home Assistant 配置目录的 `custom_components/` 下：

```
<config_dir>/
└── custom_components/
    └── epcube/
        ├── __init__.py
        ├── manifest.json
        ├── config_flow.py
        └── ...
```

然后重启 Home Assistant。

## Configuration

> 使用官方云端的用户只需做「第二步」；「第一步」是服务端维护者的一次性配置。

### 第一步：注册 OAuth2 客户端（公有客户端 + PKCE）

1. 在你的「My Server」上创建 OAuth2 客户端，类型选 **公有客户端 / Public client**，授权方式 **Authorization Code + PKCE**，并登记回调地址（Redirect URI）。
2. 回调地址 = Home Assistant 的 OAuth2 回调：`https://<你的HA域名>/auth/external/callback`；若已启用 My Home Assistant，则为 `https://my.home-assistant.io/redirect/oauth`。
3. 在 [const.py](custom_components/epcube/const.py) 中把 `OAUTH_AUTHORIZE_URL` / `OAUTH_TOKEN_URL`（授权前缀 `/epopen-api/v2/extend/auth`）、`OAUTH_SCOPE`，以及设备管理前缀 `API_PATH_PREFIX`（`/epopen-api/v2/extend/ha`）改为你服务器的实际端点。
4. **client_id 固定为 `homeassistant`**（`const.py` 的 `OAUTH_CLIENT_ID`），**无需 client_secret**；集成已绕过「应用凭据」，无需手动添加凭据。

### 第二步：添加集成

1. **设置 → 设备与服务 → 添加集成** → 搜索 **EpCube Cloud**。
2. 浏览器会跳转到你的服务器完成授权登录（PKCE，无 secret），授权成功后回到 HA。
3. 集成会自动调用 `GET /epopen-api/v2/extend/ha/device/list` 获取账号下的设备（`sgSn` 作为序列号，`name` 作为展示名）：
   - 只有 1 台设备 → 自动选择并完成；
   - 多台设备 → 下拉（显示 `name`）选择；
   - 无设备 → 提示「该账号下没有可用设备」。
4. 完成后会立即拉取一次遥测并生成实体（**无需再手动填写服务器地址或序列号**）。

> token 会由 HA 的 `OAuth2Session` 持久化并**在过期前自动刷新**；刷新失败（如 refresh_token 被吊销）时集成会进入重新授权（Reauth）流程。轮询间隔可在 **选项（Options）** 中调整（默认 30 秒）。

## Entities

集成是**动态字段**的：加载时调用 `GET /epopen-api/v2/extend/ha/telemetry/{sn}/fields` 拿到字段清单，按每个字段的 `kind` 建实体：

| `kind` | 平台 | 说明 |
| --- | --- | --- |
| `sensor` | `sensor` | 数值/文本传感器（`unit`、`deviceClass`、`stateClass`、`precision` 均来自接口） |
| `binary_sensor` | `binary_sensor` | 布尔传感器（如 `online`） |
| `null` 或 `entity=false` | — | 不建实体，仅随遥测返回 |

服务端返回什么字段，HA 就展示什么——新增字段无需改集成代码，**重载集成**即可刷新。

当前服务端默认下发的字段（**示例**，实际以 `/telemetry/{sn}/fields` 返回为准）：

| 字段 key | 显示名 | 类型 |
| --- | --- | --- |
| `gridPower` | 电网功率 | sensor（W） |
| `solarPower` | 太阳能功率 | sensor（W） |
| `loadPower` | 负载功率 | sensor（W） |
| `evPower` | EV 充电功率 | sensor（W） |
| `batterySoc` | 电池电量 | sensor（%） |
| `online` | 在线状态 | binary_sensor |

## 扩展字段

字段完全由服务端驱动：

1. 在 `/telemetry/{sn}/fields` 返回的 `fields` 里加一条（`key` 必须与遥测 JSON 字段名一致）；
2. 遥测响应里带上该字段的值；
3. 在 HA 里重载集成。

详见 [docs/API.md](docs/API.md) 第 2 节。

## Development

```bash
# 创建虚拟环境并安装依赖
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements_dev.txt

# 代码检查
./scripts/lint
```

CI 会在推送 / PR 时运行：

- **Validate**：hassfest 清单校验 + HACS 校验
- **Lint**：Ruff 静态检查

## 发布 Release

仓库地址：`https://github.com/Epcube/ha-epcube`

发版步骤：

1. 更新 `custom_components/epcube/manifest.json` 的 `version`（与 Release tag 一致）；
2. 在 GitHub 创建同 tag 的 Release（如 `v1.0.0`）；
3. HACS 会自动识别 Release 并安装。

其他可配置项：

- `custom_components/epcube/const.py`：OAuth2 端点、scope、设备管理前缀（`OAUTH_AUTHORIZE_URL` / `OAUTH_TOKEN_URL` / `OAUTH_SCOPE` / `API_PATH_PREFIX`）；
- `hacs.json`：品牌名与最低版本；
- `README.md` / `info.md`：文档与商店展示链接。

如需更换集成 `domain`（当前为 `epcube`），需同步修改三处并保持全局一致：

1. 目录名 `custom_components/epcube/` → `custom_components/<your_domain>/`
2. `custom_components/epcube/manifest.json` 中的 `"domain"` 字段
3. `custom_components/epcube/const.py` 中的 `DOMAIN` 常量

（其余代码均通过 `DOMAIN` 常量引用，无需改动。）

## License

[MIT](LICENSE)
