"""
TideProxy server — serves the static frontend and Ultraviolet assets.
All actual proxying is done client-side by Ultraviolet (service worker).
"""

import asyncio
import mimetypes
import os
import signal
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent / "static"


async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        data = await asyncio.wait_for(reader.read(8192), timeout=10)
        if not data:
            return

        lines = data.decode(errors="replace").split("\r\n")
        if not lines:
            return

        parts = lines[0].split()
        if len(parts) < 2:
            return

        path = parts[1].split("?")[0]
        if path == "/" or path == "":
            path = "/index.html"

        file_path = ROOT / path.lstrip("/")

        try:
            file_path.resolve().relative_to(ROOT.resolve())
        except ValueError:
            await send(writer, 403, "text/plain", b"Forbidden")
            return

        if file_path.exists() and file_path.is_file():
            content = file_path.read_bytes()
            ct = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
            await send(writer, 200, ct, content)
        else:
            index = ROOT / "index.html"
            if index.exists():
                await send(writer, 200, "text/html", index.read_bytes())
            else:
                await send(writer, 404, "text/plain", b"Not found")

    except Exception:
        pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


async def send(writer, status: int, ct: str, body: bytes) -> None:
    reason = {200: "OK", 403: "Forbidden", 404: "Not Found"}.get(status, "")
    headers = (
        f"HTTP/1.1 {status} {reason}\r\n"
        f"Content-Type: {ct}\r\n"
        f"Content-Length: {len(body)}\r\n"
        f"Access-Control-Allow-Origin: *\r\n"
        f"Service-Worker-Allowed: /\r\n"
        f"\r\n"
    )
    writer.write(headers.encode() + body)
    await writer.drain()


async def main() -> None:
    port = int(os.environ.get("PORT", 8080))
    server = await asyncio.start_server(handle, "0.0.0.0", port)
    print(f"TideProxy listening on port {port}", flush=True)

    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    try:
        await stop.wait()
    finally:
        server.close()
        await server.wait_closed()


def run() -> None:
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    run()
