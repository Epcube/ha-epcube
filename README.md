# EpCube Cloud — Home Assistant Custom Integration

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Epcube&repository=ha-epcube&category=integration)

将 EpCube 储能设备（EternalPlanet Cube）通过云端接入 Home Assistant 的自定义集成。
A Home Assistant custom integration that brings EpCube energy storage into Home Assistant over the cloud.

## About

| 项目 | 说明 |
| --- | --- |
| 支持区域 | **EU — 欧洲** |
| 语言支持 | **中文 / English** |
| 设备类型 | EpCube 储能设备（BESS） |
| 连接方式 | 云端 REST + OAuth2 授权码模式（PKCE）；可选本地 Modbus TCP（优先，不可用时回退云端） |

数据流向：

```
下行（控制）：HA App → HA Cloud → Home Assistant → EpCube Cloud → 储能设备
上行（遥测）：储能设备 → EpCube Cloud → Home Assistant → HA Cloud → HA App
```

本集成只负责 **Home Assistant ⇄ EpCube Cloud** 这一段，采用 **OAuth2 授权码模式（Authorization Code + PKCE）** 获取并自动刷新 token，再以 `Authorization: Bearer <access_token>` 调用 REST 接口。

## Features

- ✅ **云端账号授权**：添加集成后跳转 EpCube Cloud 登录授权，一次授权即可完成接入
- ✅ **本地 Modbus TCP（可选）**：设备通过网口接入路由器后，HA 使用设备内网 IP 走 Modbus TCP 读取/下发；优先本地读取，连接不可用时自动回退云端
- ✅ **自动发现设备**：授权后自动获取账号下的储能设备，无需手动输入序列号
- ✅ **实时功率监测**：电网、太阳能、负载、EV 充电功率
- ✅ **电池状态**：电池电量（SOC）
- ✅ **设备在线状态**：实时显示设备是否在线
- ✅ **多设备支持**：账号下有多台设备时可分别添加
- ✅ **断连保护**：设备离线或连接中断时，实体自动标记为「不可用」
- ✅ **自动恢复**：授权过期时自动重新认证，无需重新添加集成
- ✅ **可调轮询**：可在选项里调整数据刷新间隔（默认 30 秒），可选时间范围 30秒 ~ 3600秒，步长30秒
- ✅ **多语言**：界面支持中文 / English
- ✅ **排障支持**：可导出脱敏后的诊断信息，方便反馈问题

## Requirements

- Home Assistant **2025.1.0** 或更高版本
- 一个 **EpCube 账号**，且设备已绑定
- 支持区域：**EU — 欧洲**

## Installation

### 方式一：在商店中搜索安装（推荐）

**HACS（Home Assistant 2026.10 及更早）**

1. 打开 **HACS → Integrations**
2. 搜索 **EpCube Cloud**
3. 下载并重启 Home Assistant

**Marketplace（Home Assistant 2026.11+）**

1. **设置 → Marketplace**
2. 搜索 **EpCube Cloud**
3. 点击 **Install**，然后重启 Home Assistant

> 如果搜索不到，说明你的 HACS/Marketplace 目录还没刷新，或者集成尚未进入默认目录，可按下面的「方式二」先安装。

### 方式二：手动安装

将 `custom_components/epcube` 目录复制到 Home Assistant 配置目录的 `custom_components/` 下，然后重启 Home Assistant。

<!-- ha-marketplace:exclude-start -->
### 方式三：通过链接添加（集成上线前 / 私有部署）

**HACS（2026.10 及更早）**

1. HACS → Integrations → 右上角菜单 → **Custom repositories**
2. 填入 `https://github.com/Epcube/ha-epcube`，类别选 **Integration**，添加
3. 搜索 **EpCube Cloud** 并安装，然后重启 Home Assistant

**Marketplace（2026.11+）**

1. **Settings → Marketplace** → 右上角 **Add from link**
2. 填入 `https://github.com/Epcube/ha-epcube` → Add
3. 打开仓库页面 → **Install**，然后重启 Home Assistant
<!-- ha-marketplace:exclude-end -->

> 注意：`epcube` 这个 domain 也可能被第三方同类集成使用。若你已经装过其它名为 `epcube` 的集成，请先卸载再安装本集成，否则 Home Assistant 会因 domain 冲突而拒绝加载。

## Configuration

1. **设置 → 设备与服务 → 添加集成** → 搜索 **EpCube Cloud**。
2. 浏览器会跳转到 EpCube Cloud 完成授权登录（PKCE，无 secret），授权成功后回到 HA。
3. 集成自动获取账号下的设备：
   - 只有 1 台设备 → 自动选择并完成；
   - 多台设备 → 下拉选择设备；
   - 无设备 → 提示「该账号下没有可用设备」。
4. 完成后会立即拉取一次遥测并生成实体（**无需手动填写服务器地址或序列号**）。

> token 由 HA 的 `OAuth2Session` 持久化并**在过期前自动刷新**；刷新失败时集成会进入重新授权（Reauth）流程。轮询间隔可在 **选项（Options）** 中调整（默认 30 秒）。

## Modbus TCP（本地接入）

集成支持通过设备**内网 IP** 以 **Modbus TCP** 连接设备（设备通过网口接入路由器，HA 与设备在同一局域网即可）：**优先使用 Modbus**，Modbus 不可用时自动回退到云端。

- **配置位置**：设置 → 设备与服务 → EpCube Cloud → 设备条目 → **配置（Configure）**，填写 Modbus TCP 主机、端口（默认 502）、从站地址（默认 1）。
- **设备侧**：设备通过网口接入路由器，并在 EP Cube App 的 Communication Status → Network Info 中开启 **Modbus Service**；HA 与设备需在同一局域网，建议为设备配置静态 IP / DHCP 保留。
- **选择逻辑**：手动填写的 host 覆盖云端返回的地址；未填写时由云端 `/modbus/{sgsn}/connection` 提供 host / port / unitId。连接或点位校验失败时记录 warning 并回退云端。

详细说明（整体逻辑、数据点映射、解码约定、日志排查）见 **[docs/MODBUS.md](docs/MODBUS.md)**。

## Entities

当前服务端默认下发的字段（**示例**，实际以 `/telemetry/{sn}/fields` 返回为准）：

| 字段 key | 显示名 | 类型 |
| --- | --- | --- |
| `gridPower` | 电网功率 | sensor（W） |
| `solarPower` | 太阳能功率 | sensor（W） |
| `loadPower` | 负载功率 | sensor（W） |
| `evPower` | EV 充电功率 | sensor（W） |
| `batterySoc` | 电池电量 | sensor（%） |
| `online` | 在线状态 | binary_sensor |

## Support

- **文档**：[README](https://github.com/Epcube/ha-epcube#readme) · [API 契约](https://github.com/Epcube/ha-epcube/blob/main/docs/API.md) · [Modbus TCP 接入](https://github.com/Epcube/ha-epcube/blob/main/docs/MODBUS.md)
- **问题反馈**：[Issues](https://github.com/Epcube/ha-epcube/issues)
- **版本发布**：[Releases](https://github.com/Epcube/ha-epcube/releases)

<!-- ha-marketplace:exclude-start -->
## Release

仓库地址：`https://github.com/Epcube/ha-epcube`

1. 更新 `custom_components/epcube/manifest.json` 的 `version`（与 Release tag 一致）
2. 在 GitHub 创建同 tag 的 Release
3. HACS / Marketplace 会自动识别 Release 并安装
<!-- ha-marketplace:exclude-end -->

## License

[MIT](LICENSE)
