# Migration & database-shrink runbook

How to move the Chint DDSU666 from Home Assistant's built-in `modbus:` YAML to
this integration **without losing any history**, ending on this integration's
clean `sensor.ddsu666_*` entity ids, and how to reclaim the database space the
old write-churn already consumed.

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

Two recorder behaviours make a zero-SQL migration onto the clean ids possible:

- **In-place rename.** When you change an entity's entity id in the UI, the
  recorder renames its `states_meta` row (and `statistics_meta` for statistics)
  **in place** — every history row keeps its `metadata_id`, so the whole series
  moves to the new id with no row copying — **but only while the new id has no
  history of its own**. If the target id already has a `states_meta` row, the
  recorder refuses to merge, logs `Cannot migrate history ... already in use`,
  and leaves the two series split. (Source: `recorder/table_managers/states_meta.py`
  `update_metadata`; statistics in `statistics_meta.py` `update_statistic_id`.)
- **Reuse on record.** When Home Assistant records a state under an `entity_id`
  string that already has a `states_meta` row, it **reuses that existing
  `metadata_id`** instead of creating a new one.

The migration uses both. First it **renames the live meter entity to the clean
id**: the in-place rename carries all existing history onto the clean id while
that id is still empty. Then this integration **adopts the same clean id**, and
reuse-on-record keeps every new reading on the same series.

> **The one rule that matters: rename first, swap last.** The clean
> `sensor.ddsu666_*` id has to receive the old history by in-place rename
> **before** anything records under it. If you add this integration first, it
> writes fresh rows under the clean id, the id is no longer empty, and the
> in-place rename is refused — from then on only the destructive
> [SQL fallback](#fallback-offline-entity-id-remap) can recombine the two series.
> So do the renames in step 3 **before** you remove the YAML meter (step 4) and
> add the integration (step 7).

## Entity-id mapping

Your built-in `modbus:` sensors and the clean id each one becomes. The clean id
is both the rename target in step 3 and this integration's default id in step 7:

| Measurement     | Old YAML entity id                      | Clean entity id (rename target & new default) |
| --------------- | --------------------------------------- | --------------------------------------------- |
| A-phase voltage | `sensor.axiang_dian_ya`                 | `sensor.ddsu666_voltage`                      |
| A-phase current | `sensor.axiang_dian_liu`                | `sensor.ddsu666_current`                      |
| Active power    | `sensor.shun_shi_zong_you_gong_gong_lu` | `sensor.ddsu666_active_power`                 |
| Reactive power  | `sensor.shun_shi_zong_wu_gong_gong_lu`  | `sensor.ddsu666_reactive_power`               |
| Apparent power  | `sensor.shun_shi_zong_shi_zai_gong_lu`  | `sensor.ddsu666_apparent_power`               |
| Power factor    | `sensor.zong_gong_gong_lu_yin_shu`      | `sensor.ddsu666_power_factor`                 |
| Grid frequency  | `sensor.dian_wang_pin_lu`               | `sensor.ddsu666_frequency`                    |
| Total energy    | `sensor.you_gong_zong_dian_neng`        | `sensor.ddsu666_total_energy`                 |

The `ddsu666_` prefix comes from the **Device name** you enter (`DDSU666`
slugified) combined with each sensor's key. Keep the device name `DDSU666` so the
step-7 defaults land exactly on the ids you rename to in step 3. If you choose a
different device name, use that same slug consistently in both steps.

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

Confirm the clean target ids are **not yet present** — the in-place rename in
step 3 only works while they are empty. This query must return **no rows**:

```sql
SELECT metadata_id, entity_id
FROM states_meta
WHERE entity_id LIKE 'sensor.ddsu666_%';
```

If any clean id already exists (for example you added the integration earlier),
stop and use the [fallback](#fallback-offline-entity-id-remap) instead — the
zero-SQL path needs the clean ids empty.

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
2. Run steps 3–8 there.
3. Open each sensor's **History** and confirm the line is continuous across the
   cutover, and that the energy dashboard statistics are unbroken.

Only proceed on production once the dry run is clean.

## 3. Rename the live meter entities to the clean ids (the history move)

Do this **while the YAML `modbus:` meter is still running** — the entities are
then live and fully renamable — and **before** removing the YAML or adding this
integration.

For each row in the mapping table: Settings → Devices & services → **Entities** →
open the old entity → settings (gear) → **Entity ID**, and change it to the
matching **clean id**. (These modbus sensors have unique ids, so the Entity ID
field is editable.) Because the clean id has no history yet — you confirmed that
in step 1 — the recorder renames its `states_meta` row **in place**, and every
historical row, plus the energy sensor's long-term statistics, moves onto the
clean id. No data is copied and no SQL runs.

After the rename the still-running modbus entity keeps recording under the clean
id (the recorder reuses the same `metadata_id`), so history stays continuous
right through the change.

Verify (read-only) that the clean ids now carry the history and the old ids are
gone:

```sql
SELECT metadata_id, entity_id
FROM states_meta
WHERE entity_id LIKE 'sensor.ddsu666_%';
```

## 4. Remove the YAML `modbus:` meter

Delete (or comment out) the DDSU666 `modbus:` block from `configuration.yaml`.
Leave any unrelated `modbus:` devices intact.

## 5. Restart Home Assistant

Settings → System → **Restart**. The eight meter sensors (now carrying the clean
ids) become `unavailable`; their `states_meta` rows and all history **remain** in
the database under the clean ids.

## 6. Delete the orphaned registry entries

Settings → Devices & services → **Entities**. For each clean id, open it and
choose **Delete** (only possible now that the old modbus integration no longer
provides it). This frees the entity-id _string_ in the **registry** so this
integration can claim it. It does **not** touch the recorder's `states_meta` /
history rows — those keep the clean id and all history.

## 7. Add and configure this integration

Settings → Devices & services → **Add integration → Chint DDSU666 Energy Meter**.
Enter the gateway host (`<GATEWAY_IP>`), port (`<PORT>`, default `502`), slave id
(`1`), and scan interval. Keep the **Device name** as `DDSU666` so the new
entities are created with exactly the clean ids from the mapping table.

The new entities are born as `sensor.ddsu666_*`. Because those `states_meta` rows
still exist (step 6 freed only the registry string), the first poll records under
the existing `metadata_id` — so old and new history form one continuous series
under the clean ids, with no SQL and no further rename needed.

## 8. Verify (read-only)

- Each sensor's **History** spans old and new data with no gap at the cutover,
  under the clean `sensor.ddsu666_*` ids.
- The energy sensor's **statistics** (Energy dashboard / long-term graph) continue
  across the cutover.
- Re-run the step-3 query: the clean ids resolve to the same `metadata_id`s you
  noted in step 1, now fed by this integration.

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

Only needed if you cannot use the zero-SQL path — typically because a clean
`sensor.ddsu666_*` id already accrued its own history (you added the integration
before migrating), so the in-place rename was refused and you must **combine** two
existing series. Home Assistant never auto-merges two histories, so this is a
manual, destructive, backup-gated edit.

If the interim clean-id series is small, you can often stay zero-SQL instead:
remove the integration so the clean-id entity is no longer provided, purge that id
with **Developer Tools → Services → `recorder.purge_entities`** (entity id
`sensor.ddsu666_*`), and once the step-1 "no rows" check passes again, resume from
step 3. Use the SQL below only when you must keep the data in both series.

1. Take a fresh full backup.
2. **Stop Home Assistant completely** (not just a restart) so the database is not
   in use.
3. With `sqlite3` on `home-assistant_v2.db`, fold the two series together,
   respecting the `UNIQUE` constraint on `states_meta.entity_id`. Repoint the old
   id's rows onto the clean id's `metadata_id`, then delete the now-empty old
   `states_meta` row:

   ```sql
   -- Inspect both rows first and note the two metadata_id values.
   SELECT metadata_id, entity_id FROM states_meta
   WHERE entity_id IN ('sensor.ddsu666_voltage', 'sensor.axiang_dian_ya');

   -- Move the old history onto the clean id's metadata_id, then drop the empty row.
   UPDATE states SET metadata_id = <clean_metadata_id>
   WHERE metadata_id = <old_metadata_id>;
   DELETE FROM states_meta WHERE metadata_id = <old_metadata_id>;
   ```

   Do the equivalent for `statistics` / `statistics_short_term` / `statistics_meta`
   (source `recorder`) if you need to fold the energy sensor's statistics.

4. Start Home Assistant and verify as in step 8.

Because the primary procedure moves history onto the clean id _before_ this
integration ever records, you normally never need this fallback.
