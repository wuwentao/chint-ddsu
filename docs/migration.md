# Migration & database-shrink runbook

How to move the Chint DDSU666 from Home Assistant's built-in `modbus:` YAML to
this integration **without losing any history**, and how to reclaim the database
space the old write-churn already consumed.

[简体中文](migration.zh-Hans.md)

> **Safety first.** Every step that changes data is run by you, on your own
> Home Assistant. Take a full backup before you start, and do a dry run on a
> copy of the database first (see [Dry run](#2-dry-run-on-a-copy-of-the-database)).
> The verification queries here are read-only `SELECT`s. The offline SQL in the
> [fallback](#fallback-offline-entity-id-remap) is destructive and must only be
> run with Home Assistant stopped, after a verified backup.

## How history actually attaches (the mechanism)

The recorder does **not** key history to the entity registry. It stores each row
against a `metadata_id`, and `states_meta` maps a unique `entity_id` _string_ to
that id (statistics work the same way through `statistics_meta.statistic_id`).

Consequences that make a clean migration possible:

- Deleting an entity from the registry does **not** delete its `states_meta` row
  or any history. The rows become "orphaned" but stay in the database.
- When Home Assistant records a state under an `entity_id` string that already
  has a `states_meta` row, it **reuses that existing `metadata_id`**. So if the
  new integration's entities record under your old entity ids, every old row
  reattaches to the same series — no data is moved and no SQL is needed.

The migration below is built entirely on that reuse: free the old entity-id
strings, then make the new entities adopt them.

## Entity-id mapping

Your built-in `modbus:` sensors, the integration's default entity ids, and the
target you want after migration:

| Measurement     | Old YAML entity id                      | New default entity id           | Target (rename to)                      |
| --------------- | --------------------------------------- | ------------------------------- | --------------------------------------- |
| A-phase voltage | `sensor.axiang_dian_ya`                 | `sensor.ddsu666_voltage`        | `sensor.axiang_dian_ya`                 |
| A-phase current | `sensor.axiang_dian_liu`                | `sensor.ddsu666_current`        | `sensor.axiang_dian_liu`                |
| Active power    | `sensor.shun_shi_zong_you_gong_gong_lu` | `sensor.ddsu666_active_power`   | `sensor.shun_shi_zong_you_gong_gong_lu` |
| Reactive power  | `sensor.shun_shi_zong_wu_gong_gong_lu`  | `sensor.ddsu666_reactive_power` | `sensor.shun_shi_zong_wu_gong_gong_lu`  |
| Apparent power  | `sensor.shun_shi_zong_shi_zai_gong_lu`  | `sensor.ddsu666_apparent_power` | `sensor.shun_shi_zong_shi_zai_gong_lu`  |
| Power factor    | `sensor.zong_gong_gong_lu_yin_shu`      | `sensor.ddsu666_power_factor`   | `sensor.zong_gong_gong_lu_yin_shu`      |
| Grid frequency  | `sensor.dian_wang_pin_lu`               | `sensor.ddsu666_frequency`      | `sensor.dian_wang_pin_lu`               |
| Total energy    | `sensor.you_gong_zong_dian_neng`        | `sensor.ddsu666_total_energy`   | `sensor.you_gong_zong_dian_neng`        |

The `ddsu666_` prefix comes from the **Device name** you enter (`DDSU666`
slugified). If you name the device differently, the new default ids change
accordingly; the target column — your old ids — does not.

## 0. Back up

Settings → System → **Backups** → create a full backup. Use Home Assistant's
backup, **not** a live copy of `home-assistant_v2.db`: committed rows can still
be sitting in the `-wal` sidecar file, so a raw file copy of a running database
can be inconsistent.

## 1. Verify the starting state (read-only)

With the default SQLite recorder the database is `/config/home-assistant_v2.db`.
Run these from an SSH shell on the Home Assistant host, or adapt them to the
**Developer Tools → Services** `recorder` panel. They only read.

Confirm each old entity id still has a `states_meta` row and note its id:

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

Confirm the energy sensor's long-term statistics key equals its entity id (it
should; a mismatch only happens if the entity was renamed earlier while the
recorder was off, which the fallback handles):

```sql
SELECT id, statistic_id, source
FROM statistics_meta
WHERE statistic_id = 'sensor.you_gong_zong_dian_neng';
```

## 2. Dry run on a copy of the database

Do the whole sequence once against a **copy** before touching production:

1. Copy the backup's database into a scratch Home Assistant of the **same
   version** as production.
2. Run steps 3–7 there.
3. Open each sensor's **History** and confirm the line is continuous across the
   cutover, and that the energy dashboard statistics are unbroken.

Only proceed on production once the dry run is clean.

## 3. Remove the YAML `modbus:` meter

Delete (or comment out) the DDSU666 `modbus:` block from `configuration.yaml`.
Leave any unrelated `modbus:` devices intact.

## 4. Restart Home Assistant

Settings → System → **Restart**. The eight modbus sensors become `unavailable`
and then unknown entities; their `states_meta` rows and all history **remain** in
the database.

## 5. Delete the eight orphaned registry entries

Settings → Devices & services → **Entities**. For each old entity id in the
mapping table, open it and choose **Delete** (only possible because the entity is
no longer provided). This frees the entity-id _string_ in the registry. It does
**not** touch the recorder's `states_meta` / history rows.

## 6. Add and configure this integration

Settings → Devices & services → **Add integration → Chint DDSU666 Energy Meter**.
Enter the gateway host (`<GATEWAY_IP>`), port (`<PORT>`, default `502`), slave id
(`1`), and scan interval. Keep the **Device name** as `DDSU666` so the new default
ids match the mapping table.

The new entities appear as `sensor.ddsu666_*`. For each, open the entity →
settings (gear) → **Entity ID**, and rename it to the matching **target** id from
the mapping table. Because you freed those strings in step 5, the rename succeeds,
and from the next poll onward the new entity records under the old id — so the
recorder reuses the old `metadata_id` and the history is continuous.

Rename promptly after adding, before long-term statistics compile under the new
default ids (statistics are compiled roughly every five minutes). If a few interim
rows do land under a `sensor.ddsu666_*` id, they are harmless orphans; the main
series stays intact.

## 7. Verify (read-only)

- Each sensor's **History** spans old and new data with no gap at the cutover.
- The energy sensor's **statistics** (Energy dashboard / long-term graph) continue
  across the cutover.
- Re-run the step 1 queries: the old entity ids still resolve to the same
  `metadata_id`s, now fed by the new integration.

## Shrinking the database

The deadband is the durable fix: steady-state readings now write no rows, cutting
ongoing growth by roughly 10–50×. To reclaim space already used:

- **Keep all meter history (your choice).** You are preserving every datapoint, so
  do **not** purge the meter's own rows. The growth simply stops.
- **Optional one-time reclaim.** After migration is verified, run
  **Developer Tools → Services → `recorder.purge`** with `repack: true`. Repack
  runs SQLite `VACUUM`, which rewrites the file and returns freed pages to the OS.
  Do it when the system is idle; it needs temporary free disk roughly equal to the
  database size.
- **If you later want to bound raw states** for other noisy entities while keeping
  their trends: lower `recorder: purge_keep_days` or run a targeted
  `recorder.purge` with `entity_globs`. Long-term statistics are **not** governed
  by `purge_keep_days`, so trends survive a raw-state purge.
- **`exclude` also drops statistics.** Excluding an entity from the recorder stops
  its long-term statistics too — "exclude but keep trends" is not possible. Use
  `exclude` only for entities you want to drop entirely.

## Fallback: offline entity-id remap

Only needed if you must **combine** two already-existing histories (for example a
`sensor.ddsu666_*` series accumulated before you renamed). Home Assistant never
auto-merges two histories, so this is a manual, destructive, backup-gated edit.

1. Take a fresh full backup.
2. **Stop Home Assistant completely** (not just a restart) so the database is not
   in use.
3. With `sqlite3` on `home-assistant_v2.db`, remap the string, respecting the
   `UNIQUE` constraint on `states_meta.entity_id` — the target must not already
   exist, so delete or rename the conflicting row first. For example, to fold an
   interim series into the old id:

   ```sql
   -- Inspect both rows first.
   SELECT metadata_id, entity_id FROM states_meta
   WHERE entity_id IN ('sensor.ddsu666_voltage', 'sensor.axiang_dian_ya');

   -- If the old id row no longer exists, simply rename the interim one:
   UPDATE states_meta
   SET entity_id = 'sensor.axiang_dian_ya'
   WHERE entity_id = 'sensor.ddsu666_voltage';
   ```

   If both rows exist you cannot rename onto the other; repoint the child rows
   (`UPDATE states SET metadata_id = <old_id> WHERE metadata_id = <interim_id>`)
   and then delete the now-empty interim `states_meta` row. Do the equivalent for
   `statistics_meta` / `statistics` / `statistics_short_term` if you need to fold
   statistics.

4. Start Home Assistant and verify as in step 7.

Because the primary procedure frees the old ids _before_ the new entities ever
record, you normally never need this fallback.
