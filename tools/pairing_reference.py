"""Standalone synthetic reference; --auto-approve simulates browser approval, never real login."""

import argparse
import asyncio
import json
import ssl

from variko_katago_node.cli import stop_signals
from variko_katago_node.reference.pairing import PairingReference


async def run(args):
    context = None
    if not args.dev_local:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(args.cert, args.key)
    stop = asyncio.Event()
    stop_signals(stop)
    async with PairingReference(context, dev_local=args.dev_local, port=args.port) as reference:
        print(
            json.dumps(
                {
                    "mode": "synthetic-reference",
                    "site": reference.url,
                    "browser_approval": "simulated" if args.auto_approve else "harness-controlled",
                }
            ),
            flush=True,
        )
        while not stop.is_set():
            if args.auto_approve:
                for rid, row in list(reference.requests.items()):
                    if row["state"] == "pending":
                        reference.approve(rid)
            await asyncio.sleep(0.2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cert")
    parser.add_argument("--key")
    parser.add_argument("--dev-local", action="store_true", help="HTTP/WS on 127.0.0.1 only")
    parser.add_argument(
        "--port", type=int, default=0, help="Loopback site port; 0 selects a free port"
    )
    parser.add_argument("--auto-approve", action="store_true")
    args = parser.parse_args()
    if not args.dev_local and not (args.cert and args.key):
        parser.error("provide --cert and --key, or explicitly select --dev-local")
    if args.dev_local and (args.cert or args.key):
        parser.error("--dev-local cannot be combined with TLS credentials")
    asyncio.run(run(args))
