"""Pure physics models for server power, thermal dynamics, and cooling."""

from coolcompute.models.cooling import (
    ambient_temperature_c,
    compute_cop,
    cooling_power_w,
)
from coolcompute.models.power import (
    airflow_ratio,
    fan_power_w,
    server_power_w,
    voltage_scale,
)
from coolcompute.models.thermal import (
    effective_r_th,
    step_air_temperature,
    step_server_temperature,
    thermal_frequency_cap,
)

__all__ = [
    "airflow_ratio",
    "ambient_temperature_c",
    "compute_cop",
    "cooling_power_w",
    "effective_r_th",
    "fan_power_w",
    "server_power_w",
    "step_air_temperature",
    "step_server_temperature",
    "thermal_frequency_cap",
    "voltage_scale",
]
