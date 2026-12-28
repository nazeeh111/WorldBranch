"""A user-defined kernel. Handling speed changes both discharge and tomorrow's backlog."""

from worldbranch import Checkpoint, fork


def warehouse(state, crew, tape):
    path = []
    for day in range(5):
        orders = 30 + tape.index(21, "orders", day)
        capacity = 32 + crew * 9 + tape.index(5, "throughput", day)
        state["backlog"] += orders
        shipped = min(capacity, state["backlog"])
        state["backlog"] -= shipped
        path.append({"day": day, "arrivals": orders, "shipped": shipped, "held": state["backlog"]})
    return {"cost": sum(2 * r["held"] for r in path) + crew * 90, "path": path}


if __name__ == "__main__":
    initial = Checkpoint.freeze({"backlog": 12})
    result = fork(
        initial, {"standard": 0, "additional": 1}, warehouse, seed=381, draws=100, budget=200
    )
    for name, runs in result["branches"].items():
        print(name, sum(r["cost"] for r in runs) / len(runs))
