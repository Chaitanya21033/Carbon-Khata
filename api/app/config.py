"""Settings from environment / .env (see infra/.env.example). No secrets in code."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ROOT / ".env", ROOT / "infra" / ".env"), extra="ignore")

    database_url: str = "postgresql+psycopg://carbonkhata:carbonkhata@localhost:5432/carbonkhata"  # or "embedded" (no Docker)
    jwt_secret: str = "dev-only-change-me-to-a-long-random-string"
    jwt_ttl_minutes: int = 720
    otp_dev_echo: bool = True            # dev: return the OTP in the response and print it to the console
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_enabled: bool = True
    device_keys: str = "sim-vbw:dev-key-vbw,sim-afl:dev-key-afl,sim-cluster:dev-key-cluster,sim-market:dev-key-market"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    storage_dir: str = str(ROOT / "captures")   # photos and documents uploaded from phones, kept on this machine

    def model_post_init(self, _ctx):
        hub = self.mock_hub_url.rstrip("/")
        mock = {"open_meteo_url": f"{hub}/open-meteo/v1", "electricitymaps_url": f"{hub}/electricitymaps/v3", "electricitymaps_api_key": "mock-emaps-key",
                "iex_api_url": f"{hub}/iex/api/v1", "iex_api_key": "mock-iex-token", "smart_meter_api_url": f"{hub}/hes/api/v1", "smart_meter_api_key": "mock-hes-token",
                "kyb_api_url": f"{hub}/cashfree/verification", "kyb_client_id": "mock-client-id", "kyb_client_secret": "mock-client-secret",
                "openadr_vtn_url": f"{hub}/openadr/openadr3/3.0.1", "openadr_client_id": "vbw-ven", "openadr_client_secret": "mock-ven-secret",
                "nasa_power_url": f"{hub}/nasa-power/api", "whatsapp_graph_url": f"{hub}/whatsapp/v21.0", "whatsapp_token": "mock-wa-token",
                "whatsapp_app_secret": "mock-wa-app-secret", "whatsapp_phone_number_id": "109876543210123", "fx_api_url": f"{hub}/fx",
                "climatiq_url": f"{hub}/climatiq/data/v1", "climatiq_api_key": "mock-climatiq-key"}
        # Credentials follow their URL: a provider whose URL was left empty runs on the mock hub with the mock key;
        # a provider pointed at a real URL never gets a mock key (it shows as "needs key" until one is set).
        creds = {"electricitymaps_api_key": "electricitymaps_url", "iex_api_key": "iex_api_url", "smart_meter_api_key": "smart_meter_api_url",
                 "kyb_client_id": "kyb_api_url", "kyb_client_secret": "kyb_api_url", "openadr_client_id": "openadr_vtn_url", "openadr_client_secret": "openadr_vtn_url",
                 "whatsapp_token": "whatsapp_graph_url", "whatsapp_app_secret": "whatsapp_graph_url", "whatsapp_phone_number_id": "whatsapp_graph_url",
                 "climatiq_api_key": "climatiq_url"}
        was_empty = {k: not getattr(self, k) for k in mock if k not in creds}
        for k, v in mock.items():
            if getattr(self, k):
                continue
            if k in creds and not was_empty[creds[k]]:
                continue
            setattr(self, k, v)
        if self.database_url.startswith("embedded"):
            from .embedded_db import resolve
            self.database_url = resolve(self.database_url)
        if not self.storage_dir:
            self.storage_dir = str(ROOT / "captures")
    # ---- external APIs. Defaults point at the local mock hub (mockapis/, port 9000); put the real base URL + key
    # ---- in .env to go live. An empty value in .env also means "use the mock".
    mock_hub_url: str = "http://127.0.0.1:9000"
    open_meteo_enabled: bool = True
    open_meteo_url: str = ""            # real: https://api.open-meteo.com/v1
    electricitymaps_url: str = ""       # real: https://api.electricitymap.org/v3
    electricitymaps_api_key: str = ""
    iex_api_url: str = ""               # real: your trading member's IEX gateway
    iex_api_key: str = ""
    smart_meter_api_url: str = ""       # real: DISCOM / AMISP head-end system
    smart_meter_api_key: str = ""
    kyb_api_url: str = ""               # real: https://api.cashfree.com/verification
    kyb_client_id: str = ""
    kyb_client_secret: str = ""
    kyb_api_key: str = ""               # (legacy, unused)
    openadr_vtn_url: str = ""           # real: the DISCOM's OpenADR 3 VTN base URL
    openadr_client_id: str = ""
    openadr_client_secret: str = ""
    nasa_power_url: str = ""            # real: https://power.larc.nasa.gov/api
    whatsapp_graph_url: str = ""        # real: https://graph.facebook.com/v21.0
    whatsapp_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_verify_token: str = "carbonkhata-verify"
    whatsapp_phone_number_id: str = ""
    whatsapp_senders: str = "919800000001:ramesh@vardhan.example,919800000002:priya@vardhan.example"
    fx_api_url: str = ""                # real: https://api.frankfurter.app
    climatiq_url: str = ""              # real: https://api.climatiq.io/data/v1
    climatiq_api_key: str = ""
    smtp_url: str = ""                   # OTP e-mail; empty = console
    scheduler_enabled: bool = True
    demo_reset_enabled: bool = True      # allow the simulator's "reset all demo data" (admin/device only)


settings = Settings()
