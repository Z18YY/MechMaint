from __future__ import annotations

import csv
import json
import math
import re
import struct
import uuid
import wave
import zlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

DEFAULT_TOP_N_PEAKS = 10
_EPS = 1e-12
_SKILL_BEARING_REFERENCES_DIR = "skills/mechdiag-bearing-diagnosis/references"
_DEFAULT_BEARING_REFERENCE_PATHS = (
    f"{_SKILL_BEARING_REFERENCES_DIR}/bearings.jsonl",
    "knowledge/reference/bearing_fault_frequencies.jsonl",
)


@dataclass(frozen=True)
class SignalData:
    path: Path
    rel_path: str
    values: np.ndarray
    sample_rate_hz: float
    channel: str
    start_s: float
    duration_s: float
    warnings: list[str]


def signal_file_inspect(
    *,
    path: str,
    sample_rate_hz: float | None = None,
    channel: str | int | None = None,
    start_s: float | None = None,
    duration_s: float | None = None,
    rpm: float | None = None,
    bearing_fault_frequencies: dict[str, float] | None = None,
    top_n_peaks: int = DEFAULT_TOP_N_PEAKS,
    plot: bool = True,
    workspace_root: str | None = None,
) -> str:
    del rpm, bearing_fault_frequencies, top_n_peaks, plot
    root = _root(workspace_root)
    resolved = _resolve_path(root, path)
    suffix = resolved.suffix.lower()
    warnings: list[str] = []
    if suffix == ".csv":
        matrix, channels = _read_csv_matrix(resolved)
        selected = _select_channel(matrix.shape[1], channel, [item["name"] for item in channels])
        file_sample_rate = None
        fmt = "csv"
    elif suffix == ".npy":
        matrix, channels = _read_npy_matrix(resolved)
        selected = _select_channel(matrix.shape[1], channel, None)
        file_sample_rate = None
        fmt = "npy"
    elif suffix == ".wav":
        matrix, file_sample_rate, channels = _read_wav_matrix(resolved)
        selected = _select_channel(matrix.shape[1], channel, None)
        fmt = "wav"
    else:
        raise ValueError("unsupported signal file format; expected CSV, NPY, or WAV")

    sr = float(sample_rate_hz or file_sample_rate or 0.0)
    if sr <= 0:
        warnings.append("sample_rate_hz is required to compute duration for CSV/NPY files")
    start = max(0.0, float(start_s or 0.0))
    total_samples = int(matrix.shape[0])
    start_idx = int(start * sr) if sr > 0 else 0
    stop_idx = total_samples if duration_s is None or sr <= 0 else start_idx + int(max(0.0, float(duration_s)) * sr)
    segment = matrix[start_idx:max(start_idx + 1, min(stop_idx, total_samples)), selected]
    quality = _quality_summary(segment)
    warnings.extend(_quality_warnings(quality))
    duration = float(total_samples / sr) if sr > 0 else None
    selected_name = channels[selected]["name"] if selected < len(channels) else f"ch{selected}"
    payload = {
        "ok": True,
        "message": "signal file inspection completed",
        "input": {
            "path": _relative_path(resolved, root),
            "sample_rate_hz": sr or None,
            "channel": selected_name,
            "start_s": start,
            "duration_s": float(segment.size / sr) if sr > 0 else None,
            "samples": int(segment.size),
        },
        "file": {
            "path": _relative_path(resolved, root),
            "format": fmt,
            "bytes": int(resolved.stat().st_size),
            "total_samples": total_samples,
            "channel_count": int(matrix.shape[1]),
            "sample_rate_hz": sr or None,
            "sample_rate_source": "argument" if sample_rate_hz else ("file" if file_sample_rate else None),
            "duration_s": duration,
        },
        "channels": channels,
        "selected_channel": {
            "index": selected,
            "name": selected_name,
        },
        "quality": quality,
        "features": {},
        "peaks": [],
        "matches": [],
        "artifacts": [],
        "warnings": warnings,
    }
    return json.dumps(payload, ensure_ascii=False)


def bearing_fault_frequency_lookup(
    *,
    bearing_model: str,
    rpm: float | None = None,
    manufacturer: str | None = None,
    reference_paths: list[str] | None = None,
    workspace_root: str | None = None,
) -> str:
    root = _root(workspace_root)
    model = str(bearing_model or "").strip()
    if not model:
        raise ValueError("bearing_model is required")
    paths = tuple(reference_paths or _discover_bearing_reference_paths(root))
    searched: list[str] = []
    for ref in paths:
        ref_path = _resolve_reference_path(root, ref)
        if ref_path is None:
            searched.append(str(ref))
            continue
        searched.append(_relative_path(ref_path, root))
        record = _find_bearing_record(ref_path, model, manufacturer)
        if record is None:
            continue
        orders = {
            str(name).lower(): float(value)
            for name, value in dict(record.get("orders", {})).items()
            if _to_float(str(value)) is not None
        }
        fr = float(rpm) / 60.0 if rpm is not None and float(rpm) > 0 else None
        frequencies = {name: float(order * fr) for name, order in orders.items()} if fr else {}
        warnings = [] if fr else ["rpm is required to compute fault frequencies in Hz"]
        return json.dumps({
            "ok": True,
            "message": "bearing fault frequency reference found",
            "found": True,
            "input": {
                "bearing_model": model,
                "manufacturer": manufacturer,
                "rpm": rpm,
            },
            "bearing_model": str(record.get("bearing_model", model)),
            "manufacturer": record.get("manufacturer"),
            "rotational_frequency_hz": fr,
            "orders": orders,
            "frequencies_hz": frequencies,
            "source": {
                "path": _relative_path(ref_path, root),
                "record_source": record.get("source", ""),
                "notes": record.get("notes", ""),
            },
            "searched": searched,
            "features": {},
            "peaks": [],
            "matches": [],
            "artifacts": [],
            "warnings": warnings,
        }, ensure_ascii=False)
    return json.dumps({
        "ok": True,
        "message": "bearing model not found in structured reference; use RAG before giving a definitive bearing-part diagnosis",
        "found": False,
        "input": {
            "bearing_model": model,
            "manufacturer": manufacturer,
            "rpm": rpm,
        },
        "bearing_model": model,
        "manufacturer": manufacturer,
        "rotational_frequency_hz": float(rpm) / 60.0 if rpm is not None and float(rpm) > 0 else None,
        "orders": {},
        "frequencies_hz": {},
        "source": {},
        "searched": searched,
        "features": {},
        "peaks": [],
        "matches": [],
        "artifacts": [],
        "warnings": ["缺少轴承几何/特征频率依据"],
    }, ensure_ascii=False)


def time_frequency_features(
    *,
    path: str,
    sample_rate_hz: float | None = None,
    channel: str | int | None = None,
    start_s: float | None = None,
    duration_s: float | None = None,
    rpm: float | None = None,
    bearing_fault_frequencies: dict[str, float] | None = None,
    top_n_peaks: int = DEFAULT_TOP_N_PEAKS,
    plot: bool = True,
    workspace_root: str | None = None,
) -> str:
    del rpm, bearing_fault_frequencies
    signal = load_signal(
        path=path,
        sample_rate_hz=sample_rate_hz,
        channel=channel,
        start_s=start_s,
        duration_s=duration_s,
        workspace_root=workspace_root,
    )
    freqs, spectrum = amplitude_spectrum(signal.values, signal.sample_rate_hz)
    peaks = find_peaks(freqs, spectrum, top_n=top_n_peaks, min_frequency_hz=0.0)
    features = compute_features(signal.values, signal.sample_rate_hz)
    artifacts = []
    if plot:
        run_dir = artifact_dir(signal.path, workspace_root=workspace_root)
        png = run_dir / "time_frequency_overview.png"
        write_line_plot_png(
            png,
            [
                ("time", np.arange(signal.values.size) / signal.sample_rate_hz, signal.values),
                ("spectrum", freqs, spectrum),
            ],
            title="Time / Frequency Overview",
        )
        artifacts.append(_artifact(png, workspace_root))
    return _json_result(
        message="time and frequency features computed",
        signal=signal,
        features=features,
        peaks=peaks,
        artifacts=artifacts,
    )


def spectrum_analysis(
    *,
    path: str,
    sample_rate_hz: float | None = None,
    channel: str | int | None = None,
    start_s: float | None = None,
    duration_s: float | None = None,
    rpm: float | None = None,
    bearing_model: str | None = None,
    bearing_reference_paths: list[str] | None = None,
    bearing_fault_frequencies: dict[str, float] | None = None,
    top_n_peaks: int = DEFAULT_TOP_N_PEAKS,
    plot: bool = True,
    workspace_root: str | None = None,
) -> str:
    fault_freqs, lookup_meta, lookup_warnings = _resolve_bearing_fault_frequencies(
        bearing_fault_frequencies=bearing_fault_frequencies,
        bearing_model=bearing_model,
        rpm=rpm,
        reference_paths=bearing_reference_paths,
        workspace_root=workspace_root,
    )
    signal = load_signal(
        path=path,
        sample_rate_hz=sample_rate_hz,
        channel=channel,
        start_s=start_s,
        duration_s=duration_s,
        workspace_root=workspace_root,
    )
    freqs, spectrum = amplitude_spectrum(signal.values, signal.sample_rate_hz)
    resolution = frequency_resolution(signal.values.size, signal.sample_rate_hz)
    peaks = find_peaks(freqs, spectrum, top_n=top_n_peaks, min_frequency_hz=resolution)
    matches = match_fault_frequencies(peaks, fault_freqs, resolution)
    markers = _rpm_markers(rpm)
    artifacts = []
    if plot:
        run_dir = artifact_dir(signal.path, workspace_root=workspace_root)
        png = run_dir / "spectrum.png"
        write_line_plot_png(
            png,
            [("spectrum", freqs, spectrum)],
            title="FFT Spectrum",
            markers=markers,
        )
        peaks_json = run_dir / "spectrum_peaks.json"
        peaks_json.write_text(json.dumps(peaks, ensure_ascii=False, indent=2), encoding="utf-8")
        artifacts.extend([_artifact(png, workspace_root), _artifact(peaks_json, workspace_root)])
    return _json_result(
        message="spectrum analysis completed",
        signal=signal,
        peaks=peaks,
        matches=matches,
        artifacts=artifacts,
        extra={
            "frequency_resolution_hz": resolution,
            "rpm_markers": markers,
            "bearing_fault_frequencies_hz": fault_freqs,
            "bearing_reference_lookup": lookup_meta,
        },
        additional_warnings=lookup_warnings,
    )


def envelope_spectrum_analysis(
    *,
    path: str,
    sample_rate_hz: float | None = None,
    channel: str | int | None = None,
    start_s: float | None = None,
    duration_s: float | None = None,
    rpm: float | None = None,
    bearing_model: str | None = None,
    bearing_reference_paths: list[str] | None = None,
    bearing_fault_frequencies: dict[str, float] | None = None,
    top_n_peaks: int = DEFAULT_TOP_N_PEAKS,
    plot: bool = True,
    workspace_root: str | None = None,
) -> str:
    fault_freqs, lookup_meta, lookup_warnings = _resolve_bearing_fault_frequencies(
        bearing_fault_frequencies=bearing_fault_frequencies,
        bearing_model=bearing_model,
        rpm=rpm,
        reference_paths=bearing_reference_paths,
        workspace_root=workspace_root,
    )
    signal = load_signal(
        path=path,
        sample_rate_hz=sample_rate_hz,
        channel=channel,
        start_s=start_s,
        duration_s=duration_s,
        workspace_root=workspace_root,
    )
    centered = signal.values - float(np.mean(signal.values))
    envelope = np.abs(analytic_signal(centered))
    freqs, spectrum = amplitude_spectrum(envelope - float(np.mean(envelope)), signal.sample_rate_hz)
    resolution = frequency_resolution(signal.values.size, signal.sample_rate_hz)
    peaks = find_peaks(freqs, spectrum, top_n=top_n_peaks, min_frequency_hz=resolution)
    matches = match_fault_frequencies(peaks, fault_freqs, resolution)
    artifacts = []
    if plot:
        run_dir = artifact_dir(signal.path, workspace_root=workspace_root)
        png = run_dir / "envelope_spectrum.png"
        write_line_plot_png(
            png,
            [("envelope spectrum", freqs, spectrum)],
            title="Hilbert Envelope Spectrum",
            markers=_rpm_markers(rpm),
        )
        peaks_json = run_dir / "envelope_spectrum_peaks.json"
        peaks_json.write_text(json.dumps(peaks, ensure_ascii=False, indent=2), encoding="utf-8")
        artifacts.extend([_artifact(png, workspace_root), _artifact(peaks_json, workspace_root)])
    return _json_result(
        message="Hilbert envelope spectrum completed",
        signal=signal,
        peaks=peaks,
        matches=matches,
        artifacts=artifacts,
        extra={
            "frequency_resolution_hz": resolution,
            "bearing_fault_frequencies_hz": fault_freqs,
            "bearing_reference_lookup": lookup_meta,
        },
        additional_warnings=lookup_warnings,
    )


def fast_kurtogram(
    *,
    path: str,
    sample_rate_hz: float | None = None,
    channel: str | int | None = None,
    start_s: float | None = None,
    duration_s: float | None = None,
    rpm: float | None = None,
    bearing_fault_frequencies: dict[str, float] | None = None,
    top_n_peaks: int = DEFAULT_TOP_N_PEAKS,
    plot: bool = True,
    workspace_root: str | None = None,
) -> str:
    del rpm, bearing_fault_frequencies, top_n_peaks
    signal = load_signal(
        path=path,
        sample_rate_hz=sample_rate_hz,
        channel=channel,
        start_s=start_s,
        duration_s=duration_s,
        workspace_root=workspace_root,
    )
    bands = kurtogram_bands(signal.values, signal.sample_rate_hz)
    best = max(bands, key=lambda item: item["kurtosis"]) if bands else {
        "level": 0,
        "low_hz": 0.0,
        "high_hz": signal.sample_rate_hz / 2.0,
        "center_hz": signal.sample_rate_hz / 4.0,
        "bandwidth_hz": signal.sample_rate_hz / 2.0,
        "kurtosis": 0.0,
    }
    artifacts = []
    if plot:
        run_dir = artifact_dir(signal.path, workspace_root=workspace_root)
        png = run_dir / "fast_kurtogram.png"
        write_heatmap_png(png, bands, title="Fast Kurtogram Band Scan")
        bands_json = run_dir / "fast_kurtogram_bands.json"
        bands_json.write_text(json.dumps(bands, ensure_ascii=False, indent=2), encoding="utf-8")
        artifacts.extend([_artifact(png, workspace_root), _artifact(bands_json, workspace_root)])
    return _json_result(
        message="fast kurtogram band scan completed",
        signal=signal,
        artifacts=artifacts,
        extra={
            "band": best,
            "bands_scanned": len(bands),
        },
    )


def load_signal(
    *,
    path: str,
    sample_rate_hz: float | None = None,
    channel: str | int | None = None,
    start_s: float | None = None,
    duration_s: float | None = None,
    workspace_root: str | None = None,
) -> SignalData:
    root = _root(workspace_root)
    resolved = _resolve_path(root, path)
    warnings: list[str] = []
    suffix = resolved.suffix.lower()
    if suffix == ".csv":
        values, channel_label = _read_csv(resolved, channel)
        sr = _require_sample_rate(sample_rate_hz, suffix)
    elif suffix == ".npy":
        values, channel_label = _read_npy(resolved, channel)
        sr = _require_sample_rate(sample_rate_hz, suffix)
    elif suffix == ".wav":
        values, file_sr, channel_label = _read_wav(resolved, channel)
        sr = float(sample_rate_hz or file_sr)
    else:
        raise ValueError("unsupported signal file format; expected CSV, NPY, or WAV")
    values = np.asarray(values, dtype=float)
    if np.count_nonzero(np.isfinite(values)) < 4:
        raise ValueError("signal is too short after parsing")
    start = max(0.0, float(start_s or 0.0))
    start_idx = int(start * sr)
    stop_idx = values.size if duration_s is None else start_idx + int(max(0.0, float(duration_s)) * sr)
    if start_idx >= values.size:
        raise ValueError("start_s is outside the signal duration")
    values = values[start_idx:max(start_idx + 1, min(stop_idx, values.size))]
    finite_idx = np.flatnonzero(np.isfinite(values))
    if finite_idx.size < 4:
        raise ValueError("selected signal segment is too short")
    # Dropping gaps would compress the time axis and shift every frequency, so
    # interpolate them. Edge gaps (e.g. padded CSV columns) are trimmed instead.
    first, last = int(finite_idx[0]), int(finite_idx[-1])
    start += first / sr
    values = np.interp(np.arange(first, last + 1), finite_idx, values[finite_idx])
    interpolated = values.size - finite_idx.size
    if interpolated:
        warnings.append(
            f"interpolated {interpolated} missing or non-finite samples "
            f"({interpolated / values.size:.1%} of the analyzed segment)"
        )
    if np.max(np.abs(values)) <= _EPS:
        warnings.append("signal amplitude is near zero")
    return SignalData(
        path=resolved,
        rel_path=_relative_path(resolved, root),
        values=values,
        sample_rate_hz=float(sr),
        channel=channel_label,
        start_s=start,
        duration_s=float(values.size / sr),
        warnings=warnings,
    )


def compute_features(values: np.ndarray, sample_rate_hz: float) -> dict[str, float]:
    x = np.asarray(values, dtype=float)
    abs_x = np.abs(x)
    rms = float(np.sqrt(np.mean(x**2)))
    mean = float(np.mean(x))
    std = float(np.std(x))
    peak = float(np.max(abs_x))
    mean_abs = float(np.mean(abs_x))
    sqrt_abs_mean = float(np.mean(np.sqrt(abs_x)))
    centered = x - mean
    freqs, spectrum = amplitude_spectrum(x, sample_rate_hz)
    power = np.asarray(spectrum, dtype=float) ** 2
    power_sum = float(np.sum(power))
    if power_sum <= _EPS:
        spectral_entropy = 0.0
        spectral_centroid = 0.0
    else:
        probs = power / power_sum
        nonzero = probs[probs > 0]
        spectral_entropy = float(-np.sum(nonzero * np.log2(nonzero)) / math.log2(max(len(probs), 2)))
        spectral_centroid = float(np.sum(freqs * power) / power_sum)
    if std <= _EPS:
        skewness = 0.0
        kurtosis = 0.0
    else:
        z = centered / std
        skewness = float(np.mean(z**3))
        kurtosis = float(np.mean(z**4))
    return {
        "mean": mean,
        "rms": rms,
        "peak": peak,
        "peak_to_peak": float(np.ptp(x)),
        "variance": float(np.var(x)),
        "skewness": skewness,
        "kurtosis": kurtosis,
        "clearance_factor": float(peak / (sqrt_abs_mean**2 + _EPS)),
        "shape_factor": float(rms / (mean_abs + _EPS)),
        "impulse_factor": float(peak / (mean_abs + _EPS)),
        "spectral_entropy": spectral_entropy,
        "spectral_centroid_hz": spectral_centroid,
    }


def amplitude_spectrum(values: np.ndarray, sample_rate_hz: float) -> tuple[np.ndarray, np.ndarray]:
    x = np.asarray(values, dtype=float)
    x = x - float(np.mean(x))
    window = np.hanning(x.size)
    coherent_gain = float(np.sum(window) / x.size) or 1.0
    fft = np.fft.rfft(x * window)
    freqs = np.fft.rfftfreq(x.size, d=1.0 / sample_rate_hz)
    amp = np.abs(fft) * 2.0 / (x.size * coherent_gain)
    if amp.size:
        amp[0] *= 0.5
    return freqs, amp


def analytic_signal(values: np.ndarray) -> np.ndarray:
    x = np.asarray(values, dtype=float)
    spectrum = np.fft.fft(x)
    h = np.zeros(x.size)
    if x.size % 2 == 0:
        h[0] = h[x.size // 2] = 1.0
        h[1:x.size // 2] = 2.0
    else:
        h[0] = 1.0
        h[1:(x.size + 1) // 2] = 2.0
    return np.fft.ifft(spectrum * h)


def find_peaks(
    freqs: np.ndarray,
    amplitudes: np.ndarray,
    *,
    top_n: int,
    min_frequency_hz: float = 0.0,
) -> list[dict[str, float]]:
    freqs = np.asarray(freqs, dtype=float)
    amps = np.asarray(amplitudes, dtype=float)
    if amps.size < 3:
        return []
    candidates = []
    for idx in range(1, amps.size - 1):
        if freqs[idx] < min_frequency_hz:
            continue
        if amps[idx] >= amps[idx - 1] and amps[idx] >= amps[idx + 1]:
            candidates.append((float(amps[idx]), float(freqs[idx]), idx))
    if not candidates:
        order = np.argsort(amps)[::-1][:top_n]
        candidates = [(float(amps[i]), float(freqs[i]), int(i)) for i in order if freqs[i] >= min_frequency_hz]
    candidates.sort(reverse=True)
    return [
        {
            "frequency_hz": freq,
            "amplitude": amp,
            "bin": float(idx),
        }
        for amp, freq, idx in candidates[: max(1, int(top_n or DEFAULT_TOP_N_PEAKS))]
    ]


def frequency_resolution(length: int, sample_rate_hz: float) -> float:
    return float(sample_rate_hz / max(int(length), 1))


def match_fault_frequencies(
    peaks: list[dict[str, float]],
    targets: dict[str, float],
    resolution_hz: float,
) -> list[dict[str, float | str | int]]:
    matches: list[dict[str, float | str | int]] = []
    for name, base in (targets or {}).items():
        try:
            base_freq = float(base)
        except (TypeError, ValueError):
            continue
        for harmonic in (1, 2, 3):
            target = base_freq * harmonic
            tolerance = max(float(resolution_hz) * 2.0, target * 0.02)
            best = min(peaks, key=lambda peak: abs(float(peak["frequency_hz"]) - target), default=None)
            if best is None:
                continue
            error = abs(float(best["frequency_hz"]) - target)
            if error <= tolerance:
                matches.append({
                    "name": str(name).upper(),
                    "harmonic": harmonic,
                    "target_hz": target,
                    "peak_hz": float(best["frequency_hz"]),
                    "error_hz": error,
                    "tolerance_hz": tolerance,
                    "amplitude": float(best["amplitude"]),
                })
    return matches


def kurtogram_bands(values: np.ndarray, sample_rate_hz: float, *, max_level: int = 5) -> list[dict[str, float | int]]:
    x = np.asarray(values, dtype=float) - float(np.mean(values))
    freqs = np.fft.rfftfreq(x.size, d=1.0 / sample_rate_hz)
    spectrum = np.fft.rfft(x)
    nyquist = sample_rate_hz / 2.0
    bands: list[dict[str, float | int]] = []
    for level in range(1, max_level + 1):
        count = 2**level
        width = nyquist / count
        for index in range(count):
            low = index * width
            high = (index + 1) * width
            mask = (freqs >= low) & (freqs < high)
            if int(mask.sum()) < 2:
                continue
            filtered_spec = np.zeros_like(spectrum)
            filtered_spec[mask] = spectrum[mask]
            band_signal = np.fft.irfft(filtered_spec, n=x.size)
            k = compute_features(band_signal, sample_rate_hz)["kurtosis"]
            bands.append({
                "level": level,
                "index": index,
                "low_hz": float(low),
                "high_hz": float(high),
                "center_hz": float((low + high) / 2.0),
                "bandwidth_hz": float(width),
                "kurtosis": float(k),
            })
    return bands


def artifact_dir(signal_path: Path, *, workspace_root: str | None = None) -> Path:
    root = _root(workspace_root)
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    run_id = f"{signal_path.stem}-{uuid.uuid4().hex[:8]}"
    target = root / "memory" / "artifacts" / "signal" / month / run_id
    target.mkdir(parents=True, exist_ok=True)
    return target


def write_line_plot_png(
    path: Path,
    series: list[tuple[str, np.ndarray, np.ndarray]],
    *,
    title: str,
    markers: list[dict[str, float | str]] | None = None,
    width: int = 900,
    height: int = 520,
) -> None:
    canvas = _white_canvas(width, height)
    margin_left, margin_top, margin_right, margin_bottom = 62, 40, 24, 50
    plot_w = width - margin_left - margin_right
    plot_h = height - margin_top - margin_bottom
    _draw_rect(canvas, width, margin_left, margin_top, margin_left + plot_w, margin_top + plot_h, (245, 247, 250))
    _draw_axes(canvas, width, margin_left, margin_top, plot_w, plot_h)
    colors = [(34, 94, 168), (180, 72, 46), (58, 136, 84)]
    for idx, (_, xs, ys) in enumerate(series):
        xs = np.asarray(xs, dtype=float)
        ys = np.asarray(ys, dtype=float)
        if xs.size == 0 or ys.size == 0:
            continue
        if xs.size > 2500:
            step = int(math.ceil(xs.size / 2500))
            xs = xs[::step]
            ys = ys[::step]
        x_min, x_max = float(np.min(xs)), float(np.max(xs))
        y_min, y_max = float(np.min(ys)), float(np.max(ys))
        if abs(y_max - y_min) <= _EPS:
            y_max = y_min + 1.0
        points = [
            (
                int(margin_left + (float(x) - x_min) / (x_max - x_min + _EPS) * plot_w),
                int(margin_top + plot_h - (float(y) - y_min) / (y_max - y_min + _EPS) * plot_h),
            )
            for x, y in zip(xs, ys, strict=False)
        ]
        _draw_polyline(canvas, width, points, colors[idx % len(colors)])
    if markers and series:
        xs = np.asarray(series[-1][1], dtype=float)
        if xs.size:
            x_min, x_max = float(np.min(xs)), float(np.max(xs))
            for marker in markers:
                freq = float(marker.get("frequency_hz", 0.0))
                if x_min <= freq <= x_max:
                    x = int(margin_left + (freq - x_min) / (x_max - x_min + _EPS) * plot_w)
                    _draw_line(canvas, width, x, margin_top, x, margin_top + plot_h, (150, 60, 60))
    _write_png(path, width, height, canvas)


def write_heatmap_png(
    path: Path,
    bands: list[dict[str, float | int]],
    *,
    title: str,
    width: int = 900,
    height: int = 520,
) -> None:
    del title
    canvas = _white_canvas(width, height)
    if not bands:
        _write_png(path, width, height, canvas)
        return
    max_level = max(int(item["level"]) for item in bands)
    max_count = 2**max_level
    values = np.array([float(item["kurtosis"]) for item in bands], dtype=float)
    v_min, v_max = float(np.min(values)), float(np.max(values))
    margin = 44
    cell_w = max(1, (width - margin * 2) // max_count)
    row_h = max(1, (height - margin * 2) // max_level)
    for item in bands:
        level = int(item["level"])
        index = int(item["index"])
        span = max_count // (2**level)
        x0 = margin + index * span * cell_w
        x1 = margin + (index + 1) * span * cell_w - 1
        y0 = margin + (level - 1) * row_h
        y1 = margin + level * row_h - 1
        color = _heat_color((float(item["kurtosis"]) - v_min) / (v_max - v_min + _EPS))
        _draw_rect(canvas, width, x0, y0, x1, y1, color)
    _write_png(path, width, height, canvas)


def _read_csv(path: Path, channel: str | int | None) -> tuple[np.ndarray, str]:
    matrix, channels = _read_csv_matrix(path)
    col = _select_channel(matrix.shape[1], channel, [item["name"] for item in channels])
    return matrix[:, col], channels[col]["name"]


def _read_csv_matrix(path: Path) -> tuple[np.ndarray, list[dict[str, str | int]]]:
    rows = list(csv.reader(path.read_text(encoding="utf-8-sig").splitlines()))
    if not rows:
        raise ValueError("CSV file is empty")
    header = rows[0]
    has_header = any(_to_float(cell) is None for cell in header)
    data_rows = rows[1:] if has_header else rows
    width = len(header) if has_header else max((len(row) for row in data_rows if row), default=0)
    if width <= 0:
        raise ValueError("CSV file has no numeric columns")
    parsed = []
    for row in data_rows:
        if not row:
            continue
        padded = list(row[:width]) + ["nan"] * max(0, width - len(row))
        parsed.append([
            float(cell) if _to_float(cell) is not None else float("nan")
            for cell in padded
        ])
    matrix = np.array(parsed, dtype=float)
    if matrix.ndim == 1:
        matrix = matrix.reshape(-1, 1)
    names = header[:width] if has_header else [f"ch{idx}" for idx in range(width)]
    channels = [{"index": idx, "name": str(names[idx] if idx < len(names) else f"ch{idx}")} for idx in range(width)]
    return matrix, channels


def _read_npy(path: Path, channel: str | int | None) -> tuple[np.ndarray, str]:
    matrix, _ = _read_npy_matrix(path)
    col = _select_channel(matrix.shape[1], channel, None)
    return matrix[:, col].astype(float), f"ch{col}"


def _read_npy_matrix(path: Path) -> tuple[np.ndarray, list[dict[str, str | int]]]:
    data = np.load(path)
    if data.ndim == 1:
        matrix = data.reshape(-1, 1).astype(float)
    elif data.ndim == 2:
        matrix = data.astype(float)
    else:
        raise ValueError("NPY signal must be a 1D or 2D array")
    channels = [{"index": idx, "name": f"ch{idx}"} for idx in range(matrix.shape[1])]
    return matrix, channels


def _read_wav(path: Path, channel: str | int | None) -> tuple[np.ndarray, float, str]:
    data, sample_rate, _channels = _read_wav_matrix(path)
    col = _select_channel(data.shape[1], channel, None)
    return data[:, col], sample_rate, f"ch{col}"


def _read_wav_matrix(path: Path) -> tuple[np.ndarray, float, list[dict[str, str | int]]]:
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        sample_rate = float(handle.getframerate())
        sample_width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if sample_width == 1:
        data = np.frombuffer(frames, dtype=np.uint8).astype(float) - 128.0
        scale = 128.0
    elif sample_width == 2:
        data = np.frombuffer(frames, dtype="<i2").astype(float)
        scale = 32768.0
    elif sample_width == 4:
        data = np.frombuffer(frames, dtype="<i4").astype(float)
        scale = 2147483648.0
    else:
        raise ValueError("unsupported WAV sample width")
    data = data.reshape(-1, channels) / scale
    channel_info = [{"index": idx, "name": f"ch{idx}"} for idx in range(channels)]
    return data, sample_rate, channel_info


def _quality_summary(values: np.ndarray) -> dict[str, float | int | bool | None]:
    x = np.asarray(values, dtype=float)
    finite = x[np.isfinite(x)]
    missing = int(x.size - finite.size)
    if finite.size == 0:
        return {
            "total_samples": int(x.size),
            "finite_samples": 0,
            "missing_or_nonfinite_samples": missing,
            "min": None,
            "max": None,
            "mean": None,
            "std": None,
            "near_zero": True,
            "possible_saturation": False,
        }
    max_abs = float(np.max(np.abs(finite)))
    near_limit_ratio = float(np.mean(np.abs(finite) >= max_abs * 0.999)) if max_abs > _EPS else 0.0
    return {
        "total_samples": int(x.size),
        "finite_samples": int(finite.size),
        "missing_or_nonfinite_samples": missing,
        "min": float(np.min(finite)),
        "max": float(np.max(finite)),
        "mean": float(np.mean(finite)),
        "std": float(np.std(finite)),
        "near_zero": bool(max_abs <= _EPS),
        "possible_saturation": bool(finite.size >= 16 and near_limit_ratio > 0.05),
    }


def _quality_warnings(quality: dict[str, float | int | bool | None]) -> list[str]:
    warnings = []
    if int(quality["missing_or_nonfinite_samples"] or 0) > 0:
        warnings.append("signal contains missing or non-finite samples")
    if quality.get("near_zero"):
        warnings.append("signal amplitude is near zero")
    if quality.get("possible_saturation"):
        warnings.append("signal may contain saturated samples")
    return warnings


def _resolve_reference_path(root: Path, value: str) -> Path | None:
    raw = Path(value).expanduser()
    path = raw if raw.is_absolute() else root / raw
    resolved = path.resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        return None
    return resolved if resolved.is_file() else None


def _discover_bearing_reference_paths(root: Path) -> tuple[str, ...]:
    paths: list[str] = []
    seen: set[str] = set()

    def add(rel: str) -> None:
        if rel not in seen:
            seen.add(rel)
            paths.append(rel)

    for rel in _DEFAULT_BEARING_REFERENCE_PATHS:
        if _resolve_reference_path(root, rel) is not None:
            add(rel)

    ref_dir = root / _SKILL_BEARING_REFERENCES_DIR
    if ref_dir.is_dir():
        for path in sorted(ref_dir.glob("*.jsonl")):
            add(_relative_path(path, root))

    if not paths:
        return _DEFAULT_BEARING_REFERENCE_PATHS
    return tuple(paths)


def _bearing_match_keys(model: str) -> set[str]:
    raw = str(model or "").strip().lower()
    if not raw:
        return set()
    compact = re.sub(r"[^a-z0-9]", "", raw)
    keys = {raw, compact}
    keys.update(re.findall(r"\d{3,5}", compact))
    return {item for item in keys if item}


def _record_match_keys(record: dict[str, Any]) -> set[str]:
    keys = _bearing_match_keys(str(record.get("bearing_model", "")))
    aliases = record.get("aliases")
    if isinstance(aliases, list):
        for alias in aliases:
            keys |= _bearing_match_keys(str(alias))
    return keys


def _find_bearing_record(path: Path, model: str, manufacturer: str | None) -> dict[str, Any] | None:
    target_keys = _bearing_match_keys(model)
    if not target_keys:
        return None
    target_manufacturer = manufacturer.strip().lower() if manufacturer else None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record.get("orders"), dict):
            continue
        if not (target_keys & _record_match_keys(record)):
            continue
        if target_manufacturer:
            record_manufacturer = str(record.get("manufacturer", "")).strip().lower()
            if record_manufacturer != target_manufacturer:
                continue
        return record
    return None


def _resolve_bearing_fault_frequencies(
    *,
    bearing_fault_frequencies: dict[str, float] | None,
    bearing_model: str | None,
    rpm: float | None,
    reference_paths: list[str] | None,
    workspace_root: str | None,
) -> tuple[dict[str, float], dict[str, Any] | None, list[str]]:
    if bearing_fault_frequencies:
        return dict(bearing_fault_frequencies), None, []
    model = str(bearing_model or "").strip()
    if not model:
        return {}, None, []
    payload = json.loads(
        bearing_fault_frequency_lookup(
            bearing_model=model,
            rpm=rpm,
            reference_paths=reference_paths,
            workspace_root=workspace_root,
        )
    )
    lookup_meta = {
        "found": bool(payload.get("found")),
        "bearing_model": payload.get("bearing_model"),
        "orders": payload.get("orders") or {},
        "frequencies_hz": payload.get("frequencies_hz") or {},
        "source": payload.get("source") or {},
        "searched": payload.get("searched") or [],
    }
    warnings: list[str] = []
    if payload.get("found"):
        return dict(payload.get("frequencies_hz") or {}), lookup_meta, warnings
    warnings.append(
        "bearing reference not found; fault-frequency peak matching skipped. "
        "Add the model to skills/mechdiag-bearing-diagnosis/references/*.jsonl or call bearing_fault_frequency_lookup first."
    )
    return {}, lookup_meta, warnings


def _select_channel(count: int, channel: str | int | None, header: list[str] | None) -> int:
    if channel is None or channel == "":
        return 0
    if isinstance(channel, int) or str(channel).isdigit():
        index = int(channel)
        if 0 <= index < count:
            return index
        raise ValueError(f"channel index out of range: {channel}")
    if header:
        lowered = [item.strip().lower() for item in header]
        target = str(channel).strip().lower()
        if target in lowered:
            return lowered.index(target)
    raise ValueError(f"channel not found: {channel}")


def _to_float(value: str) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _require_sample_rate(value: float | None, suffix: str) -> float:
    if value is None:
        raise ValueError(f"sample_rate_hz is required for {suffix} files")
    sample_rate = float(value)
    if sample_rate <= 0:
        raise ValueError("sample_rate_hz must be greater than 0")
    return sample_rate


def _root(workspace_root: str | None) -> Path:
    return Path(workspace_root or Path.cwd()).resolve()


def _resolve_path(root: Path, value: str) -> Path:
    raw = Path(value).expanduser()
    path = raw if raw.is_absolute() else root / raw
    resolved = path.resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"signal path outside workspace: {value}") from exc
    if not resolved.is_file():
        raise ValueError(f"signal file not found: {value}")
    return resolved


def _relative_path(path: Path, workspace_root: str | Path | None) -> str:
    root = _root(str(workspace_root) if workspace_root is not None else None)
    try:
        return path.resolve().relative_to(root).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _artifact(path: Path, workspace_root: str | None) -> dict[str, str]:
    return {"path": _relative_path(path, workspace_root), "kind": path.suffix.lower().lstrip(".")}


def _json_result(
    *,
    message: str,
    signal: SignalData,
    features: dict[str, float] | None = None,
    peaks: list[dict[str, float]] | None = None,
    matches: list[dict[str, Any]] | None = None,
    artifacts: list[dict[str, str]] | None = None,
    extra: dict[str, Any] | None = None,
    additional_warnings: list[str] | None = None,
) -> str:
    payload = {
        "ok": True,
        "message": message,
        "input": {
            "path": signal.rel_path,
            "sample_rate_hz": signal.sample_rate_hz,
            "channel": signal.channel,
            "start_s": signal.start_s,
            "duration_s": signal.duration_s,
            "samples": int(signal.values.size),
        },
        "features": features or {},
        "peaks": peaks or [],
        "matches": matches or [],
        "artifacts": artifacts or [],
        "warnings": list(signal.warnings) + list(additional_warnings or []),
    }
    if extra:
        payload.update(extra)
    return json.dumps(payload, ensure_ascii=False)


def _rpm_markers(rpm: float | None) -> list[dict[str, float | str]]:
    if rpm is None:
        return []
    fr = float(rpm) / 60.0
    if fr <= 0:
        return []
    return [
        {"label": f"{order}X", "frequency_hz": fr * order}
        for order in range(1, 4)
    ]


def _white_canvas(width: int, height: int) -> bytearray:
    return bytearray([255, 255, 255] * width * height)


def _set_px(canvas: bytearray, width: int, x: int, y: int, color: tuple[int, int, int]) -> None:
    if x < 0 or y < 0:
        return
    idx = (y * width + x) * 3
    if idx < 0 or idx + 2 >= len(canvas):
        return
    canvas[idx:idx + 3] = bytes(color)


def _draw_rect(canvas: bytearray, width: int, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int]) -> None:
    for y in range(max(0, y0), max(y0, y1) + 1):
        for x in range(max(0, x0), max(x0, x1) + 1):
            _set_px(canvas, width, x, y, color)


def _draw_line(canvas: bytearray, width: int, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int]) -> None:
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    x, y = x0, y0
    while True:
        _set_px(canvas, width, x, y, color)
        if x == x1 and y == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x += sx
        if e2 <= dx:
            err += dx
            y += sy


def _draw_polyline(canvas: bytearray, width: int, points: list[tuple[int, int]], color: tuple[int, int, int]) -> None:
    for first, second in zip(points, points[1:], strict=False):
        _draw_line(canvas, width, first[0], first[1], second[0], second[1], color)


def _draw_axes(canvas: bytearray, width: int, left: int, top: int, plot_w: int, plot_h: int) -> None:
    color = (80, 80, 80)
    _draw_line(canvas, width, left, top + plot_h, left + plot_w, top + plot_h, color)
    _draw_line(canvas, width, left, top, left, top + plot_h, color)


def _heat_color(value: float) -> tuple[int, int, int]:
    value = max(0.0, min(1.0, value))
    return (
        int(40 + 210 * value),
        int(80 + 100 * (1.0 - abs(value - 0.5) * 2.0)),
        int(180 * (1.0 - value)),
    )


def _write_png(path: Path, width: int, height: int, rgb: bytearray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = b"".join(
        b"\x00" + bytes(rgb[y * width * 3:(y + 1) * width * 3])
        for y in range(height)
    )
    png = b"\x89PNG\r\n\x1a\n"
    png += _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += _png_chunk(b"IDAT", zlib.compress(raw, level=6))
    png += _png_chunk(b"IEND", b"")
    path.write_bytes(png)


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )
