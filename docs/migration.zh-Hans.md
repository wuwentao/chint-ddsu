# 迁移与数据库瘦身操作手册

如何将正泰 DDSU666 从 Home Assistant 内置的 `modbus:` YAML 迁移到本集成，并且
**不丢失任何历史数据**，以及如何回收此前写入波动已经占用的数据库空间。

[English](migration.md)

> **安全第一。** 所有会修改数据的步骤都由你在自己的 Home Assistant 上执行。开始前请先做
> 一次完整备份，并先在数据库的副本上进行演练（见[演练](#2-在数据库副本上演练)）。本文中的
> 校验查询都是只读的 `SELECT`。[回退方案](#回退方案离线重映射实体-id)中的离线 SQL 具有
> 破坏性，只能在 Home Assistant 已停止、且已有可用备份的前提下执行。

## 历史数据到底是如何关联的（原理）

记录器（recorder）并**不**按实体注册表来保存历史，而是把每一行关联到一个 `metadata_id`，
再由 `states_meta` 将唯一的 `entity_id` _字符串_ 映射到该 id（统计数据也通过
`statistics_meta.statistic_id` 以相同方式工作）。

由此得出让迁移可以干净完成的两个结论：

- 从注册表中删除一个实体，**不会**删除它的 `states_meta` 行或任何历史。这些行会变成
  “孤立（orphaned）”状态，但仍保留在数据库中。
- 当 Home Assistant 以某个已存在 `states_meta` 行的 `entity_id` 字符串记录状态时，它会
  **复用该已有的 `metadata_id`**。因此只要新集成的实体以你原来的实体 id 记录数据，所有旧行
  都会重新关联到同一条序列——无需移动任何数据，也无需执行 SQL。

下面的迁移完全建立在这种复用之上：先释放旧的实体 id 字符串，再让新实体采用这些 id。

## 实体 id 对应关系

你内置 `modbus:` 的传感器、本集成的默认实体 id，以及迁移后希望得到的目标 id：

| 测量项         | 旧 YAML 实体 id                         | 新默认实体 id                   | 目标（重命名为）                        |
| -------------- | --------------------------------------- | ------------------------------- | --------------------------------------- |
| A相电压        | `sensor.axiang_dian_ya`                 | `sensor.ddsu666_voltage`        | `sensor.axiang_dian_ya`                 |
| A相电流        | `sensor.axiang_dian_liu`                | `sensor.ddsu666_current`        | `sensor.axiang_dian_liu`                |
| 瞬时总有功功率 | `sensor.shun_shi_zong_you_gong_gong_lu` | `sensor.ddsu666_active_power`   | `sensor.shun_shi_zong_you_gong_gong_lu` |
| 瞬时总无功功率 | `sensor.shun_shi_zong_wu_gong_gong_lu`  | `sensor.ddsu666_reactive_power` | `sensor.shun_shi_zong_wu_gong_gong_lu`  |
| 瞬时总视在功率 | `sensor.shun_shi_zong_shi_zai_gong_lu`  | `sensor.ddsu666_apparent_power` | `sensor.shun_shi_zong_shi_zai_gong_lu`  |
| 总功率因数     | `sensor.zong_gong_gong_lu_yin_shu`      | `sensor.ddsu666_power_factor`   | `sensor.zong_gong_gong_lu_yin_shu`      |
| 电网频率       | `sensor.dian_wang_pin_lu`               | `sensor.ddsu666_frequency`      | `sensor.dian_wang_pin_lu`               |
| 有功总电能     | `sensor.you_gong_zong_dian_neng`        | `sensor.ddsu666_total_energy`   | `sensor.you_gong_zong_dian_neng`        |

`ddsu666_` 前缀来自你填写的 **设备名称**（`DDSU666` 经 slug 化）。如果设备命名不同，新的
默认 id 会相应改变；而目标列——也就是你的旧 id——不变。

## 0. 备份

设置 → 系统 → **备份** → 创建完整备份。请使用 Home Assistant 的备份功能，**不要**直接复制
正在运行的 `home-assistant_v2.db`：已提交的数据可能仍停留在 `-wal` 旁路文件中，直接复制运行
中的数据库文件可能导致数据不一致。

## 1. 校验起始状态（只读）

默认使用 SQLite 记录器时，数据库位于 `/config/home-assistant_v2.db`。可在 Home Assistant
主机的 SSH 终端中运行以下查询，或改用 **开发者工具 → 服务** 中的 `recorder` 面板。它们只读。

确认每个旧实体 id 仍有 `states_meta` 行，并记下其 id：

```sql
SELECT metadata_id, entity_id
FROM states_meta
WHERE entity_id IN (
  'sensor.axiang_dian_ya', 'sensor.axiang_dian_liu',
  'sensor.shun_shi_zong_you_gong_gong_lu', 'sensor.shun_shi_zong_wu_gong_gong_lu',
  'sensor.shun_shi_zong_shi_zai_gong_lu', 'sensor.zong_gong_gong_lu_yin_shu',
  'sensor.dian_wang_pin_lu', 'sensor.you_gong_zong_dian_neng'
);
```

确认电能传感器的长期统计键等于其实体 id（通常如此；只有当实体此前在记录器关闭期间被重命名
过才会不一致，这种情况由回退方案处理）：

```sql
SELECT id, statistic_id, source
FROM statistics_meta
WHERE statistic_id = 'sensor.you_gong_zong_dian_neng';
```

## 2. 在数据库副本上演练

在动生产之前，先针对一份**副本**完整走一遍流程：

1. 将备份中的数据库复制到一个与生产环境**版本相同**的临时 Home Assistant 中。
2. 在其中执行第 3–7 步。
3. 打开每个传感器的 **历史记录**，确认曲线在切换处连续，且能源仪表盘的统计数据没有断裂。

只有演练干净无误后，再在生产环境上继续。

## 3. 移除 YAML `modbus:` 电能表

从 `configuration.yaml` 中删除（或注释掉）DDSU666 的 `modbus:` 配置块。保留其它无关的
`modbus:` 设备。

## 4. 重启 Home Assistant

设置 → 系统 → **重启**。八个 modbus 传感器会变为 `unavailable`，随后成为未知实体；它们的
`states_meta` 行和全部历史**仍然保留**在数据库中。

## 5. 删除八个孤立的注册表条目

设置 → 设备与服务 → **实体**。对照对应表，逐个打开每个旧实体 id 并选择 **删除**（只有在实体
不再被提供时才可删除）。这会释放注册表中的实体 id _字符串_，但**不会**触及记录器的
`states_meta` / 历史行。

## 6. 添加并配置本集成

设置 → 设备与服务 → **添加集成 → Chint DDSU666 Energy Meter**。填写网关地址
（`<GATEWAY_IP>`）、端口（`<PORT>`，默认 `502`）、从站地址（`1`）和扫描间隔。将 **设备名称**
保持为 `DDSU666`，使新的默认 id 与对应表一致。

新实体会显示为 `sensor.ddsu666_*`。逐个打开实体 → 设置（齿轮）→ **实体 ID**，将其重命名为
对应表中匹配的**目标** id。由于你在第 5 步已释放这些字符串，重命名会成功；从下一次轮询起，
新实体就以旧 id 记录数据——记录器复用旧的 `metadata_id`，历史得以连续。

添加后请尽快重命名，赶在长期统计以新默认 id 编译之前（统计大约每五分钟编译一次）。即便有少量
过渡行落在某个 `sensor.ddsu666_*` id 下，它们也只是无害的孤立数据，主序列保持完整。

## 7. 校验（只读）

- 每个传感器的 **历史记录** 覆盖新旧数据，切换处无缺口。
- 电能传感器的 **统计数据**（能源仪表盘 / 长期图表）在切换处连续。
- 重新运行第 1 步的查询：旧实体 id 仍解析到相同的 `metadata_id`，现在由新集成写入。

## 数据库瘦身

死区是治本之策：稳态读数现在不再写入任何行，持续增长量下降约 10–50 倍。要回收已占用的空间：

- **保留全部电能表历史（你的选择）。** 你要保留每一个数据点，因此**不要**清理电能表自身的行。
  增长会自然停止。
- **可选的一次性回收。** 迁移校验通过后，在 **开发者工具 → 服务 → `recorder.purge`** 中以
  `repack: true` 执行。repack 会运行 SQLite `VACUUM`，重写文件并把已释放的页归还给操作系统。
  请在系统空闲时执行；它需要大约与数据库同等大小的临时可用磁盘空间。
- **如果之后想为其它噪声实体限制原始状态** 同时保留其趋势：降低 `recorder: purge_keep_days`，
  或用 `entity_globs` 执行定向 `recorder.purge`。长期统计**不**受 `purge_keep_days` 约束，
  因此原始状态被清理后趋势依然保留。
- **`exclude` 会连同统计一起丢弃。** 把某实体从记录器中排除也会停止其长期统计——“排除但保留
  趋势”是做不到的。仅对想要完全丢弃的实体使用 `exclude`。

## 回退方案：离线重映射实体 id

仅在你必须**合并**两段已存在的历史时才需要（例如在重命名之前已积累了一段 `sensor.ddsu666_*`
序列）。Home Assistant 从不自动合并两段历史，因此这是一项手动、破坏性、以备份为前提的编辑。

1. 重新做一次完整备份。
2. **完全停止 Home Assistant**（不是重启），确保数据库未被占用。
3. 用 `sqlite3` 打开 `home-assistant_v2.db`，在遵守 `states_meta.entity_id` 的 `UNIQUE`
   约束的前提下重映射字符串——目标不能已存在，因此需先删除或重命名冲突的那一行。例如，把一段
   过渡序列并入旧 id：

   ```sql
   -- 先查看两行。
   SELECT metadata_id, entity_id FROM states_meta
   WHERE entity_id IN ('sensor.ddsu666_voltage', 'sensor.axiang_dian_ya');

   -- 如果旧 id 的行已不存在，直接把过渡行改名即可：
   UPDATE states_meta
   SET entity_id = 'sensor.axiang_dian_ya'
   WHERE entity_id = 'sensor.ddsu666_voltage';
   ```

   如果两行都存在，则无法直接改名到对方；需要改指子行
   （`UPDATE states SET metadata_id = <old_id> WHERE metadata_id = <interim_id>`），
   再删除已清空的过渡 `states_meta` 行。若需合并统计，对
   `statistics_meta` / `statistics` / `statistics_short_term` 做等价处理。

4. 启动 Home Assistant，并按第 7 步校验。

由于主流程会在新实体开始记录**之前**就释放旧 id，通常你根本不需要这个回退方案。
