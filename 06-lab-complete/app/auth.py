"""
API Key authentication (tiêu chí 6).

Client gửi header X-API-Key; key phải trùng biến môi trường AGENT_API_KEY.
Thiếu hoặc sai key → HTTP 401.
"""
import hmac

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

from app.config import settings

# auto_error=False để tự trả 401 (mặc định FastAPI có thể trả 403)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_api_key(api_key: str | None = Security(api_key_header)) -> str:
    """Dependency cho FastAPI — dùng trong /ask: Depends(verify_api_key)."""
    expected = settings.agent_api_key
    # Chưa cấu hình AGENT_API_KEY thì từ chối tất cả, không mở cửa mặc định.
    # compare_digest: thời gian so sánh không phụ thuộc số ký tự đúng (chống timing attack).
    if not expected or not api_key or not hmac.compare_digest(api_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
    return api_key
