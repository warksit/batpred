# Parked findings

Things noticed while doing something else. **Not** work orders — Andrew pulls
from this list. Per `CLAUDE.md` rule 3, findings go here silently instead of
being appended to replies.

Format: `- [date] finding — why it might matter — evidence`

## Live behaviour

- [2026-10-25] CM's full-pack take-the-wheel runs Max Export, which SELLS the pack
  and throttles PV — the opposite of curtailment management. With the pack at 100%
  and a 0.1 kWh overflow forecast, CM flapped on/off four times 12:10-13:35 GMT
  (RD51 hand-offs). Each active spell: Max Export dispatches 6.6 kW, the battery
  discharges ~6.1 kW and PV is crowded out by the 6.6 kW AC limit — 13:33-13:35 PV
  0.46 kW against ~5 kW either side (PV + discharge = 6.59 kW), export pinned at
  3.43 kW. Pack 100% -> 97.3% in 5 min, sold at 12p inside the 13.46p Cosy window,
  then refilled from PV under Predbat (PV back to 4.7-5.0 kW, battery +1.5-2.0,
  grid ~0, nothing lost). So the active spells are the only time PV is lost. May
  want Hold (max(pv, load)) rather than Max Export when CM takes a full pack on a
  sub-1 kWh overflow. Evidence: HA history 2026-10-25 13:30-13:42 GMT; box log
  `Curtailment: PHASE` 12:10/12:55/13:15/13:25/13:35.

- **[2026-08-17] FIXED same day (`81c5112d`), NOT yet verified live.** RD41's
  session charge target did not reach the decision on an overflow-fits day: RD28's
  `no_drain` branch computed its target from the overnight reserve alone, so
  `charge_below` published 60.5% while the Schmitt compared SOC against 6.93 kWh
  and answered Hold. Fixed by taking `max(no_overflow_target, session_charge_target)`.
  **Success =** on the next overflow-fits day with a joined session, CM flips to
  Solar Charge Battery while SOC is below the published `session_charge_target_pct`,
  instead of sitting in Hold. **Failure =** policy stays Hold with SOC below that
  line. Cannot be told apart tonight — the branch only runs inside the curtailment
  window, and there is no session armed.

- [2026-09-28] HA Green came back from a power cut with IPv6 only, no IPv4, and
  stayed that way for 14.7 h until power-cycled — no inverter data and no control
  path for the whole night (SOC 89% -> 51% unobserved). `end0` is `method: auto`
  (DHCP), so the box depends on the Eero answering inside NetworkManager's 45 s
  window at boot. A static IPv4 on `end0` would remove the dependency. Evidence:
  every failure in that boot is IPv4 `Network unreachable` (Sigen 192.168.5.145,
  Cloudflared, Solcast) while DNS still resolved.
  **APPLIED 2026-09-28 10:03, NOT verified against the fault.** Andrew set `end0`
  to static 192.168.5.179/22, gateway and DNS 192.168.4.1, and reserved the
  address on the Eero. Box reports `method: static`; gateway, inverter and
  internet all reachable. **Success =** after the next power cut, or a staged
  power-cycle of the Eero and the box together, the box is reachable on IPv4
  without intervention. A plain reboot of the box alone proves only that the
  setting persists.
- [2026-09-28] The Sigen integration logs three tracebacks per poll when the
  inverter is unreachable (`int('unknown')` in `sigen_entity.py:175`) — over
  200,000 journal lines in 100 minutes, which rotated the boot-time
  NetworkManager records out of the journal and destroyed the evidence for the
  entry above. Matters the next time anything needs diagnosing after an outage.
- [2026-09-28] HA Green RTC reports `rtc-pcf8563: low voltage detected, date/time
  is not reliable` on every boot. Without NTP the clock resumes from the last
  recorded timestamp, so an outage's duration is invisible in box timestamps.

## Awaiting data (measuring, not yet conclusive)

- **[2026-08-19] Battery round-trip loss: CHECK THE NEW SENSORS AND REFINE.**
  Built `sensor.battery_round_trip_loss` + `sensor.battery_throughput_since_baseline`
  (+ three `input_number.battery_eff_base_*` holding the baseline). Repo record:
  `apps/predbat/ha/battery_efficiency_sensors.yaml`.
  **Baseline set 2026-08-19 at charge 456.08 / discharge 429.72 / stored 17.538 kWh.**
  **When to look:** the sensor reports `unknown` below 50 kWh throughput; treat it as
  indicative under ~200 kWh and solid past ~500 kWh. At ~15 kWh/day of charge that is
  roughly **two weeks for indicative, five weeks for solid** — so review from early
  September, and again in late September.
  **What we think now:** whole-life figure at creation was **1.94%** loss (stored-term
  corrected; the naive ratio said 5.78% on a 97%-full battery — a 3.8 point error, so
  never quote the naive one). Predbat is configured at **2.78%** (`battery_loss` 1.4%
  + `battery_loss_discharge` 1.4%), i.e. slightly PESSIMISTIC about storage.
  **Decision taken:** leave the loss settings alone. 1.94% vs 2.78% is inside the
  uncertainty while throughput is this small, and the error points the safe way —
  it makes Predbat marginally less keen to cycle, which is the direction we want.
  Correcting them downward would make it MORE willing to cycle.
  **What to do at review:** if the sensor settles well below 2.78% with >500 kWh
  behind it, consider lowering `battery_loss`/`battery_loss_discharge` to match — but
  only alongside a deliberate view on `metric_battery_cycle`, since the two knobs
  push the same decision in opposite directions.
  **Plan with the review steps and the open 3.5% decision:**
  `.claude/plans/battery-efficiency-review.md`.
  **Known gap:** this is a single blended figure across all charge/discharge rates.
  Efficiency is load-dependent. If that matters, bin by average power over
  matched-SOC spans (the analyser design in
  `~/.claude/plans/mellow-dazzling-platypus.md`, not built).

## Security

- **[2026-08-17] The Predbat MCP bearer token is committed to a PUBLIC repo.**
  `.mcp.json` is tracked and pushed to `origin/cm-on-latest-predbat`, and
  `gh repo view warksit/batpred` reports `"visibility":"PUBLIC"`. The token is the
  same value as `mcp_secret` in the box `apps.yaml`. Found while scanning apps.yaml
  for credentials before mirroring it into the repo (the mirror redacts it; this
  copy does not). **Mitigation already in place:** the endpoint is
  `http://100.110.70.80:8199`, a Tailscale CGNAT address, so the token is only
  usable by someone already on the tailnet — exposure, not an open door.
  **Needs a decision:** rotate `mcp_secret` on the box and in `.mcp.json`, then
  untrack `.mcp.json` (`.gitignore` + `git rm --cached`). Purging it from history
  needs a force-push, which is a bigger call. Not actioned — rotating breaks the
  running MCP config, so it is Andrew's to time.

- **[2026-08-17] No API keys in apps.yaml.** Checked while mirroring: `ha_key`,
  `solcast_api_key` and `axle_api_key` are all commented-out placeholders
  (`'xxx'` / `'xxxx'` / `"xxxxxxx"`). Solar forecasts come from the Solcast HA
  integration's sensors via `re:`, so no cloud key is needed. `mcp_secret` is the
  only real credential in the file. Recorded so the next audit does not re-derive it.

## Awaiting a discriminating observation (deployed, NOT verified)

- **[2026-08-26] RD49 FULLY VERIFIED, including the session risk it took (`cae3b1c0`).**
  **❌ RD49 REMOVED 2026-08-29 by RD50 (`b4c89fbb`) — the observations below still
  happened, but they are no longer evidence for anything in force. Do not cite.**
  Deployed 15:17 mid-hold; a Hold reset costs at most one cycle and RD49 re-engages
  on SOC alone.
  **1. The discriminating case — holding BELOW the cap, which RD48 could not.**
  16:27: PV 1.380, load 0.447 -> surplus **0.933 kW** against a 3.68 kW cap, SOC
  69.4%. CM still **Hold Battery**, grid **-0.933 kW** (whole surplus exported),
  battery **-0.012 kW — flat**. Compare 15:06 under the old code: SOC 61.4% vs a
  61.2% ceiling, **+1.07 kW into the pack, 0.037 kW exported**. Same day, same site,
  opposite outcome. (The 15:25 reading — surplus 5.78, split -3.646 export /
  +2.111 bank — is correct but NOT discriminating; RD48 would have matched it.)
  **2. The risk RD49 knowingly took did NOT materialise.** RD45 exists because on
  2026-08-18 CM held at 58.7% while Predbat banked 85% and sold the session for
  ~60p more. Tonight was the first test of RD41's charge target with CM driving:
    * Pre-session 17:20: SOC **69.6%** against `session_charge_target` **61.2%** —
      banked ABOVE its own target, not below it.
    * Session hour 18:00-19:00: SOC **69.5% -> 49.5%** (3.62 kWh from the pack),
      daily export **25.36 -> 29.04 kWh = exactly 3.68 kWh — the DNO cap x 1 h.**
  **The window was saturated for its full duration; selling more was physically
  impossible.** RD41 sized the bank correctly and the 08-18 under-sell did not
  repeat. Ended 49.5%, comfortably above the 40% keep floor, because filling the
  cap for an hour only needed 3.62 kWh.
  **Method note:** an `ha_get_state` read during this check returned data stamped
  **17:20 while the box clock said 20:20** — a three-hour stale MCP cache that
  briefly looked like a dead plugin. Clocks matched to the second once compared
  directly. Read `last_reported` against the BOX clock, every time.

- **[2026-08-24] RD48 — VERIFIED on the first cycle after deploy (`5c24b545`).**
  **❌ RD48 REMOVED 2026-08-29 by RD50 (`b4c89fbb`). Do not cite.**
  Deployed 17:17 straight into live trigger conditions, so the check was immediate
  rather than needing another day.
  **Before (17:15, Predbat driving):** PV 4.531, load 0.358, surplus 4.17 kW —
  battery **+4.177 kW** taking essentially all of it, grid **0.0 kW**, cap idle,
  SOC 84.8% and climbing.
  **After (17:23, CM holding):** intended policy **Hold Battery**, select written
  17:19:42, `predbat.status` Read-Only. PV 4.631, load 0.538, surplus 4.09 kW —
  grid **−3.659 kW (at the 3.68 cap)**, battery **+0.432 kW**. The surplus now
  splits export-first, banking only the above-cap remainder, which is precisely
  the designed behaviour.
  **Still to confirm tonight — the half that protects the arbitrage.** CM must
  hand back before Predbat's 18:00-19:00 high-rate `Exp` window (20.5p vs 12.0p),
  which happens when surplus falls below `cap − EXPORT_HOLD_MARGIN_KW` = 3.38 kW,
  i.e. PV under ~3.9 kW. At 17:23 surplus was 4.09 and falling.
  **Success =** policy back to Predbat and `read_only` cleared before ~18:00, with
  the `Exp` window then running. **Failure =** CM still holding at 18:00, in which
  case Predbat cannot sell — though the loss is bounded, because surplus above
  3.38 kW means live PV is already filling most of the export pipe and the pack
  could only have sold the difference. If it does bite, the lever is
  `EXPORT_HOLD_MARGIN_KW` or a lead-time release before a known high-rate window.

- **[2026-08-24] RD47 — the overflow floor grades instead of saturating (`efb25181`).**
  Deployed 16:33, after CM handed back (policy Predbat, status Demand) — the
  charter forbids landing control-path changes mid-window, and CM held the wheel
  until ~16:30 today. Helper `input_number.curtailment_min_floor_pct` created and
  **set explicitly to 10.0** (a fresh `input_number` defaults to its MINIMUM, and
  0 means "disabled" in the code — creating it and walking away would have left
  RD47 silently inert).
  **Today cannot verify it.** By deploy time `floor_overflow` had already
  unsaturated to 14.38 kWh (remaining overflow is small that late), and below
  ~13.8 kWh the old and new curves are identical by construction.
  **Success =** on the next morning with forecast overflow above ~15.5 kWh,
  `sensor.predbat_curtailment_floor_overflow` reads **~1.81 kWh (10%)** instead
  of 0.00, and minimum SOC lands near 10% instead of the 1.0% drain-floor helper.
  **Failure =** floor still 0.00 with a large forecast (the softening is not
  reached), or a floor above the raw requirement on a small-forecast day (the
  `max` direction inverted — RD43's failure mode in reverse).
  **Two days of evidence now, not one.** 08-23 realised **12.81 kWh** and peaked
  at 71.6%; 08-24 realised **11.18 kWh** and peaked at **71.5%** — the same ~28%
  spare, both days, with the floor saturated at 0.00 all morning both mornings
  and SOC bottoming at 1.0% and 7.4% respectively.
  **Still unmeasured:** whether a 10% floor ever actually costs curtailment here.
  Across the 26 days of `sensor.curtailment_overflow_daily` only one exceeded the
  16.27 kWh a 10% floor leaves (17.04, by 0.77 kWh). Keep watching that meter
  against the floor chosen; if a second day exceeds it, revisit the 10%.

- **[2026-08-23] RD46 VERIFIED END TO END on its first night (`e3d01b3f`).**
  Deployed 2026-08-22 21:42. The evening could not discriminate (`_dawn_released`
  still latched from that morning, so the cap correctly read 0.0 — identical to
  pre-deploy). Everything below is from the first full night.
  **1. The cap writes and TRACKS.** First change since 2026-08-18: 3.98 kWh at
  00:10:25, then 2.91 (02:00), 2.21 (03:05), 1.61 (04:05), 1.02 (05:05), 0.41
  (06:05) — monotonically down as `compute_morning_gap` closes toward sunrise.
  5.19 kWh at 21:40 the evening before. A static cap would not have moved, and
  the shrink is what removes the pre-dawn top-up.
  **2. The plan changed shape.** At 00:10 the 48 h plan held **zero `Chrg` and
  zero `HoldChrg`**: 00:00-04:00 Demand, 04:00-07:00 FrzChrg target 23%, FrzExp
  from 07:00. The 2026-08-20 complaint was a 22:00-00:00 hold plus an **active
  04:00 top-up**; the top-up became a freeze — the residual RD46 documents as
  unfixable by this lever — and **the freeze never even engaged** (status stayed
  Demand from 02:56 through 06:40, battery serving load throughout).
  **3. The night cost nothing.** `sensor.sigen_plant_daily_grid_import_energy`
  **0.010 kWh** from the midnight reset to 06:40 — ten watt-hours. The house ran
  on the pack, which drained 35.5% -> 17.2% by 06:09. Compare 23:46 the previous
  evening, pre-cap: battery idle at 35.5% with 0.397 kW of load on the meter.
  **4. The solar-blocking path never opened.**
  `number.sigen_plant_ess_charge_cut_off_state_of_charge` stayed **100.0%,
  unchanged since 2026-08-21 13:01**, through the whole night with the cap as low
  as 0.41 kWh. So the cap shaped the PLAN without ever writing a restrictive
  cut-off to the hardware — `inverter_soc_reset` holds the register open outside
  a charge window, and there was no charge window. The hazard is real but did not
  fire, which is the outcome the dawn gate exists to guarantee.
  **5. The critical clear fired, in one second.** CM took the wheel at 06:40:40
  (intended policy -> **Max Export**, `predbat.status` -> Read-Only 06:41:29,
  SOC 17.2% -> 3.0% on the pre-dawn drain). **`best_soc_max` -> 0.0 at
  06:40:41**, one second after the policy change. This is the
  `_cm_controlling` branch — the "catastrophically wrong if missed" case — and it
  is the path a per-branch hook could have missed.
  **Not observed, and now moot for today:** the DAWN-LATCH clear specifically.
  CM's takeover cleared the cap first, and at 07:10 PV (0.241 kW) still had not
  met load (0.476 kW), so the crossing had not happened. That path stays covered
  by `test_rd46_cap_cleared_once_pv_meets_load` rather than by live observation;
  worth catching on a day CM stands down (an RD45 "fits" day), which is exactly
  the day-type it was written for.

- **[2026-08-14] RD41 — session reserve as a charge target (`ac8b04cf`).**
  Deployed 11:57 and confirmed LOADED: `session_charge_target_kwh` appears in the
  published attributes from 12:02 (absent before the reload; HA keeps null
  attributes, so the key's presence is the discriminator). **Not behaviourally
  verified** — no session was armed on the 14th, and without one RD41 is a no-op
  by construction, so today proves nothing about the control path.
  **Success =** on the next session day, `session_charge_target_kwh` is non-null,
  it sits at `min(session_protect, overflow_floor)` while headroom is still owed,
  and CM flips to Solar Charge once the clamp lifts — with PV still to come, not
  at the break-even minute. **Failure =** SOC stalls below the reserve through the
  afternoon again, or Charge fires while `headroom_short_kwh` is still positive
  (that would be the clamp failing, i.e. RD41 eating the p90 drain).

- **[2026-08-13] Intended-freeze alert suppression (`99614c22`).** Deployed and
  structurally confirmed live (stop guard sits between the variables block and
  the notify). **Not behaviourally verified.** Needs a pre-dawn hour where
  `input_select.predbat_requested_mode` is actually **Freeze Charging** or
  **Freeze Discharging** while policy is **Predbat**. Checked 14 Aug: overnight
  modes were Demand/Discharging only, so the precondition never occurred — the
  alert staying silent proves nothing yet.
  **Success =** the automation trace shows the run stopping at the guard, with no
  notify. **Failure =** a "Meter Communication Fault" push at ~05:55 with
  `meter_dead: false` in the same trace.

## Open

- **[2026-10-17] R26 (sunny-day keep reduction) is dead in production.** It runs in
  `on_before_plan`, before `calculate_plan` fills `pv_forecast_minute_step`, and
  Predbat clears that forecast at the end of every cycle unless debug is on. So it
  always returns `no_pv_forecast`. Masked all summer because the keep was 0 anyway.
  It matters now that the keep is 4.0. The Status index lists R26 as IN FORCE.

- **[2026-10-17] PredHeat: the GSHP runs at 04:31 every day, but the model's day
  period starts at 06:00.** The heat pump ran at 04:31 every morning from 10-13 to
  10-17, for 21-62 min (longer on colder nights, so likely CH, not DHW). The tod helper
  `binary_sensor.predheat_day_period` is 06:00-22:00 and the night target is 12, so
  PredHeat forecasts nothing before 06:00. That is the run that drains the battery
  overnight. The apps.yaml comment "timer blocks pre-06:00 running anyway" is wrong.
  Fix candidate: day period from 04:30. Not done; needs Andrew's OK.
- **[2026-10-17] PredHeat `heat_loss_watts: 130` was derived with COP 3.5.** With
  COP 4.5 (984d2a1a), the same March meter data implies ~1.29x the heat (≈167). Not
  changed; recalibrate against the cooling curve alongside it.
- **[2026-10-17] PredHeat still has no DHW.** ~2 kWh at 13:09 daily on the same
  meter; needs a fixed-schedule adder before `load_forecast` wiring.

- **[2026-10-17] apps.yaml `reserve:` points at the wrong register vs upstream.**
  Ours is `number.sigen_plant_ess_backup_state_of_charge` (40046), which proved
  inert tonight. Upstream `templates/sigenergy_sigenstor.yaml` uses
  `number.sigen_plant_ess_discharge_cut_off_state_of_charge` (40048). The Sigen
  Modbus protocol V2.9 (local clone `~/Documents/code/Sigenergy-Local-Modbus`)
  lists 40046-40048 with no semantics at all; the integration's code and issues
  say nothing either. Harmless today, because has_reserve_soc is False and
  Predbat only reads it. Decide: repoint, or leave it with a comment. Don't
  enable has_reserve_soc onto 40048 without the R-rules: a cut-off above SoC
  grid-charges in MSC (sig-control.md), and #4375.
  **Cut-off retested DC-coupled, 2026-10-17 21:18 BST** (MSC, PV 0, load ~1.0 kW):
  cut-off set to 50.7 with SoC 50.9. At 21:19:23 SoC reached 50.7: battery went
  from -1.13 kW to 0.0 within 10 s, grid from 0.0 to +1.08 kW (import), steady for
  2.5 min. Restored to 0.0 at 21:22 (read-back 0.0): a 10 s transient of -2.96 kW
  battery and -0.64 kW grid (export), then normal (-0.92 kW battery, grid 0). So
  it IS a working hard floor that hands the load to the grid, i.e. the reserve
  semantics Predbat expects. Untested: cut-off above SoC (grid-charge, per the
  AC-era notes) and whether PV still charges above the floor (needs daylight).

- **[2026-10-17] SIG backup-SOC reserve test RUN: reserve IGNORED (DC-coupled).**
  20:20 BST, PV 0, Remote EMS = Maximum Self Consumption, status Demand, policy
  Predbat. Backup SOC set to 54.0 with SoC 54.3. SoC passed 54.0 (20:24:48), 53.9
  (20:26:53), 53.8 (20:28:58) with battery steady at -0.50 kW and grid 0.0. No
  stop. Restored to 0.0 at ~20:30 (read-back 0.0). The SoC+3 grid-charge step
  was skipped to avoid import at 24p. So `has_reserve_soc: true` is NOT a lever
  in MSC remote-EMS mode. Untested: whether it applies in other EMS modes or
  only on grid loss. The SoC floor has to come from best_soc_keep/min (plan) or
  discharge cut-off / discharge limit 0 (execution).

- **[2026-10-17] v9 plans twice per 5 min (xx:x0:20 and xx:x0:55).** Each SIG
  hold at target (Freeze Charging, discharge limit 0) is undone by the :55 replan,
  which lowers the target ~1% and requests Demand again. On v8.46.4 (2026-10-08)
  the flips were ~5 min apart. Find what triggers the second run; it may halve
  every hold on the SIG.
- **[2026-10-17] Stock "Hold charging" with SoC above target has no stop on the
  SIG** (`has_reserve_soc` and `has_timed_pause` are both False; `execute.py`
  "Else we will be holding on reserve"). It discharges freely until SoC reaches
  target. Behaviour identical on v8.46.4 (10-08) and v9.3.7 (10-17).

- **[2026-08-26] STRATEGIC: Predbat already prices curtailment — it just cannot see
  it.** Andrew: "the more we tweak CM, the more I wish Predbat understood
  curtailment cost." The investigation says that wish is cheaper to grant than it
  looks. Predbat models the export cap end to end and clips in the forward
  simulation (`prediction.py:1074-1081`); `clipped_today` carries no metric term
  and does not need one, because clipped PV never reaches the export branch, so the
  metric loses `export_rate x energy` — **curtailment is already priced, and priced
  correctly.** What is missing is (a) **risk posture** — Predbat plans the median
  and there is no P90 load scenario in stock at all, so on a "fits" day it never
  SEES the clipping coming; and (b) the **terminal-value bug** (`plan.py:1326-1331`)
  biasing toward holding.
  **Why it matters:** RD46, RD47 and RD48/RD49 are all scaffolding around that blind
  spot, not around a missing cost model. Fix the posture and the valuation and most
  of the drain-depth tuning, the useful ceiling and the handback boundary become
  redundant.
  Full write-up, evidence and suggested sequencing:
  `.claude/plans/predbat-curtailment-awareness.md`. **Deferred proposal, NOT the
  current path** — do not start without deciding it explicitly.

- **[2026-08-26] The solar-blocking cut-off register is being commanded LOW every
  cycle, and occasionally the write lands.** Found while asking whether RD46's
  `best_soc_max` channel could bound daytime banking.
  `charge_limit` maps to `number.sigen_plant_ess_charge_cut_off_state_of_charge`
  (`ha/mum-apps.yaml:105-106`) — the SOC at which the pack stops charging from ANY
  source, solar included (the 2026-03-17 bug).
  **Outside a charge window Predbat commands it to 1%.** SIG is `has_target_soc:
  False`, so the path is `execute.py:574-577` -> `adjust_battery_target_multi(…, 0)`
  -> `execute.py:656-657` -> `inverter.adjust_battery_target(0.0)` -> clamped to
  `reserve_percent` (live `set_reserve_min` = **1**) at `inverter.py:1897` ->
  written at `inverter.py:1919`. Box log 2026-08-26 04:00:47: "setting charging SoC
  to 0% … inverter doesn't support target SoC" then "Wrote 1 to charge_limit".
  **Most writes do not reach the plant** — `write_and_poll_value`'s verify-read is
  a no-op when Predbat holds an HA key (`ha.py:763`, `if refresh and not
  self.ha_key`), so Predbat confirms against its own cache. **But some DO:** the
  register history for 25-26 Aug has exactly three records — 100.0, then **0.0 at
  18:22:00 on 25 Aug**, then 100.0 at 18:22:05. Five seconds at the value that
  blocks all charging. Intermittent, not dormant.
  **Not acted on:** this is stock `execute.py`/`inverter.py` behaviour, which the
  charter forbids editing for site behaviour, and the correct fix is not obvious —
  candidates are `set_reserve_min`, the `has_target_soc` declaration for SIG, or an
  upstream fix to the hybrid gating below. Needs a decision, not a patch.

- **[2026-08-26] RD46's stated safety premise is FALSE — correct the record.**
  RD46 (and my `REQUIREMENTS.md` row for it) justify clearing the charge cap at
  dawn by claiming "Predbat holds that register at 100% outside charge windows
  (`inverter_soc_reset`)". **It does not.** All four reset-to-100% branches are
  gated on `not self.inverter_hybrid` (`execute.py:509, 545, 566, 578`), and live
  `switch.predbat_inverter_hybrid` = **on**, so every one is dead code here.
  `inverter_soc_reset` = on is inert.
  **The dawn gate itself is still right** — but for a different reason than
  recorded, and RD46 does not make the register situation worse (the cap would
  produce ~55%, far above the 1% already being commanded). Fix the reasoning in the
  RD46 row and the `_predbat_charge_cap_kwh` docstring rather than the behaviour.

- **[2026-08-26] `best_soc_max` CANNOT bound daytime PV banking — answered, no.**
  Its only functional use is `plan.py:1392-1393` (`loop_soc = min(loop_soc,
  best_soc_max)`), seeding `try_socs` in `optimise_charge_limit` — charge-**window**
  targets only. Passive PV -> battery in Demand mode never consults it, in the plan
  or in `execute.py`. On a sunny afternoon with no charge window planned there is no
  target to cap. Capping can only shrink or remove **grid** charge windows; it
  cannot create export. Forcing export needs the export side
  (`export_limits_best` / `calculate_export_on_pv`), which is why RD48 acts through
  CM's dispatch policy instead.

- **[2026-08-23] The known-broken IOG test fails ONLY between 00:00 and 01:00 BST —
  cause identified.** `multi_car_iog_load_slots_regression` (MEMORY pending task 5,
  recorded there as "missing `car_charging_limit`") blocked a push at 00:16 having
  passed the same suite three times earlier the same night. Not a regression: the
  only tree change between the green runs and the red one was a markdown file.
  **Cause:** `tests/test_multi_car_iog.py:199-201` pins the clock with
  `datetime.now(tz=timezone.utc).replace(hour=12, ...)`, intending "noon today" so
  the `now+1h..now+3h` slots cannot cross midnight. In the BST hour after local
  midnight the UTC date is still YESTERDAY, so that resolves to yesterday noon and
  the slots are filtered as past events — hence "Expected car 0 to have charging
  slots from IOG, got none". It is a LOCAL-vs-UTC day-boundary bug in the fixture,
  not in production, and it will fire in the same hour every night of BST.
  **Fix shape:** derive the pinned time from the same day basis the fixture's
  `midnight_utc` uses, rather than from a UTC `now()` that has already rolled over.
  Not done: unrelated to the work in flight, and it self-clears at 01:00.

- **[2026-08-22] RD46 designed, not built — Predbat carries an overnight reserve CM
  dumps at dawn.** Full design, verified mechanism and the two ruled-out approaches:
  `.claude/plans/rd46-overnight-soc-cap.md`. Andrew asked for this after overriding
  the 22:00-00:00 slots to Demand by hand on 2026-08-20. Also holds the
  `metric_battery_cycle` finding (currently 3.0, documented range 0-2, blocked on the
  battery's capital cost; 1.5p is the defensible fallback).




- **[2026-08-20] Clearing a manual override drops the plant onto a STALE select for
  up to one CM cycle.** RD13a has CM stand off `sig_dispatch_policy` entirely while
  an override is held — the override IS the policy, so CM must not fight it. Correct,
  but it leaves the select holding whatever was last written, which can be days old.
  Live this morning: the select still read `Predbat` from the 2026-08-18 handback, so
  every time the override was cleared the effective policy fell to `Predbat`, the
  heartbeat parked to MSC, and the **pre-dawn drain paused** — on a day with 15.9 kWh
  at risk. It looked like "reverting to Predbat" and was in fact a stale value with a
  ~5 min repair time (measured: 72 s once given a real gap, 08:20:57 -> 08:22:09).
  Four attempts in a row lasting 7-17 s never gave CM a cycle to fix it, so it looked
  permanent.
  **Fix shape:** have CM keep the select in sync while manual is held (write it to the
  intended policy without acting on it), or write it on the cycle the override
  releases. The first is better — it means the select is never stale, so the fall-back
  target is always current. Needs care not to re-create the RD13a fight it was written
  to prevent: writing the select is not the same as driving from it.
  Not done: this is control-path code and it surfaced mid-drain.

- **[2026-08-16] Octopus legacy entities — RESOLVED 2026-08-17.** ADR 0004 renamed
  Saving Sessions -> Power Down; the legacy binary sensor AND calendar are both
  gone on v19.0.0 (the calendar went too, sooner than this note predicted). All
  three consequences landed and are fixed:
  - `apps.yaml: octopus_saving_session` matched nothing, so `auto_config` deleted
    the arg and Predbat skipped the whole saving-session block — no auto-join, no
    saving rate in the plan (`ad6ae8c8`).
  - `curtailment_plugin` read the dead sensor and calendar, so `session_need_kwh`
    published null and RD41 had nothing to act on (`0aab0125`, `c5b1d811`).
  - `sig_saving_session.yaml` triggered off the dead sensor; deleted rather than
    repointed, because it pins the select to Max Export — the thing RD14c removed
    (`81c5112d`).
  Verified end to end on the 17 Aug 18:00 session: joined at 13:00, priced into
  the plan at 12.625 p/kWh, the discrimination sensor and all three window sensors
  flipped on at 18:00:00 and off at 19:00:00, and the dump ran the full hour.
  Guarded by `test_plugin_reads_only_window_sensors_this_file_publishes` and
  `test_yaml_mum_apps.py`, both watched failing first.

- **[2026-08-15] The fault alert cannot see a DEAD inverter, only a dead meter.**
  SIG unreachable from ~15:48 (ARP FAILED on 192.168.5.145, 100% ping loss, TCP
  502 closed) and `automation.sig_inverter_fault_alert` never fired — its
  `last_triggered` was still 13 Aug 05:55 nearly 90 minutes in. The triggers key
  on the meter-dead signature (`grid_*` stale while `pv`/`battery` update); when
  the whole integration goes `unknown` there is nothing left to compare, so no
  trigger fires. The site is blind to the more serious of the two failures.
  Needs an availability trigger (`to: unavailable`/`unknown` on a core SIG
  entity, `for:` a few minutes) rather than another value comparison.

- **[2026-08-15] The heartbeat keeps beating into an unreachable plant.**
  `sig_dispatch_heartbeat` was still firing every minute (last 17:08) with all
  its target entities `unknown`, and `current: 1` — an instance in flight. It
  neither backs off nor reports. Harmless in itself, but it means "the heartbeat
  is running" tells you nothing about whether anything is being written.

- **[2026-08-14] `session_reserve_is_reachable` measures PV the pack cannot
  receive.** It sums `max(0, pv - load)` — gross surplus — but in Hold the pack
  only receives the *overflow* (`pv - load - cap`). On 12 Aug that is ~44 kWh of
  "available" PV against 11.5 kWh actually absorbable. Not what bit that
  afternoon (the reserve was armed by 14:20), but it is what released the floor
  to 0.18 kWh at 07:17 for the deep morning drain, and the arithmetic is wrong
  either way. `curtailment_calc.py:269`.

- **[2026-08-14] `estimate_session_end_kwh` clamps at a floor nothing enforces.**
  The clamp exists "because the keep-floor guard stops the sell there", but the
  guard defers to a live session (RD14-own), so the dump runs straight through
  it. Live 12 Aug 19:00: published `session_end_soc_pct` **39.3%** (exactly
  `overnight_target_pct`, i.e. the clamp), unclamped model 33.0%, actual end
  **31.2%**. The card was most optimistic at the one moment you would act on it.
  `curtailment_calc.py:595`. Either drop the clamp for a live session or make the
  guard actually hold it.

- **[2026-08-12] The saving-session reserve is not SOC-aware.**
  `session_reserve_is_reachable` compares remaining P10 PV against a deficit
  measured from the *drain floor*, never against current SOC. As
  `minutes_to_session` shrinks, remaining PV shrinks with it, so the reserve can
  arm late in the day on an already-full battery, where it has nothing to
  protect and only blocks the afternoon drain. `curtailment_calc.py:223`.

- **[2026-08-12] The tracking band and the overflow advice disagree by design.**
  Both consume the same pair (`pv_actual_kwh`, `pv_expected_p50_kwh`) but gate at
  3.0 kWh and 1.0 kWh respectively. So the card can say "too early to judge the
  band" while asserting "✓ fits" — and the *load-bearing* claim (fits ⇒ no action
  needed) runs on the *looser* gate. Backwards on risk. Options: align the gates,
  gate the verdict on the band being nameable, or mark the advice provisional.

- **[2026-08-12] Overnight reserve will ratchet through autumn.**
  `compute_morning_gap` runs on "PV below 0.3 kW", not the clock. Those shoulders
  widen far faster than sunset/sunrise move: the window went **10.5 h → 12.0 h in
  one week** (astronomical night grew only 0.4 h). Legitimate — the pack really
  must cover it — but it is multiplied by the ×1.10 safety, so worth a look
  before October rather than a surprise at a 60% overnight reserve.

- **[2026-08-12] `sig_keep_floor_guard` writes selects but cannot swap the writer
  role.** Its dusk branch can leave up to 5 minutes with nobody driving.
  (Pre-existing; recorded in REQUIREMENTS.md "Known gap".)

## Answered

- **[2026-08-20] RD7: Predbat's export path DOES fire — the 2026-08-18 session proves it.**
  With CM stood down and `sig_dispatch_heartbeat` DISABLED, the only possible writer was
  Predbat's mapper chain, and it ran the whole 18:00-19:00 Power Down unaided:
  session on 18:00:00.48 -> `requested_mode` Discharging 18:01:19.95 -> EMS
  `Command Discharging (PV First)` 18:01:20.21 (270 ms) -> `predbat.status` Exporting ->
  released 19:00:51. **SOC 74.8% -> 52.7%, about 4.0 kWh from the pack** in the paid hour.
  **This reverses the standing assumption.** The 2026-07-27 note ("Freeze charging took
  effect, two Exporting windows did not") is best explained by CM holding the wheel that
  day: the three Predbat mappers are disabled whenever CM drives, so Predbat's export
  windows had no write path. Not a broken export path — a muzzled one. A hypothesis, but
  it fits both observations and there is no competing one on offer.
  **Implication:** CM's saving-session handling is redundant on any day CM is not already
  driving for curtailment. That is the RD45 direction, and it means RD44's session floor
  may guard a path that need not exist. Do NOT act on one session's evidence — but stop
  treating "Predbat cannot export" as a known constraint, because it is not one.
  **Process note:** I left this open for two days having written that only the session
  window itself would tell us, then never looked at the window. Andrew asked.

## Done

- [2026-08-12] Double-counted discharge efficiency in the overnight target —
  fixed, RD39, `5f37ad45`.
- [2026-08-12] `classify_forecast_tracking` parameters named `*_scale` while the
  caller passes energies — fixed, `a76d9e40`.
- [2026-08-13] RD36/RD38 first real dawn — **VERIFIED 14 Aug**: pack drained to
  3.5% and daily grid import was **0.000 kWh**. That was the criterion named in
  advance (anything material would have meant the pv-covers-load crossing ran
  early and the thinner reserve failed to cover it).
- [2026-08-13] RD39 still holding 14 Aug: `morning_gap_kwh` == `morning_gap_load_kwh`
  (6.04 = 6.04), target 6.64 kWh / 36.7% — no efficiency double-count.
- [2026-08-13] Structural guards: pre-commit hook installed (blocks commits on a
  failed gate, caught 3 real issues on day one), pre-push hook runs 15 suites
  (`72d8d64d`), orphan-test guard (`baca17df`). Both hooks copied to
  `.claude/hooks/`; `.git/hooks` is untracked so a fresh clone needs re-install.

## Parked 2026-10-18 — cold-weather plugin: feed GSHP energy into load_forecast, not keep/weight
Andrew: "park for now". Proposal: cold_weather_plugin publishes a per-slot additive kWh delta
(weather-fit GSHP energy minus what history already carries), wired as
`load_forecast: <sensor>$external` (fetch.py adds load_forecast on top of history unless
load_forecast_only). Widen fit beyond 04-08 to day/evening, heating-season days only,
backtest first, clip at >= 0. Retire the keep/weight boosts once it works; revisit
best_soc_keep 4.0. PredHeat stays display-only (room-stat model vs return-temp WPM —
manual in .claude/reference/). LoadML (has temperature feature) revisit late Nov.
Fit done 2026-10-18 (66 heating days, 26 Feb-26 Apr + 11-17 Oct, Open-Meteo actuals,
leave-one-out): DAILY kWh = HDD(15.5) + daily wind + daily solar → LOO-R² 0.78, MAE 1.5 kWh on
mean 10.9 (HDD alone 0.57; the plugin's morning features on the daily target 0.29). Base 15.5
is chosen, not fitted (in-season temps never reach it); its 2.1 kWh intercept matches summer
DHW-only days. Coefficients ≈ 1.31 kWh/HDD, +0.14 per km/h wind, −0.020 per W/m² mean solar.
Use this for the daily total; spread it over the day by the hourly shape (hourly LTS kept).
Scripts: scratchpad only — rebuild from this note.

## Parked 2026-10-18 — cold-weather plugin: add previous-day solar to the morning model
Same fit: 04-08 kWh with the plugin's own features (temp 20-03, wind 12-03, drop) LOO-R² 0.61;
adding previous-day mean solar radiation → 0.70, MAE 0.66 → 0.57 kWh. Degree days alone are
WORSE for the morning (0.48), so keep the plugin's features and add solar. Sunny day = warm slab
= smaller warm-up. Open-Meteo archive has `shortwave_radiation`.

## Parked 2026-10-18 — HA records nothing long-term for the heating-season flag
`input_boolean.gshp_ch_active` has no long-term stats, and raw history keeps ~10 days (oldest row
10-08). The spring switch-off date is lost — the fit had to infer 26 Apr from daily kWh. Fix:
a template sensor 1/0 from it with `state_class: measurement`, so hourly means persist. Same for
any WPM Modbus entities when they land: temps `measurement`, energy/heat `total_increasing`.
Andrew 2026-10-18: Modbus will report summer/winter itself — operating mode register 142/222
(column TBD, see the GSHP Modbus memory note). Define it as a NUMERIC sensor with
`state_class: measurement` so the mode persists long-term; it can then replace the manual
`gshp_ch_active` flag in cold_weather_plugin. Interim template sensor only if Modbus slips.

## Open 2026-10-18 — should CM take the wheel during a FREE session?
12:05:21 CM `PHASE off -> active` (overflow 3.5 kWh, floor 100%) mid Power Up session while
Predbat grid-charged at 8.8 kW; handed back 12:10:30. RD53 keeps CM out of SAVING sessions
only. CM's argument (filling to 100% from grid just before a 3.5 kWh-overflow afternoon only
displaces PV that would be curtailed) is not obviously wrong, but a 5-minute grab decides
nothing. Andrew's call. The hand-back half is fixed as RD54.

## Parked 2026-10-21 — apps.yaml comment says the PredHeat indoor sensor is in the office
`internal_temperature: sensor.gw1200a_indoor_temperature  # in the office — ...` — it is now in the
hallway. Comment-only, but the mirror must stay byte-identical, and editing the box apps.yaml restarts
Predbat (~3.5 min). Fold it into the next real apps.yaml change.

## Parked 2026-10-21 — upstream octopus.py day/night schedule drops a night across the clock change (blocks pushes until ~28 Oct)
`async_get_day_night_rates` (octopus.py ~2010): with a pytz `local_tz` (production uses pytz,
predbat.py:725), `normalize(local_base).replace(hour=0)` after the BST→GMT change turns 26 Oct
00:00+01:00 into **25 Oct** 00:00+00:00. The 25 Oct night appears twice (00:30-05:30 BST and GMT),
26 Oct is missing, and the 8-day schedule has 15 entries. Reproduced with a pinned clock: today
→ 15, June/March/27 Oct → 16. The standard-library ZoneInfo path is fine. Fix: `local_tz.localize(datetime.combine(local_midnight.date()
+ timedelta(days=day), time()))`. Its test (test_octopus_url Test 1/7) pins `my_predbat.now_utc_exact`,
which OctopusAPI never reads (component_base.py:276 uses the real clock), so it only fails during
the clock-change window. Stock module — upstream issue/PR, not a site edit. Mum is probably not
affected (rates come from the Octopus integration, not a standard-unit-rates URL) — unverified.
Pre-push unit suite fails on this until the window passes (~28 Oct); commits since 10-21 are local only.

## Parked 2026-10-27 — Predbat mapper missed a write across the HA core restart; pack full, importing at peak
Predbat set `input_number.discharge_rate` 0 → 9200 at 15:16 GMT (after CM's 13:25 Freeze), but
`automation.predbat_max_discharging_limit_action` never ran (last_triggered 13:25; HA core restarted
~15:37 — Predbat's websocket got 502s 15:37:24–15:38:05). `number.sigen_plant_ess_max_discharging_limit`
stayed 0.0 while Predbat logged "current discharge rate 9660W" from the helper, so it never rewrote it.
Result: 100% pack in MSC, ~0.9–2.5 kW grid import through the 16–19 peak until fixed by hand
(`automation.trigger` on the mapper, 17:43; register 9.2, battery −1.4 kW). Same exposure on the
charge-limit and requested-mode mappers. Fix candidate: a `homeassistant: start` trigger (plus a
periodic sweep) on the three mappers so they re-sync register from helper; repo YAML + harness first.
Also check why the 15:16 state change didn't trigger at all (shutdown already in progress?).

## Parked 2026-10-28 — GSHP DHW/CH split (kept the existing `gshp_mode` set) has gaps

Andrew chose the existing UI-helper split (`sensor.gshp_{dhw,heating}_electrical_power` -> energy -> `*_elec_today`) over a parallel one built 2026-10-27 (deleted). Not in the repo; known gaps, none urgent:
- No idle bucket: pump-only (~46 W) and standby draw lands in neither, so DHW + heating < `sensor.gshp_daily`. Option: one template "GSHP other today" = gshp_daily − DHW − heating.
- `float(0)` with no availability guard: Modbus/meter dark files the energy as 0 W (lost), not unknown.
- DHW = compressor AND DHW pump, so DHW-pump run-on after the compressor stops counts as "Pumps only".
- Record the helpers in `apps/predbat/ha/` with a Jinja harness if they ever feed Predbat.

## Parked 2026-10-28 — upstream: predheat.py reads `volume_temp` without `domain="predheat"`

`predheat.py:575` `self.get_arg("volume_temp", self.get_arg("next_volume_temp", ...))` has no `domain="predheat"`, unlike every other PredHeat arg, so a `volume_temp` under `predheat:` is silently ignored. Workaround: key at top level of apps.yaml (guarded by test_yaml_mum_apps). Candidate one-line upstream PR. Also: `minute_data_age` is the MIN age over all four inputs, so pointing any input at a new entity drops PredHeat to 0 days and `get_historical` returns its default (target 20.0) until that entity has a day of history.

## Parked 2026-11-28 — tomorrow-PV detection only looks at 05:00-07:00, so it is blind all winter

Found while checking whether RD46 could be gated on tomorrow's overflow risk.
- `_compute_tomorrow_forecast` (`curtailment_plugin.py` ~2343) sets `has_pv` from tomorrow 05:00-07:00 only. Sunrise is 07:46 GMT (2026-11-28), so it returns None every night with no log line. `sensor.predbat_curtailment_tomorrow` has read "Pending" since 2026-11-05 (no recorder history, so when it last held a value is unknown). Any RD46 risk gate that reads it would see "no forecast" all winter.
- The same 05:00 + 120 min `has_pv` test sits in the keep-offset path (~885) and publishes `reason: no_tomorrow_pv` (zero offset) all winter. That may be the right outcome in winter, but for the wrong reason. Fix candidate for both: scan the whole tomorrow window (or test the Solcast tomorrow total).
- Tomorrow (2026-11-29) has a free session 10:00-12:00. Predbat plans a 0p grid charge from 22% to 100% by 12:00, right as raw Solcast p90 peaks at 5.8 kW (11:30). That is a full pack at the midday peak: the RD53/Power Up interaction, not RD46. Predbat's calibrated forecast peaks at 4.7 kW, below the 3.68 kW cap plus load, so it may not matter. Worth watching tomorrow.

## Parked 2026-11-29 — Power Up session-end alert race, and CM taking the wheel inside a session

- **Race in `automation` "Octoplus Power Up - grid charge" (box `automations.yaml` ~L993).** Its `/5` sweep fired at 12:00:00.234, `binary_sensor.octoplus_power_up_active` went off at 12:00:00.397, so the sweep saw the window still open and stood CM down (spurious "Power Up — CM stood down" alert, CM off 12:00–12:05, then "Power Up — finished" at 12:05). Fix idea: don't stand CM down in the last few minutes of a window (needs the window end time), or skip the sweep at :00 boundaries.
- **CM took the wheel (Max Export) at 11:55:21 inside the 10:00–12:00 free session**, pack ~98%. RD53 says a session keeps an incumbent CM but never puts CM there — check whether CM saw the session at 11:55 (`Curtailment: PHASE` lines around 11:55 GMT).

## Parked 2026-12-17 — RD46 charge cap active overnight in mid-December

Found checking Mum's "strange grid little bits". Predbat's `best_soc_max` ran 16.0 → 12.6 kWh between 00:03 and 02:30 GMT (≈71% of 18.08), so the 04:00–07:00 cheap charge was capped to ~71%. ee840028 (2026-11-29) is meant to clear the cap on no-overflow days; today's PV peaked ~3.6 kW with zero export, so it should not have bitten. Check which gate held it (cap reason in the `Curtailment:` lines around 00:00–02:30) Not the cause of the 02:30 peak import: the cap was ~16 kWh (88%) during the 22:00-24:00 charge, and Predbat's own target was only 50-56%.

## RESOLVED 2026-12-17 (ec3bc623, deployed) — live SIG Inverter Fault Alert had drifted ahead of the repo

`automation.sig_inverter_fault_alert` (id 1774884719302) on the box has changes in no git commit: an `ac_power_zero` trigger id plus an "AC ~0, battery moving AND grid CT live" stop step (2026-11-22 14:17 CT freeze), a "Meter dead is owned by SIG Meter Auto Reset" stop step (`automation.sig_meter_auto_reset`, also not in the repo), and a rewritten description. The repo still has the household meter-dead branch, which live dropped. The 1.x/2.x spelling change (6b743eda) is committed but NOT deployed to this automation, because full replacement from the repo would delete those live fixes. Next step: pull the live config into the repo, reconcile the household tests, re-apply the spelling change, then deploy.
