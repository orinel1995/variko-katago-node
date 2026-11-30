"""Durable idempotent browser enrollment. Never asks for a site password/session."""

import asyncio
import hashlib
import json
import os
import time
import webbrowser
from urllib.parse import urlsplit

from variko_katago_node.pairing.contract import (
    PairingError,
    message,
    origin,
    validate,
    validate_connection,
)
from variko_katago_node.pairing.http import HTTPS

PREFIX = "/api/node-pairing/v1"


def open_browser(url):
    if os.name == "nt":
        os.startfile(url)
        return True
    return webbrowser.open(url)


class PairingClient:
    def __init__(
        self,
        store,
        *,
        http=None,
        clock=time.time,
        browser=open_browser,
        sleep=asyncio.sleep,
        poll_floor=1,
    ):
        self.store, self.http = store, http or HTTPS(dev_local=store.dev_local)
        self.clock, self.browser, self.sleep = clock, browser, sleep
        self.poll_floor = poll_floor

    async def enroll(self, site=None, *, resume=None, tell=print, stop=None, ssh_public_key=None):
        row = (
            self.store.read()["requests"].get(resume)
            if resume
            else self.store.new_request(site, ssh_public_key)
        )
        if row is None:
            raise PairingError("request_not_found")
        origin(row["site"], dev_local=self.store.dev_local)
        if row["stage"] in {"cancelled", "denied", "expired"}:
            return {"stage": row["stage"]}
        if row.get("local_id"):
            binding = self.store.bindings()[row["local_id"]]
            if binding["status"] in {"revoked", "authorization_denied"}:
                return {"stage": binding["status"]}
        rid = row["request_id"]
        base = row["site"] + PREFIX + "/requests"
        body = message(
            "create",
            request_id=rid,
            device_id=self.store.read()["device_id"],
            poll_secret_sha256=hashlib.sha256(row["secret"].encode()).hexdigest(),
            **({"ssh_public_key": row["ssh_public_key"]} if row.get("ssh_public_key") else {}),
        )
        deadline = min(row["deadline"], self.clock() + 600)
        interval = 0.1
        created = False
        operation = "registration_create"
        try:
            for _ in range(180):
                local_stage = self.store.read()["requests"][rid]["stage"]
                if local_stage in {"cancelled", "expired", "denied"}:
                    return {"stage": local_stage}
                if stop and stop.is_set():
                    await self.cancel(rid)
                    return {"stage": "cancelled"}
                if self.clock() >= deadline:
                    self.store.update_request(rid, stage="expired")
                    return {"stage": "expired"}
                try:
                    operation = "registration_poll" if created else "registration_create"
                    response = await self.http(
                        "GET" if created else "POST",
                        base + "/" + rid if created else base,
                        token=row["secret"] if created else None,
                        data=None if created else body,
                    )
                    validate(response, "request")
                    if response["request_id"] != rid:
                        raise PairingError("request_mismatch")
                    deadline = min(deadline, response["expires_at"])
                    interval = max(self.poll_floor, response["interval"])
                    state = response["state"]
                    if state in {"denied", "expired", "cancelled"}:
                        self.store.update_request(rid, stage=state)
                        return {"stage": state}
                    if not created:
                        p = urlsplit(response["confirmation_url"])
                        if (
                            f"{p.scheme}://{p.netloc.lower()}"
                            != origin(row["site"], dev_local=self.store.dev_local)
                            or p.username
                            or p.password
                        ):
                            raise PairingError("untrusted_confirmation_url")
                        tell(
                            {
                                "stage": "browser_confirmation",
                                "url": response["confirmation_url"],
                                "code": response["code"],
                                "resume_request": rid,
                            }
                        )
                        # Public browser hint only. Host bootstrap can open this URL even
                        # when the wizard itself runs inside a Linux container.
                        notice = self.store.directory / "browser.json"
                        notice.write_text(
                            json.dumps(
                                {
                                    "request_id": rid,
                                    "url": response["confirmation_url"],
                                    "code": response["code"],
                                    "expires_at": deadline,
                                }
                            ),
                            encoding="utf-8",
                        )
                        self.store.update_request(rid, stage="pending", deadline=deadline)
                        try:
                            self.browser(response["confirmation_url"])
                        except Exception:
                            pass  # Link/code were already shown; browser is optional.
                        created = True
                    state = response["state"]
                    if state in {"denied", "expired", "cancelled"}:
                        self.store.update_request(rid, stage=state)
                        return {"stage": state}
                    if state == "approved":
                        operation = "registration_result"
                        result = await self.http(
                            "GET", base + "/" + rid + "/result", token=row["secret"]
                        )
                        validate(result, "result")
                        connection = result["connection"]
                        validate_connection(connection, row["site"], dev_local=self.store.dev_local)
                        local_id = await self._accept_grant(rid, result)
                        closed = self._closed_stage(rid, local_id)
                        if closed:
                            return {"stage": closed}
                        operation = "registration_ack"
                        await self.http(
                            "POST",
                            base + "/" + rid + "/ack",
                            token=row["secret"],
                            data=message("ack", request_id=rid),
                        )
                        self.store.update_request(rid, stage="paired")
                        closed = self._closed_stage(rid, local_id)
                        if closed:
                            return {"stage": closed}
                        return {"stage": "verification_pending", "local_id": local_id}
                    if state == "slow_down":
                        interval = min(30, interval * 2)
                except PairingError as exc:
                    if exc.code in {"expired", "denied", "cancelled"}:
                        self.store.update_request(rid, stage=exc.code)
                        return {"stage": exc.code}
                    if exc.code == "api_not_available":
                        return {
                            "stage": "registration_api_pending",
                            "operation": operation,
                            "resume_request": rid,
                            "code": exc.code,
                            "details": exc.details,
                            "remedy": exc.remedy
                            or "Ask the site operator to enable the pairing API, then retry or resume enrollment.",
                        }
                    if exc.code not in {"network_unavailable", "slow_down", "binding_changed"}:
                        exc.stage = operation
                        if operation == "registration_create" and exc.code == "unauthorized":
                            exc.remedy = (
                                "The site rejected anonymous registration creation. Ask its operator "
                                "to check API access/CSRF policy; browser login happens only after "
                                "creation. Keep the local configuration."
                            )
                        raise
                    interval = min(30, max(interval * 2, 0.1))
                await self.sleep(min(interval, max(0, deadline - self.clock())))
            return {"stage": "polling_paused", "operation": operation, "resume_request": rid}
        except asyncio.CancelledError:
            # Preserve the durable request for explicit resume; no browser cookie/secret printed.
            raise

    def _closed_stage(self, rid, local_id):
        state = self.store.read()
        stage = state["requests"][rid]["stage"]
        if stage in {"cancelled", "denied", "expired"}:
            return stage
        status = state["bindings"][local_id]["status"]
        return status if status in {"revoked", "authorization_denied"} else None

    async def _accept_grant(self, rid, result):
        if result["request_id"] != rid:
            raise PairingError("request_mismatch")
        site = self.store.read()["requests"][rid]["site"]
        previous = {
            local_id: row
            for local_id, row in self.store.bindings().items()
            if row["site"] == site and row["binding_id"] == result["binding_id"]
        }
        if previous and all(row["request_id"] != rid for row in previous.values()):
            remedy = (
                "This grant is no longer authorized. Start a new browser-confirmed enrollment; "
                "existing local bindings are preserved."
            )
            try:
                current = await self.status({**result, "site": site})
            except PairingError as exc:
                if exc.code != "unauthorized":
                    raise
                raise PairingError(
                    "authorization_denied", details=exc.details, remedy=remedy
                ) from None
            if current["state"] != "active":
                raise PairingError("authorization_denied", remedy=remedy)
        return self.store.add_binding(rid, result, expected_binding_ids=previous)

    async def cancel(self, rid):
        row = self.store.read()["requests"].get(rid)
        if row is None:
            raise PairingError("request_not_found")
        self.store.update_request(rid, stage="cancelled")
        if row.get("local_id"):
            binding = self.store.bindings()[row["local_id"]]
            self.store.revoke(binding["number"])
            try:
                await self.notify_revoke(binding)
            except PairingError:
                pass
            return  # Durable grants are revoked with their own binding token.
        try:
            await self.http(
                "DELETE", row["site"] + PREFIX + "/requests/" + rid, token=row["secret"]
            )
        except PairingError:
            pass

    async def status(self, binding):
        response = await self.http(
            "GET",
            binding["site"] + PREFIX + "/bindings/" + binding["binding_id"],
            token=binding["binding_token"],
        )
        validate(response, "binding_state")
        if response["binding_id"] != binding["binding_id"]:
            raise PairingError("binding_mismatch")
        return response

    async def retry_authorization(self, binding):
        """Explicit retry only: the binding credential must still prove active authority."""
        if binding["status"] != "authorization_denied" or self.store.superseded(binding):
            return binding["status"]
        try:
            response = await self.status(binding)
        except PairingError as exc:
            if exc.code == "unauthorized":
                return "authorization_denied"
            raise
        if response["state"] == "revoked":
            await asyncio.to_thread(self.store.revoke, binding["number"])
            return "revoked"
        return await asyncio.to_thread(self.store.retry_authorization, binding)

    async def notify_revoke(self, binding):
        outcome = "confirmed"
        if self.store.superseded(binding):
            outcome = "superseded"
        else:
            try:
                await self.http(
                    "DELETE",
                    binding["site"] + PREFIX + "/bindings/" + binding["binding_id"],
                    token=binding["binding_token"],
                )
            except PairingError as exc:
                if exc.code != "unauthorized":
                    raise
                outcome = "authorization_denied"
        with self.store.transaction() as state:
            state["bindings"][binding["local_id"]]["notify_revoke"] = False
        return outcome
