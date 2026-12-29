# EpCube Modbus TCP 本地接入

集成支持两条数据通道：

- **本地 Modbus TCP（优先）**：设备通过网口接入路由器，Home Assistant 使用设备的内网 IP（Modbus TCP，端口 502）读取/写入 Modbus 寄存器。
- **EpCube Cloud（云端回退）**：通过云端 REST 接口获取字段与遥测，并下发控制。

两条通道使用**同一套实体**（`sensor` / `binary_sensor` / `select` / `number` / `button`），只是数据来源不同。

> 仅支持 **Modbus TCP**（设备通过网口接入局域网/路由器），不支持串口 Modbus RTU。

## 整体逻辑

```
HA 启动 / 重载集成
  │
  ├─ 1. 解析 Modbus 连接信息
  │     ├─ 集成选项里手动填写了「Modbus TCP 主机」→ 使用手动配置（覆盖云端）
  │     └─ 未填写 → 调用云端 /modbus/{sgsn}/connection
  │           ├─ enabled=true 且返回 host → 使用云端 host / port / unitId
  │           └─ enabled=false、无 host 或接口不存在 → 不启用 Modbus
  │
  ├─ 2. 有 host → 尝试 Modbus TCP 连接
  │     ├─ 连接失败 → 记录 warning，回退云端
  │     └─ 连接成功 → 调用 /modbus/{sgsn}/fields 获取字段和点位
  │           └─ 读取一个点位做校验
  │                 ├─ 校验失败 → 关闭连接，回退云端
  │                 └─ 校验成功 → 进入 Modbus 模式
  │                       ├─ 实体字段来自 Modbus 字段接口
  │                       ├─ 轮询：按 readPoints 分块读取寄存器
  │                       └─ 控制：按 writePoint 写入寄存器
  │
  └─ 3. 云端模式（无 host 或 Modbus 不可用）
        ├─ 调用 /telemetry/{sgsn}/fields 获取实体字段
        ├─ 轮询 /device/{sgsn}/telemetry 获取云端遥测
        └─ 控制调用 /device/{sgsn}/control
```

## 模式选择规则

| 条件 | 结果 |
| --- | --- |
| 选项里手动填了 Modbus host | 使用手动 host / port / unitId（覆盖云端返回） |
| 未手动填写，云端 `/connection` 返回 `enabled=true` 且有 `host` | 使用云端返回的 host / port / unitId |
| 未手动填写，`/connection` 返回 `enabled=false`、无 `host` 或 404 | 使用云端模式 |
| 有 host，但 Modbus 连接或点位校验失败 | 记录 warning，回退云端模式 |

模式在 **集成加载/重载时** 确定（保存选项会自动重载）。

> Modbus 模式下若运行中读取失败，Coordinator 会标记实体不可用并在下一轮重试，**不会在运行中自动切换到云端**；如需重新判定是否回退，重载集成即可。

## 设备侧准备

1. 在 EP Cube App 中进入 **Communication Status → Network Info**，开启 **Modbus Service**，并记下设备 IP。
2. 确保 Home Assistant 主机与设备在**同一局域网**（设备通过网口接入的路由器下，或通过 VPN 互通；无需与 HA 主机直接连线）。设备上报的通常是内网私有地址（如 `10.x.x.x`），公网无法直达。
3. 建议为设备配置**静态 IP** 或路由器 **DHCP 保留**，避免 IP 变化导致连接失败。
4. 默认参数：**端口 502**，**Modbus 从站地址（Unit ID）1**（通用默认值，范围 1–247，以设备实际配置为准）。

## 在 Home Assistant 中配置

入口：**设置 → 设备与服务 → EpCube Cloud → 对应设备条目 → 配置（Configure）**。

选项表单包含：

| 选项 | 说明 |
| --- | --- |
| 轮询间隔（秒） | 30–3600 秒，默认 30 秒 |
| Modbus TCP 主机 | 可选；填写后作为手动地址，**覆盖**云端返回的地址；留空则使用云端连接信息或云端遥测 |
| Modbus TCP 端口 | 默认 502 |
| Modbus 从站地址（Unit ID） | 默认 1 |

选项页的描述会显示当前解析到的连接，例如：

```
当前 Modbus 连接：10.30.62.215:502 (unit 1)
```

- 保存时若填写了 Modbus host，会先尝试连接并读取一个点位；**校验失败会提示 `cannot_connect`，不会保存**。
- 要回退到纯云端模式：清除手动 host，并确保云端 `/connection` 返回 `enabled=false` 或不返回 host（例如在设备侧关闭 Modbus Service）。
- 保存后条目自动重载，新配置立即生效。

## 数据点与映射

Modbus 地址与字段映射由服务端维护（`tbl_modbus` / `tbl_modbus_ha_mapping`，区分单相/三相），插件在加载时通过接口获取：

- `GET /epopen-api/v2/extend/ha/modbus/{sgsn}/connection`
  返回 `host`、`port`、`unitId`、`enabled`。
- `GET /epopen-api/v2/extend/ha/modbus/{sgsn}/fields`
  返回 `List<HaModbusField>`，每个字段包含：
  - 字段元数据（`key`、`name`、`kind`、`type`、`unit`、`deviceClass`、`stateClass`、`precision`、`options` 等）；
  - `readPoints`（可多点，配合 `aggregate`：`sum` / `max` / `first`）；
  - `writePoint`（可写字段）；
  - `enumMap`、`transform`（如 `value*10`、`bit:6`）。

解码约定：

- 数据类型：`u16 / s16 / u32 / s32 / f32 / u64 / s64 / f64`（大端字序）；
- 读取：原始值按 `transform` 转换（未配置 `transform` 时按 `factor`），再按 `aggregate` 合并，最后按 `enumMap` 映射为语义值；
- 写入：语义值经 `enumMap` 反查、`transform` / `factor` 逆变换后写入 `writePoint`；
- 读取使用 FC03（保持寄存器），写入使用 FC16（写多个寄存器），连续点位会合并为块读取（每块最多 125 个寄存器）。

## 日志与排障

集成日志（`custom_components.epcube`）会输出：

- `Using Modbus TCP <host>:<port> unit <id> (source: manual|cloud)`：已启用 Modbus 模式；
- `Modbus TCP connection to <host>:<port> (unit <id>) failed; the device IP may have changed (DHCP)...`：连接失败，提示检查 IP 或静态分配；
- `Modbus host <host> (...) is not reachable, falling back to cloud telemetry`：回退云端。

常见问题：

| 现象 | 排查 |
| --- | --- |
| 一直走云端 | 查看日志是否连接/校验失败；确认 HA 与设备同网段；确认 `/connection` 返回 `enabled=true` 且有 host |
| 手动填写后保存失败 | 检查 IP、端口、Unit ID 是否与设备一致，设备是否已开启 Modbus Service |
| 之前能用后来失效 | 设备 IP 可能因 DHCP 变化，改为静态 IP / DHCP 保留，或更新选项里的 host |

## 限制

- 仅支持 Modbus TCP（设备需通过网口接入路由器/局域网），不支持串口 RTU。
- Modbus 模式仍依赖云端接口获取 OAuth 鉴权、连接信息、字段/点位元数据。
- 服务端未部署 `/connection` 时（404）视为“无云端连接信息”，此时可使用手动 host 或回退云端。
- 运行中 Modbus 读取失败不会自动降级到云端，仅标记实体不可用并在下一轮重试。
