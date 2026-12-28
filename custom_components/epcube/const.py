"""Constants for the EpCube Cloud integration."""

from __future__ import annotations

from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "epcube"
ATTRIBUTION = "Data provided by EpCube Cloud"

MANUFACTURER = "EpCube"
MODEL = "EpCube"

# EpCube Cloud 环境地址（两套配置，切换 BASE_DOMAIN 即可）
_PROD_BASE_DOMAIN = "https://eu.epcube-monitoring.com"

# 当前启用环境：本地联调用 LOCAL，发布上线改为 PROD
BASE_DOMAIN = _PROD_BASE_DOMAIN

# Config flow / options keys
CONF_BASE_URL = "base_url"
CONF_DEVICE_SN = "device_sn"
CONF_NAME = "name"
CONF_POLL_INTERVAL = "poll_interval"

DEFAULT_POLL_INTERVAL = 30  # seconds
MIN_POLL_INTERVAL = 30  # seconds
MAX_POLL_INTERVAL = 3600  # seconds
POLL_INTERVAL_STEP = 30  # seconds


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
