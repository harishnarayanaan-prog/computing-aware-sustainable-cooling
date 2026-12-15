# Model Assumptions, Equations, Units, and Limitations

> **Disclaimer**: All models in `coolcompute` are simplified, lumped-parameter equations with illustrative parameters. They are **not** Computational Fluid Dynamics (CFD) models, have **not** been validated against real datacenter hardware, and are intended solely for offline control-interaction studies.

## 1. Server Power Model (`models/power.py`)

$$
V_{\text{rel}}(f) = v_{\min} + (1 - v_{\min}) \frac{f - f_{\min}}{1 - f_{\min}}, \quad f \in [f_{\min}, 1]
$$

$$
P_{\text{server}}(u, f) = P_{\text{idle}} + (P_{\max} - P_{\text{idle}}) \cdot u \cdot f \cdot V_{\text{rel}}(f)^2 \quad [\text{W}]
$$

- **Units**: $P_{\text{idle}}, P_{\max}$ in Watts ($\text{W}$); $u \in [0, 1]$ dimensionless utilization; $f \in [f_{\min}, 1]$ dimensionless relative frequency; $v_{\min} \in (0, 1]$ dimensionless relative voltage at $f_{\min}$.
- **Validity range**: $0 \le P_{\text{idle}} \le P_{\max}$, $0 < f_{\min} \le 1$.
- **Limitations**: Assumes linear $V(f)$ over the DVFS range and ignores static leakage temperature dependence ($P_{\text{leak}}(T)$), memory/network power decoupling, and sub-step power-state transition overhead.

## 2. Fan Affinity Model (`models/power.py`)

$$
\text{airflow} = s \cdot d, \quad P_{\text{fan}}(s) = N \cdot P_{\text{fan,max}} \cdot s^3 \quad [\text{W}]
$$

- **Units**: $s \in [s_{\min}, 1]$ dimensionless fan speed; $d \in (0, 1]$ degradation factor ($1.0$ = healthy); $P_{\text{fan,max}}$ in Watts ($\text{W}$); $N$ number of fans.
- **Limitations**: Ideal affinity cube law; neglects static pressure drops across server chassis, fan-curve stall regions, and recirculation.

## 3. Lumped RC Thermal Model (`models/thermal.py`)

Effective thermal resistance decreases with airflow:

$$
R_{\text{th}}(a) = R_{\text{th,base}} \cdot \max(a, 0.1)^{-\alpha} \quad [\text{K/W}]
$$

Server temperature obeys a single-node lumped RC ODE:

$$
C_{\text{th}} \frac{dT}{dt} = P_{\text{server}} - \frac{T - T_{\text{air}}}{R_{\text{th}}(a)}
$$

Integrated over fixed step $\Delta t$ via exact exponential step:

$$
T_{\text{ss}} = T_{\text{air}} + P_{\text{server}} R_{\text{th}}, \quad T(t + \Delta t) = T_{\text{ss}} + (T(t) - T_{\text{ss}}) e^{-\Delta t / (R_{\text{th}} C_{\text{th}})}
$$

- **Units**: $T, T_{\text{air}}$ in $^\circ\text{C}$; $C_{\text{th}}$ in $\text{J/K}$; $R_{\text{th}}$ in $\text{K/W}$; $\Delta t$ in $\text{s}$.
- **Thermal protection**: Linear frequency cap from $1.0$ at $T_{\text{throttle}}$ down to $f_{\min}$ at $T_{\max}$; server enters thermal shutdown ($u = 0$, standby draw $0.2 P_{\text{idle}}$) when $T \ge T_{\max}$.
- **Limitations**: Single-node lumped thermal mass per server; no spatial hot-spots, no inter-server conductive/radiative coupling, no CFD airflow recirculation.

## 4. Cold-Aisle Air & Cooling Plant COP (`models/thermal.py`, `models/cooling.py`)

Cold-aisle inlet temperature $T_{\text{air}}$ tracks $T_{\text{target}}$ with a small load-proportional offset and thermal capacitance $C_{\text{air}}$.

Chiller Coefficient of Performance (COP):
- **Economizer / Free-cooling mode** ($T_{\text{ambient}} \le T_{\text{economizer}}$): $\text{COP} = \text{COP}_{\text{econ}}$ (default $18.0$).
- **Mechanical cooling mode** ($T_{\text{ambient}} > T_{\text{economizer}}$):

$$
\text{COP} = \text{clamp}\left(\eta_{\text{Carnot}} \frac{T_{\text{cold,K}}}{T_{\text{hot,K}} - T_{\text{cold,K}}}, \; \text{COP}_{\min}, \; \text{COP}_{\max}\right)
$$

where $T_{\text{hot,C}} = \max(T_{\text{ambient}} + \Delta T_{\text{approach}}, T_{\text{cold,C}} + 5)$. Cooling electrical power is $P_{\text{cool}} = \max(0, Q_{\text{plant}}) / \text{COP}\;[\text{W}]$.

- **Limitations**: Simplified Carnot-fraction model; ignores part-load chiller efficiency curves, pump power, and humidity/latent cooling loads.

## 5. Workload, Batching, and Carbon Intensity (`workload.py`)

- **Arrivals**: Poisson per time step $\Delta t$ with rate $\lambda(t)$ modulated by scenario (`steady`, `diurnal` sinusoid, `bursty` 2-state MMPP, `overload`).
- **Batching**: Batch of size $b$ has compute cost $b^{1 - \alpha} \cdot t_{\text{base}} / f$ seconds ($\alpha = 0.35$), reducing per-request energy while adding queueing/batching latency.
- **Carbon**: Synthetic diurnal cosine profile ($\text{gCO}_2/\text{kWh}$, illustrative only).
