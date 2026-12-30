# Divar Kenar Public MCP Service

A secure remote MCP backend for Divar's documented public Kenar Finder and Assets APIs. Passing CI does not mean a live Kenar or Render connection exists.

## Implemented MCP tools

- `kenar_configuration_status`: reports whether secrets are present, never their values.
- `divar_check_api_connection`: makes one read-only categories request to test the API key's Assets access.
- `divar_get_taxonomy`: retrieves categories, cities, districts, permissions, OAuth scopes, and a category submission schema.
- `divar_search_public_posts`: Finder V2 public search with filters and optional full-text query.
- `divar_search_property_area`: searches up to five street phrases, deduplicates results by token, reports request/result coverage, and optionally fetches up to ten public details.
- `divar_get_public_post`: fetches public details for one published listing.
- `divar_get_public_posts_details`: fetches details for up to ten tokens.

## Finder filter support

The SDK schema defines `size`, `production_year`, `rent`, `credit`, `usage` ranges, `rooms`, `brand_model`, and `only_with_parking`. Use official category schemas and taxonomy for valid enum values. Elevator/package availability must be verified in detail fields; they are not represented as general Finder query filters.

## Known API limits

Finder returns published public posts only, at most 100 per request, and has no cursor pagination. Results are deduplicated by token by the multi-term tool. The API's `last_modified_at` is not the original publication time. HTTP 429 responses are never retried automatically; bounded retries apply only to transient network and upstream 5xx errors.

Private-account posts, posting/editing/deletion, chat, webhooks, payment, add-ons, and semantic APIs are not wired into this backend. They require separate OAuth/API scopes, user consent, commercial approval, or production access. See `API_COVERAGE.md`.

## Deployment

- Render Blueprint: `render.yaml` (Frankfurt region, Free plan).
- Required secrets: `KENAR_API_KEY` (Kenar-issued key with `SEARCH_POST` and `GET_POST`) and generated `MCP_ACCESS_TOKEN` (protects MCP itself).
- Health check: `GET /health`; this only checks config presence.
- MCP endpoint: `https://<render-host>/mcp`, protected with Bearer authentication.

Never put credentials into GitHub, chat, logs, or source files. A live connection is confirmed only after Render deploys and a successful Finder request and public-detail request have been run.

## Tests

`python -m pip install -r requirements.txt pytest && pytest -q`. GitHub Actions runs unit tests and imports the actual MCP SDK on push/PR.
