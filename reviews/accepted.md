# Review and replication record

Two reviewers independently examined finite input sets. Each reviewer was a separate model agent started with fresh context (`fork_turns="none"`). The readers could inspect the packet and calculate checks. They had no editing assignment or lead transcript. This was a bounded technical review. No human peer review or publication decision has taken place.

## Method review

The methods reviewer challenged attribution, subgroup composition, individual week influence, resource accounting and the routing controls. The [original review](methods.md) and [resolution](methods-disposition.md) are separate. The earlier combined starred-or-zero summary is superseded. The private local packet store preserves the snapshots.

- Reading packet `59245e7552ca12ca11ab9b89f5ac6be1538207792ecee5a79f077bdf8189b959`
- Verified revision `51ddaac2eb453c8175b9174dcbb176fa75193e306e65520dcbc158a693ad9dd2`

## Manuscript review

The paper reviewer reconstructed the numerical results, checked the proofs and identified a decisive one-call benchmark. The [original review](paper.md) and [resolution](paper-disposition.md) document each finding. The first reading used a frozen version of the figure source. The revised packet records the final displays, paper, evidence and distributable files.

- Reading packet `7c5200515798d439154127a6dea703f4a4d04b3bf8dd6e617f2699d99ca7ede6`
- Verified revision `ee737224c35dd81a3eec4292b4896f298fbd993c99631b6a90573c54d84fefcd`

The IDs identify versioned review inputs. A verified digest establishes file integrity. The review findings require separate empirical checks. Both revisions passed their respective current-file checks at acceptance.

## Public checks

From a fresh clone of [the fixed replication revision](https://github.com/nazeeh111/WorldBranch/tree/37242353d63a3a50d8caf188c1fd20b3898074d8), `python3 -m research.rebuild run` matched the Washington forecast and shocks, event order, settled count, numerical study, chronology, allocation, sensitivity, screening, rewiring, pooling, recorded interviews and exported HTML. It checked all 51 outstanding originals against the archive. This replays recorded responses. It cannot establish a model's training contents or reproduce historical machine load.

The [source ZIP](../output/claims-arxiv.zip) was extracted into a fresh directory and compiled twice with pdfLaTeX, shell escape disabled. The log had no box, reference, citation or missing glyph warnings. I inspected all 16 pages at a 1,050-pixel long edge and checked the PDF link destinations and the source bibliography. After text edits on pages 5, 9 and 15, I rendered the complete bundle again. Thirteen page images were byte-identical. I visually checked all three changed pages. The public links identify the source repository.

| Artifact | SHA-256 |
|---|---|
| `output/claims-arxiv.zip` | `d00d0cf8cb0d1c2ab1b3502585a8a325590a1ea8e1596c27fa132d3f7a5da2d3` |
| `output/pdf/claims.pdf` | `8a07c4d1695bc4d1487e41fa9c75736055e64fd2fe681435bb3af168a5c42482` |

The [submission notes](../manuscripts/README.md) list the author and metadata decisions needed before upload.

## Later software revisions

The accepted paper packet names files from the replication revision and the linked [paper release](https://github.com/nazeeh111/WorldBranch/commit/c923ddc25c4d392e8bde1b241e7a42f15900efee). Later changes to archive loading, additional simulations, simultaneous commuting changes, and follow-up interviews are separate work. Use the linked revision to compare original review inputs. The later experiments have their own tests and do not expand the scope of the manuscript review.
