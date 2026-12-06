"""Portable reduced-order Womersley flow and illustrative CSF transport.

This is not a patient-specific CFD solver. Geometry, boundary conditions and
physiological signals are simulated, not reconstructed from clinical imaging.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import least_squares
from scipy.special import jv


@dataclass(frozen=True)
class FlowParameters:
    heart_rate_bpm: float = 71.4
    peak_forward_cm_s: float = 5.4
    peak_reverse_cm_s: float = -4.1
    stroke_volume_ul: float = 38.2
    net_flow_ml_min: float = 0.34
    kinematic_viscosity_mm2_s: float = 0.7

    def __post_init__(self):
        if not all(np.isfinite(v) for v in asdict(self).values()):
            raise ValueError("Flow parameters must be finite.")
        if self.heart_rate_bpm <= 0 or self.kinematic_viscosity_mm2_s <= 0:
            raise ValueError("Heart rate and viscosity must be positive.")
        if self.peak_forward_cm_s <= 0 or self.peak_reverse_cm_s >= 0:
            raise ValueError("Forward/reverse peaks must have opposite signs.")
        if self.stroke_volume_ul <= 0:
            raise ValueError("Stroke volume must be positive.")
        net_volume_ul = self.net_flow_ml_min * self.period_s * 1000 / 60
        if abs(net_volume_ul) >= 2 * self.stroke_volume_ul:
            raise ValueError("Net volume exceeds the specified bidirectional volume.")

    @property
    def period_s(self):
        return 60.0 / self.heart_rate_bpm


class WomersleyFlow:
    """Analytic circular-tube harmonics, calibrated to simulated input targets."""

    def __init__(self, parameters: FlowParameters | None = None, harmonics=24):
        self.parameters = parameters or FlowParameters()
        if not 4 <= harmonics <= 128:
            raise ValueError("Use between 4 and 128 Fourier harmonics.")
        self.harmonics = harmonics
        self.n = np.arange(1, harmonics + 1)
        self.omega = 2 * np.pi / self.parameters.period_s
        fit = least_squares(
            self._residual,
            [1.35, 0.46],
            bounds=([0.2, 0.15], [4.0, 0.85]),
            xtol=1e-12,
            ftol=1e-12,
            gtol=1e-12,
        )
        if not fit.success or np.max(np.abs(fit.fun)) > 1e-6:
            raise RuntimeError(f"Inconsistent flow targets: {fit.message}; {fit.fun}")
        self.radius_mm, self.forward_duty = map(float, fit.x)
        self.center_coefficients = self._center_coefficients(self.forward_duty)
        self.flow_coefficients = self._flow_coefficients(
            self.radius_mm, self.center_coefficients
        )

    def _center_coefficients(self, duty):
        phase = np.arange(4096) / 4096
        p = self.parameters
        wave = np.empty_like(phase)
        forward = phase < duty
        wave[forward] = 10 * p.peak_forward_cm_s * np.sin(
            np.pi * phase[forward] / duty
        )
        wave[~forward] = 10 * p.peak_reverse_cm_s * np.sin(
            np.pi * (phase[~forward] - duty) / (1 - duty)
        )
        coefficients = np.fft.rfft(wave)[: self.harmonics + 1] / len(wave)
        filtered = self._uniform_samples(coefficients)
        scale = 10 * (p.peak_forward_cm_s - p.peak_reverse_cm_s) / np.ptp(filtered)
        offset = 10 * p.peak_forward_cm_s - scale * np.max(filtered)
        coefficients *= scale
        coefficients[0] += offset
        return coefficients

    @staticmethod
    def _uniform_samples(coefficients, count=4096):
        spectrum = np.zeros(count // 2 + 1, dtype=complex)
        spectrum[: len(coefficients)] = coefficients * count
        return np.fft.irfft(spectrum, n=count)

    def _lambda(self, radius):
        return (
            np.asarray(radius)[..., None]
            * np.sqrt(self.n * self.omega / self.parameters.kinematic_viscosity_mm2_s)
            * (-1 + 1j)
            / np.sqrt(2)
        )

    def _flow_coefficients(self, radius, center):
        lam = self._lambda(radius)
        j0 = jv(0, lam)
        mean_factor = 1 - 2 * jv(1, lam) / (lam * j0)
        center_factor = 1 - 1 / j0
        ratio = np.r_[0.5, mean_factor / center_factor]
        return np.pi * radius**2 * center * ratio / 1000

    def _residual(self, values):
        radius, duty = values
        coefficients = self._flow_coefficients(radius, self._center_coefficients(duty))
        q = self._uniform_samples(coefficients)
        stroke = 500 * self.parameters.period_s * np.mean(np.abs(q))
        return [
            stroke / self.parameters.stroke_volume_ul - 1,
            (60 * np.mean(q) - self.parameters.net_flow_ml_min) / 0.34,
        ]

    def _evaluate(self, coefficients, time):
        time = np.asarray(time)
        phase = np.exp(1j * time[..., None] * self.omega * self.n)
        return coefficients[0].real + 2 * np.real(phase @ coefficients[1:])

    def flow_ml_s(self, time):
        return self._evaluate(self.flow_coefficients, time)

    def center_velocity_cm_s(self, time):
        return self._evaluate(self.center_coefficients, time) / 10

    def velocity_coefficients(self, radius_mm, radial_fraction, flow_fraction=1.0):
        radius, eta, fraction = np.broadcast_arrays(
            radius_mm, radial_fraction, flow_fraction
        )
        if (
            np.any(radius <= 0)
            or np.any((eta < 0) | (eta > 1))
            or not np.all(np.isfinite(radius + eta + fraction))
        ):
            raise ValueError("Invalid tube radius or normalized radial coordinate.")
        lam = self._lambda(radius)
        j0 = jv(0, lam)
        mean_factor = 1 - 2 * jv(1, lam) / (lam * j0)
        profile = (1 - jv(0, lam * eta[..., None]) / j0) / mean_factor
        result = np.empty(radius.shape + (self.harmonics + 1,), dtype=complex)
        area = np.pi * radius**2
        result[..., 0] = (
            self.flow_coefficients[0] * 1000 / area * 2 * (1 - eta**2) * fraction
        )
        result[..., 1:] = (
            self.flow_coefficients[1:] * 1000 / area[..., None]
            * profile * fraction[..., None]
        )
        return result

    def report(self):
        q = self._uniform_samples(self.flow_coefficients)
        v = self._uniform_samples(self.center_coefficients) / 10
        return {
            "model": "reduced_order_circular_tube_Womersley",
            "patient_specific_CFD": False,
            "measured_clinical_flow": False,
            "input_parameters": asdict(self.parameters),
            "period_s": self.parameters.period_s,
            "computed_simulation": {
                "peak_forward_cm_s": float(v.max()),
                "peak_reverse_cm_s": float(v.min()),
                "stroke_volume_ul": float(
                    500 * self.parameters.period_s * np.mean(np.abs(q))
                ),
                "net_flow_ml_min": float(60 * q.mean()),
                "net_volume_ul_per_cycle": float(
                    1000 * self.parameters.period_s * q.mean()
                ),
                "effective_aqueduct_radius_mm": self.radius_mm,
                "radius_provenance": "calibrated_parameter_not_an_anatomical_measurement",
                "forward_duty": self.forward_duty,
            },
            "stroke_volume_definition": "0.5 * integral(abs(Q), one cardiac cycle)",
            "ecg_source": "synthetic_R_wave_timing_from_supplied_mean_heart_rate",
            "eeg_source": "synthetic_illustration_not_48h_recording",
            "glymphatic_clearance": "not_measured_not_inferred",
            "geometry": "illustrative_tube_network_not_segmented_from_patient",
            "limitations": [
                "Not a full 3D Navier-Stokes or fluid-structure interaction solver.",
                "Circular tubes approximate ventricular and subarachnoid spaces.",
                "Junction mixing, compliance and pressure inference are not modeled.",
                "Basal and cervical routes branch after the fourth ventricle.",
            ],
            "references": [
                "https://github.com/ChristofferGreen/FourFlow",
                "https://github.com/tomasvikner/CSF-Flow-4D",
                "https://github.com/hherlyng/lagrangian-csf-ventricles",
            ],
            "implementation": "independent_Python_no_reference_repository_code_copied",
        }


@dataclass
class Route:
    points: np.ndarray
    radius: np.ndarray
    fraction: np.ndarray
    distance: np.ndarray
    normal: np.ndarray
    binormal: np.ndarray


def build_routes(aqueduct_radius_mm):
    """Illustrative MNI-relative geometry; not a segmentation or registration."""
    shared = [
        (0, 0, 9), (0, -7, 7), (0, -12, 1), (0, -18, -5),
        (0, -23, -11), (0, -27, -20), (0, -32, -30), (0, -31, -42),
    ]
    shared_radii = [2.2, 1.8, aqueduct_radius_mm, aqueduct_radius_mm,
                    aqueduct_radius_mm, 3.0, 4.0, 4.0]
    routes = []
    for sign in (-1, 1):
        upstream = [
            (sign * 23, -43, 31), (sign * 20, -23, 36),
            (sign * 15, 2, 29), (sign * 7, 8, 17),
        ]
        for basal in (True, False):
            downstream = (
                [(0, -22, -43), (0, -10, -34), (0, 4, -26), (0, 7, -14)]
                if basal else
                [(0, -27, -51), (0, -22, -65), (0, -19, -83), (0, -17, -98)]
            )
            points = np.array(upstream + shared + downstream, dtype=float)
            radii = [5.0, 6.0, 4.0, 2.0] + shared_radii + (
                [4.0, 4.0, 3.0, 2.0] if basal else [3.5, 3.2, 3.0, 2.8]
            )
            fraction = np.r_[np.full(4, 0.5), np.ones(8), np.full(4, 0.5)]
            t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
            dense_t = np.linspace(0, t[-1], 2048)
            dense = PchipInterpolator(t, points)(dense_t)
            arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))]
            distance = np.linspace(0, arc[-1], 480)
            sample_t = np.interp(distance, arc, dense_t)
            sampled = PchipInterpolator(t, points)(sample_t)
            tangent = np.gradient(sampled, axis=0)
            tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
            normal = np.empty_like(tangent)
            reference = np.array([1.0, 0, 0])
            if abs(np.dot(reference, tangent[0])) > 0.9:
                reference = np.array([0.0, 1, 0])
            normal[0] = np.cross(tangent[0], reference)
            normal[0] /= np.linalg.norm(normal[0])
            for i in range(1, len(normal)):
                normal[i] = normal[i - 1] - np.dot(normal[i - 1], tangent[i]) * tangent[i]
                normal[i] /= np.linalg.norm(normal[i])
            routes.append(Route(
                sampled,
                PchipInterpolator(t, radii)(sample_t),
                np.interp(sample_t, t, fraction),
                distance,
                normal,
                np.cross(tangent, normal),
            ))
    return routes


class LagrangianParticles:
    def __init__(self, flow, count=1200, seed=42):
        if count < 4:
            raise ValueError("At least four particles are required.")
        self.flow = flow
        self.routes = build_routes(flow.radius_mm)
        self.count = count
        rng = np.random.default_rng(seed)
        self.route_ids = np.arange(count) % len(self.routes)
        self.eta = 0.93 * np.sqrt(rng.uniform(0.01, 1.0, count))
        self.theta = rng.uniform(0, 2 * np.pi, count)
        self.s = np.zeros(count)
        self.tables = []
        self.eta_grid = np.linspace(0, 1, 25)
        for route_id, route in enumerate(self.routes):
            selected = self.route_ids == route_id
            self.s[selected] = rng.uniform(0, route.distance[-1], selected.sum())
            self.tables.append(flow.velocity_coefficients(
                route.radius[:, None],
                self.eta_grid[None, :],
                route.fraction[:, None],
            ))
        self.time = 0.0
        self.last_reset = np.zeros(count, dtype=bool)

    def _velocity(self, s, time):
        result = np.empty(self.count)
        phase = np.exp(1j * self.flow.omega * self.flow.n * time)
        for i, route in enumerate(self.routes):
            selected = self.route_ids == i
            x = np.clip(s[selected] / route.distance[-1] * (len(route.distance) - 1),
                        0, len(route.distance) - 1.000001)
            y = self.eta[selected] * (len(self.eta_grid) - 1)
            ix, iy = x.astype(int), y.astype(int)
            fx, fy = (x - ix)[:, None], (y - iy)[:, None]
            table = self.tables[i]
            lower = table[ix, iy] * (1 - fy) + table[ix, iy + 1] * fy
            upper = table[ix + 1, iy] * (1 - fy) + table[ix + 1, iy + 1] * fy
            coefficients = lower * (1 - fx) + upper * fx
            result[selected] = coefficients[:, 0].real + 2 * np.real(
                coefficients[:, 1:] @ phase
            )
        return result

    def advance(self, dt):
        if not np.isfinite(dt) or dt <= 0:
            raise ValueError("Particle timestep must be finite and positive.")
        self.last_reset[:] = False
        steps = max(1, int(np.ceil(dt / 0.01)))
        h = dt / steps
        for _ in range(steps):
            v0 = self._velocity(self.s, self.time)
            vm = self._velocity(self.s + 0.5 * h * v0, self.time + 0.5 * h)
            self.s += h * vm
            for i, route in enumerate(self.routes):
                selected = self.route_ids == i
                escaped = selected & ((self.s < 0) | (self.s > route.distance[-1]))
                self.last_reset |= escaped
                self.s[escaped] %= route.distance[-1]
            self.time += h
        return self.positions()

    def positions(self):
        result = np.empty((self.count, 3))
        for i, route in enumerate(self.routes):
            selected = self.route_ids == i
            s = self.s[selected]
            center = np.column_stack([
                np.interp(s, route.distance, route.points[:, axis]) for axis in range(3)
            ])
            normal = np.column_stack([
                np.interp(s, route.distance, route.normal[:, axis]) for axis in range(3)
            ])
            binormal = np.column_stack([
                np.interp(s, route.distance, route.binormal[:, axis]) for axis in range(3)
            ])
            radial = np.interp(s, route.distance, route.radius) * self.eta[selected]
            result[selected] = center + radial[:, None] * (
                normal * np.cos(self.theta[selected, None])
                + binormal * np.sin(self.theta[selected, None])
            )
        return result
