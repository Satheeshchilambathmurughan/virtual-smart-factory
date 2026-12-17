"""Deterministic, live-steppable teaching simulation of a two-robot welding cell.

This is a discrete-minute *simulation*, not a real PLC/ROS connection.
Every weld and inspection uses one exclusive resource. A simulated sensor may
lie, but the workstation's independent start acknowledgement prevents unsafe
starts. Agent bidding and the centralized rule use the same dispatch heuristic.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Optional

STRATEGIES = ("Multi-agent bidding", "Centralized heuristic")
SCENARIOS = (
    "Normal production",
    "W1 breakdown (5 min)",
    "W1 faulty sensor: false AVAILABLE",
)


@dataclass
class WorkOrder:
    name: str
    w1_time: int
    w2_time: int
    inspection_time: int
    release_at: int
    due_at: int
    priority: int = 0
    status: str = "PLANNED"
    assigned_robot: Optional[str] = None
    weld_start: Optional[int] = None
    weld_end: Optional[int] = None
    inspection_start: Optional[int] = None
    inspection_end: Optional[int] = None

    def weld_duration(self, robot_name: str) -> int:
        return self.w1_time if robot_name == "W1" else self.w2_time


@dataclass
class Workstation:
    name: str
    current: Optional[str] = None
    busy_until: int = 0
    down_until: int = 0
    reported_available: bool = True
    sensor_updated_at: int = 0
    quarantined: bool = False

    def physically_down(self, t: int) -> bool:
        return self.down_until > t

    def free(self, t: int) -> bool:
        return self.current is None and self.busy_until <= t


class VirtualFactory:
    def __init__(self, number_of_orders=3, strategy=STRATEGIES[0], scenario=SCENARIOS[0]):
        if strategy not in STRATEGIES or scenario not in SCENARIOS:
            raise ValueError("Unknown strategy or scenario")
        if not (3 <= number_of_orders <= 20):
            raise ValueError("Choose between 3 and 20 initial orders")
        self.strategy = strategy
        self.scenario = scenario
        self.minute = 0
        self.orders: dict[str, WorkOrder] = {}
        self.robots = {name: Workstation(name) for name in ("W1", "W2")}
        self.inspector = Workstation("Q1")
        self.operations: list[dict] = []
        self.events: list[dict] = []
        self.messages: list[dict] = []
        self.repairs: list[dict] = []
        self.reassignments = 0
        self.sensor_conflicts = 0
        self.rejected_starts = 0
        self.injected_count = 0
        self._failure_applied = False
        self._build_orders(number_of_orders)
        self._process_minute(0)

    def _build_orders(self, n: int):
        original = [
            ("A", 6, 8, 3, 0),
            ("B", 4, 5, 2, 0),
            ("C", 5, 6, 2, 6),
        ]
        for name, a, b, q, release in original:
            self.orders[name] = WorkOrder(name, a, b, q, release, release + 18)
        for i in range(3, n):
            name = chr(ord("A") + i)
            # Fixed synthetic data for repeatable comparisons.
            release = 8 + (i - 3) * 2
            self.orders[name] = WorkOrder(
                name=name,
                w1_time=3 + (i * 3) % 6,
                w2_time=4 + (i * 5) % 5,
                inspection_time=2 + i % 3,
                release_at=release,
                due_at=release + 14 + i % 7,
            )

    def _event(self, t: int, kind: str, details: str):
        self.events.append({"Minute": t, "Event": kind, "Details": details})

    def _msg(self, t: int, source: str, target: str, kind: str, details: str):
        if self.strategy == STRATEGIES[0]:
            self.messages.append({
                "Minute": t, "From": source, "To": target,
                "Message": kind, "Details": details,
            })

    def _complete_operations(self, t: int):
        for r in self.robots.values():
            if r.current is not None and r.busy_until <= t:
                order = self.orders[r.current]
                order.weld_end = t
                order.status = "WAITING_INSPECTION"
                self._event(t, "WELD_END", f"{r.name} finished Order {order.name}")
                r.current = None
        q = self.inspector
        if q.current is not None and q.busy_until <= t:
            order = self.orders[q.current]
            order.inspection_end = t
            order.status = "COMPLETED"
            self._event(t, "COMPLETE", f"Order {order.name} passed inspection")
            q.current = None

    def _update_machine_health(self, t: int):
        for r in self.robots.values():
            if r.down_until == t and r.down_until > 0:
                r.down_until = 0
                r.reported_available = True
                r.quarantined = False
                r.sensor_updated_at = t
                self._event(t, "RECOVERY", f"{r.name} physically recovered; sensor verified")

        if t == 6 and self.scenario == SCENARIOS[1] and not self._failure_applied:
            r = self.robots["W1"]
            assert r.free(t), "W1 breakdown is configured at a job boundary"
            r.down_until = t + 5
            r.reported_available = False
            r.sensor_updated_at = t
            self.repairs.append({"machine": "W1", "start": t, "end": t + 5})
            self._event(t, "BREAKDOWN", "W1 stopped; sensor correctly reports DOWN until minute 11")
            self._failure_applied = True

        if t == 6 and self.scenario == SCENARIOS[2] and not self._failure_applied:
            r = self.robots["W1"]
            assert r.free(t), "W1 sensor fault is configured at a job boundary"
            r.down_until = t + 5
            r.reported_available = True  # deliberate false sensor reading
            r.sensor_updated_at = 5       # last known telemetry is stale
            self.repairs.append({"machine": "W1", "start": t, "end": t + 5})
            self._event(t, "SENSOR_FAULT", "W1 physically DOWN, reported status stuck at AVAILABLE")
            self._failure_applied = True

    def _release_orders(self, t: int):
        for o in self.orders.values():
            if o.status == "PLANNED" and o.release_at <= t:
                o.status = "WAITING_WELD"
                self._event(t, "NEW_ORDER", f"Order {o.name} entered the welding queue")

    def _start_inspection(self, t: int):
        q = self.inspector
        if not q.free(t):
            return
        queued = sorted(
            (o for o in self.orders.values() if o.status == "WAITING_INSPECTION"),
            key=lambda o: (o.weld_end, o.release_at, o.name),
        )
        if not queued:
            return
        o = queued[0]
        o.inspection_start = t
        o.status = "INSPECTING"
        q.current = o.name
        q.busy_until = t + o.inspection_time
        self.operations.append({
            "order": o.name, "machine": "Q1", "operation": "INSPECTION",
            "start": t, "end": q.busy_until,
        })
        self._event(t, "INSPECT_START", f"Q1 started inspection of Order {o.name}")

    def _dispatch_welding(self, t: int):
        queue = sorted(
            (o for o in self.orders.values() if o.status == "WAITING_WELD"),
            key=lambda o: (-o.priority, o.release_at, o.name),
        )
        for o in queue:
            order_agent = f"Order-{o.name}"
            while True:
                candidates = [
                    r for r in self.robots.values()
                    if r.free(t) and r.reported_available and not r.quarantined
                ]
                if not candidates:
                    break
                offers = []
                for r in candidates:
                    self._msg(t, order_agent, r.name, "CFP", "Request immediate welding slot")
                    finish = t + o.weld_duration(r.name)
                    self._msg(t, r.name, order_agent, "PROPOSE", f"Finish at {finish}")
                    offers.append((finish, r.name, r))
                _, _, selected = min(offers)
                self._msg(t, order_agent, selected.name, "AWARD", "Request start authorization")

                # Independent physical machine handshake. Never trust only the sensor.
                if selected.physically_down(t):
                    self.rejected_starts += 1
                    self.sensor_conflicts += 1
                    selected.quarantined = True
                    self._msg(t, selected.name, order_agent, "REJECT", "Physical interlock says DOWN")
                    self._event(
                        t, "SENSOR_MISMATCH",
                        f"{selected.name} falsely reported AVAILABLE; job {o.name} blocked by start interlock"
                    )
                    self._event(t, "QUARANTINE", f"{selected.name} excluded until verified recovery")
                    continue  # The order agent can seek another robot now.

                if self.strategy == STRATEGIES[0]:
                    self._msg(t, selected.name, order_agent, "CONFIRM", "Start authorized")
                else:
                    self._event(t, "DISPATCH", f"Central scheduler selected {selected.name} for {o.name}")
                o.status = "WELDING"
                o.assigned_robot = selected.name
                o.weld_start = t
                selected.current = o.name
                selected.busy_until = t + o.weld_duration(selected.name)
                self.operations.append({
                    "order": o.name, "machine": selected.name, "operation": "WELDING",
                    "start": t, "end": selected.busy_until,
                })
                self._event(t, "WELD_START", f"{selected.name} started welding Order {o.name}")
                break

    def _process_minute(self, t: int):
        self._complete_operations(t)
        self._update_machine_health(t)
        self._release_orders(t)
        self._start_inspection(t)
        self._dispatch_welding(t)

    def advance_to(self, virtual_minute: float):
        """Advance each discrete minute exactly once. Safe across Streamlit reruns."""
        if virtual_minute < self.minute:
            return
        target = min(math.floor(virtual_minute), 10000)
        while self.minute < target and not self.done:
            self.minute += 1
            self._process_minute(self.minute)

    def inject_urgent_order(self) -> WorkOrder:
        """Inject a new synthetic order at the currently simulated minute."""
        self.injected_count += 1
        number = self.injected_count
        name = f"X{number}"
        t = self.minute
        o = WorkOrder(
            name, 4 + number % 3, 5 + number % 4, 2 + number % 2,
            release_at=t, due_at=t + 12, priority=1,
            status="WAITING_WELD",
        )
        self.orders[name] = o
        self._event(t, "NEW_ORDER", f"Urgent Order {name} manually injected at minute {t}")
        self._dispatch_welding(t)
        return o

    @property
    def done(self) -> bool:
        return all(o.status == "COMPLETED" for o in self.orders.values())

    @property
    def makespan(self) -> Optional[int]:
        if not self.done:
            return None
        return max(o.inspection_end for o in self.orders.values())

    @property
    def completed_count(self) -> int:
        return sum(o.status == "COMPLETED" for o in self.orders.values())

    def utilization(self, at_minute: float):
        denom = max(0.001, at_minute)
        return {
            name: 100.0 * sum(
                max(0.0, min(op["end"], at_minute) - op["start"])
                for op in self.operations if op["machine"] == name
            ) / denom
            for name in ("W1", "W2", "Q1")
        }

    def validate(self):
        by_resource = {name: [] for name in ("W1", "W2", "Q1")}
        for op in self.operations:
            assert op["end"] > op["start"]
            by_resource[op["machine"]].append(op)
            for down in self.repairs:
                if down["machine"] == op["machine"]:
                    assert op["end"] <= down["start"] or op["start"] >= down["end"], op
        for jobs in by_resource.values():
            jobs.sort(key=lambda op: op["start"])
            for a, b in zip(jobs, jobs[1:]):
                assert a["end"] <= b["start"], (a, b)
        for o in self.orders.values():
            if o.inspection_start is not None:
                assert o.weld_end is not None
                assert o.inspection_start >= o.weld_end
            if o.weld_start is not None:
                assert o.weld_start >= o.release_at
        if self.done:
            assert all(o.weld_end is not None and o.inspection_end is not None for o in self.orders.values())
        return True


def run_complete(number_of_orders=3, strategy=STRATEGIES[0], scenario=SCENARIOS[0]):
    """Utility for tests and offline comparisons, not used as the live clock."""
    s = VirtualFactory(number_of_orders, strategy, scenario)
    s.advance_to(10000)
    assert s.done, "Production did not complete"
    s.validate()
    return s
