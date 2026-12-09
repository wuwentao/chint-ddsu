# 迁移与数据库瘦身操作手册

如何将正泰 DDSU666 从 Home Assistant 内置的 `modbus:` YAML 迁移到本集成，
**不丢失任何历史数据**，并最终落在本集成干净的 `sensor.ddsu666_*` 实体 id 上，
以及如何回收此前写入波动已经占用的数据库空间。

[English](migration.md)

> **安全第一。** 所有会修改数据的步骤都由你在自己的 Home Assistant 上执行。开始前请先做
> 一次完整备份，并先在数据库的副本上进行演练（见[演练](#2-在数据库副本上演练)）。本文中的
> 校验查询都是只读的 `SELECT`。[回退方案](#回退方案离线重映射实体-id)中的离线 SQL 具有
> 破坏性，只能在 Home Assistant 已停止、且已有可用备份的前提下执行。

## 历史数据到底是如何关联的（原理）

记录器（recorder）并**不**按实体注册表来保存历史，而是把每一行关联到一个 `metadata_id`，
再由 `states_meta` 将唯一的 `entity_id` _字符串_ 映射到该 id（统计数据也通过
`statistics_meta.statistic_id` 以相同方式工作）。

有两条记录器行为，使得"零 SQL 迁移到干净 id"成为可能：

- **就地改名。** 当你在 UI 中修改一个实体的 entity id 时，记录器会**就地**重命名它的
  `states_meta` 行（统计则是 `statistics_meta`）——每一行历史都保留自己的 `metadata_id`，
  因此整条序列不复制任何行就迁移到新 id——**但前提是新 id 自身还没有任何历史**。如果目标
  id 已存在 `states_meta` 行，记录器会拒绝合并，打印 `Cannot migrate history ... already
in use` 警告，并把两条序列保持为分开状态。（源码：`recorder/table_managers/states_meta.py`
  的 `update_metadata`；统计见 `statistics_meta.py` 的 `update_statistic_id`。）
- **记录时复用。** 当 Home Assistant 以某个已存在 `states_meta` 行的 `entity_id` 字符串
  记录状态时，它会**复用该已有的 `metadata_id`**，而不是新建一个。

迁移同时用到这两点：先**把在线的电能表实体改名为干净 id**——趁干净 id 还是空的，就地改名
会把全部既有历史迁移到干净 id 上；随后本集成**采用同一个干净 id**，记录时复用让每一个新读数
都落在同一条序列上。

> **唯一关键的规则：先改名，后替换。** 干净的 `sensor.ddsu666_*` id 必须在任何数据写入它
> **之前**，通过就地改名接收旧历史。如果你先添加本集成，它会在干净 id 下写入新行，该 id 就
> 不再是空的，就地改名会被拒绝——此后只能用破坏性的
> [SQL 回退方案](#回退方案离线重映射实体-id)才能把两条序列重新合并。所以第 3 步的改名一定要
> 在移除 YAML 电能表（第 4 步）和添加集成（第 7 步）**之前**完成。

## 实体 id 对应关系

你内置 `modbus:` 的传感器，以及每个传感器将变成的干净 id。该干净 id 既是第 3 步的改名目标，
也是第 7 步本集成的默认 id：

| 测量项         | 旧 YAML 实体 id                         | 干净实体 id（改名目标 & 新默认 id） |
| -------------- | --------------------------------------- | ----------------------------------- |
| A相电压        | `sensor.axiang_dian_ya`                 | `sensor.ddsu666_voltage`            |
| A相电流        | `sensor.axiang_dian_liu`                | `sensor.ddsu666_current`            |
| 瞬时总有功功率 | `sensor.shun_shi_zong_you_gong_gong_lu` | `sensor.ddsu666_active_power`       |
| 瞬时总无功功率 | `sensor.shun_shi_zong_wu_gong_gong_lu`  | `sensor.ddsu666_reactive_power`     |
| 瞬时总视在功率 | `sensor.shun_shi_zong_shi_zai_gong_lu`  | `sensor.ddsu666_apparent_power`     |
| 总功率因数     | `sensor.zong_gong_gong_lu_yin_shu`      | `sensor.ddsu666_power_factor`       |
| 电网频率       | `sensor.dian_wang_pin_lu`               | `sensor.ddsu666_frequency`          |
| 有功总电能     | `sensor.you_gong_zong_dian_neng`        | `sensor.ddsu666_total_energy`       |

`ddsu666_` 前缀来自你填写的 **设备名称**（`DDSU666` 经 slug 化）与每个传感器的键组合而成。
请将设备名称保持为 `DDSU666`，这样第 7 步的默认 id 会精确落在你第 3 步改名到的 id 上。
如果你选用了不同的设备名称，请在这两步中一致地使用同一个 slug。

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

确认干净的目标 id **尚不存在**——第 3 步的就地改名只有在它们为空时才有效。这条查询必须返回
**零行**：

```sql
SELECT metadata_id, entity_id
FROM states_meta
WHERE entity_id LIKE 'sensor.ddsu666_%';
```

如果任何一个干净 id 已存在（例如你此前已添加过本集成），请停止并改用
[回退方案](#回退方案离线重映射实体-id)——零 SQL 路径要求干净 id 为空。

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
2. 在其中执行第 3–8 步。
3. 打开每个传感器的 **历史记录**，确认曲线在切换处连续，且能源仪表盘的统计数据没有断裂。

只有演练干净无误后，再在生产环境上继续。

## 3. 把在线的电能表实体改名为干净 id（历史迁移）

请**在 YAML `modbus:` 电能表仍在运行时**执行——此时实体在线、可随意改名——并且要在移除
YAML 或添加本集成**之前**完成。

对照对应表逐行操作：设置 → 设备与服务 → **实体** → 打开旧实体 → 设置（齿轮）→ **实体 ID**，
将其改为匹配的**干净 id**。（这些 modbus 传感器带有 unique id，因此实体 ID 字段可编辑。）
由于干净 id 还没有任何历史——你已在第 1 步确认——记录器会**就地**重命名它的 `states_meta`
行，每一行历史，加上电能传感器的长期统计，都会迁移到干净 id 上。不复制任何数据，也不执行 SQL。

改名后，仍在运行的 modbus 实体会继续以干净 id 记录数据（记录器复用同一个 `metadata_id`），
因此历史在改名前后保持连续。

只读校验：确认干净 id 现在承载了历史，且旧 id 已消失：

```sql
SELECT metadata_id, entity_id
FROM states_meta
WHERE entity_id LIKE 'sensor.ddsu666_%';
```

## 4. 移除 YAML `modbus:` 电能表

从 `configuration.yaml` 中删除（或注释掉）DDSU666 的 `modbus:` 配置块。保留其它无关的
`modbus:` 设备。

## 5. 重启 Home Assistant

设置 → 系统 → **重启**。八个电能表传感器（现在带着干净 id）会变为 `unavailable`；它们的
`states_meta` 行和全部历史**仍然保留**在数据库中，并挂在干净 id 下。

## 6. 删除孤立的注册表条目

设置 → 设备与服务 → **实体**。逐个打开每个干净 id 并选择 **删除**（只有在旧的 modbus 集成
不再提供它之后才可删除）。这会释放**注册表**中的实体 id _字符串_，让本集成可以认领它，但
**不会**触及记录器的 `states_meta` / 历史行——这些行保留着干净 id 和全部历史。

## 7. 添加并配置本集成

设置 → 设备与服务 → **添加集成 → Chint DDSU666 Energy Meter**。填写网关地址
（`<GATEWAY_IP>`）、端口（`<PORT>`，默认 `502`）、从站地址（`1`）和扫描间隔。将 **设备名称**
保持为 `DDSU666`，使新实体正好以对应表中的干净 id 创建。

新实体会以 `sensor.ddsu666_*` 出生。由于那些 `states_meta` 行依然存在（第 6 步只释放了注册表
字符串），第一次轮询就会以已有的 `metadata_id` 记录——于是新旧历史在干净 id 下连成一条序列，
无需 SQL，也无需在此再做任何改名。

## 8. 校验（只读）

- 每个传感器的 **历史记录** 在干净的 `sensor.ddsu666_*` id 下覆盖新旧数据，切换处无缺口。
- 电能传感器的 **统计数据**（能源仪表盘 / 长期图表）在切换处连续。
- 重新运行第 3 步的查询：干净 id 仍解析到你在第 1 步记下的相同 `metadata_id`，现在由本集成写入。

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
- **`exclude` 会连同统计一起丢弃。** 把某实体从记录器中排除也会停止其长期统计——"排除但保留
  趋势"是做不到的。仅对想要完全丢弃的实体使用 `exclude`。

## 回退方案：离线重映射实体 id

仅在你无法使用零 SQL 路径时才需要——通常是因为某个干净的 `sensor.ddsu666_*` id 已经积累了
自己的历史（你在迁移前就添加了本集成），导致就地改名被拒绝，而你又必须**合并**两段已存在的
序列。Home Assistant 从不自动合并两段历史，因此这是一项手动、破坏性、以备份为前提的编辑。

如果那段过渡性的干净 id 序列很小，你通常可以仍然走零 SQL：先移除本集成，使该干净 id 实体不再
被提供，再用 **开发者工具 → 服务 → `recorder.purge_entities`**（实体 id `sensor.ddsu666_*`）
清理它；一旦第 1 步的"零行"检查再次通过，就从第 3 步继续。只有当你必须保留两段序列中的数据时，
才使用下面的 SQL。

1. 重新做一次完整备份。
2. **完全停止 Home Assistant**（不是重启），确保数据库未被占用。
3. 用 `sqlite3` 打开 `home-assistant_v2.db`，在遵守 `states_meta.entity_id` 的 `UNIQUE`
   约束的前提下把两段序列并到一起。把旧 id 的行改指到干净 id 的 `metadata_id`，再删除已清空的
   旧 `states_meta` 行：

   ```sql
   -- 先查看两行，并记下两个 metadata_id 值。
   SELECT metadata_id, entity_id FROM states_meta
   WHERE entity_id IN ('sensor.ddsu666_voltage', 'sensor.axiang_dian_ya');

   -- 把旧历史改指到干净 id 的 metadata_id，然后删除已清空的行。
   UPDATE states SET metadata_id = <clean_metadata_id>
   WHERE metadata_id = <old_metadata_id>;
   DELETE FROM states_meta WHERE metadata_id = <old_metadata_id>;
   ```

   若需合并电能传感器的统计，对 `statistics` / `statistics_short_term` / `statistics_meta`
   （source 为 `recorder`）做等价处理。

4. 启动 Home Assistant，并按第 8 步校验。

由于主流程会在本集成开始记录**之前**就把历史迁移到干净 id，通常你根本不需要这个回退方案。
