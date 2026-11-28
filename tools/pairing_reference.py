"""Standalone synthetic reference; --auto-approve simulates browser approval, never real login."""

import argparse
import asyncio
import json
import ssl

from variko_katago_node.cli import stop_signals
from variko_katago_node.reference.pairing import PairingReference


async def run(args):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(args.cert, args.key)
    stop = asyncio.Event()
    stop_signals(stop)
    async with PairingReference(context) as reference:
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
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--auto-approve", action="store_true")
    asyncio.run(run(parser.parse_args()))
