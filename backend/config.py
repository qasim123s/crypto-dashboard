"""Central configuration loaded from environment / .env (project root)."""
import os
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_ENV_PATH, extra="ignore")

    bybit_env: str = "testnet"
    bybit_api_key: str = ""
    bybit_api_secret: str = ""
    auto_execute: bool = False
    risk_per_trade: float = 0.01
    min_rr: float = 4.0
    default_symbol: str = "BTCUSDT"
    default_interval: str = "5"
    cryptopanic_token: str = ""

    @property
    def rest_base(self) -> str:
        return ("https://api-testnet.bybit.com"
                if self.bybit_env == "testnet" else "https://api.bybit.com")

    @property
    def public_ws(self) -> str:
        return ("wss://stream-testnet.bybit.com/v5/public/linear"
                if self.bybit_env == "testnet" else "wss://stream.bybit.com/v5/public/linear")

    @property
    def trading_enabled(self) -> bool:
        # mainnet is intentionally never trade-enabled in this build
        return bool(self.auto_execute and self.bybit_api_key and self.bybit_api_secret
                    and self.bybit_env == "testnet")


settings = Settings()
