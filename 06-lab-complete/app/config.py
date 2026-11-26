"""
Config — 12-Factor: mọi cấu hình đọc từ biến môi trường.
Giá trị mặc định chỉ để chạy local; không có secret nào nằm trong code.
"""
import os
from dataclasses import dataclass, field


@dataclass
class Settings:
    port: int = field(default_factory=lambda: int(os.getenv("PORT", "8000")))
    environment: str = field(default_factory=lambda: os.getenv("ENVIRONMENT", "development"))
    agent_api_key: str = field(default_factory=lambda: os.getenv("AGENT_API_KEY", ""))
    # `or`: biến có tồn tại nhưng rỗng cũng dùng mặc định, để app vẫn khởi động
    # (/health 200, còn /ready 503) thay vì sập ngay lúc import
    redis_url: str = field(
        default_factory=lambda: os.getenv("REDIS_URL") or "redis://localhost:6379/0"
    )
    rate_limit_per_minute: int = field(
        default_factory=lambda: int(os.getenv("RATE_LIMIT_PER_MINUTE", "10"))
    )
    daily_budget_usd: float = field(
        default_factory=lambda: float(os.getenv("DAILY_BUDGET_USD", "1.0"))
    )
    monthly_budget_usd: float = field(
        default_factory=lambda: float(os.getenv("MONTHLY_BUDGET_USD", "10.0"))
    )


settings = Settings()
