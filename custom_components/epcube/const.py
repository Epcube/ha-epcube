"""Constants for the EpCube Cloud integration."""

from __future__ import annotations

import os
from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "epcube"
ATTRIBUTION = "Data provided by EpCube Cloud"

MANUFACTURER = "EpCube"
MODEL = "EpCube"

# 本地联调：HA 跑在 Docker 容器里时，容器内的 localhost ≠ 宿主机，
# 必须用宿主机局域网 IP（或 host.docker.internal）才能访问本地 OAuth2 服务。
# 端口按你的 OAuth2 服务实际端口修改（例如 8888）。
_LOCAL_BASE_DOMAIN = "http://10.20.20.144:8577"
# 測試
_TEST_BASE_DOMAIN = "https://eu-test.epcube-monitoring.com"
# EpCube Cloud 环境地址
_PROD_BASE_DOMAIN = "https://eu.epcube-monitoring.com"

# 启动时读取环境变量选择环境：LOCAL / TEST / PROD（默认 PROD）
ENV_ENVIRONMENT = "EPCUBE_ENV"
_BASE_DOMAINS: dict[str, str] = {
    "LOCAL": _LOCAL_BASE_DOMAIN,
    "TEST": _TEST_BASE_DOMAIN,
    "PROD": _PROD_BASE_DOMAIN,
}
_ENVIRONMENT = os.environ.get(ENV_ENVIRONMENT, "PROD").strip().upper()
BASE_DOMAIN = _BASE_DOMAINS.get(_ENVIRONMENT, _PROD_BASE_DOMAIN)

# Config flow / options keys
CONF_BASE_URL = "base_url"
CONF_DEVICE_SN = "device_sn"
CONF_NAME = "name"
CONF_POLL_INTERVAL = "poll_interval"
CONF_MODBUS_HOST = "modbus_host"
CONF_MODBUS_PORT = "modbus_port"
CONF_MODBUS_UNIT_ID = "modbus_unit_id"

DEFAULT_POLL_INTERVAL = 30  # seconds
MIN_POLL_INTERVAL = 30  # seconds
MAX_POLL_INTERVAL = 3600  # seconds
POLL_INTERVAL_STEP = 30  # seconds

# Modbus TCP (Ethernet) connection defaults
DEFAULT_MODBUS_PORT = 502
DEFAULT_MODBUS_UNIT_ID = 1
MODBUS_TIMEOUT = 10  # seconds
MODBUS_MAX_BLOCK = 125  # holding registers per read
MODBUS_PROBE_ADDRESS = 0x511  # system working mode, present for all phases


# HTTP request timeout for API and OAuth token requests (seconds)
REQUEST_TIMEOUT = 30

# OAuth2 authorization endpoints（scope 固定为 epcube.read epcube.write）
OAUTH_AUTHORIZE_URL = BASE_DOMAIN + "/epopen-api/v2/extend/auth/authorize"
OAUTH_TOKEN_URL = BASE_DOMAIN + "/epopen-api/v2/extend/auth/token"
OAUTH_SCOPE = "epcube.read epcube.write"

# 公有客户端固定 client_id（PKCE，无 secret）
OAUTH_CLIENT_ID = "homeassistant"

# REST API path prefix (device management endpoints)
API_PATH_PREFIX = "/epopen-api/v2/extend/ha"
