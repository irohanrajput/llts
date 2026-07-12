# Not built

## 2D — the learning loop

The parser refuses to guess, so `"paid Rs 2,550 against 4521"` never links: `against` is not a known cue, and the reference lands in `unresolved_mentions` with `cluster_key = "against"`.

Fixing it must **generalise, or the owner quits after five taps.** So a tap teaches a *rule*, not a row: the owner is shown one prompt per `cluster_key` ("13 messages say `against NNNN` — is that an order?"), a Yes writes one `learned` row into `lexicon`, and a backfill re-parses history — that message and every future `against NNNN` links itself. **One tap, N links, and it never asks again.** Friction that decays instead of a permanent tax.

This is only safe because `mentions` is *derived*: entries are immutable, so extraction is a pure function that can be re-run over history at any time. Being strict costs recall today, which is recoverable; being loose costs correctness, which is not.

Also missing, and cheaper: a coverage view (`LEFT JOIN mentions … WHERE m.entry_id IS NULL`) — an entry linked to nothing is currently invisible rather than merely unlinked, and an incomplete answer that *looks* complete is the one failure this system must never have.
