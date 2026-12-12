
import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters


PROJECT_DIR = Path(__file__).resolve().parent.parent
SERVER_PATH = PROJECT_DIR / "ai_assistant" / "mcp_server.py"


async def main():
    server = StdioServerParameters(
        command=sys.executable,
        args=[str(SERVER_PATH)]
    )

    async with Client(server) as client:

        print("Connected to Nablus Waste GIS MCP Server!")

        tools = await client.list_tools()

        print("\nAvailable tools:")
        for tool in tools.tools:
            print("-", tool.name)

        print("\nTesting nearest containers:")

        result = await client.call_tool(
            "find_nearest_containers",
            {
                "bldg_id": 2219,
                "limit": 5
            }
        )

        for item in result.content:
            if hasattr(item, "text"):
                print(item.text)

        print("\nTesting shortest route:")

        result = await client.call_tool(
            "find_shortest_route",
            {
                "end_node": "431988687"
            }
        )

        for item in result.content:
            if hasattr(item, "text"):
                print(item.text)

        print("\nTesting route to building:")

        result = await client.call_tool(
            "find_route_to_building",
            {
                "bldg_id": 2219
            }
        )

        for item in result.content:
            if hasattr(item, "text"):
                print(item.text)


if __name__ == "__main__":
    asyncio.run(main())
