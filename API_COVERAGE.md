# Kenar API coverage and authorization boundaries

This document maps the uploaded official Python SDK to this project's current implementation. The uploaded SDK is generated OpenAPI client code; its presence does not grant authorization or create a live connection.

## Implemented here

| API area | Implemented operations | Required access |
|---|---|---|
| Assets | Categories, cities, districts, permissions, OAuth scopes, category submit schema | API Key |
| Public Finder | Search published posts | API Key permission `SEARCH_POST` |
| Public Finder | Get any published post's public fields by token | API Key permission `GET_POST` |

The Finder search is read-only. This backend does not access private, unpublished, deleted or account-only listing content.

## Present in the SDK but not wired into this backend

| SDK area | Examples of API operations | Why it is not enabled here |
|---|---|---|
| User Finder | Current user's posts, user profile, user ID lookup | Requires user OAuth scopes; phone/identity data are unnecessary for public listing search |
| Post management | Submit, edit, delete, renew, reorder, upload media, retrieve stats | Requires separate scopes, user consent, and some production/experimental approvals; write actions need per-action confirmation |
| Chat | Read conversations, send text/media, chatbot messages | Requires conversation or supplier OAuth scopes; user consent and careful message approval |
| Events | Register subscriptions, send event notifications | Experimental/event setup and webhook verification are not configured |
| Payments | Read price, balance, transactions, create/commit wallet payments, publish/renew/reorder | Requires commercial permissions and separate confirmation for each consequential financial operation |
| Add-ons | Add-ons for posts, users, businesses; custom buttons | Requires matching scopes and app publication/configuration |
| Semantic API | User/post semantic data creation/deletion | Requires dedicated scopes and data minimization; personal data implications |

No OAuth client, client secret, access token, refresh token, webhook receiver, wallet or billing flow is configured in this service. Do not expose a tool for these operations until its scopes, token lifecycle, consent UI, and action-level confirmation have been implemented and tested.

## SDK compatibility note

The supplied Python SDK is generated OpenAPI client version 0.1.0 and its `FinderSearchPostsV2Request` model does not serialize the newer documented `query_text` field. The current backend therefore uses a small REST adapter for Finder V2 instead of relying on that stale request model. The adapter sends the documented `X-API-Key` header and validates the documented filter fields.

## API limits and correctness

- Finder V2 returns only published listings, at most 100 results per request, with no cursor pagination.
- Multi-street searches issue one request per phrase (max five) and report that exact request count. Overlapping records are deduplicated by token.
- Details are fetched only when explicitly requested, up to ten at a time.
- `first_published_at` and `last_modified_at` must remain separate; the latter is not initial publication time.
- HTTP 429 stops further calls and is not retried. Exact daily quota/minute limits are app-specific and must be read from the Kenar developer portal.
