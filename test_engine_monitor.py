"""监测页四项新增指标自测：KV/抢占、专家分层+RAM/SSD+PCIe、TTFT/排队/完成原因、加载状态机。"""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from _paths import SRC
sys.path.insert(0, str(SRC))
from launcher import telemetry as tm  # noqa: E402

PASS = 0


def check(cond, msg):
    global PASS
    if not cond:
        raise AssertionError(msg)
    PASS += 1
    print("PASS:", msg)


PROM_FULL = """# HELP basalt_kv_refused_total KV refusals
# TYPE basalt_kv_refused_total counter
basalt_kv_refused_total{model_name="Qwen4",reason="admit"} 2
basalt_kv_refused_total{model_name="Qwen4",reason="grow"} 3
# TYPE basalt_requests_preempted gauge
basalt_requests_preempted{model_name="Qwen4"} 1
basalt_preemptions_total{model_name="Qwen4"} 5
basalt_preemption_seconds_total{model_name="Qwen4"} 7.5
basalt_kv_cache_used_tokens{model_name="Qwen4"} 50000
basalt_kv_cache_capacity_tokens{model_name="Qwen4"} 200000
basalt_kv_cache_used_tokens_peak{model_name="Qwen4"} 80000
basalt_expert_lookups_total{model_name="Qwen4",tier="vram"} 800
basalt_expert_lookups_total{model_name="Qwen4",tier="peer"} 100
basalt_expert_lookups_total{model_name="Qwen4",tier="ram"} 50
basalt_expert_lookups_total{model_name="Qwen4",tier="ssd"} 50
basalt_requests_finished_total{model_name="Qwen4",finished_reason="stop"} 7
basalt_requests_finished_total{model_name="Qwen4",finished_reason="length"} 2
basalt_requests_finished_total{model_name="Qwen4",finished_reason="error"} 1
basalt_ram_experts_bytes{model_name="Qwen4"} 2147483648
basalt_experts{model_name="Qwen4"} 1000
basalt_experts_spilled{model_name="Qwen4"} 150
basalt_experts_spilled_bytes{model_name="Qwen4"} 157286400
basalt_model_state{model_name="Qwen4",state="generating"} 1
basalt_model_state{model_name="Qwen4",state="idle"} 0
basalt_decode_tokens_per_second{model_name="Qwen4"} 88.5
basalt_prefill_tokens_per_second{model_name="Qwen4"} 1200.0
basalt_requests_running{model_name="Qwen4"} 1
basalt_requests_waiting{model_name="Qwen4"} 2
basalt_generation_tokens_total{model_name="Qwen4"} 1234
basalt_draft_tokens_total{model_name="Qwen4"} 10
basalt_draft_tokens_accepted_total{model_name="Qwen4"} 8
basalt_prefix_cache_query_tokens_total{model_name="Qwen4"} 100
basalt_prefix_cache_hit_tokens_total{model_name="Qwen4"} 60
basalt_time_to_first_token_seconds_bucket{model_name="Qwen4",le="0.1"} 1
basalt_time_to_first_token_seconds_bucket{model_name="Qwen4",le="0.5"} 8
basalt_time_to_first_token_seconds_bucket{model_name="Qwen4",le="1.0"} 9
basalt_time_to_first_token_seconds_bucket{model_name="Qwen4",le="+Inf"} 10
basalt_time_to_first_token_seconds_sum{model_name="Qwen4"} 6.5
basalt_time_to_first_token_seconds_count{model_name="Qwen4"} 10
basalt_request_queue_time_seconds_bucket{model_name="Qwen4",le="0.01"} 1
basalt_request_queue_time_seconds_bucket{model_name="Qwen4",le="0.1"} 5
basalt_request_queue_time_seconds_bucket{model_name="Qwen4",le="0.5"} 9
basalt_request_queue_time_seconds_bucket{model_name="Qwen4",le="1.0"} 10
basalt_request_queue_time_seconds_bucket{model_name="Qwen4",le="+Inf"} 10
basalt_request_queue_time_seconds_sum{model_name="Qwen4"} 2.0
basalt_request_queue_time_seconds_count{model_name="Qwen4"} 10
basalt_request_duration_seconds_sum{model_name="Qwen4"} 55
basalt_request_duration_seconds_count{model_name="Qwen4"} 10
"""

STATUS_FULL = {
    "service": "basalt", "model": "Qwen4-35B-A3B", "loaded": True, "loading": False, "asleep": False,
    "load": None, "max_context": 131072, "uptime_s": 321,
    "context": {"max_positions": 131072, "elastic_kv_ceiling": 200000},
    "concurrency": {"serving": 4, "requested": 4, "running": 1, "queued": 1, "preempted": 1, "preemptions": 5},
    "activity": {"requests": 10, "in_flight": 1, "last_request_at": 1700000000},
    "machine": {"ram": {"used_gib": 20.0, "total_gib": 63.9}},
}

METRICS_JSON = {
    "engine": {"model": "Qwen4-35B-A3B", "max_context": 131072, "expert_slots": 800, "expert_total": 1000,
               "spill": {"experts": 150, "bytes": 157286400}, "ram_experts_mib": 2048,
               "resident_budget_requested_bytes": 4294967296},
    "live": {"state": "generating", "phase": "thinking", "tok_s": 88.5, "prefill_tok_s_mean": 1200.0,
             "load": {"kind": "weights", "percent": 42, "gib": 3.5}, "queued": 1,
             "slots": {"total": 4, "active": 1, "queue_depth": 1},
             "queue": [{"api": "/v1/chat/completions", "model": "Qwen4-35B-A3B", "prompt_tokens": 100, "waited_s": 2.5}],
             "kv": {"used_tokens": 50000, "capacity_tokens": 200000}, "preempted": 1},
    "totals": {"since": 1700000000, "requests": 10, "prompt": 1000, "reused": 400, "written": 1234},
    "requests": [
        {"id": "r_0010", "time": 1700000000, "duration_s": 5.2, "finish": "stop", "prompt_tokens": 100,
         "output_tokens": 50, "decode_tok_s": 88.5, "prompt_ms": 40, "hit_rate": 0.8, "pcie_share": 0.15,
         "ssd_share": 0.03, "ttft_s": 0.42, "drafts_offered": 4, "drafts_accepted": 3},
        {"id": "r_0009", "time": 1699999990, "duration_s": 3.0, "finish": "length", "prompt_tokens": 80,
         "output_tokens": 20, "decode_tok_s": 70.0, "prompt_ms": 30, "hit_rate": 0.7, "pcie_share": 0.2,
         "ssd_share": 0.05, "ttft_s": 0.55, "drafts_offered": 2, "drafts_accepted": 1},
    ],
    "experts_map": {"kind": "routed", "total": 1000, "window_s": 1,
                    "tier": [0, 0, 0, 0, 0, 0, 1, 1, 2, 3], "routed": [0] * 10, "recent": [0] * 10},
    "hardware": {"gpus": [{"index": 0, "name": "RTX 4070 Ti Super", "pcie_rx_mb": 12.5, "pcie_tx_mb": 1.25,
                            "h2d_gbps": 22.4, "expert_slots": 800,
                            "vram_parts": {"experts": 9000000000, "kv": 1073741824, "other": 1000000000}}],
                 "ram_parts": {"experts": 2147483648, "page_cache": 100, "other": 200}},
    "hardware_static": {"gpus": [{"name": "RTX 4070 Ti Super"}], "cpu_name": "i5-12600KF"},
    "history": {"tok_s": [80, 88.5], "prefill_tok_s_mean": [1000, 1200],
                "gpus": [{"pcie_rx_mb": [1, 12.5], "pcie_tx_mb": [0.1, 1.25]}]},
    "gaps": None, "best": {}, "conversation": {}, "started": 1699999000,
}


class Handler(BaseHTTPRequestHandler):
    mode = "full"
    prom_ok = True

    def log_message(self, *args):
        return

    def _send(self, code, body, ctype="application/json"):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path)
        if path.path == "/v1/status":
            if self.mode == "prom":
                self._send(200, json.dumps({"model": "Qwen4-35B-A3B", "loaded": True, "loading": False,
                                            "asleep": False, "max_context": 131072, "uptime_s": 99,
                                            "concurrency": {"preempted": 1, "preemptions": 5}}))
            else:
                self._send(200, json.dumps(STATUS_FULL))
            return
        if path.path == "/metrics":
            fmt = "prometheus" if "format=prometheus" in path.query else ""
            if fmt and not self.prom_ok:
                self._send(404, "not found", "text/plain")
                return
            if fmt == "prometheus" or self.mode == "prom":
                self._send(200, PROM_FULL, "text/plain; version=0.0.4")
            else:
                self._send(200, json.dumps(METRICS_JSON))
            return
        self._send(404, "not found", "text/plain")


def start_server(mode="full", prom_ok=True):
    cls = type("H", (Handler,), {"mode": mode, "prom_ok": prom_ok})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), cls)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def main():
    # 1) Prometheus 解析保留标签，同时求和口径保留
    parsed = tm._parse_prometheus(PROM_FULL)
    ref = [s for s in parsed["series"] if s[0] == "basalt_kv_refused_total"]
    check(len(ref) == 2 and {s[1]["reason"] for s in ref} == {"admit", "grow"},
          "_parse_prometheus 保留同名指标的 reason 标签")
    check(parsed["sums"]["basalt_kv_refused_total"] == 5.0, "同名 counter 求和口径保留")
    check("basalt_time_to_first_token_seconds_bucket" not in parsed["sums"]
          and any(s[0].endswith("_bucket") for s in parsed["series"]),
          "直方图 bucket 不进 sums 但完整保留在 series")

    # 2) JSON + Prometheus 全量
    srv, base = start_server("full", True)
    try:
        res = tm.engine_metrics(base)
    finally:
        srv.shutdown(); srv.server_close()
    m = res["metrics"]
    check(res["ok"] is True and m["state"] == "generating" and m["phase"] == "thinking",
          "JSON+Prom：状态机识别 generating / phase=thinking")
    check(m["load"] == {"kind": "weights", "percent": 42.0, "gib": 3.5}, "加载进度解析 percent/gib")

    kv = m["kv"]
    check(kv["used_tokens"] == 50000 and kv["capacity_tokens"] == 200000 and kv["fill_pct"] == 25.0,
          "KV 已用/容量/占用率正确")
    check(kv["used_peak_tokens"] == 80000, "KV 峰值来自 basalt_kv_cache_used_tokens_peak")
    check(kv["refused_admit"] == 2 and kv["refused_grow"] == 3 and kv["refused_total"] == 5,
          "KV 拒绝按 admit/grow 分开计数并汇总")
    check(kv["preempted_now"] == 1 and kv["preemptions_total"] == 5 and kv["preemption_seconds"] == 7.5,
          "抢占当前/累计次数/耗时正确")
    check(kv["gpu_kv_bytes"] == 1073741824, "KV 显存字节来自 hardware.gpus[].vram_parts.kv")

    ex = m["experts"]
    check(ex["lookups"] == {"vram": 800, "peer": 100, "ram": 50, "ssd": 50} and ex["lookup_total"] == 1000,
          "专家累计查询按四层分开统计")
    check(ex["lookup_pct"] == {"vram": 80.0, "peer": 10.0, "ram": 5.0, "ssd": 5.0},
          "专家查询四层占比正确")
    check(ex["map_counts"] == [6, 2, 1, 1] and ex["map_sampled"] == 10 and ex["map_total"] == 1000,
          "专家驻留采样统计（显存/Peer/内存/SSD）")
    check(ex["ram_experts_bytes"] == 2147483648 and ex["budget_bytes"] == 4294967296,
          "内存专家量与预算字节解析正确")
    check(ex["spill_experts"] == 150 and ex["spill_bytes"] == 157286400, "SSD 溢出专家数量/字节正确")
    check(ex["last_request"] == {"hit_pct": 80.0, "pcie_pct": 15.0, "ssd_pct": 3.0},
          "最近请求专家显存命中/PCIe/SSD 占比正确")
    check(len(ex["pcie"]) == 1 and ex["pcie"][0]["rx_mb_s"] == 12.5 and ex["pcie"][0]["tx_mb_s"] == 1.25
          and ex["pcie"][0]["h2d_gbps"] == 22.4 and ex["pcie"][0]["expert_slots"] == 800,
          "每卡 PCIe 实测 RX/TX 与 H2D 带宽解析正确")

    lat = m["latency"]
    check(lat["ttft_last_s"] == 0.42 and lat["ttft_source"] == "histogram" and lat["ttft_count"] == 10,
          "最近 TTFT 取最近请求，分位数来源为直方图")
    check(abs(lat["ttft_p50_s"] - 0.329) < 0.002 and lat["ttft_p95_s"] == 1.0,
          "TTFT 直方图 P50/P95 插值正确")
    check(lat["queue_p50_s"] == 0.1 and lat["queue_p95_s"] == 0.75 and lat["queue_count"] == 10,
          "排队等待直方图 P50/P95 正确")
    check(lat["queue_wait_now_s"] == 2.5, "当前排队最长等待解析正确")
    check(lat["finish_counts"] == {"stop": 7, "length": 2, "error": 1} and lat["finished_total"] == 10
          and lat["finish_source"] == "cumulative",
          "完成原因累计计数（stop/length/error）正确")
    check(lat["error_count"] == 1 and lat["error_rate_pct"] == 10.0
          and lat["length_count"] == 2 and lat["length_rate_pct"] == 20.0,
          "错误率与截断率计算正确")
    check(m["avg_latency_s"] == 5.5 and lat["duration_avg_s"] == 5.5,
          "平均请求耗时由 duration 直方图补充到引擎卡")
    check(m["expert_total"] == 1000 and m["expert_slots"] == 800, "专家总数/显存槽位保留")

    # 3) 仅 Prometheus（老版本引擎）路径
    srv, base = start_server("prom", True)
    try:
        res = tm.engine_metrics(base)
    finally:
        srv.shutdown(); srv.server_close()
    m = res["metrics"]
    check(res["ok"] is True and m["decode_tps"] == 88.5 and m["prefill_tps"] == 1200.0
          and m["running"] == 1 and m["waiting"] == 2,
          "Prom-only：基础速率与运行/排队解析正确")
    check(m["requests_total"] == 10 and m["gen_tokens_total"] == 1234
          and m["draft_ok"] == 8 and m["draft_total"] == 10 and m["prefix_hit"] == 60.0,
          "Prom-only：请求/tokens/草稿/前缀命中解析正确")
    check(m["state"] == "generating" and m["max_context"] == 131072,
          "Prom-only：模型状态与上下文上限解析正确")
    check(m["kv"]["used_tokens"] == 50000 and m["kv"]["capacity_tokens"] == 200000
          and m["kv"]["fill_pct"] == 25.0 and m["kv"]["refused_total"] == 5,
          "Prom-only：KV 与拒绝指标正常")
    check(m["experts"]["lookup_total"] == 1000 and m["experts"]["spill_experts"] == 150
          and m["experts"]["ram_experts_bytes"] == 2147483648 and m["experts"]["expert_total"] == 1000,
          "Prom-only：专家分层/RAM/SSD 指标正常")
    check(m["latency"]["ttft_p95_s"] == 1.0 and m["latency"]["queue_p95_s"] == 0.75
          and m["latency"]["error_rate_pct"] == 10.0,
          "Prom-only：延迟分位数与错误率正常")
    check(m["experts"]["last_request"]["hit_pct"] is None and m["experts"]["pcie"] == [],
          "Prom-only：缺少 JSON 时最近请求/PCIe 流量保持 None/空，不编造")

    # 4) 仅 JSON（无 Prometheus 端点）降级
    srv, base = start_server("full", False)
    try:
        res = tm.engine_metrics(base)
    finally:
        srv.shutdown(); srv.server_close()
    m = res["metrics"]
    kv = m["kv"]
    check(kv["fill_pct"] == 25.0 and kv["refused_total"] is None and kv["refused_admit"] is None,
          "JSON-only：KV 占用可用，拒绝计数未知为 None 而不是假 0")
    check(kv["preempted_now"] == 1 and kv["preemptions_total"] == 5,
          "JSON-only：抢占当前值来自 live，累计缺失时由 /v1/status concurrency 兜底")
    lat = m["latency"]
    check(lat["ttft_last_s"] == 0.42 and lat["ttft_p50_s"] == 0.42 and lat["ttft_p95_s"] == 0.55
          and lat["ttft_source"] == "recent",
          "JSON-only：TTFT 分位数按最近请求估算")
    check(lat["queue_p95_s"] is None and lat["finish_source"] == "recent"
          and lat["finish_counts"] == {"stop": 1, "length": 1}
          and lat["error_rate_pct"] == 0.0,
          "JSON-only：排队 P95 缺失为 None，完成原因按最近请求统计")
    check(m["experts"]["lookups"]["vram"] is None and m["experts"]["lookup_total"] is None
          and m["experts"]["map_counts"] == [6, 2, 1, 1],
          "JSON-only：分层累计未知为 None，专家驻留采样仍可用")
    check(m["experts"]["ram_experts_bytes"] == 2147483648 and m["experts"]["spill_experts"] == 150
          and len(m["experts"]["pcie"]) == 1,
          "JSON-only：RAM/SSD/PCIe 仍从 JSON 获取")

    # 5) 引擎不可达
    check(tm.engine_metrics("http://127.0.0.1:1")["ok"] is False, "引擎不可达返回 ok=False")

    print(f"ENGINE MONITOR TESTS PASSED ({PASS} checks)")


if __name__ == "__main__":
    main()
