# When does a pulse help another spin?

Open **Quantum network**. The initial state has every site at zero. The **Flip** branch applies an X pulse to site 0 at time zero. **Leave** applies no pulse. The goal is to read zero at site 1 at the end. Select a site to trace its movement, drag the time control and compare the two maps. All calculations run on a classical CPU.

| Try this | What to look for |
|---|---|
| Five-site open chain, default settings | The pulse reduces the target's chance of reading zero by 4.28 percentage points. Leave it alone. |
| Same chain, no links | Removing all interactions eliminates the difference at the target, up to roundoff. |
| Four-site chain, time 5, 50 steps | The pulse increases the chance by about 56 percentage points. The readout time and network both matter. |
| Strong fields, coarse steps | Look at the error interval before choosing a branch. The sign can be a discretization artifact. |

The offline casebook has five presets and complete trajectories. The self-hosted lab allows changes to the network, size, coupling, field, time, seed, disorder and integration steps.

```sh
python3 -m worldbranch spins --summary
python3 -m worldbranch spins --graph off --summary
python3 -m worldbranch spins --sites 4 --time 5 --steps 50 --summary
python3 -m worldbranch spins --sites 3 --graph ring --coupling 2 --field 2 --time 5 --steps 32 --summary
```

## What evolves

The [SDK](../worldbranch/spins.py) uses a pure state of $2^n$ complex amplitudes for two to eight sites. With $\hbar=1$, its transverse-field Ising Hamiltonian is

$$
H=-J\sum_{(i,j)\in E}Z_i Z_j-\sum_i h_i X_i.
$$

$E$ lists the links. An open chain links adjacent sites. A ring closes the chain, using each edge once. $J$ controls the interaction. $X_i$ flips a bit and $Z_i$ assigns opposite signs to zero and one. Each field $h_i$ gets a uniform offset between minus and plus the requested noise amplitude. The SDK draws one field per site, freezes it in the checkpoint and shares that realization between branches. This is static disorder. A different seed tests a different realization.

At each frame $\langle Z_i\rangle$ is the zero probability minus the one probability. Connected correlations subtract the product of individual means from the joint $ZZ$ mean. A nonzero correlation alone does not establish entanglement. The one-site entropy measures entanglement between that site and the rest for this pure state. Final loss is $P(1)$ at the target. Gain equals loss without the pulse minus loss with it. There is no physical measurement noise or hardware calibration in this calculation.

## A sign that survives refinement

Each step applies half a field evolution, the full interaction evolution, then the remaining field half. The display uses twice the requested number of steps. The coarser run supplies a diagnostic. Comparing these grids is useful even when both point in the wrong direction.

For the three-site ring in the last command, the coarse and displayed gains are +0.023433 and +0.004914. At 96 requested steps the displayed gain becomes −0.027995. Direct diagonalization gives −0.033047. The 32-step analytical interval covers the full range from −1 to +1. **Leave the direction unresolved** when the interval contains zero.

For the error calculation write $A=i\sum_i h_i X_i$ and $B=iJ\sum_{(i,j)\in E}Z_iZ_j$. A commutator $[A,B]=AB-BA$ measures the failure of the two evolutions to commute. A bound for one branch after $m$ refined steps of total duration $t$ is

$$
\epsilon=\min\left(1,\frac{t^3}{24m^2}
\left(\|[A,[A,B]]\|+2\|[B,[A,B]]\|\right)\right).
$$

The implementation upper-bounds the two operator norms using the field strengths and the links meeting each site. It bounds the gain error by twice the resulting branch bound. The [derivation](../worldbranch/spins.py) is in `_split_bound`. See [Childs et al., A Theory of Trotter Error](https://arxiv.org/abs/1912.08854) for the product-formula framework. This interval covers splitting error in ideal arithmetic. Floating-point error and uncertainty in the Hamiltonian remain separate.

## Check against independent calculations

```sh
python3 -m research.spin_check --sweep
python3 -m research.noise_check
```

Both checks use optional NumPy. The reference run used 2.3.5. The [spin check](../research/spin_check.py) constructs full matrices and independently computes each site's reduced state. Across 59 grids, the reference gains fell inside the reported bounds within tolerance. On the 42 additional grids the largest observable discrepancy from a separately assembled split evolution was $2.14\times10^{-12}$. That number measures implementation agreement. The continuous-time error can be much larger.

The [noise check](../research/noise_check.py) separately compares 324 risks in the [paired-error experiment](dependence.md) against density matrices. The largest absolute discrepancy was $4.44\times10^{-16}$ on this machine. **Circuit lab** also provides a gate editor and matched Bell phase-correction trials. These demonstrations make no claim of quantum acceleration or a quantum mechanism behind unemployment filings.
