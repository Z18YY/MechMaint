from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from . import core

mcp = FastMCP("PHM_signal_processing")


@mcp.tool()
def signal_file_inspect(
    path: str,
    sample_rate_hz: float | None = None,
    channel: str | int | None = None,
    start_s: float | None = None,
    duration_s: float | None = None,
    rpm: float | None = None,
    bearing_fault_frequencies: dict[str, float] | None = None,
    top_n_peaks: int = core.DEFAULT_TOP_N_PEAKS,
    plot: bool = True,
) -> str:
    """Inspect signal file format, channels, duration, and basic data quality."""
    return core.signal_file_inspect(
        path=path,
        sample_rate_hz=sample_rate_hz,
        channel=channel,
        start_s=start_s,
        duration_s=duration_s,
        rpm=rpm,
        bearing_fault_frequencies=bearing_fault_frequencies,
        top_n_peaks=top_n_peaks,
        plot=plot,
    )


@mcp.tool()
def bearing_fault_frequency_lookup(
    bearing_model: str,
    rpm: float | None = None,
    manufacturer: str | None = None,
    reference_paths: list[str] | None = None,
) -> str:
    """Look up bearing BPFO/BPFI/BSF/FTF orders and compute Hz from rpm.

    When reference_paths is omitted, all *.jsonl files under
    skills/mechdiag-bearing-diagnosis/references/ are searched automatically.
    """
    return core.bearing_fault_frequency_lookup(
        bearing_model=bearing_model,
        rpm=rpm,
        manufacturer=manufacturer,
        reference_paths=reference_paths,
    )


@mcp.tool()
def time_frequency_features(
    path: str,
    sample_rate_hz: float | None = None,
    channel: str | int | None = None,
    start_s: float | None = None,
    duration_s: float | None = None,
    rpm: float | None = None,
    bearing_fault_frequencies: dict[str, float] | None = None,
    top_n_peaks: int = core.DEFAULT_TOP_N_PEAKS,
    plot: bool = True,
) -> str:
    """Compute time-domain and frequency-domain scalar features for a signal file."""
    return core.time_frequency_features(
        path=path,
        sample_rate_hz=sample_rate_hz,
        channel=channel,
        start_s=start_s,
        duration_s=duration_s,
        rpm=rpm,
        bearing_fault_frequencies=bearing_fault_frequencies,
        top_n_peaks=top_n_peaks,
        plot=plot,
    )


@mcp.tool()
def spectrum_analysis(
    path: str,
    sample_rate_hz: float | None = None,
    channel: str | int | None = None,
    start_s: float | None = None,
    duration_s: float | None = None,
    rpm: float | None = None,
    bearing_model: str | None = None,
    bearing_reference_paths: list[str] | None = None,
    bearing_fault_frequencies: dict[str, float] | None = None,
    top_n_peaks: int = core.DEFAULT_TOP_N_PEAKS,
    plot: bool = True,
) -> str:
    """Compute FFT amplitude spectrum, peaks, optional rpm markers, and plot artifacts.

    Pass bearing_model (and rpm) to auto-resolve fault frequencies from skill references
    when bearing_fault_frequencies is omitted.
    """
    return core.spectrum_analysis(
        path=path,
        sample_rate_hz=sample_rate_hz,
        channel=channel,
        start_s=start_s,
        duration_s=duration_s,
        rpm=rpm,
        bearing_model=bearing_model,
        bearing_reference_paths=bearing_reference_paths,
        bearing_fault_frequencies=bearing_fault_frequencies,
        top_n_peaks=top_n_peaks,
        plot=plot,
    )


@mcp.tool()
def envelope_spectrum_analysis(
    path: str,
    sample_rate_hz: float | None = None,
    channel: str | int | None = None,
    start_s: float | None = None,
    duration_s: float | None = None,
    rpm: float | None = None,
    bearing_model: str | None = None,
    bearing_reference_paths: list[str] | None = None,
    bearing_fault_frequencies: dict[str, float] | None = None,
    top_n_peaks: int = core.DEFAULT_TOP_N_PEAKS,
    plot: bool = True,
) -> str:
    """Compute Hilbert envelope spectrum without band-pass filtering.

    Pass bearing_model (and rpm) to auto-resolve fault frequencies from skill references
    when bearing_fault_frequencies is omitted.
    """
    return core.envelope_spectrum_analysis(
        path=path,
        sample_rate_hz=sample_rate_hz,
        channel=channel,
        start_s=start_s,
        duration_s=duration_s,
        rpm=rpm,
        bearing_model=bearing_model,
        bearing_reference_paths=bearing_reference_paths,
        bearing_fault_frequencies=bearing_fault_frequencies,
        top_n_peaks=top_n_peaks,
        plot=plot,
    )


@mcp.tool()
def fast_kurtogram(
    path: str,
    sample_rate_hz: float | None = None,
    channel: str | int | None = None,
    start_s: float | None = None,
    duration_s: float | None = None,
    rpm: float | None = None,
    bearing_fault_frequencies: dict[str, float] | None = None,
    top_n_peaks: int = core.DEFAULT_TOP_N_PEAKS,
    plot: bool = True,
) -> str:
    """Scan frequency bands by kurtosis and return a recommended impulsive band."""
    return core.fast_kurtogram(
        path=path,
        sample_rate_hz=sample_rate_hz,
        channel=channel,
        start_s=start_s,
        duration_s=duration_s,
        rpm=rpm,
        bearing_fault_frequencies=bearing_fault_frequencies,
        top_n_peaks=top_n_peaks,
        plot=plot,
    )


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
