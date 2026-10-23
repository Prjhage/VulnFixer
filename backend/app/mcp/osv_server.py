"""OSV MCP Server — exposes OSV.dev querying as MCP tools."""
from __future__ import annotations

import sys

import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from app.core.config import get_settings

server = Server("vulnfixer-osv")


@server.list_tools()
async def list_tools():
    return [
        Tool(
            name="scan_dependencies",
            description="Scan a list of packages against OSV.dev for known vulnerabilities.",
            inputSchema={
                "type": "object",
                "properties": {
                    "packages": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "version": {"type": "string"},
                                "ecosystem": {"type": "string"},
                            },
                            "required": ["name", "version", "ecosystem"],
                        },
                    }
                },
                "required": ["packages"],
            },
        ),
        Tool(
            name="query_advisory",
            description="Fetch details for a specific OSV advisory by ID.",
            inputSchema={
                "type": "object",
                "properties": {"advisory_id": {"type": "string"}},
                "required": ["advisory_id"],
            },
        ),
        Tool(
            name="get_fixed_versions",
            description="Get the fixed version(s) for a package vulnerability.",
            inputSchema={
                "type": "object",
                "properties": {
                    "package_name": {"type": "string"},
                    "ecosystem": {"type": "string"},
                    "advisory_id": {"type": "string"},
                },
                "required": ["package_name", "ecosystem"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict):
    settings = get_settings()
    base = settings.osv_api_base_url

    if name == "scan_dependencies":
        packages = arguments.get("packages", [])
        queries = [
            {"package": {"name": p["name"], "ecosystem": p["ecosystem"]}, "version": p["version"]}
            for p in packages
        ]
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(f"{base}/querybatch", json={"queries": queries})
            resp.raise_for_status()
            data = resp.json()
        results = []
        for i, result in enumerate(data.get("results", [])):
            pkg = packages[i] if i < len(packages) else {}
            vulns = result.get("vulns", [])
            results.append({
                "package": pkg.get("name"),
                "version": pkg.get("version"),
                "vulnerability_count": len(vulns),
                "advisories": [v.get("id") for v in vulns],
            })
        return [TextContent(type="text", text=str({"success": True, "results": results}))]

    elif name == "query_advisory":
        advisory_id = arguments["advisory_id"]
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{base}/vulns/{advisory_id}")
            resp.raise_for_status()
            data = resp.json()
        return [TextContent(type="text", text=str({"success": True, "advisory": data}))]

    elif name == "get_fixed_versions":
        pkg_name = arguments["package_name"]
        ecosystem = arguments["ecosystem"]
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                f"{base}/query",
                json={"package": {"name": pkg_name, "ecosystem": ecosystem}},
            )
            resp.raise_for_status()
            data = resp.json()
        fixed_versions = set()
        for vuln in data.get("vulns", []):
            for affected in vuln.get("affected", []):
                for r in affected.get("ranges", []):
                    for event in r.get("events", []):
                        if "fixed" in event:
                            fixed_versions.add(event["fixed"])
        return [TextContent(type="text", text=str({
            "success": True,
            "package": pkg_name,
            "ecosystem": ecosystem,
            "fixed_versions": sorted(fixed_versions),
        }))]

    return [TextContent(type="text", text=str({"error": f"Unknown tool: {name}"}))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
