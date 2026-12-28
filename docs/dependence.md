# When the individual rates stay fixed

Open **Paired errors** in the studio. The first example prepares two entangled qubits and asks whether to pay for perfect suppression of the first of two possible phase errors. The calculation runs on a classical CPU. All rates, the intervention and the loss are hypothetical. No claim about an existing processor follows.

| Input or outcome | Independent | Alternative |
|---|---:|---:|
| First error rate | 12% | 12% |
| Second error rate | 12% | 12% |
| Both at once | 1.44% | 10% |
| Miss target without protection | 21.12% | 4% |
| Miss target with protection | 12% | 12% |
| Cost with protection, including a fee of 0.02 | 0.14 | 0.14 |
| Preferred action | Protect | Leave |

## Why the decision flips

A Hadamard on wire 0 followed by a controlled X from 0 to 1 prepares the Bell state $(|00\rangle+|11\rangle)/\sqrt{2}$. A single Z changes the relative sign. Two Z operations on different wires cancel on this state. Reversing the preparation and testing for 00 detects an odd number of phase errors. Labeling the two marginal probabilities $a,b$ and their joint rate $q$, the miss probability is $a+b-2q$. Suppression leaves only the second error. With protection fee $c$, protection saves $a-2q-c$. The break-even joint rate is **5%**. Protecting during frequent paired errors can turn a canceling pair into a single remaining error.

The gate and error conventions follow [IBM Quantum's discussion of Pauli noise](https://quantum.cloud.ibm.com/learning/en/courses/tools-for-quantum-advantage/noise-and-errors) and its [guide to measurement bases](https://quantum.cloud.ibm.com/docs/en/qiskit/specify-observables-pauli). The two-world comparison and fee are an illustrative decision model.

Try **No decoder** in the casebook. Both phase patterns give 00 on half of direct computational-basis measurements. With a decoder, the worlds predict different miss rates. Under an equal prior and 20 independent calibration trials without protection, **three or more misses favor protection**. The gross information value is about 0.0272 loss units for one later decision. Within each world, calibration and the decision trial must be independent. Calibration cost, drift, imperfect protection, leakage and additional gate noise would require a new model.

## Run and edit

```sh
python3 -m worldbranch noise examples/noise.json --summary
python3 -m worldbranch noise examples/noise.json -o noise-trials.json
python3 -m worldbranch depend examples/backup.json --summary
python3 -m examples.backup
```

Use the studio's **Save program** button, edit its JSON and supply that file to `noise`. Specify the preparation and decoder as lists of gates, two distinct wires, a string of two error letters from `xyz`, and the exact target bit string. Wire 0 is the rightmost bit. Rotations use radians. The [register](../worldbranch/quantum.py) supports 1–12 qubits. The paired channel requires two or more. The simulator allows up to 256 gates per preparation or decoder, subject to a ceiling of 1.5 million gate-amplitude products across the four patterns.

Each pattern starts from the same prepared state. Applying the error operators and decoder gives the exact probability of the target. Suppression reuses the pattern with the first error set to zero. Four simulated branches then draw from the precomputed tables. They share uniforms for the first error, the conditional second error and the binary target measurement. This is a variance-reducing numerical coupling. It does not imply simultaneous physical observation of incompatible measurements. The seed affects the trials only. The default budget permits 4,096 branch trials. Analytic results are separate.

## Use the same calculation outside quantum simulation

The [backup example](../examples/backup.py) has two redundant links. Outage requires both to fail. With individual failure rates of 10% and 15%, independence predicts a 1.5% outage rate and the alternative assumes 8%. A perfect backup at 0.04 loss units is worthwhile only in the second case.

```python
from worldbranch import depend

test = depend(
    leave=[0, 0, 0, 1],
    protect=[0, 0, 0, 0],
    first=0.10, second=0.15, joint=0.08, fee=0.04,
)
print(test["switch"], test["max_regret"])
```

The four risks are conditional probabilities of losing one unit, in order **neither, B alone, A alone, both**. The fee is added to the protected action on every trial. Both outcomes can be uncertain for every pattern.

For fixed marginal rates the weights must be

$$
(1-a-b+q,\ b-q,\ a-q,\ q),
\qquad \max(0,a+b-1)\le q\le\min(a,b).
$$

They are nonnegative and sum to one precisely on this interval. The gain from changing actions is affine in $q$, so the two endpoints give exact bounds on gain. The largest regret of leaving is the positive part of the highest gain. The largest regret of protecting is the positive part of the negative lowest gain. `minimax` selects the better of these two fixed actions. The reported threshold is the root when unique and feasible. Exact ties favor leaving, with a numerical tolerance of $10^{-12}$. This certificate applies to the supplied tables. It cannot establish the rates or justify an intervention in the real world.

## Independent numerical check

With NumPy 2.3.5 installed, run `python3 -m research.noise_check`. A separate two-qubit implementation constructs full complex matrices, propagates a density matrix through the probability-weighted error channel, and projects onto the target. It checks both actions and both dependence assumptions for 81 configurations. The maximum absolute difference in 324 risk comparisons on the original run was about 4.44 × 10⁻¹⁶. This checks implementation agreement on these circuits. It provides no evidence about a physical device.
