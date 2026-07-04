# ticktick-mcp

MCP server exposing TickTick over Streamable HTTP.

## Setup

1. Register a TickTick OAuth app and obtain a client ID/secret and access token.
2. `cp ticktick.env.example ticktick.env` and fill in your credentials.
3. `docker compose up -d --build`

## Verify

```bash
curl -s http://localhost:5091/healthz
```

This server has no built-in authentication. If you expose it beyond
localhost, put it behind your own auth layer (reverse proxy, VPN, etc.)
before pointing an MCP client at it.
