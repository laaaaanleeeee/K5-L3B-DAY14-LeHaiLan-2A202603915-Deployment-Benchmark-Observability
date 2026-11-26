# Deployment Information

## Public URL

https://day14-agent-production-bd656d68.up.railway.app

## Platform

Railway. Deploy thư mục `06-lab-complete/` bằng `railway up`, build từ `Dockerfile` theo `railway.toml`.

Project gồm hai service:

- `day14-agent`: agent (FastAPI)
- `Redis`: lưu state của rate limit và cost guard

## Test Commands

```bash
BASE=https://day14-agent-production-bd656d68.up.railway.app
read -rsp "API key: " AGENT_API_KEY; echo

curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"     # 200
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"      # 200
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -d '{"question":"Hello"}'   # 401
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" -d '{"question":"Hello"}'   # 200
```

### Kết quả

| Lệnh | Mong đợi | Thực tế |
|------|----------|---------|
| `GET /health` | 200 | 200 `{"status":"ok"}` |
| `GET /ready` | 200 | 200 `{"status":"ready","redis":true}` |
| `POST /ask` không key | 401 | 401 `{"detail":"Invalid or missing API key"}` |
| `POST /ask` có key | 200 | 200 |

## Environment Variables Set

Đặt trong tab Variables của service `day14-agent`, không ghi trong code:

| Biến | Giá trị |
|------|---------|
| `AGENT_API_KEY` | secret, không công bố |
| `REDIS_URL` | `${{Redis.REDIS_URL}}` (Railway tự thay bằng địa chỉ Redis nội bộ) |
| `ENVIRONMENT` | `production` |
| `RATE_LIMIT_PER_MINUTE` | `10` |
| `DAILY_BUDGET_USD` | `1.0` |
| `MONTHLY_BUDGET_USD` | `10.0` |
| `PORT` | Railway tự cấp |

## Screenshots

- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
