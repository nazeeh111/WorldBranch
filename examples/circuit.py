"""Fork an entangled checkpoint with the same readout variate on both branches."""

from worldbranch import Checkpoint, fork
from worldbranch.quantum import Register


def run(state, program, tape):
    reg = Register.load(state["amplitudes"]).run(program)
    return format(reg.sample(tape.uniform("readout")), "02b")


if __name__ == "__main__":
    bell = Register.zero(2).gate("h", 0).gate("cx", 0, 1)
    snapshot = Checkpoint.freeze({"amplitudes": bell.dump()})
    arms = {"unchanged": [], "flip": [["x", 0]]}
    print(fork(snapshot, arms, run, seed=19, draws=12)["branches"])
