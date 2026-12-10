# EpCube Cloud — Home Assistant Custom Integration

将 EpCube 储能设备（EternalPlanet Cube）通过云端接入 Home Assistant 的自定义集成。

## About

| 项目 | 说明 |
| --- | --- |
| 支持区域 | **EU — 欧洲** |
| 语言支持 | **中文 / English** |
| 设备类型 | EpCube 储能设备（BESS） |
| 连接方式 | 云端 REST + OAuth2 授权码模式（PKCE） |

数据流向：

```
下行（控制）：HA App → HA Cloud → Home Assistant → EpCube Cloud → 储能设备
上行（遥测）：储能设备 → EpCube Cloud → Home Assistant → HA Cloud → HA App
```

本集成只负责 **Home Assistant ⇄ EpCube Cloud** 这一段，采用 **OAuth2 授权码模式（Authorization Code + PKCE）** 获取并自动刷新 token，再以 `Authorization: Bearer <access_token>` 调用 REST 接口。

## Features

- ✅ **云端账号授权**：添加集成后跳转 EpCube Cloud 登录授权，一次授权即可完成接入
- ✅ **自动发现设备**：授权后自动获取账号下的储能设备，无需手动输入序列号
- ✅ **实时功率监测**：电网、太阳能、负载、EV 充电功率
- ✅ **电池状态**：电池电量（SOC）
- ✅ **设备在线状态**：实时显示设备是否在线
- ✅ **多设备支持**：账号下有多台设备时可分别添加
- ✅ **断连保护**：设备离线或连接中断时，实体自动标记为「不可用」
- ✅ **自动恢复**：授权过期时自动重新认证，无需重新添加集成
- ✅ **可调轮询**：可在选项里调整数据刷新间隔（默认 30 秒）
- ✅ **多语言**：界面支持中文 / English
- ✅ **排障支持**：可导出脱敏后的诊断信息，方便反馈问题

## Requirements

- Home Assistant **2025.1.0** 或更高版本
- 一个 **EpCube 账号**，且设备已绑定
- 支持区域：**EU — 欧洲**

## Installation

### 方式一：HACS / Marketplace（推荐）

**HACS（HA 2026.10 及更早）**

1. HACS → Integrations → 右上角菜单 → **Custom repositories**
2. 填入 `https://github.com/Epcube/ha-epcube`，类别选 **Integration**，添加
3. 搜索 **EpCube Cloud** 并安装
4. 重启 Home Assistant

**Marketplace（HA 2026.11+）**

1. **Settings → Marketplace** → 右上角 **Add from link**
2. 填入 `https://github.com/Epcube/ha-epcube` → Add
3. 打开仓库页面 → **Install**
4. 重启 Home Assistant

### 方式二：手动安装

将 `custom_components/epcube` 目录复制到 Home Assistant 配置目录的 `custom_components/` 下，然后重启 Home Assistant。

## Configuration

1. **设置 → 设备与服务 → 添加集成** → 搜索 **EpCube Cloud**。
2. 浏览器会跳转到 EpCube Cloud 完成授权登录（PKCE，无 secret），授权成功后回到 HA。
3. 集成自动获取账号下的设备：
   - 只有 1 台设备 → 自动选择并完成；
   - 多台设备 → 下拉选择设备；
   - 无设备 → 提示「该账号下没有可用设备」。
4. 完成后会立即拉取一次遥测并生成实体（**无需手动填写服务器地址或序列号**）。

> token 由 HA 的 `OAuth2Session` 持久化并**在过期前自动刷新**；刷新失败时集成会进入重新授权（Reauth）流程。轮询间隔可在 **选项（Options）** 中调整（默认 30 秒）。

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

- **文档**：[README](https://github.com/Epcube/ha-epcube#readme) · [API 契约](https://github.com/Epcube/ha-epcube/blob/main/docs/API.md)
- **问题反馈**：[Issues](https://github.com/Epcube/ha-epcube/issues)
- **版本发布**：[Releases](https://github.com/Epcube/ha-epcube/releases)

## Release

仓库地址：`https://github.com/Epcube/ha-epcube`

1. 更新 `custom_components/epcube/manifest.json` 的 `version`（与 Release tag 一致）
2. 在 GitHub 创建同 tag 的 Release
3. HACS / Marketplace 会自动识别 Release 并安装

## License

[MIT](LICENSE)
