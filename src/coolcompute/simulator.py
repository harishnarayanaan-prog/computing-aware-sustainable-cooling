"""Deterministic fixed-step cluster and cooling simulator."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from coolcompute.config import SimulationConfig
from coolcompute.metrics import SimulationSummary, compute_latency_percentiles, compute_pue
from coolcompute.models.cooling import compute_cop, cooling_power_w
from coolcompute.models.power import airflow_ratio, fan_power_w, server_power_w
from coolcompute.models.thermal import (
    effective_r_th,
    step_air_temperature,
    step_server_temperature,
    thermal_frequency_cap,
)
from coolcompute.policies import (
    ServerStateSnapshot,
    build_fan_controller,
    select_batch_size,
    select_frequency,
    select_server,
)
from coolcompute.workload import ScenarioTrace, batch_compute_cost_s, generate_trace

# Tuple representation of a job: (arrival_s, deadline_s_or_none)
JobTuple = tuple[float, float | None]


@dataclass
class SimulationResult:
    """Full simulation output including summary and optional time series."""

    summary: SimulationSummary
    timeseries: list[dict[str, float]]


def run_simulation(
    cfg: SimulationConfig,
    trace: ScenarioTrace | None = None,
    record_timeseries: bool = False,
) -> SimulationResult:
    """Run a deterministic fixed-step simulation."""
    if trace is None:
        trace = generate_trace(cfg)

    n_srv = cfg.server.num_servers
    dt_s = cfg.dt_s

    # Cooling degradation scenario: reduce effective airflow if not already configured
    degradation = cfg.cooling.fan_degradation_factor
    if cfg.scenario == "cooling_degradation" and degradation == 1.0:
        degradation = 0.55

    temps_c = [cfg.server.t_init_c for _ in range(n_srv)]
    utils = [0.0 for _ in range(n_srv)]
    powers_w = [cfg.server.p_idle_w for _ in range(n_srv)]
    queues: list[deque[JobTuple]] = [deque() for _ in range(n_srv)]
    deferred_buffer: deque[JobTuple] = deque()
    overflow_queue: deque[JobTuple] = deque()

    t_air_c = cfg.cooling.t_air_init_c
    rr_cursor = 0
    fan_ctrl = build_fan_controller(cfg.policy, cfg.server, cfg.cooling)
    fan_ctrl.reset()

    it_energy_kwh = 0.0
    fan_energy_kwh = 0.0
    chiller_energy_kwh = 0.0
    carbon_kg = 0.0
    throttling_events = 0
    shutdown_events = 0
    peak_temp_c = max(temps_c)
    temp_sum = 0.0
    temp_count = 0

    realtime_latencies_s: list[float] = []
    deferred_total = 0
    deferred_deadline_misses = 0
    total_arrivals = 0
    total_completed = 0

    timeseries: list[dict[str, float]] = []

    for step in trace.steps:
        t_now = step.time_s
        total_arrivals += step.realtime_arrivals + step.deferrable_arrivals
        deferred_total += step.deferrable_arrivals

        # 1. Enqueue realtime arrivals (uniformly spaced within [t_now, t_now + dt_s))
        n_rt = step.realtime_arrivals
        if n_rt > 0:
            inv_n_rt = dt_s / n_rt
            for i in range(n_rt):
                overflow_queue.append((t_now + (i + 0.5) * inv_n_rt, None))

        n_def = step.deferrable_arrivals
        if n_def > 0:
            inv_n_def = dt_s / n_def
            defer_now = (
                cfg.policy.enable_deferral
                and step.carbon_g_per_kwh > cfg.policy.deferral_carbon_threshold_g_per_kwh
            )
            dl_offset = cfg.workload.deferrable_deadline_s
            for i in range(n_def):
                arr_t = t_now + (i + 0.5) * inv_n_def
                job: JobTuple = (arr_t, arr_t + dl_offset)
                if defer_now:
                    deferred_buffer.append(job)
                else:
                    overflow_queue.append(job)

        # Release deferred jobs if carbon is favorable or deadline is approaching
        if deferred_buffer:
            safety_margin_s = max(60.0, 4.0 * dt_s)
            kept_deferred: deque[JobTuple] = deque()
            carbon_ok = (
                not cfg.policy.enable_deferral
                or step.carbon_g_per_kwh <= cfg.policy.deferral_carbon_threshold_g_per_kwh
            )
            while deferred_buffer:
                djob = deferred_buffer.popleft()
                dl = djob[1]
                if carbon_ok or (dl is not None and (dl - t_now) <= safety_margin_s):
                    overflow_queue.append(djob)
                else:
                    kept_deferred.append(djob)
            deferred_buffer = kept_deferred

        # 2. Place queued jobs onto active servers
        active_sids = [
            sid
            for sid in range(n_srv)
            if not thermal_frequency_cap(
                temps_c[sid], cfg.server.t_throttle_c, cfg.server.t_max_c, cfg.server.f_min
            )[1]
        ]
        if not active_sids:
            pass  # all servers thermally shutdown; overflow_queue waits
        elif cfg.policy.placement == "round_robin":
            n_act = len(active_sids)
            while overflow_queue:
                sid = active_sids[rr_cursor % n_act]
                rr_cursor = (rr_cursor + 1) % n_act
                queues[sid].append(overflow_queue.popleft())
        elif cfg.policy.placement == "least_loaded":
            q_lens = [len(queues[sid]) for sid in range(n_srv)]
            while overflow_queue:
                sid = min(active_sids, key=lambda s: (q_lens[s], utils[s], s))
                queues[sid].append(overflow_queue.popleft())
                q_lens[sid] += 1
        elif cfg.policy.placement == "thermal_aware":
            q_lens = [len(queues[sid]) for sid in range(n_srv)]
            while overflow_queue:
                sid = min(active_sids, key=lambda s: (temps_c[s] + 2.5 * q_lens[s], utils[s], s))
                queues[sid].append(overflow_queue.popleft())
                q_lens[sid] += 1
        else:
            snapshots = [
                ServerStateSnapshot(
                    server_id=sid,
                    temp_c=temps_c[sid],
                    utilization=utils[sid],
                    queue_depth=len(queues[sid]),
                    is_shutdown=(sid not in active_sids),
                    freq_cap=1.0,
                )
                for sid in range(n_srv)
            ]
            while overflow_queue:
                sid_opt, rr_cursor = select_server(snapshots, cfg.policy.placement, rr_cursor)
                if sid_opt is None:
                    break
                queues[sid_opt].append(overflow_queue.popleft())
                snapshots[sid_opt].queue_depth += 1

        # 3. Execute batches on each server and compute server power
        step_server_powers: list[float] = []
        for sid in range(n_srv):
            f_cap, is_shut = thermal_frequency_cap(
                temps_c[sid], cfg.server.t_throttle_c, cfg.server.t_max_c, cfg.server.f_min
            )
            if f_cap < 1.0:
                throttling_events += 1
            if is_shut:
                shutdown_events += 1
                utils[sid] = 0.0
                p_srv = cfg.server.p_idle_w * 0.2  # standby draw while thermally shut down
                step_server_powers.append(p_srv)
                continue

            # Estimate utilization from queue depth vs single-step capacity
            q_len = len(queues[sid])
            est_u = min(
                1.0,
                q_len * cfg.workload.batch_base_service_s / max(dt_s, 1e-6),
            )
            freq = select_frequency(
                cfg.policy.dvfs_mode,
                est_u,
                temps_c[sid],
                cfg.server,
                f_cap,
                dvfs_floor=cfg.policy.dvfs_floor,
                dvfs_util_scale=cfg.policy.dvfs_util_scale,
            )

            busy_s = 0.0
            active_service_s = 0.0
            while queues[sid] and busy_s < dt_s:
                b_size = select_batch_size(
                    cfg.policy.batch_mode,
                    len(queues[sid]),
                    cfg.workload.max_batch_size,
                    cfg.workload.slo_latency_s,
                    cfg.workload.batch_base_service_s,
                    freq,
                    batch_budget_frac=cfg.policy.batch_budget_frac,
                )
                b_cost_s = batch_compute_cost_s(
                    b_size,
                    cfg.workload.batch_base_service_s,
                    cfg.workload.batch_efficiency_alpha,
                    freq,
                )
                # Peek batch arrival times to respect causality (server cannot start before arrival)
                batch_jobs: list[JobTuple] = []
                for _ in range(min(b_size, len(queues[sid]))):
                    batch_jobs.append(queues[sid][len(batch_jobs)])
                batch_ready_t = max(t_now + busy_s, max(arr_s for arr_s, _ in batch_jobs))
                finish_t = batch_ready_t + b_cost_s
                if (finish_t - t_now) > dt_s and busy_s > 0.0:
                    # Try batch of 1 if full batch overflows the step
                    if b_size > 1:
                        b_size = 1
                        b_cost_s = batch_compute_cost_s(
                            1,
                            cfg.workload.batch_base_service_s,
                            cfg.workload.batch_efficiency_alpha,
                            freq,
                        )
                        batch_jobs = [queues[sid][0]]
                        batch_ready_t = max(t_now + busy_s, batch_jobs[0][0])
                        finish_t = batch_ready_t + b_cost_s
                    if (finish_t - t_now) > dt_s:
                        break

                busy_s = finish_t - t_now
                active_service_s += b_cost_s
                for _ in range(len(batch_jobs)):
                    arr_s, dl_s = queues[sid].popleft()
                    total_completed += 1
                    lat = max(b_cost_s, finish_t - arr_s)
                    if dl_s is not None:
                        if finish_t > dl_s:
                            deferred_deadline_misses += 1
                    else:
                        realtime_latencies_s.append(lat)

            u_actual = min(1.0, active_service_s / dt_s)
            utils[sid] = u_actual
            p_srv = server_power_w(
                u=u_actual,
                f=freq,
                p_idle_w=cfg.server.p_idle_w,
                p_max_w=cfg.server.p_max_w,
                f_min=cfg.server.f_min,
                v_min=cfg.server.v_min,
            )
            step_server_powers.append(p_srv)

        powers_w = step_server_powers

        # 4. Cooling control & thermal step
        fan_speed = fan_ctrl.step(temps_c, t_air_c, step.ambient_temp_c, powers_w, dt_s)
        air = airflow_ratio(fan_speed, degradation)
        r_th = effective_r_th(cfg.server.r_th_base_k_per_w, air, cfg.server.r_th_airflow_exp)

        total_heat_removed_j = 0.0
        for sid in range(n_srv):
            t_next, q_rem_j = step_server_temperature(
                temps_c[sid], powers_w[sid], t_air_c, cfg.server.c_th_j_per_k, r_th, dt_s
            )
            temps_c[sid] = t_next
            total_heat_removed_j += q_rem_j
            peak_temp_c = max(peak_temp_c, t_next)
            temp_sum += t_next
            temp_count += 1

        q_removed_w = total_heat_removed_j / dt_s
        t_air_c, q_plant_w = step_air_temperature(
            t_air_c,
            cfg.cooling.t_cold_aisle_target_c,
            q_removed_w,
            cfg.cooling.c_air_j_per_k,
            dt_s,
        )

        cop = compute_cop(
            t_cold_c=t_air_c,
            t_ambient_c=step.ambient_temp_c,
            eta_carnot=cfg.cooling.eta_carnot,
            cop_min=cfg.cooling.cop_min,
            cop_max=cfg.cooling.cop_max,
            t_economizer_c=cfg.cooling.t_economizer_c,
            cop_economizer=cfg.cooling.cop_economizer,
            t_condenser_approach_k=cfg.cooling.t_condenser_approach_k,
        )
        p_fan_total_w = fan_power_w(fan_speed, cfg.cooling.p_fan_max_w, num_fans=n_srv)
        p_chiller_w = cooling_power_w(q_plant_w, cop)
        p_it_total_w = sum(powers_w)

        step_it_kwh = p_it_total_w * dt_s / 3_600_000.0
        step_fan_kwh = p_fan_total_w * dt_s / 3_600_000.0
        step_chiller_kwh = p_chiller_w * dt_s / 3_600_000.0
        step_total_kwh = step_it_kwh + step_fan_kwh + step_chiller_kwh

        it_energy_kwh += step_it_kwh
        fan_energy_kwh += step_fan_kwh
        chiller_energy_kwh += step_chiller_kwh
        carbon_kg += step_total_kwh * step.carbon_g_per_kwh / 1000.0

        if record_timeseries:
            q_depth_total = sum(len(q) for q in queues) + len(overflow_queue) + len(deferred_buffer)
            timeseries.append(
                {
                    "time_s": t_now,
                    "peak_temp_c": max(temps_c),
                    "mean_temp_c": sum(temps_c) / n_srv,
                    "t_air_c": t_air_c,
                    "ambient_temp_c": step.ambient_temp_c,
                    "fan_speed": fan_speed,
                    "cop": cop,
                    "p_it_w": p_it_total_w,
                    "p_fan_w": p_fan_total_w,
                    "p_chiller_w": p_chiller_w,
                    "pue": (p_it_total_w + p_fan_total_w + p_chiller_w) / max(p_it_total_w, 1e-9),
                    "queue_depth": float(q_depth_total),
                    "carbon_g_per_kwh": step.carbon_g_per_kwh,
                }
            )

    # Count any still-deferred jobs whose deadline passed before simulation end
    t_end = trace.steps[-1].time_s + dt_s if trace.steps else 0.0
    for djob in deferred_buffer:
        if djob[1] is not None and t_end > djob[1]:
            deferred_deadline_misses += 1
    for q in queues:
        for job in q:
            if job[1] is not None and t_end > job[1]:
                deferred_deadline_misses += 1
    for job in overflow_queue:
        if job[1] is not None and t_end > job[1]:
            deferred_deadline_misses += 1

    total_remaining = sum(len(q) for q in queues) + len(overflow_queue) + len(deferred_buffer)
    cooling_energy_kwh = fan_energy_kwh + chiller_energy_kwh
    total_energy_kwh = it_energy_kwh + cooling_energy_kwh
    pue = compute_pue(it_energy_kwh, cooling_energy_kwh)
    p50, p95, p99 = compute_latency_percentiles(realtime_latencies_s)
    slo_violations = sum(1 for lat in realtime_latencies_s if lat > cfg.workload.slo_latency_s)
    slo_violation_rate = slo_violations / len(realtime_latencies_s) if realtime_latencies_s else 0.0
    mean_temp_c = temp_sum / temp_count if temp_count > 0 else cfg.server.t_init_c

    summary = SimulationSummary(
        scenario=cfg.scenario,
        policy_name=cfg.policy.name,
        seed=cfg.seed,
        it_energy_kwh=it_energy_kwh,
        fan_energy_kwh=fan_energy_kwh,
        chiller_energy_kwh=chiller_energy_kwh,
        cooling_energy_kwh=cooling_energy_kwh,
        total_energy_kwh=total_energy_kwh,
        pue=pue,
        p50_latency_s=p50,
        p95_latency_s=p95,
        p99_latency_s=p99,
        slo_violation_rate=slo_violation_rate,
        throttling_events=throttling_events,
        shutdown_events=shutdown_events,
        peak_temp_c=peak_temp_c,
        mean_temp_c=mean_temp_c,
        deferred_total=deferred_total,
        deferred_deadline_misses=deferred_deadline_misses,
        carbon_kg=carbon_kg,
        total_arrivals=total_arrivals,
        total_completed=total_completed,
        total_remaining=total_remaining,
    )
    return SimulationResult(summary=summary, timeseries=timeseries)
