from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_bearing_diagnosis_skill_documents_required_workflow() -> None:
    skill_path = ROOT / "skills" / "mechdiag-bearing-diagnosis" / "SKILL.md"

    content = skill_path.read_text(encoding="utf-8").lower()

    assert "phm_signal_processing" in content
    assert "bpfo" in content
    assert "bpfi" in content
    assert "bsf" in content
    assert "ftf" in content
    assert "max(freq_resolution * 2, target_frequency * 0.02)" in content
    assert "mcp_phm_signal_processing_signal_file_inspect" in content
    assert "mcp_phm_signal_processing_bearing_fault_frequency_lookup" in content
    assert "mcp_phm_signal_processing_time_frequency_features" in content
    assert "mcp_phm_signal_processing_spectrum_analysis" in content
    assert "mcp_phm_signal_processing_fast_kurtogram" in content
    assert "mcp_phm_signal_processing_envelope_spectrum_analysis" in content
    assert "缺少轴承几何/特征频率依据" in content
    assert "aliases" in content
    assert "bearing_model" in content
    assert "references/*.jsonl" in content or "references/" in content
