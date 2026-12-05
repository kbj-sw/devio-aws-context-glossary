"""mcp-proxy-for-aws 経由で AWS Context の MCP ツール一覧を取る。

AWS_PROFILE=... uvx --with mcp python list_tools.py
"""

import asyncio

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

URL = "https://context-mcp.us-east-1.api.aws/mcp"
SERVER = StdioServerParameters(
    command="uvx", args=["mcp-proxy-for-aws", URL, "--service", "context-mcp", "--region", "us-east-1"]
)


async def main() -> None:
    async with stdio_client(SERVER) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        for t in (await session.list_tools()).tools:
            print(f"{t.name}: {(t.description or '').splitlines()[0][:100]}")


asyncio.run(main())
