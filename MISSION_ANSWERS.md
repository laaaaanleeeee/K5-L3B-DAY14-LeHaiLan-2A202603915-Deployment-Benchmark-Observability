# Day 14 Lab - Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found

Trong `01-localhost-vs-production/develop/app.py`:

1. **Hardcode secret** (dòng 17–18): API key và chuỗi kết nối database có mật khẩu nằm trong code, push lên Git là lộ.
2. **Không quản lý config** (dòng 21–22): `DEBUG`, `MAX_TOKENS` cố định, muốn đổi theo môi trường phải sửa code.
3. **Log bằng `print()` và in cả secret** (dòng 33–34, 38): không có level, khó lọc; API key bị ghi ra log.
4. **Không có health check** (dòng 42–43): nền tảng không biết agent còn sống để restart.
5. **Bind `localhost`** (dòng 51): chỉ nhận kết nối trong cùng máy, chạy trong container thì bên ngoài không gọi được.
6. **Port cố định 8000** (dòng 52): Railway/Render cấp port qua biến `PORT`.
7. **`reload=True`** (dòng 53): chế độ dev, tốn tài nguyên và không nên dùng ở production.
8. **Không có xử lý shutdown**: app không có bước dọn dẹp nào khi bị tắt.

### Exercise 1.2: Kết quả chạy bản develop

```
$ curl -i -X POST "http://localhost:8000/ask?question=Hello"
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:43:14 GMT
server: uvicorn
content-length: 95
content-type: application/json

{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

Agent trả lời được, nhưng chưa production-ready vì còn các vấn đề ở Exercise 1.1.

### Exercise 1.3: Comparison table

| Feature | Develop | Production | Why Important? |
|---------|---------|------------|----------------|
| Config | Hardcode trong `app.py` | Đọc từ env, gom ở `config.py` | Một code chạy được nhiều môi trường, đổi config không cần sửa code |
| Secrets | Nằm trong code, bị in ra log | Lấy từ env, không log secret | Tránh lộ key qua Git và log |
| Health check | Không có | `/health` (liveness) và `/ready` (readiness) | Nền tảng biết khi nào cần restart, khi nào được gửi traffic |
| Logging | `print()` | `logging`, sự kiện dạng JSON | Lọc và tìm kiếm được trong hệ thống log |
| Shutdown | Không xử lý | `lifespan` và handler `SIGTERM` | Request đang chạy được hoàn thành khi deploy hoặc restart |
| Host / Port | `localhost:8000` cố định | `0.0.0.0`, port từ `PORT` | Chạy được trong container và trên cloud |
| Reload | Luôn bật | Chỉ bật khi `DEBUG=true` | Không chạy chế độ dev ở production |

**Anti-pattern đã được sửa (ví dụ):** hardcode secret ở `develop/app.py` dòng 17 được thay bằng `os.getenv("OPENAI_API_KEY", "")` ở `production/config.py` dòng 27.

## Part 2: Docker

### Exercise 2.1: Dockerfile questions

(`02-docker/develop/Dockerfile`)

1. **Base image:** `python:3.11` (bản đầy đủ, dòng 8).
2. **Working directory:** `/app` (dòng 11).
3. **Vì sao `COPY requirements.txt` trước:** để tận dụng layer cache. Khi chỉ sửa code, layer `pip install` được dùng lại, không phải cài lại thư viện.
4. **`CMD` và `ENTRYPOINT`:** `CMD` là lệnh (hoặc tham số) mặc định, bị thay thế khi truyền lệnh khác sau `docker run <image>`. `ENTRYPOINT` là chương trình luôn được chạy, tham số của `docker run` được nối vào sau nó (muốn thay phải dùng `--entrypoint`).

### Exercise 2.2: Kết quả gọi container

```
$ docker run --rm -d -p 8000:8000 --name agent-dev my-agent:develop
$ curl -i -X POST "http://localhost:8000/ask?question=Hello"
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:47:16 GMT
server: uvicorn
content-length: 95

{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

### Exercise 2.3: Image size comparison

```
$ docker images my-agent
IMAGE               ID             DISK USAGE   CONTENT SIZE
my-agent:advanced   3304955a1b5f        240MB         57.4MB
my-agent:develop    51425c254edd       1.67GB          426MB
```

- Develop: 1670 MB (1.67 GB, cột DISK USAGE)
- Production: 240 MB
- Difference: nhỏ hơn khoảng 85.6% (theo CONTENT SIZE: 426 MB → 57.4 MB, khoảng 86.5%)

- **Stage 1 (builder):** cài `gcc`, `libpq-dev` và các thư viện Python vào `/root/.local`.
- **Stage 2 (runtime):** chỉ copy thư viện đã cài và source code, chạy bằng user non-root, có `HEALTHCHECK`.
- **Vì sao nhỏ hơn:** runtime dùng `python:3.11-slim` thay cho `python:3.11` đầy đủ (phần giảm chính), và công cụ build ở stage 1 không đi vào image cuối.

### Exercise 2.4: Docker Compose stack

```
client ──:80──> nginx ──> agent:8000 ──(REDIS_URL)──> redis:6379
                              └────────(QDRANT_URL)─> qdrant:6333
                 (mạng nội bộ "internal")
```

- **Services:** `nginx`, `agent`, `redis`, `qdrant`.
- **Giao tiếp:** qua mạng bridge `internal`, gọi nhau bằng tên service. Chỉ `nginx` mở cổng ra ngoài (80, 443).
- **Thứ tự khởi động:** `agent` chờ `redis` và `qdrant` healthy; `nginx` khởi động sau `agent`.
- **Nhận xét:** `main.py` của stack này chưa dùng Redis hay Qdrant, hai service chỉ được khai báo và truyền URL.

**Kết quả chạy và test qua Nginx:**

```
$ docker compose -p k5-day14-docker ps
SERVICE   IMAGE                   STATUS                    PORTS
agent     k5-day14-docker-agent   Up 27 seconds (healthy)   8000/tcp
nginx     nginx:alpine            Up 26 seconds             80->80/tcp, 443->443/tcp
qdrant    qdrant/qdrant:v1.9.0    Up 37 seconds (healthy)   6333-6334/tcp
redis     redis:7-alpine          Up 37 seconds (healthy)   6379/tcp

$ curl -i http://localhost/health
HTTP/1.1 200 OK
Server: nginx

{"status":"ok","uptime_seconds":34.2,"version":"2.0.0","timestamp":"2026-11-26T07:51:58.543815"}

$ curl -i -X POST http://localhost/ask -H "Content-Type: application/json" -d '{"question":"Explain microservices"}'
HTTP/1.1 200 OK
Server: nginx

{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

## Part 3: Cloud Deployment

### Exercise 3.1 / 3.2: Deployment

- Nền tảng: Railway (deploy `06-lab-complete/`, agent Part 6)
- URL: https://day14-agent-production-bd656d68.up.railway.app
- Kiểm tra: `/health` 200, `/ready` 200, `/ask` không key 401, `/ask` có key 200 (chi tiết trong `DEPLOYMENT.md`)
- Screenshot: [dashboard](screenshots/dashboard.png), [running](screenshots/running.png), [test](screenshots/test.png)
- Sự cố khi deploy: lần đầu chọn nhầm service Redis nên code bị deploy đè lên Redis; sau đó `REDIS_URL` bị đặt sai (chỉ 1 ký tự) làm agent sập lúc khởi động. Đã xoá và tạo lại Redis, đặt lại `REDIS_URL=${{Redis.REDIS_URL}}`.

### So sánh `railway.toml` và `render.yaml`

| Điểm khác | `railway.toml` | `render.yaml` | Vì sao |
|---|---|---|---|
| Phạm vi | Cấu hình build và deploy cho **một** service | Blueprint khai báo **cả hạ tầng**: web service và Redis (`keyvalue`) | Render dựng toàn bộ tài nguyên từ file; Railway tạo Redis trên dashboard hoặc CLI |
| Định dạng | TOML | YAML | Quy ước của từng nền tảng |
| Build | `builder = "DOCKERFILE"` | `runtime: docker`, kèm `dockerfilePath`, `dockerContext` | `render.yaml` nằm trong thư mục con nên phải chỉ rõ đường dẫn từ gốc repo |
| Health check | `healthcheckPath` | `healthCheckPath` | Cùng chức năng, khác cách viết hoa |
| Restart | `restartPolicyType`, `restartPolicyMaxRetries` | Không khai báo, nền tảng tự quản | |
| Biến môi trường | Không ghi trong file, đặt trên nền tảng | Khai báo trong `envVars`; secret dùng `generateValue: true` | Cả hai đều không đưa secret vào repo |
| Kết nối Redis | Đặt `REDIS_URL` bằng tay | `fromService` tự lấy connection string | |
| Cách deploy | `railway up` từ thư mục local | Kết nối repo GitHub rồi tạo Blueprint | |

### Exercise 3.3: Pipeline Cloud Run

`cloudbuild.yaml` chạy 4 bước nối tiếp nhau (`waitFor`), bước trước lỗi thì dừng:

1. **test:** cài thư viện và chạy `pytest`.
2. **build:** build Docker image, gắn tag theo `$COMMIT_SHA` và `latest`, dùng image cũ làm cache.
3. **push:** đẩy image lên Container Registry.
4. **deploy:** `gcloud run deploy` ở `asia-southeast1`, 1–10 instance, secret lấy từ Secret Manager.

`service.yaml` mô tả service dưới dạng khai báo: giới hạn CPU/RAM, concurrency 80, `startupProbe` gọi `/ready` và `livenessProbe` gọi `/health`.

## Part 4: API Security

### Exercise 4.1-4.3: Test results

**4.1 API key** (`04-api-gateway/develop/app.py`)

- Key được kiểm trong dependency `verify_api_key`, gắn vào `/ask`.
- Thiếu key trả 401, sai key trả 403.
- Đổi (rotate) key: đặt giá trị `AGENT_API_KEY` mới rồi khởi động lại app.

```
$ curl -i -X POST http://localhost:8000/ask ... (không có key)
HTTP/1.1 401 Unauthorized

$ curl -i -X POST http://localhost:8000/ask ... -H "X-API-Key: wrong"
HTTP/1.1 403 Forbidden

$ curl -i -X POST http://localhost:8000/ask ... -H "X-API-Key: <key>"
HTTP/1.1 200 OK
```

**4.2 JWT:** `POST /auth/token` đổi username/password lấy token (hết hạn sau 60 phút). Server kiểm chữ ký và lấy `sub`, `role` từ token, không cần tra database ở mỗi request.

**4.3 Rate limiting**

- Thuật toán: sliding window, lưu timestamp của từng user trong `deque` (trong RAM).
- Giới hạn: user 10 request/phút, admin 100 request/phút.
- Admin không bị bỏ giới hạn mà dùng limiter riêng có hạn mức cao hơn, chọn theo `role` trong token.

```
--- request 1
HTTP/1.1 200 OK
{... "usage":{"requests_remaining":9, ...}}
--- request 10
HTTP/1.1 200 OK
{... "usage":{"requests_remaining":0, ...}}
--- request 11
HTTP/1.1 429 Too Many Requests
retry-after: 59
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
--- request 12
HTTP/1.1 429 Too Many Requests
retry-after: 59
```

### Exercise 4.4: Cost guard implementation

Cách bản production làm (`cost_guard.py`):

1. Trước khi gọi LLM, `check_budget` kiểm tổng chi phí: vượt $10/ngày toàn hệ thống trả 503, vượt $1/ngày của một user trả 402.
2. Sau khi gọi, `record_usage` cộng số token và quy ra tiền.
3. Dùng tới 80% ngân sách thì ghi cảnh báo.

Output `/me/usage` sau 10 request:

```
{"user_id":"student","date":"2026-11-26","requests":10,"input_tokens":60,"output_tokens":300,"cost_usd":0.000189,"budget_usd":1.0,"budget_remaining_usd":0.999811,"budget_used_pct":0.0}
```

**Hạn chế:** dữ liệu nằm trong RAM nên mất khi restart và mỗi instance đếm riêng. Cách đúng cho production là lưu trong Redis, key theo user và kỳ (ví dụ `budget:<user>:<YYYY-MM>`), cộng bằng `INCRBYFLOAT` và đặt TTL để tự reset.

**Lỗi nhận thấy:** trong response của `/ask`, trường `budget_remaining_usd` thực ra là số tiền đã dùng (tăng dần), không phải số còn lại.

**Vì sao cần cả hai:** rate limit chặn gọi quá nhanh, cost guard chặn tiêu quá nhiều tiền (gọi chậm nhưng lâu vẫn có thể vượt ngân sách).

## Part 5: Scaling & Reliability

### Exercise 5.1-5.5: Implementation notes

**5.1 Health checks**

- `/health` (liveness): process còn sống không. Lỗi thì nền tảng restart container.
- `/ready` (readiness): có nhận traffic được không. Trả 503 thì chỉ ngừng chuyển request tới, không restart.

```
$ curl -i http://localhost:8000/health
HTTP/1.1 200 OK
{"status":"ok","uptime_seconds":13.2,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T08:00:35.924102+00:00","checks":{"memory":{"status":"ok","used_percent":11.6}}}

$ curl -i http://localhost:8000/ready
{"ready":true,"in_flight_requests":1}

$ curl -i -X POST "http://localhost:8000/ask?question=Hello"
HTTP/1.1 200 OK
```

**5.2 Graceful shutdown**

```
$ kill -TERM $PID; wait $PID; echo "exit code: $?"
exit code: 0

INFO:     Shutting down
INFO:     Waiting for application shutdown.
2026-11-26 08:01:18,805 INFO 🔄 Graceful shutdown initiated...
2026-11-26 08:01:18,806 INFO ✅ Shutdown complete
INFO:     Application shutdown complete.
INFO:     Finished server process [15015]
2026-11-26 08:01:18,806 INFO Received signal 15 — uvicorn will handle graceful shutdown
```

Process tắt theo đúng trình tự và thoát với exit code 0. Lần thử này gửi SIGTERM khi không còn request nào đang chạy, nên chưa kiểm chứng việc request dở dang được hoàn thành.

**5.3 Stateless:** history lưu trong Redis (`session:<id>`, TTL 3600 giây, tối đa 20 message) thay vì trong RAM, nên instance nào cũng đọc được. State trong RAM sẽ hỏng khi chạy nhiều instance vì mỗi instance có bộ nhớ riêng.

**5.4 Load balancing** (`--scale agent=3`, Nginx cổng 8080)

```
SERVICE   STATUS                  PORTS
agent-1   Up 49 seconds (healthy) 8000/tcp
agent-2   Up 49 seconds (healthy) 8000/tcp
agent-3   Up 49 seconds (healthy) 8000/tcp
nginx     Up 48 seconds           8080->80/tcp
redis     Up (healthy)            6379/tcp
```

**5.5 Test stateless** (`python test_stateless.py`)

```
Request 1: [instance-298b9b]
Request 2: [instance-5b5f76]
Request 3: [instance-374762]
Request 4: [instance-298b9b]
Request 5: [instance-5b5f76]
Total requests: 5
Instances used: {'instance-298b9b', 'instance-5b5f76', 'instance-374762'}
Total messages: 10
✅ Session history preserved across all instances via Redis!
```

5 request được chia cho 3 instance, history vẫn đủ 10 message vì nằm trong Redis.

**Thử tắt một instance** (`docker stop k5-day14-scaling-agent-1`, chạy lại script): request 1 và 2 được trả lời, request 3 bị treo và tôi dừng bằng Ctrl+C trước khi có kết quả. Nguyên nhân nhiều khả năng (chưa kiểm chứng bằng log): `nginx.conf` chỉ phân giải tên `agent` lúc khởi động nên vẫn gửi tới IP của container đã tắt và chờ tới hết timeout kết nối. Cách khắc phục có thể là đặt `proxy_connect_timeout` ngắn hơn.

## Part 6: Output `check_production_ready.py`

```
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
```

Image build ra: 273 MB. `docker stop`: exit code 0, 0.5s.

## AI log

| Hỏi gì | Nhận gì | Tự sửa và tự kiểm tra thế nào |
|--------|---------|-------------------------------|
| Nhờ Claude Code tóm tắt yêu cầu lab, lập checklist theo checkpoint | Bản tóm tắt và checklist CP0–CP8 | Làm lần lượt theo từng checkpoint trong checklist. |
| Nhờ Claude Code hoàn thành CP0 (setup môi trường) | Kiểm tra Docker, WSL2, repo; tạo khung file này; hướng dẫn lệnh cài Python 3.11 trong WSL | Tự cài uv và Python 3.11, bật Docker trong WSL; chạy `python --version`, `os.name`, `docker compose version`, `hello-world`, đều đạt. |
| Nhờ Claude Code viết phần Part 1 từ code và output curl của tôi | Danh sách anti-pattern, bảng so sánh | Tự chạy bản develop và gọi `curl`, nhận 200. |
| Nhờ Claude Code viết phần Part 2 từ Dockerfile, Compose và output tôi chạy | Câu trả lời 2.1, so sánh kích thước, sơ đồ stack | Tự build hai image, đo bằng `docker images` (1.67 GB và 240 MB), chạy stack Compose và gọi `/health`, `/ask` qua Nginx, đều 200. |
| Nhờ Claude Code viết phần Part 4 từ code và output tôi chạy | Câu trả lời 4.1–4.4, giải thích cost guard | Tự chạy hai bản và gọi `curl`: 401 / 403 / 200, vòng lặp rate limit ra 429 từ request thứ 11. |
| Nhờ Claude Code viết phần Part 5 từ code và output tôi chạy | Câu trả lời 5.1–5.5, phân tích request bị treo | Tự chạy health/ready, gửi SIGTERM (exit code 0), scale 3 agent và chạy `test_stateless.py`; thử tắt một instance và thấy request bị treo. |
| Nhờ Claude Code viết TODO trong `06-lab-complete/` | Code trong `app/`, Dockerfile, Compose, railway.toml, render.yaml; Claude đã chạy script chấm (PASS 12/12) và thử lỗi input | Tự chạy lại `python check_production_ready.py` trong WSL: PASS 12/12, 43/43 check. |
| Nhờ Claude Code so sánh Railway/Render và mô tả pipeline Cloud Run | Bảng so sánh, mô tả Exercise 3.3 | Chưa tự kiểm chứng riêng; `render.yaml` chưa được deploy thử. |
| Nhờ Claude Code hướng dẫn deploy Railway và gỡ lỗi crash | Các bước CLI, nguyên nhân lỗi `REDIS_URL`, sửa `config.py` để `REDIS_URL` rỗng không làm sập app, viết `DEPLOYMENT.md` | Tự deploy bằng Railway CLI, xoá và tạo lại Redis, đặt lại `REDIS_URL`; chạy 4 lệnh tự kiểm trên URL public (200 / 200 / 401 / 200) và chụp ảnh. |
| Nhờ Claude Code chạy và viết Part 7 Bước 1 | Script chạy load test và eval, thêm 2 tài liệu vào `KNOWLEDGE_BASE`, metric `agent_question_length_chars`, job `eval.yml`, điền mục 1–3 của `BENCHMARK_REPORT.md` | Tự chạy hai script trên máy mình: load test 4 mức concurrency và 3 mức slow rate, eval v1 (1/23), v2 (21/23), sau khi sửa (23/23, quality gate PASS, exit code 0). |
| Nhờ Claude Code hướng dẫn và viết Part 7 Bước 2 | Sửa lỗi `production/Dockerfile`, phát hiện thiếu `--no-deps`, script đo thời gian alert, lấy trace và log từ Jaeger/Docker, điền mục 4–6 của `BENCHMARK_REPORT.md` | Tự bật stack, chạy Locust (đo lại khi sai số instance), chạy script alert và chụp 4 ảnh Grafana, Jaeger, Prometheus. |
