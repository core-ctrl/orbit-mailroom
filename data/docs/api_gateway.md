# Acme Cloud API Gateway Documentation

## Overview
The Acme Cloud API Gateway is the central entry point for all API calls into the Acme Cloud platform. It handles authentication, rate limiting, request routing, and telemetry.

## Authentication
- All API requests must include an `Authorization` header with a valid API key:
  `Authorization: Bearer <your_api_key>`
- API keys can be generated in the Acme Cloud Dashboard under **Settings > API Keys**.
- Expired or invalid tokens return an `HTTP 401 Unauthorized` response.
- Permission errors (insufficient role access) return an `HTTP 403 Forbidden` response.

## Rate Limits
- **Starter Tier:** 100 requests per minute per IP address.
- **Professional Tier:** 1,000 requests per minute.
- **Enterprise Tier:** 10,000 requests per minute with dedicated endpoints.
- If you exceed the rate limit, the API returns `HTTP 429 Too Many Requests` with a `Retry-After` header indicating the wait time in seconds.

## Common Troubleshooting
- **401 Unauthorized:** Verify the API key is active and has not been revoked in the dashboard.
- **403 Forbidden:** Confirm your account has the required scope (e.g., `analytics:read` or `users:write`).
- **Connection Timeouts:** Ensure outbound HTTPS (port 443) traffic to `api.acmecloud.io` is permitted by your firewall.

