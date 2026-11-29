import asyncio
import ssl
from pathlib import Path

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve


def tls_contexts():
    cert = Path(__file__).with_name("tls") / "localhost.crt"
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, cert.with_suffix(".key"))
    return context, ssl.create_default_context(cafile=str(cert))


async def test_local_https_forwards_post_body_and_overwrites_proxy_identity():
    from tools.dev_https import start_proxy

    observed = {}

    async def backend(reader, writer):
        observed["headers"] = await reader.readuntil(b"\r\n\r\n")
        observed["body"] = await reader.readexactly(4)
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    server_tls, client_tls = tls_contexts()
    async with await asyncio.start_server(backend, "127.0.0.1", 0) as upstream:
        port = upstream.sockets[0].getsockname()[1]
        async with await start_proxy(server_tls, upstream_port=port, port=0) as proxy:
            proxy_port = proxy.sockets[0].getsockname()[1]
            reader, writer = await asyncio.open_connection(
                "127.0.0.1", proxy_port, ssl=client_tls, server_hostname="127.0.0.1"
            )
            writer.write(
                b"POST /api/node-pairing/v1/requests HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 4\r\nX-Forwarded-Proto: forged\r\n\r\nbody"
            )
            await writer.drain()
            assert (await asyncio.wait_for(reader.read(), 3)).endswith(b"OK")
            writer.close()
            await writer.wait_closed()
    assert observed["body"] == b"body"
    assert b"X-Forwarded-Proto: https\r\n" in observed["headers"]
    assert b"Connection: close\r\n" in observed["headers"]
    assert b"forged" not in observed["headers"]


async def test_local_https_also_forwards_websocket_upgrade_and_frames():
    from tools.dev_https import start_proxy

    async def echo(socket):
        assert socket.request.headers["X-Forwarded-Proto"] == "https"
        async for frame in socket:
            await socket.send(frame)

    server_tls, client_tls = tls_contexts()
    async with serve(echo, "127.0.0.1", 0) as upstream:
        port = upstream.sockets[0].getsockname()[1]
        async with await start_proxy(server_tls, upstream_port=port, port=0) as proxy:
            proxy_port = proxy.sockets[0].getsockname()[1]
            async with connect(
                f"wss://127.0.0.1:{proxy_port}/compute", ssl=client_tls, proxy=None
            ) as socket:
                for value in ("synthetic-frame", b"binary-frame"):
                    await socket.send(value)
                    assert await socket.recv() == value
