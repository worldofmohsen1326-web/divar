# Divar Kenar MCP service

Deployable remote MCP server for Divar's public Kenar Finder API. See `README-fa.md` for setup and deployment instructions.

Tools:
- `kenar_configuration_status`: checks whether required secrets are present; it does not prove Kenar authorization.
- `divar_get_taxonomy`: retrieves official category, city, and district slugs.
- `divar_search_public_posts`: searches published listings via Finder V2.
- `divar_get_public_post`: retrieves public details for a listing token.

Required server-side secrets: `KENAR_API_KEY` and `MCP_ACCESS_TOKEN`. Never commit credentials.

Run checks with `pip install -r requirements.txt pytest && pytest -q`. GitHub Actions also imports the actual MCP SDK and app module.
