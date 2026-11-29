"""Loopback-only development TLS ingress for an HTTP/WebSocket site on this host.

Requires a separately generated local certificate. Does not install trust or disable verification.
The upstream must explicitly trust this local proxy's X-Forwarded-Proto header.
"""

import argparse
import asyncio
import json
import ssl


async def forward(reader, writer, upstream_port):
    upstream = None
    pumps = []
    try:
        headers = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
        if len(headers) > 65536:
            return
        lines = headers[:-4].split(b"\r\n")
        websocket = any(
            line.partition(b":")[0].lower() == b"upgrade"
            and line.partition(b":")[2].strip().lower() == b"websocket"
            for line in lines[1:]
        )
        # Discard caller-supplied forwarding metadata before asserting our own TLS boundary.
        lines = [lines[0]] + [
            line
            for line in lines[1:]
            if line.partition(b":")[0].lower()
            not in {
                b"x-forwarded-proto",
                b"x-forwarded-host",
                b"forwarded",
            }
        ]
        lines.append(b"X-Forwarded-Proto: https")
        if not websocket:
            # One HTTP request per TLS connection: every request must pass header rewriting.
            # WebSocket connections retain their Upgrade/Connection headers and stream frames.
            lines = [line for line in lines if line.partition(b":")[0].lower() != b"connection"]
            lines.append(b"Connection: close")
        upstream_reader, upstream = await asyncio.wait_for(
            asyncio.open_connection("127.0.0.1", upstream_port), 3
        )
        upstream.write(b"\r\n".join(lines) + b"\r\n\r\n")
        await upstream.drain()

        async def pump(source, destination):
            while chunk := await source.read(16384):
                destination.write(chunk)
                await destination.drain()

        pumps = [
            asyncio.create_task(pump(reader, upstream)),
            asyncio.create_task(pump(upstream_reader, writer)),
        ]
        await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
    except (OSError, TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        pass  # No request bodies, cookies, authorization headers or raw exceptions in logs.
    finally:
        for task in pumps:
            task.cancel()
        await asyncio.gather(*pumps, return_exceptions=True)
        for stream in (upstream, writer):
            if stream:
                stream.close()
                try:
                    await stream.wait_closed()
                except (OSError, TimeoutError):
                    pass


async def start_proxy(context, *, upstream_port=8000, port=8443):
    if context is None:
        raise ValueError("TLS certificate required")
    if port and port == upstream_port:
        raise ValueError("TLS ingress and upstream ports must differ")
    return await asyncio.start_server(
        lambda reader, writer: forward(reader, writer, upstream_port),
        "127.0.0.1",
        port,
        ssl=context,
        limit=65536,
    )


async def run(args):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(args.cert, args.key)
    async with await start_proxy(
        context, upstream_port=args.upstream_port, port=args.port
    ) as server:
        port = server.sockets[0].getsockname()[1]
        print(
            json.dumps(
                {
                    "status": "local_https_proxy_ready",
                    "site": f"https://127.0.0.1:{port}",
                    "upstream": f"http://127.0.0.1:{args.upstream_port}",
                    "note": "Dev only. Site must trust this proxy header and provision a reachable local WSS endpoint.",
                }
            ),
            flush=True,
        )
        await server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--upstream-port", type=int, default=8000)
    args = parser.parse_args()
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        pass
