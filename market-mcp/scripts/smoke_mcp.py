"""Protocol smoke test: start the server over HTTP and exercise it through a real client."""

import asyncio
import socket
import subprocess
import sys
import time
from pathlib import Path

from fastmcp import Client

ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_until_listening(port: int, timeout_seconds: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                return
        except OSError:
            time.sleep(0.1)
    raise TimeoutError(f"server did not listen on port {port}")


async def check(url: str) -> None:
    async with Client(url) as client:
        tools = [tool.name for tool in await client.list_tools()]
        assert tools == ["get_market_price", "get_guaranteed_price"], tools
        price = await client.call_tool("get_market_price", {"variety": "Nadu", "week": "previous"})
        assert price.structured_content is not None
        assert price.structured_content["price_lkr_per_kg"] == 126, price.structured_content
        failure = await client.call_tool(
            "get_market_price", {"variety": "Basmati"}, raise_on_error=False
        )
        assert failure.is_error
        print(f"{len(tools)} tools, calls ok")


def main() -> None:
    port = free_port()
    server = subprocess.Popen(
        [sys.executable, "-m", "market_mcp", "--transport", "http", "--port", str(port)],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_until_listening(port)
        asyncio.run(check(f"http://127.0.0.1:{port}/mcp"))
    finally:
        server.terminate()
        server.wait(timeout=5)
    print("MCP protocol smoke passed.")


if __name__ == "__main__":
    main()
