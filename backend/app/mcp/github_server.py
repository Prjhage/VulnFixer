"""GitHub MCP Server — exposes GitHub operations as MCP tools."""
from __future__ import annotations

import asyncio

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from app.services import github_service

server = Server("vulnfixer-github")

# Write-capable tools require explicit authorization
_WRITE_AUTHORIZED = False


def authorize_writes():
    global _WRITE_AUTHORIZED
    _WRITE_AUTHORIZED = True


@server.list_tools()
async def list_tools():
    return [
        Tool(
            name="get_repository_metadata",
            description="Fetch metadata for a GitHub repository.",
            inputSchema={
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "repo": {"type": "string"},
                },
                "required": ["owner", "repo"],
            },
        ),
        Tool(
            name="read_file",
            description="Read a file from a GitHub repository.",
            inputSchema={
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "repo": {"type": "string"},
                    "path": {"type": "string"},
                    "branch": {"type": "string"},
                },
                "required": ["owner", "repo", "path"],
            },
        ),
        Tool(
            name="create_branch",
            description="Create a new branch (write operation — requires authorization).",
            inputSchema={
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "repo": {"type": "string"},
                    "branch_name": {"type": "string"},
                    "base_sha": {"type": "string"},
                },
                "required": ["owner", "repo", "branch_name", "base_sha"],
            },
        ),
        Tool(
            name="create_pull_request",
            description="Create a pull request (write operation — requires explicit approval).",
            inputSchema={
                "type": "object",
                "properties": {
                    "owner": {"type": "string"},
                    "repo": {"type": "string"},
                    "head_branch": {"type": "string"},
                    "base_branch": {"type": "string"},
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["owner", "repo", "head_branch", "base_branch", "title", "body"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict):
    if name == "get_repository_metadata":
        data = await github_service.get_repository_metadata(arguments["owner"], arguments["repo"])
        return [TextContent(type="text", text=str({"success": True, "data": data}))]

    elif name == "read_file":
        import httpx
        from app.core.config import get_settings
        settings = get_settings()
        owner = arguments["owner"]
        repo = arguments["repo"]
        path = arguments["path"]
        branch = arguments.get("branch", "main")
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
        headers = {}
        if settings.github_token:
            headers["Authorization"] = f"Bearer {settings.github_token}"
        async with httpx.AsyncClient(timeout=20) as client:
            resp = await client.get(raw_url, headers=headers)
            if resp.status_code == 404:
                return [TextContent(type="text", text=str({"success": False, "error": "File not found"}))]
            resp.raise_for_status()
            return [TextContent(type="text", text=str({"success": True, "content": resp.text}))]

    elif name == "create_branch":
        if not _WRITE_AUTHORIZED:
            return [TextContent(type="text", text=str({"success": False, "error": "Write operations not authorized"}))]
        data = await github_service.create_branch(
            arguments["owner"], arguments["repo"],
            arguments["branch_name"], arguments["base_sha"]
        )
        return [TextContent(type="text", text=str({"success": True, "data": data}))]

    elif name == "create_pull_request":
        if not _WRITE_AUTHORIZED:
            return [TextContent(type="text", text=str({"success": False, "error": "Write operations not authorized. Require explicit approval first."}))]
        data = await github_service.create_pull_request(
            arguments["owner"], arguments["repo"],
            arguments["head_branch"], arguments["base_branch"],
            arguments["title"], arguments["body"],
        )
        return [TextContent(type="text", text=str({"success": True, "pr_url": data.get("html_url"), "pr_number": data.get("number")}))]

    return [TextContent(type="text", text=str({"error": f"Unknown tool: {name}"}))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
