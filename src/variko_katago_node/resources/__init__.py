"""Pure local admission plus one resource owner shared by every engine."""

import copy
from dataclasses import dataclass

from variko_katago_node.protocol import CATALOGUE, ProtocolError, validate_query


class AdmissionError(ValueError):
    pass


@dataclass(frozen=True)
class Policy:
    max_concurrent: int = 2
    max_visits: int = 100
    max_time: float = 300
    overrides: tuple = ()
    disabled_fields: tuple = ()
    human_model: bool = False
    model: str = "default"

    def __post_init__(self):
        if (
            type(self.max_concurrent) is not int
            or not 1 <= self.max_concurrent <= 64
            or type(self.max_visits) is not int
            or not 1 <= self.max_visits <= 2_000_000_000
            or type(self.max_time) not in (int, float)
            or not 0 < self.max_time <= 3600
            or type(self.human_model) is not bool
            or not isinstance(self.model, str)
        ):
            raise ValueError("invalid_local_limits")
        if set(self.overrides) - CATALOGUE["override_fields"].keys():
            raise ValueError("unknown_local_override")
        if set(self.disabled_fields) - CATALOGUE["query_fields"].keys():
            raise ValueError("unknown_disabled_field")


@dataclass
class Permit:
    owner: "Resources"
    query: dict
    requested: dict
    accepted: dict
    cost: int
    released: bool = False
    bound: bool = False
    required_outputs: tuple = ()
    engine: object = None
    startup: bool = False

    def release(self):
        if not self.released:
            self.released = True
            self.owner.used -= self.cost


class Resources:
    def __init__(self, policy):
        self.policy = policy
        self.used = 0
        self.paused = False
        self.handles = {}
        self.engine = None

    def bind_engine(self, engine):
        self.engine = engine

    @property
    def bundle(self):
        return self.engine.bundle if self.engine and self.engine.ready else None

    @property
    def human_profiles(self):
        return (
            self.bundle.profiles
            if (
                self.bundle
                and self.policy.human_model
                and "humanSLProfile" in self.policy.overrides
                and "overrideSettings" not in self.policy.disabled_fields
            )
            else ()
        )

    @property
    def available(self):
        return max(0, self.policy.max_concurrent - self.used)

    @property
    def capabilities(self):
        return {
            "operation": "analysis",
            "baseline": CATALOGUE["baseline"],
            "query_fields": sorted(
                set(CATALOGUE["query_fields"])
                - {"id", "maxVisits"}
                - set(self.policy.disabled_fields)
            ),
            "overrides": [
                key
                for key in self.policy.overrides
                if self.human_profiles or not key.startswith("human")
            ],
            "human_model": bool(self.human_profiles),
            "human_profiles": list(self.human_profiles),
            **({"bundle_id": self.bundle.id} if self.bundle else {}),
            **(
                {"score_perspective": "BLACK"}
                if self.engine and getattr(self.engine, "score_perspective", None) == "BLACK"
                else {}
            ),
            "model": self.policy.model,
            "max_turns": self.policy.max_concurrent,
        }

    def admit(self, query, budget, *, required_outputs=(), model=None):
        try:
            validate_query(query)
        except ProtocolError:
            raise AdmissionError("invalid_query") from None
        if self.paused:
            raise AdmissionError("paused")
        if model is not None and model != self.policy.model:
            raise AdmissionError("model_mismatch")
        if set(query) & set(self.policy.disabled_fields):
            raise AdmissionError("unsupported_field")
        overrides = query.get("overrideSettings", {})
        if set(overrides) - set(self.policy.overrides):
            raise AdmissionError("unsupported_override")
        if any(key.startswith("human") for key in overrides) and not self.human_profiles:
            raise AdmissionError("human_model_unavailable")
        needs_human = any(key.startswith("human") for key in overrides) or any(
            key.startswith("human") for key in required_outputs
        )
        if self.human_profiles and needs_human:
            if not overrides.get("humanSLProfile"):
                raise AdmissionError("human_profile_required")
            if overrides["humanSLProfile"] not in self.human_profiles:
                raise AdmissionError("unsupported_human_profile")
        supported = set(
            CATALOGUE["response_fields"] + CATALOGUE["move_fields"] + CATALOGUE["root_fields"]
        )
        if not self.human_profiles:
            supported = {field for field in supported if not field.startswith("human")}
        if set(required_outputs) - supported:
            raise AdmissionError("unsupported_output")
        flags = {
            "policy": "includePolicy",
            "humanPolicy": "includePolicy",
            "ownership": "includeOwnership",
            "ownershipStdev": "includeOwnershipStdev",
            "pvVisits": "includePVVisits",
            "pvEdgeVisits": "includePVVisits",
            "noResultValue": "includeNoResultValue",
        }
        if any(field in flags and not query.get(flags[field]) for field in required_outputs):
            raise AdmissionError("missing_output_option")
        if (
            set(budget) != {"maxVisits", "maxTime"}
            or type(budget["maxVisits"]) is not int
            or not 1 <= budget["maxVisits"] <= 2e9
            or type(budget["maxTime"]) not in (int, float)
            or not 0 < budget["maxTime"] <= 3600
        ):
            raise AdmissionError("invalid_budget")
        cost = len(query.get("analyzeTurns", [len(query["moves"])]))
        if cost > self.available:
            raise AdmissionError("busy")
        self.used += cost
        return Permit(
            self,
            copy.deepcopy(query),
            copy.deepcopy(budget),
            {
                "maxVisits": min(budget["maxVisits"], self.policy.max_visits),
                "maxTime": min(budget["maxTime"], self.policy.max_time),
            },
            cost,
            required_outputs=tuple(required_outputs),
            engine=self.engine,
        )

    def reserve_startup(self, query, budget, *, required_outputs):
        if self.used:
            raise AdmissionError("startup_requires_idle_resources")
        self.used += 1
        return Permit(
            self,
            copy.deepcopy(query),
            copy.deepcopy(budget),
            {
                "maxVisits": min(budget["maxVisits"], self.policy.max_visits),
                "maxTime": min(budget["maxTime"], self.policy.max_time),
            },
            1,
            required_outputs=tuple(required_outputs),
            startup=True,
        )

    async def execute(self, engine, permit):
        if permit.owner is not self or permit.released or permit.bound:
            raise AdmissionError("invalid_permit")
        permit.bound = True
        try:
            if permit.engine is not None and permit.engine is not engine and not permit.startup:
                raise AdmissionError("engine_generation_mismatch")
            handle = await engine.submit(
                permit.query,
                permit.accepted,
                required_outputs=permit.required_outputs,
                startup=permit.startup,
            )
            self.handles[handle.id] = handle

            def release(_future):
                self.handles.pop(handle.id, None)
                permit.release()

            handle.done.add_done_callback(release)
            if self.paused:
                await handle.cancel("paused")
            return handle
        except BaseException:
            permit.release()
            raise

    async def pause(self):
        self.paused = True
        for handle in list(self.handles.values()):
            await handle.cancel("paused")

    def resume(self):
        self.paused = False
