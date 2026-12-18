"""Constants for the EpCube Cloud integration."""

from __future__ import annotations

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
# EpCube Cloud 环境地址（两套配置，切换 BASE_DOMAIN 即可）
_PROD_BASE_DOMAIN = "https://eu.epcube-monitoring.com"

# 当前启用环境：本地联调用 LOCAL，发布上线改为 PROD
BASE_DOMAIN = _TEST_BASE_DOMAIN

# Config flow / options keys
CONF_BASE_URL = "base_url"
CONF_DEVICE_SN = "device_sn"
CONF_NAME = "name"
CONF_POLL_INTERVAL = "poll_interval"

DEFAULT_POLL_INTERVAL = 30  # seconds
MIN_POLL_INTERVAL = 30  # seconds
MAX_POLL_INTERVAL = 3600  # seconds
POLL_INTERVAL_STEP = 30  # seconds

# OAuth2 authorization endpoints（scope 固定为 epcube.read epcube.write）
OAUTH_AUTHORIZE_URL = BASE_DOMAIN + "/epopen-api/v2/extend/auth/authorize"
OAUTH_TOKEN_URL = BASE_DOMAIN + "/epopen-api/v2/extend/auth/token"
OAUTH_SCOPE = "epcube.read epcube.write"

# 公有客户端固定 client_id（PKCE，无 secret）
OAUTH_CLIENT_ID = "homeassistant"

# REST API path prefix (device management endpoints)
API_PATH_PREFIX = "/epopen-api/v2/extend/ha"
