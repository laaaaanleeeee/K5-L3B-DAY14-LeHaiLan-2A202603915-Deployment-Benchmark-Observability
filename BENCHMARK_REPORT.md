# Benchmark & Observability Report — Day 14

> Copy file này thành `BENCHMARK_REPORT.md` trong repo của bạn và điền đầy đủ.
> Mọi con số phải lấy từ report JSON / CSV / screenshot thật, không ước lượng.

**Họ tên:** Lê Hải Lân
**Ngày chạy:** 26/11/2026
**Môi trường:** Windows 11 + WSL2 Ubuntu 26.04, Intel i5-11400H (12 luồng), WSL 7.6 GiB RAM, Python 3.11

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | Latency bình thường của mock khoảng 150–220 ms, 500 ms đủ dư cho dao động nhưng vẫn bắt được tình trạng quá tải |
| Error rate `/ask` | < 2 % | Mock cố ý lỗi khoảng 1% (`MOCK_ERROR_RATE`), vượt 2% là bất thường |
| Accuracy trên golden dataset | ≥ 85 % | Trùng ngưỡng của job CI, thấp hơn thì không cho merge |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.0 Metrics của agent (Exercise 7.1)

Mỗi loại một ví dụ, lấy từ `/metrics` của agent v2 sau lần eval cuối:

```
http_requests_total{method="POST",route="/ask",status="200"} 23.0     # Counter
http_requests_total{method="POST",route="/ask",status="503"} 1.0      # Counter
agent_in_flight_requests 0.0                                          # Gauge
agent_question_length_chars_bucket{le="50.0"} 17.0                    # Histogram (metric mới thêm)
agent_question_length_chars_count 24.0
agent_question_length_chars_sum 1101.0
```

**Vì sao label `route` dùng `route.path` thay cho URL thật:** nếu dùng `request.url.path`, bot quét hàng nghìn URL lạ (`/wp-admin`, `/.env`...) sẽ tạo hàng nghìn time series, làm Prometheus tốn RAM. Dùng route template và gom URL lạ vào `unmatched` thì số series không đổi.

### 2.1 Concurrency vs latency (agent v2)

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.69 | 190.1 | 219.9 | 1672.6 | 1.67% | PASS |
| 10 | 39.76 | 189.2 | 218.0 | 1707.9 | 1.33% | PASS |
| 50 | 115.72 | 197.0 | 242.1 | 1688.7 | 1.67% | PASS |
| 100 | 87.12 | 324.6 | 2767.9 | 3036.3 | 1.33% | FAIL |

**Nhận xét:** RPS có tăng tuyến tính theo concurrency không? Vì sao?

Không. Từ 1 lên 10 request song song, RPS tăng gần 8,5 lần (4.69 → 39.76) vì phần lớn thời gian là chờ LLM. Lên 50 chỉ tăng thêm khoảng 2,9 lần (115.72). Lên 100 thì RPS giảm còn 87.12 và p95 tăng vọt lên 2767.9 ms, vi phạm SLO: hệ thống đã quá điểm bão hoà. Nhiều khả năng nút thắt là một process agent (một event loop) chạy chung máy với công cụ tạo tải, nhưng tôi chưa đo CPU để khẳng định. Mỗi mức chỉ có 300 request nên số liệu ở mức cao còn dao động.

### 2.2 Tail latency

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 189.6 | 216.9 | 223.5 |
| 0.03 (mặc định) | 230.5 | 219.8 | 1689.7 |
| 0.1 | 336.2 | 1685.2 | 1711.8 |

**Nhận xét:** Chỉ số nào nhạy nhất với request chậm? Vì sao SLO không nên đặt theo average?

p99 nhạy nhất: chỉ cần 3% request chậm là p99 nhảy từ 223.5 lên 1689.7 ms, trong khi avg chỉ tăng 189.6 → 230.5 ms và p95 gần như không đổi. Khi tỉ lệ chậm lên 10% (hơn 5%), p95 cũng nhảy lên 1685.2 ms, còn avg mới là 336.2 ms. Average trộn request chậm vào số đông request nhanh nên che mất việc một phần người dùng phải chờ gần 2 giây. Vì vậy SLO đặt theo p95 hoặc p99.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 57.3 | 108.7 | 113.8 |
| Tổng cost (USD) | 0.000406 | 0.000756 | 0.000792 |
| Cost / câu đúng (USD) | 0.00040635 | 0.00003599 | 0.00003442 |
| Quality gate | FAIL | PASS (ngưỡng 80%) | PASS (ngưỡng 100%, không regression) |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| security-02 | token, hết hạn, chữ ký | Thêm tài liệu so sánh JWT với API key vào `KNOWLEDGE_BASE` (từ khoá `jwt`) |
| scaling-03 | cpu, memory, custom metrics | Thêm tài liệu về Kubernetes HPA (từ khoá `hpa`, `kubernetes`, `autoscal`) |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

v2 đúng hơn nhiều (4.3% → 91.3%) nhờ có retrieval, đổi lại dùng nhiều token hơn (57.3 → 108.7 token/câu), tổng cost cao hơn (0.000406 → 0.000756 USD) và p95 trong eval tăng (186.7 → 209.1 ms, mẫu chỉ 23 câu). Tính theo cost / câu đúng thì v2 rẻ hơn khoảng 11 lần, vì v1 tốn tiền cho gần như toàn câu trả lời sai. Do đó cost / câu đúng so sánh công bằng hơn cost / câu.

**Chặn merge bằng CI:** `.github/workflows/eval.yml` chạy agent v2 rồi chạy `run_eval.py --min-accuracy 0.85` trên mỗi pull request. Khi không đạt, `run_eval.py` trả exit code 1, job fail; bật branch protection yêu cầu job này phải xanh thì PR không merge được.

---

## 4. Observability stack (production)

### 4.0 Quan sát trên Grafana (Exercise 7.4)

Số đọc từ Prometheus cuối lần đo 3 instance.

1. **p95 và avg:** p95 khoảng 294 ms, avg khoảng 234 ms, p99 khoảng 1839 ms. avg và p95 khá gần nhau nhưng p99 cao gấp nhiều lần: chỉ một nhóm nhỏ request (mock cho khoảng 3% chậm) tạo đuôi dài. p95 trên Grafana cao hơn Locust (220 ms) vì `histogram_quantile` nội suy trong bucket 200–300 ms.
2. **Chia tải:** đều, ba instance nhận lần lượt 20,6 / 20,6 / 20,4 req/s.
3. **Input tokens/s lớn hơn output** (khoảng 4724 so với 2478): prompt gồm system prompt, tài liệu retrieval và câu hỏi, còn câu trả lời chỉ là đoạn tài liệu.
4. **`curl http://localhost:8080/metrics`** trả `404 Not Found`: Nginx chặn route này vì metrics lộ thông tin hệ thống; Prometheus scrape trực tiếp trong mạng nội bộ.

**Sửa lỗi trong stack:** ban đầu agent restart liên tục (`No module named 'uvicorn'`, Nginx trả 502) vì user `agent` có home `/app` trong khi thư viện được copy vào `/home/agent/.local`. Đã sửa `production/Dockerfile` thành `useradd ... -d /home/agent`.

### 4.1 Screenshot

- [x] Dashboard Grafana khi đang có tải (thấy rõ Golden Signals): `screenshots/grafana-dashboard.png`
- [x] Một trace chậm trong Jaeger (thấy span nào chiếm thời gian): `screenshots/jaeger-slow-trace.png`
- [x] Một trace lỗi trong Jaeger (có event `exception`): `screenshots/jaeger-error-trace.png`
- [x] Trang Alerts của Prometheus với ít nhất 1 alert đang **firing**: `screenshots/prometheus-alert-firing.png`

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` | 95 giây | Error rate |
| B | `MOCK_SLOW_RATE=0.3` (giữ nguyên lỗi của A) | `AgentHighLatencyP95` | 150 giây | Latency p50 / p95 / p99 |
| C | `LLM_MODEL=mock-llm-large` | Không thực hiện | | |
| D | `docker pause` 1 instance | Không thực hiện | | |
| E | `AGENT_VERSION=v1` | Không thực hiện | | |

**Phân tích thí nghiệm A và B** (tải nền 50 user, 3 instance; unit test `alert_rules_test.yml` đạt):

- Error rate đo được khoảng 21% (ngưỡng 5%). Thời gian 95 giây gồm lúc tạo lại container, lúc cửa sổ `rate(...[1m])` vượt ngưỡng và `for: 1m`.
- p95 lên khoảng 1,89 giây (ngưỡng 1 giây). Alert này lâu hơn (150 giây) chủ yếu vì `for: 2m`.
- `for` đánh đổi tốc độ phát hiện lấy việc tránh báo động giả do spike ngắn.
- Ảnh còn thấy `LLMCostBurnRateHigh` đang firing (khoảng 2,77 USD/giờ, ngưỡng 2). Tôi không đổi model hay giá; alert này đến từ lưu lượng của tải nền, không phải do thí nghiệm A hay B.
- Sau khi chụp, cấu hình được đưa về mặc định.

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

(Trả lời theo lý thuyết, tôi không chạy thí nghiệm này.) v1 vẫn trả 200 và còn nhanh hơn, nên metric về lỗi và latency không thấy gì. Phải đo chất lượng: chạy eval trên golden dataset trong CI trước khi deploy, chạy lại định kỳ trên bản đang chạy, theo dõi tỉ lệ retrieval có tài liệu và phản hồi của người dùng, rồi đặt alert trên các chỉ số đó.

### 4.3 Debug bằng trace

Chọn 1 trace chậm nhất bạn tìm được:

- `trace_id`: `0d4748e3f7d2849f3d32d65e6a39ba49`
- Tổng thời gian: 1787.8 ms
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (1695.7 ms, 95%); `agent.retrieve_context` chỉ 80.8 ms
- Dòng log tương ứng (grep theo `trace_id`):

```json
{"ts": "2026-11-26T10:09:35.921226+00:00", "level": "INFO", "service": "observable-agent", "instance": "73138610a316", "event": "llm_call", "trace_id": "0d4748e3f7d2849f3d32d65e6a39ba49", "span_id": "d2dafd40a8aa420a", "request_id": "efa60b972e49", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 95, "output_tokens": 55, "cost_usd": 4.7e-05, "llm_ms": 1694.8}
{"ts": "2026-11-26T10:09:35.921565+00:00", "level": "INFO", "service": "observable-agent", "instance": "73138610a316", "event": "http_request", "trace_id": "0d4748e3f7d2849f3d32d65e6a39ba49", "span_id": "d2dafd40a8aa420a", "request_id": "efa60b972e49", "method": "POST", "route": "/ask", "status": 200, "ms": 1787.4}
```

**Trace lỗi:** `trace_id` `64c993f350afd334ede152ddd54bc92c`, span `chat mock-llm-small` và `agent.run` có status lỗi kèm event `exception` (`LLMError`).

```json
{"ts": "2026-11-26T10:10:46.709819+00:00", "level": "INFO", "service": "observable-agent", "instance": "ee571aec3cb2", "event": "llm_error", "trace_id": "64c993f350afd334ede152ddd54bc92c", "span_id": "50f4188c55e80bac", "request_id": "67d11d4db456", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
{"ts": "2026-11-26T10:10:46.710123+00:00", "level": "INFO", "service": "observable-agent", "instance": "ee571aec3cb2", "event": "http_request", "trace_id": "64c993f350afd334ede152ddd54bc92c", "span_id": "50f4188c55e80bac", "request_id": "67d11d4db456", "method": "POST", "route": "/ask", "status": 503, "ms": 108.0}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 60.35 | 190 | 240 | 1700 | 80/7206 (1.11%) |
| 3 | 59.83 | 190 | 220 | 1700 | 85/7140 (1.19%) |

Số liệu lấy từ dòng `/ask` trong `scale_1_stats.csv` và `scale_3_stats.csv`.

**Giải thích kết quả:** Scale có cải thiện p95 không? Nút thắt nằm ở đâu?

Gần như không. p50 giữ nguyên (190 ms), RPS không tăng (60.35 → 59.83), p95 chỉ chênh 240 → 220 ms, nằm trong dao động đo. Nút thắt không phải số instance: mỗi user Locust nghỉ 0,5–2 giây giữa hai request nên 100 user chỉ tạo khoảng 60–66 req/s, mức mà một instance vẫn đáp ứng được. Latency chủ yếu là thời gian chờ LLM giả lập, thêm instance không làm LLM trả lời nhanh hơn. Muốn thấy lợi ích của scale cần tăng tải cho đến khi một instance (giới hạn 0,5 CPU) bão hoà. Lỗi khoảng 1% là do `MOCK_ERROR_RATE=0.01`.

**Lưu ý khi đo:** lệnh `docker compose run` cho Locust phải có `--no-deps`, nếu không Compose đưa số agent về 2 (`replicas` trong file) và cả hai lần đo đều chạy 2 instance. Lần đo đầu của tôi bị lỗi này nên đã bỏ.

---

## 6. Kết luận

- 3 điều bạn học được về benchmark & observability:
  1. Phải nhìn percentile: 3% request chậm làm p99 tăng từ 223,5 lên 1689,7 ms trong khi p95 gần như không đổi.
  2. Thêm instance không tự làm nhanh hơn: 1 và 3 instance cho cùng khoảng 60 req/s vì tải chưa đủ để một instance bão hoà.
  3. Metrics cho biết có vấn đề, trace cho biết bước nào (LLM chiếm khoảng 95% request chậm), log cùng `trace_id` cho biết chi tiết. Chất lượng câu trả lời phải đo riêng bằng eval.
- Nếu đưa agent này lên production thật, bạn sẽ thêm metric / alert nào nữa?

Accuracy của eval chạy định kỳ, tỉ lệ retrieval không tìm được tài liệu, latency và tỉ lệ lỗi của riêng LLM provider, tỉ lệ 429/402 (bị chặn do rate limit hoặc hết budget), tình trạng kết nối Redis. Alert cost nên đặt theo ngân sách ngày thay vì một ngưỡng USD/giờ cố định, và gắn Alertmanager để gửi thông báo.
