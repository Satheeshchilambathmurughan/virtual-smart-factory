"""Small, reproducible discrete-event virtual welding factory simulator.

This educational model has three orders and two parallel welding robots. Orders
are released at t=0. Weld operations are non-preemptive. All times are minutes.
"""

from dataclasses import dataclass, field
from heapq import heappop, heappush
from itertools import count


@dataclass
class Order:
    name: str
    welding_times: dict[str, int]
    inspection_time: int


@dataclass
class WeldingRobot:
    name: str
    bookings: list[dict] = field(default_factory=list)
    down_until: int = 0

    def propose(self, order: Order, now: int) -> dict:
        last_end = max((b["end"] for b in self.bookings), default=0)
        start = max(now, last_end, self.down_until)
        return {"start": start, "end": start + order.welding_times[self.name]}

    def accept(self, order: Order, proposal: dict) -> dict:
        operation = {
            "order": order.name,
            "machine": self.name,
            "operation": "WELDING",
            **proposal,
        }
        self.bookings.append(operation)
        return operation


@dataclass
class Inspector:
    available_at: int = 0

    def reserve(self, order: Order, ready_at: int) -> dict:
        start = max(ready_at, self.available_at)
        end = start + order.inspection_time
        self.available_at = end
        return {
            "order": order.name,
            "machine": "Q1",
            "operation": "INSPECTION",
            "start": start,
            "end": end,
        }


STRATEGIES = ("Multi-agent bidding", "Centralized heuristic")
SCENARIOS = (
    "Normal production",
    "Breakdown: wait for repair",
    "Breakdown: dynamic rescheduling",
)


def simulate(
    strategy: str = "Multi-agent bidding",
    scenario: str = "Breakdown: dynamic rescheduling",
    repair_minutes: int = 5,
) -> dict:
    """Simulate one deterministic factory run.

    Both strategies use the same earliest-completion decision rule. In the MAS
    version, orders solicit and accept robot proposals; the centralized version
    reads robot estimates directly. This isolates differences in coordination,
    *not* optimization performance.
    """
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {strategy}")
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario}")
    if not isinstance(repair_minutes, int) or repair_minutes < 1:
        raise ValueError("repair_minutes must be a positive integer")

    orders = {
        o.name: o
        for o in [
            Order("A", {"W1": 6, "W2": 8}, 3),
            Order("B", {"W1": 4, "W2": 5}, 2),
            Order("C", {"W1": 5, "W2": 6}, 2),
        ]
    }
    robots = {name: WeldingRobot(name) for name in ("W1", "W2")}
    inspector = Inspector()
    is_mas = strategy == "Multi-agent bidding"
    has_breakdown = scenario != "Normal production"
    allow_reassignment = scenario == "Breakdown: dynamic rescheduling"
    breakdown_at = 6

    pending = []
    serial = count()
    assigned = {}
    completed_operations = []
    communications = []
    event_log = []
    repair_windows = []
    reassignments = 0

    def schedule_event(t, priority, name, task=None):
        heappush(pending, (t, priority, next(serial), name, task))

    def record_event(t, event, description):
        event_log.append({"Minute": t, "Event": event, "Details": description})

    def message(t, sender, recipient, msg_type, detail):
        communications.append(
            {"Minute": t, "From": sender, "To": recipient,
             "Message": msg_type, "Details": detail}
        )

    def allocate(order, now, eligible=None):
        """Order-led proposals (MAS) or central earliest-finish assignment."""
        candidates = eligible if eligible is not None else list(robots.values())
        proposals = []
        order_name = f"Order-{order.name}"

        for robot in candidates:
            if is_mas:
                message(now, order_name, robot.name, "CFP", "Request welding slot")
            proposal = robot.propose(order, now)
            if is_mas:
                message(
                    now, robot.name, order_name, "PROPOSE",
                    f"Start {proposal['start']}, finish {proposal['end']}",
                )
            proposals.append((proposal["end"], robot.name, robot, proposal))

        _, _, winner, proposal = min(proposals)
        if is_mas:
            message(
                now, order_name, winner.name, "AWARD",
                f"Reservation {proposal['start']}-{proposal['end']}",
            )
        task = winner.accept(order, proposal)
        if is_mas:
            message(now, winner.name, order_name, "CONFIRM", "Reservation accepted")
        else:
            record_event(now, "DISPATCH", f"Central scheduler assigned Order {order.name} to {winner.name}")

        assigned[order.name] = task
        schedule_event(task["start"], 2, "WELD_START", task)
        return task

    for order in orders.values():
        allocate(order, 0)

    if has_breakdown:
        schedule_event(breakdown_at, 1, "BREAKDOWN")

    while pending:
        now, _, _, event, task = heappop(pending)

        if event == "BREAKDOWN":
            broken = robots["W1"]
            broken.down_until = breakdown_at + repair_minutes
            repair_windows.append(
                {"machine": "W1", "start": now, "end": broken.down_until}
            )
            record_event(now, "BREAKDOWN", f"W1 unavailable until minute {broken.down_until}")

            # Only reservations that have NOT begun can be canceled.
            affected = [b for b in broken.bookings if b["start"] >= now]
            for old in affected:
                broken.bookings.remove(old)
                name = old["order"]
                record_event(now, "CANCEL", f"Cancel Order {name}'s unstarted W1 reservation")
                if allow_reassignment:
                    new = allocate(orders[name], now)
                    if new["machine"] != old["machine"]:
                        reassignments += 1
                        record_event(now, "REASSIGN", f"Order {name}: W1 -> {new['machine']}")
                    else:
                        record_event(now, "RESCHEDULE", f"Order {name} remains on W1")
                else:
                    new = allocate(orders[name], now, eligible=[broken])
                    record_event(now, "WAIT", f"Order {name} will resume on W1 at minute {new['start']}")

            schedule_event(broken.down_until, 1, "RECOVERY")

        elif event == "RECOVERY":
            record_event(now, "RECOVERY", "W1 repaired")

        elif event == "WELD_START":
            if assigned[task["order"]] is not task:
                continue  # Old appointment was invalidated by rescheduling.
            if now < robots[task["machine"]].down_until:
                raise AssertionError("A weld started while its robot was unavailable")
            record_event(now, "WELD_START", f"{task['machine']} starts Order {task['order']}")
            schedule_event(task["end"], 0, "WELD_END", task)

        elif event == "WELD_END":
            completed_operations.append(task)
            name = task["order"]
            record_event(now, "WELD_END", f"{task['machine']} finishes Order {name}")
            inspection = inspector.reserve(orders[name], now)
            record_event(
                now, "INSPECTION_BOOKED",
                f"Order {name}: Q1 reserved {inspection['start']}-{inspection['end']}",
            )
            schedule_event(inspection["start"], 3, "INSPECT_START", inspection)
            schedule_event(inspection["end"], 0, "INSPECT_END", inspection)

        elif event == "INSPECT_START":
            record_event(now, "INSPECT_START", f"Q1 starts inspecting Order {task['order']}")

        elif event == "INSPECT_END":
            completed_operations.append(task)
            record_event(now, "COMPLETE", f"Order {task['order']} passes inspection")

    completed_operations.sort(key=lambda t: (t["start"], t["end"], t["machine"]))
    makespan = max(t["end"] for t in completed_operations)
    completion = {
        name: next(
            task["end"] for task in completed_operations
            if task["order"] == name and task["operation"] == "INSPECTION"
        )
        for name in orders
    }
    busy = {
        name: sum(
            task["end"] - task["start"]
            for task in completed_operations if task["machine"] == name
        )
        for name in ("W1", "W2", "Q1")
    }

    result = {
        "strategy": strategy,
        "scenario": scenario,
        "repair_minutes": repair_minutes,
        "schedule": completed_operations,
        "events": event_log,
        "messages": communications,
        "repairs": repair_windows,
        "makespan": makespan,
        "completed_orders": len(completion),
        "completion_times": completion,
        "mean_flow_time": sum(completion.values()) / len(completion),
        "throughput_per_hour": 60 * len(completion) / makespan,
        "utilization": {machine: 100 * busy_time / makespan for machine, busy_time in busy.items()},
        "reassignments": reassignments,
    }
    validate_schedule(result)
    return result


def validate_schedule(result: dict) -> None:
    tasks = result["schedule"]
    for name in ("A", "B", "C"):
        welds = [t for t in tasks if t["order"] == name and t["operation"] == "WELDING"]
        inspections = [t for t in tasks if t["order"] == name and t["operation"] == "INSPECTION"]
        assert len(welds) == 1 and len(inspections) == 1
        assert inspections[0]["start"] >= welds[0]["end"]
    for machine in ("W1", "W2", "Q1"):
        jobs = sorted((t for t in tasks if t["machine"] == machine), key=lambda t: t["start"])
        for earlier, later in zip(jobs, jobs[1:]):
            assert earlier["end"] <= later["start"], f"Overlapping tasks on {machine}"
        for job in jobs:
            assert job["start"] < job["end"]
            for outage in result["repairs"]:
                if machine == outage["machine"]:
                    assert job["end"] <= outage["start"] or job["start"] >= outage["end"]
