# 正泰 DDSU666 电能表 Home Assistant 集成

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Validate](https://github.com/wuwentao/chint-ddsu/actions/workflows/validate.yml/badge.svg)](https://github.com/wuwentao/chint-ddsu/actions/workflows/validate.yml)
[![Tests](https://github.com/wuwentao/chint-ddsu/actions/workflows/tests.yml/badge.svg)](https://github.com/wuwentao/chint-ddsu/actions/workflows/tests.yml)

适用于 **正泰 DDSU666** 单相导轨式电能表的 Home Assistant 自定义集成（可通过 HACS
安装），经 RS485 转 Modbus-TCP 网关，通过 Modbus TCP 读取数据。

[English](README.md)

## 为什么需要它

Home Assistant 内置的 `modbus:` 平台几乎每次轮询都会写入一条记录器（recorder）记录：
电能表的电气读数持续微小波动，而内置平台没有任何变化阈值。在 15 秒的扫描间隔下，这意味着
每个传感器每天数千条记录。在某台此类电能表上，波动最明显的四个传感器约产生了 20 万条记录，
约占一个 130 万行数据库的 15%。

本集成用来替换 YAML 的 `modbus:` 配置，并提供内置平台做不到的一件事：**每个传感器独立的
死区（deadband）**。只有当读数变化达到所配置的阈值时才会记录；更小的变化会保持上一个值，
因此 Home Assistant 不触发状态变化，记录器也就不写入新行。每个传感器都带有 `state_class`，
因此无论之后如何激进地清理原始状态（raw states），Home Assistant 都会保留长期统计数据
（最小值/平均值/最大值，电能则是递增总量）。

本仓库附带一份**保留历史数据的[迁移手册](docs/migration.zh-Hans.md)**，让你从 YAML 配置
切换到本集成时**不丢失任何已有历史数据**。

## 功能

- 通过 Modbus TCP 本地轮询，不依赖云端（`iot_class: local_polling`）。
- 图形界面配置（config flow），无需 YAML。
- 九个传感器归入同一个设备，包含正向（有功）与反向（输出）电能。
- 每个传感器的死区与扫描间隔均可在选项对话框中调整。
- 每个传感器的 Modbus 寄存器地址均可覆盖，以适配将某个数值放在非默认寄存器的电能表变体。
- 可就地重新配置网关地址、端口或从站地址，无需删除设备，也不丢失历史数据。
- 每个传感器都有长期统计数据。
- 从身份寄存器读取设备固件版本与电能表型号，并显示在设备页面上。
- 可下载诊断信息，其中网关地址已脱敏。
- 提供英文与简体中文翻译。

## 环境要求

- Home Assistant **2024.12.0** 或更新版本。
- 一台可通过 Modbus TCP 访问的正泰 DDSU666 电能表（原生 TCP 电能表，或接在 RS485 转
  Modbus-TCP 网关后的 RS485 电能表）。
- 网关地址/IP、TCP 端口（默认 `502`）以及电能表的 Modbus 从站地址（默认 `1`）。

## 安装

### HACS（推荐）

1. 在 HACS 中打开右上角三点菜单 → **自定义存储库（Custom repositories）**。
2. 添加 `https://github.com/wuwentao/chint-ddsu`，类别选择 **集成（Integration）**。
3. 搜索 **Chint DDSU666 Energy Meter**，安装后重启 Home Assistant。

### 手动安装

将 `custom_components/chint_ddsu/` 复制到 Home Assistant 的
`config/custom_components/` 目录下并重启。

## 配置

在 **设置 → 设备与服务 → 添加集成 → Chint DDSU666 Energy Meter** 中添加集成并填写：

| 字段            | 含义                                                | 默认值    |
| --------------- | --------------------------------------------------- | --------- |
| 设备名称        | 设备显示名称，也用于生成实体 id                     | `DDSU666` |
| 网关地址        | Modbus-TCP 网关的主机名或 IP（例如 `<GATEWAY_IP>`） | —         |
| 网关端口        | Modbus TCP 端口                                     | `502`     |
| Modbus 从站地址 | 电能表的单元/从站地址                               | `1`       |
| 扫描间隔        | 两次轮询之间的秒数                                  | `15`      |

创建条目前会先校验连接。条目以 `host:port:slave` 唯一标识，因此同一台电能表不会被重复添加。

### 重新配置（修改地址、端口或从站地址）

当网关的 IP、端口或电能表的从站地址发生变化时，请使用设备的 **重新配置（Reconfigure）**
操作，而不是删除后重新添加。端点会就地更新并重新加载条目，因此所有实体都会保留其历史数据。
新端点会先经过校验，若与另一台已配置的电能表冲突则会被拒绝。

### 选项（死区、扫描间隔与寄存器地址）

打开集成的 **配置（Configure）** 对话框，可修改扫描间隔、每个传感器的死区，以及——针对非标准
电能表变体——每个传感器的 Modbus 寄存器地址。只有当读数变化达到其死区时才会记录；记录前会先
按传感器精度对保持值取整。除非你的电能表将某个数值映射到不同的寄存器，否则请将寄存器字段保留
为默认值。修改任一选项都会重新加载该条目。

## 实体

一个设备（**Chint / DDSU666**）提供九个传感器。寄存器映射的唯一来源是
[`registers.py`](custom_components/chint_ddsu/registers.py)。

| 传感器         | 寄存器   | 单位 | 设备类别     | 状态类别         | 精度 | 默认死区 |
| -------------- | -------- | ---- | ------------ | ---------------- | ---- | -------- |
| A相电压        | `0x2000` | V    | voltage      | measurement      | 1    | 0.5      |
| A相电流        | `0x2002` | A    | current      | measurement      | 2    | 0.02     |
| 瞬时总有功功率 | `0x2004` | kW¹  | power        | measurement      | 3    | 0.005    |
| 瞬时总无功功率 | `0x2006` | kW¹  | power        | measurement      | 3    | 0.005    |
| 瞬时总视在功率 | `0x2008` | kW¹  | power        | measurement      | 3    | 0.005    |
| 总功率因数     | `0x200A` | —    | power_factor | measurement      | 2    | 0.01     |
| 电网频率       | `0x200E` | Hz   | frequency    | measurement      | 2    | 0.02     |
| 有功总电能     | `0x4000` | kWh  | energy       | total_increasing | 2    | 0.01     |
| 反向有功总电能 | `0x400A` | kWh  | energy       | total_increasing | 2    | 0.01     |

所有数值均为 IEEE-754 float32，存放在两个连续的保持寄存器（holding register）中，大端、
高字在前（寄存器 `N` 为高字，`N+1` 为低字），与 Home Assistant modbus 默认值以及电能表
当前上报的数值一致。

正向电能（`0x4000`）与反向电能（`0x400A`）各自独立于瞬时数据块读取，因此批量读取不会跨越
中间未使用的寄存器空档。反向电能的读取为**尽力而为（best effort）**：对于未实现 `0x400A`
的电能表变体，该传感器显示为不可用，其余八个传感器不受影响。

¹ **有功、无功与视在功率均使用 `kW` 单位与 `power` 设备类别。** 电能表原生以 kW 上报
P/Q/S（相邻的 float32 寄存器共用同一单位）。原 YAML 误将有功功率标为 `W`，并使用了精度 0、
死区 5.0 的粗配置，导致任何小于 1 kW 的负载都被舍入为 0 且永不更新；本集成将其更正为 `kW`。
存储的数值保持不变，因此记录器历史仍落在同一条连续序列上，仅单位标签发生变化。无功/视在功率
物理上正确的单位为 `var` 与 `VA`；切换单位属于可选的后续改进，会开启一条全新的统计序列
（参见 `registers.py` 中的说明）。

## 硬件与协议参考

本设备是正泰 **DDSU666** 单相导轨式电能表，采用 RS485 Modbus-RTU（功能码 `03H`），
经 RS485 转 Modbus-TCP 网关以 Modbus TCP 方式读取。所有测量量均为跨两个保持寄存器的
float32，大端、高字在前。

完整的寄存器映射、通信参数（波特率、DL/T645 → Modbus 切换、从站地址）、身份寄存器，
以及厂家说明书链接，见 **[docs/ddsu666-protocol.zh-Hans.md](docs/ddsu666-protocol.zh-Hans.md)**
（[English](docs/ddsu666-protocol.md)）。该文档与
[`registers.py`](custom_components/chint_ddsu/registers.py) 保持一致，供后续协议开发参考。
官方产品页：[chintglobal.com](https://www.chintglobal.com/global/en/products/instruments-meters/electricity-meter/ddsu666.html)。

![正泰 DDSU666 单相导轨式电能表](docs/images/ddsu666.png)

_标准版正泰 DDSU666（本集成作者使用的是带背光 RS485“昆仑版”，外观可能略有差异）。图片来源：Chint。_

集成品牌的处理方式——集成图标 / Logo 使用 Chint 品牌，设备型号保持 DDSU666——见
**[docs/branding.zh-Hans.md](docs/branding.zh-Hans.md)**（[English](docs/branding.md)）。

## 从内置 `modbus:` 平台迁移

从 YAML `modbus:` 切换到本集成可以保留**全部**已有历史数据。记录器是按实体 id _字符串_
保存历史的，因此只要新实体以你原来的实体 id 记录数据，这些行就会自动重新关联，无需复制任何
数据。完整的、以备份为前提、经只读校验的操作步骤，以及如何回收此前波动已经占用的空间，详见
**[docs/migration.zh-Hans.md](docs/migration.zh-Hans.md)**（[English](docs/migration.md)）。

## 开发

开发环境使用 [uv](https://docs.astral.sh/uv/) 管理，Python 3.14+。

```bash
uv sync --locked                                   # 开发工具
uv run --no-sync pre-commit run --all-files        # ruff、格式化、codespell 等
uv sync --locked --no-default-groups --group test  # HA 测试框架
uv run --no-sync pytest \
  --cov=custom_components.chint_ddsu --cov-report=term-missing
```

测试必须保持 100% 覆盖率。提交信息遵循
[Conventional Commits](https://www.conventionalcommits.org/)。

## 许可证

[MIT](LICENSE)。
