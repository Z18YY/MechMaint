# PHM Signal Processing MCP

`PHM_signal_processing` 是仓库内置的 stdio MCP 服务，用于把常用振动信号处理算法暴露给 Agent。工具读取信号文件并返回结构化摘要，可按调用权限生成图表。

## 启动方式

```bash
python -m agent.mcp_servers.PHM_signal_processing.server
```

在本地 `mcp_config.json` 中注册示例：

```json
{
  "servers": {
    "PHM_signal_processing": {
      "transport": "stdio",
      "command": "python",
      "args": ["-m", "agent.mcp_servers.PHM_signal_processing.server"],
      "enabled": true,
      "tool_overrides": {
        "signal_file_inspect": {"read_only": true},
        "bearing_fault_frequency_lookup": {"read_only": true},
        "time_frequency_features": {"read_only": true},
        "spectrum_analysis": {"read_only": true},
        "envelope_spectrum_analysis": {"read_only": true},
        "fast_kurtogram": {"read_only": true}
      }
    }
  }
}
```

Agent 可见工具名会按现有 MCP adapter 变为：

- `mcp_PHM_signal_processing_signal_file_inspect`
- `mcp_PHM_signal_processing_bearing_fault_frequency_lookup`
- `mcp_PHM_signal_processing_time_frequency_features`
- `mcp_PHM_signal_processing_spectrum_analysis`
- `mcp_PHM_signal_processing_envelope_spectrum_analysis`
- `mcp_PHM_signal_processing_fast_kurtogram`

## Artifact 策略

按上面的示例注册为 `read_only: true` 后，Agent 调用会强制关闭绘图，子代理也使用同一规则。需要保存图表时，可由用户直接调用 MCP，或将对应工具配置为 `read_only: false`，在允许写入的权限模式下使用 `plot: true`。支持绘图的调用会在以下目录生成独立产物：

```text
memory/artifacts/signal/YYYY-MM/<signal-stem>-<run-id>/
```

典型文件包括：

- `overview.png`
- `spectrum.png`
- `envelope_spectrum.png`
- `kurtogram.png`
- `features.json`
- `peaks.json`
- `matches.json`

MCP 返回 JSON 中只包含可推理摘要、峰值、匹配结果、warning 和 artifact 相对路径。大数组不进入模型上下文；需要人工复核时查看 PNG/JSON artifact。

## 支持输入

- CSV：`sample_rate_hz` 必填，自动选择第一个数值列，或用 `channel` 指定列名/列号。
- NPY：`sample_rate_hz` 必填，支持一维数组或二维数组。
- WAV：可从文件读取采样率，支持常见 PCM 格式。

通用字段：

- `path`
- `sample_rate_hz`
- `channel`
- `start_s`
- `duration_s`
- `rpm`
- `bearing_fault_frequencies`
- `top_n_peaks`
- `plot`（仅对允许写入的调用开放）

## 轴承诊断配合

轴承诊断流程见 `skills/mechdiag-bearing-diagnosis/SKILL.md`。该 Skill 先用 `signal_file_inspect` 核对文件与数据质量，再用 `bearing_fault_frequency_lookup` 查询轴承 BPFO/BPFI/BSF/FTF order 并用转速计算 Hz，最后把目标频率传入 MCP 工具做峰值匹配。
