# EpCube Cloud — 云端 API 契约（My Server 实现指南）

本集成（Home Assistant 侧）通过 REST/HTTPS 与你的云服务器（"My Server"）通信。请在你的服务器上按本文档实现以下接口，即可无缝对接。

## 约定

- **Base URL**：集成在 [`const.py`](../custom_components/epcube/const.py) 的 `BASE_DOMAIN` 中硬编码（不是用户在配置向导中填写）。所有设备管理 API 路径均以 `/epopen-api/v2/extend/ha` 为前缀。
- **鉴权**：OAuth2 授权码模式 + **PKCE（公有客户端，无 client_secret）**。Home Assistant 用固定 `client_id=homeassistant` 获取 `access_token`（自动刷新），随后每个 API 请求携带请求头 `Authorization: Bearer <access_token>`。
- **内容类型**：请求与响应均为 `application/json`（除 204 外）。
- **`sgsn`**：设备序列号，作为路径参数，用于区分多台设备。
- **多语言**：集成会在所有请求上带 `Accept-Language: <语言>`（如 `zh-Hans`、`en`，取自 HA 的实例/用户语言）。字段元数据接口可据此返回本地化的 `name`。

---

## 0. OAuth2 授权端点（先行实现，PKCE）

你的服务器需提供标准 OAuth2 授权码 + PKCE 的两个端点（客户端为公有客户端，**无需 client_secret**），路径前缀为 `/epopen-api/v2/extend/auth`：

| 端点 | 用途 |
| --- | --- |
| `GET https://<host>/epopen-api/v2/extend/auth/authorize` | 授权端点。参数含 `response_type=code`、`client_id`、`redirect_uri`、`state`、`scope`、`code_challenge`、`code_challenge_method=S256` |
| `POST https://<host>/epopen-api/v2/extend/auth/token` | 令牌端点。`grant_type=authorization_code`（换 token，带 `code_verifier`）与 `grant_type=refresh_token`（刷新 token） |

授权端点（HA 发起，注意 `code_challenge`）：

```
GET {authorize_url}?response_type=code&client_id=<client_id>&redirect_uri=<redirect_uri>&state=<state>&scope=<scope>&code_challenge=<challenge>&code_challenge_method=S256
```

换 token（`POST {token_url}`，表单编码；**不含 client_secret**）：

```
grant_type=authorization_code&code=<code>&redirect_uri=<redirect_uri>&client_id=<client_id>&code_verifier=<verifier>
```

刷新 token（`POST {token_url}`，表单编码）：

```
grant_type=refresh_token&refresh_token=<refresh_token>&client_id=<client_id>
```

令牌端点响应（两种 grant 都适用）：

```json
{
  "access_token": "…",
  "refresh_token": "…",
  "token_type": "Bearer",
  "expires_in": 3600
}
```

> 要点：`authorization_code` 换取时**必须返回 `refresh_token`**，且刷新时即使 `access_token` 过期也要能凭 `refresh_token` 成功换取新 token，否则 HA 无法自动续期、会触发重新授权。授权/令牌端点的 URL 在集成 [const.py](../custom_components/epcube/const.py) 的 `OAUTH_AUTHORIZE_URL` / `OAUTH_TOKEN_URL` 中配置。

## 1. 拉取遥测（上行）

Home Assistant 定时调用此接口获取设备最新状态。

### 请求

```
GET {base_url}/epopen-api/v2/extend/ha/device/{sgsn}/telemetry
Authorization: Bearer <access_token>
```

### 响应（200 OK）

```json
{
  "devId": 15028,
  "sgsn": "10010001000125A250129",
  "gridPower": 1234.5,
  "solarPower": 2500.0,
  "loadPower": 800.0,
  "evPower": 0.0,
  "batterySoc": 82,
  "online": true
}
```

### 字段说明

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `devId` | number | 否 | 设备内部 ID |
| `sgsn` | string | 是 | 设备序列号（与路径参数一致） |
| `gridPower` | number | 否 | 电网功率（W），**正值=从电网取电，负值=向电网售电** |
| `solarPower` | number | 否 | 太阳能功率（W） |
| `loadPower` | number | 否 | 负载功率（W），≥ 0 |
| `evPower` | number | 否 | EV 充电功率（W），当前暂不使用 |
| `batterySoc` | number | 否 | 电池电量 SOC（百分比，0–100） |
| `online` | boolean | 否 | 设备在线状态；缺省视为在线 |

---

## 2. 字段元数据（供 HA 动态建实体）

Home Assistant 在加载集成时会调用此接口，**按返回的字段列表动态创建实体**。服务端新增/删除字段后，用户在 HA 里**重载集成**即可刷新。

### 请求

```
GET {base_url}/epopen-api/v2/extend/ha/telemetry/{sgsn}/fields
Authorization: Bearer <access_token>
```

### 响应（200 OK）

```json
[
  { "key": "gridPower",  "name": "电网功率",    "kind": "sensor",        "type": "number",  "unit": "W", "deviceClass": "power",        "stateClass": "measurement", "precision": 1, "entity": true,  "optional": false },
  { "key": "solarPower", "name": "太阳能功率",  "kind": "sensor",        "type": "number",  "unit": "W", "deviceClass": "power",        "stateClass": "measurement", "precision": 1, "entity": true,  "optional": false },
  { "key": "loadPower",  "name": "负载功率",    "kind": "sensor",        "type": "number",  "unit": "W", "deviceClass": "power",        "stateClass": "measurement", "precision": 1, "entity": true,  "optional": false },
  { "key": "evPower",    "name": "EV 充电功率", "kind": "sensor",        "type": "number",  "unit": "W", "deviceClass": "power",        "stateClass": "measurement", "precision": 1, "entity": true,  "optional": false },
  { "key": "batterySoc", "name": "电池电量",    "kind": "sensor",        "type": "integer", "unit": "%", "deviceClass": "battery",      "stateClass": "measurement", "precision": 0, "entity": true,  "optional": false },
  { "key": "online",     "name": "在线状态",    "kind": "binary_sensor", "type": "boolean",               "deviceClass": "connectivity",                              "entity": true,  "optional": false },
  { "key": "devId",      "name": "设备ID",      "kind": null,            "type": "integer",                                                                          "entity": false }
]
```

> 响应体为字段数组本身（顶层为 `[...]`），不是 `{"fields": [...]}` 包装。

### 字段元数据说明

| 属性 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `key` | string | 是 | 遥测 JSON 中的字段名（如 `gridPower`），HA 用它取值 |
| `name` | string | 否 | 实体显示名，缺省用 `key` |
| `kind` | string | 否 | 实体类型：`sensor` / `binary_sensor`；`null` 表示不建实体 |
| `type` | string | 否 | 数据类型：`number` / `integer` / `boolean` / `string` |
| `unit` | string | 否 | 单位，如 `W`、`%` |
| `deviceClass` | string | 否 | HA `device_class`，如 `power` / `battery` / `connectivity` |
| `stateClass` | string | 否 | HA `state_class`，如 `measurement` / `total` / `total_increasing` |
| `precision` | number | 否 | 显示精度（小数位数） |
| `entity` | boolean | 是 | 是否作为 HA 实体暴露 |
| `optional` | boolean | 否 | 字段可能缺省（如分相字段，单相设备不返回） |

> 仅当 `entity == true` 且 `kind` 为 `sensor` / `binary_sensor` 时才会建实体。`key` 必须与遥测响应字段名一致并保持稳定——HA 用 `entry_id_key` 作为实体唯一标识，字段改名会被视为新实体。

## 3. Modbus TCP 本地接入（可选）

集成支持通过设备**内网 IP** 以 **Modbus TCP** 连接设备（设备通过网口接入路由器）：优先本地读取，不可用时回退云端。相关端点如下。

### 3.1 连接信息

```
GET {base_url}/epopen-api/v2/extend/ha/modbus/{sgsn}/connection
Authorization: Bearer <access_token>
```

响应（200 OK）：

```json
{
  "host": "10.30.62.215",
  "port": 502,
  "unitId": 1,
  "enabled": true
}
```

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `host` | string \| null | 设备局域网 IP；不可用时为 null |
| `port` | number | Modbus TCP 端口，默认 502 |
| `unitId` | number | 从站地址，默认 1 |
| `enabled` | boolean | 设备是否已开启 Modbus Service |

接口不存在（404）时，集成视为无云端连接信息，使用手动配置或回退云端。

### 3.2 字段与点位

```
GET {base_url}/epopen-api/v2/extend/ha/modbus/{sgsn}/fields
Authorization: Bearer <access_token>
```

响应（200 OK）为 `List<HaModbusField>`。每个字段在云端字段元数据（`key` / `name` / `kind` / `type` / `unit` / `deviceClass` / `stateClass` / `precision` / `entity` / `optional` / `entityCategory` / `options`）之外，还包含：

| 字段 | 说明 |
| --- | --- |
| `enumMap` | 枚举映射，如 `{"1":"selfConsumption"}` |
| `writable` | 是否支持写入 |
| `transform` | 取值转换，如 `value*10`、`bit:6` |
| `aggregate` | 多点聚合方式：`sum` / `max` / `first` |
| `readPoints` | 读取点位列表（`registerAddr`、`addrStart`、`addrEnd`、`dataType`、`rwAuth`、`factor`、`unit`、`name` 等） |
| `writePoint` | 写入点位，不可写字段为 `null` |

> 插件在 Modbus 模式下使用该接口返回的字段创建实体并读取/写入 Modbus 数据；Modbus 不可用时继续使用云端 `/fields` 与 `/telemetry`。详见 [MODBUS.md](MODBUS.md)。

---

## 错误处理约定

| HTTP 状态码 | HA 侧行为 |
| --- | --- |
| `200` / `204` | 成功 |
| `401` / `403` | 视为鉴权失败，触发重新认证（Reauth）流程 |
| `429` | 视为限流，按 `Retry-After` 头（秒，缺省 60）退避重试 |
| 其他 `4xx` / `5xx` | 视为请求失败，记录日志并在下一轮重试 |

## 参考实现（伪代码）

```python
# GET /epopen-api/v2/extend/ha/device/{sgsn}/telemetry
def telemetry(sgsn, token):
    device = lookup_device(sgsn)
    if not check_token(token):
        return 401, {"error": "invalid token"}
    return 200, {
        "devId": device.id,
        "sgsn": device.sgsn,
        "gridPower": device.grid_power,
        "solarPower": device.solar_power,
        "loadPower": device.load_power,
        "evPower": device.ev_power,
        "batterySoc": device.battery_soc,
        "online": device.is_online(),
    }
```

## 与设备（My Device）的对接

本契约只规定「Home Assistant ⇄ My Server」这一段。My Server 与储能设备之间的协议（Modbus、私有 TCP/UDP、厂商云 API 等）由你自行实现，本集成不感知。
