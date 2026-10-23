"""Sandbox MCP Server — exposes local execution tools via MCP."""
from __future__ import annotations

import asyncio

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from app.services import sandbox_service, test_service, scanner_service, repair_service

server = Server("vulnfixer-sandbox")


@server.list_tools()
async def list_tools():
    return [
        Tool(
            name="create_workspace",
            description="Create an isolated workspace directory.",
            inputSchema={
                "type": "object",
                "properties": {"base_dir": {"type": "string"}},
                "required": ["base_dir"],
            },
        ),
        Tool(
            name="apply_patch",
            description="Apply a unified diff patch to files in the workspace.",
            inputSchema={
                "type": "object",
                "properties": {
                    "workspace_path": {"type": "string"},
                    "patch_text": {"type": "string"},
                },
                "required": ["workspace_path", "patch_text"],
            },
        ),
        Tool(
            name="run_tests",
            description="Run tests in the workspace.",
            inputSchema={
                "type": "object",
                "properties": {"workspace_path": {"type": "string"}},
                "required": ["workspace_path"],
            },
        ),
        Tool(
            name="run_security_scan",
            description="Re-scan dependencies in the workspace for vulnerabilities.",
            inputSchema={
                "type": "object",
                "properties": {
                    "workspace_path": {"type": "string"},
                    "manifests": {"type": "array"},
                },
                "required": ["workspace_path"],
            },
        ),
        Tool(
            name="get_execution_logs",
            description="Get the diff and changed files from the workspace.",
            inputSchema={
                "type": "object",
                "properties": {"workspace_path": {"type": "string"}},
                "required": ["workspace_path"],
            },
        ),
        Tool(
            name="cleanup_workspace",
            description="Remove the workspace directory and all contents.",
            inputSchema={
                "type": "object",
                "properties": {"workspace_path": {"type": "string"}},
                "required": ["workspace_path"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict):
    if name == "create_workspace":
        from app.core.config import get_settings
        base = arguments.get("base_dir", get_settings().workspace_base_dir)
        path = sandbox_service.create_workspace(base)
        return [TextContent(type="text", text=str({"success": True, "workspace_path": path}))]

    elif name == "apply_patch":
        ws = arguments["workspace_path"]
        patch = arguments["patch_text"]
        success, error = repair_service._apply_llm_patch(ws, patch)
        return [TextContent(type="text", text=str({"success": success, "error": error}))]

    elif name == "run_tests":
        ws = arguments["workspace_path"]
        results = await test_service.run_tests(ws)
        return [TextContent(type="text", text=str({"success": True, "results": results}))]

    elif name == "run_security_scan":
        ws = arguments["workspace_path"]
        manifests = arguments.get("manifests", [])
        findings = await scanner_service.scan_all_manifests(manifests)
        return [TextContent(type="text", text=str({"success": True, "findings": findings}))]

    elif name == "get_execution_logs":
        ws = arguments["workspace_path"]
        diff = sandbox_service.capture_diff(ws)
        files = sandbox_service.list_changed_files(ws)
        return [TextContent(type="text", text=str({"success": True, "diff": diff, "changed_files": files}))]

    elif name == "cleanup_workspace":
        ws = arguments["workspace_path"]
        sandbox_service.cleanup_workspace(ws)
        return [TextContent(type="text", text=str({"success": True}))]

    return [TextContent(type="text", text=str({"error": f"Unknown tool: {name}"}))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
