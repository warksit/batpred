.mode csv
.headers on
select metadata_id, start_ts, mean, min, max, state, sum from statistics where metadata_id in (176,177,229,239,240,269) and start_ts >= strftime('%s','2026-10-27 00:00:00') order by metadata_id, start_ts;
