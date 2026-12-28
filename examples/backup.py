"""Hypothetical failure of two redundant links. Only a joint failure interrupts service."""

from worldbranch import depend

result = depend(
    leave=[0, 0, 0, 1],
    protect=[0, 0, 0, 0],
    first=0.10,
    second=0.15,
    joint=0.08,
    fee=0.04,
    draws=128,
    seed=9,
)
for name, case in result["worlds"].items():
    print(name, case["action"], round(case["gain"], 4))
print("Break-even probability of simultaneous loss", result["switch"])
print("Worst-case regret", result["max_regret"])
assert result["reversal"] and result["switch"] == 0.04
