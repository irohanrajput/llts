# Not built

## 2D — the learning loop

The parser refuses to guess, so `"paid Rs 2,550 against 4521"` never links: `against` is not a known cue, and the reference lands in `unresolved_mentions` with `cluster_key = "against"`.

Fixing it must **generalise, or the owner quits after five taps.** So a tap teaches a *rule*, not a row: the owner is shown one prompt per `cluster_key` ("13 messages say `against NNNN` — is that an order?"), a Yes writes one `learned` row into `lexicon`, and a backfill re-parses history — that message and every future `against NNNN` links itself. **One tap, N links, and it never asks again.** Friction that decays instead of a permanent tax.

The same tap belongs on the **read** side, where it costs nothing extra. `"how's floor 2"` fails because `floor` is not a cue we know — so instead of a shrug, ask: *"I don't know what `floor` means. Is it a machine?"* One tap, and the question answers itself while every past `floor N` message links retroactively. The chain is the same on both sides: **parser → LLM fallback → still nothing → ask the human, once, and remember the answer.**

This is only safe because `mentions` is *derived*: entries are immutable, so extraction is a pure function that can be re-run over history at any time. Being strict costs recall today, which is recoverable; being loose costs correctness, which is not.

## Free-form questions (Level 3.5's `/ask`)

`GET /v1/entities?q=…&summary=true` answers *"tell me about X"* — you name the entity, we fetch its mentions, the model reads only those. It cannot answer *"which shipment is delayed?"*, because the answer **is** an entity rather than the subject of the question, and the retrieval is a search rather than an index seek.

That needs a different retriever (keyword/FTS over the business's messages, ranked) feeding **the same grounded-summary and the same citation gate**. The gate is the reusable part; only the way evidence is gathered changes.

## Coverage

Cheaper than either, and a real correctness hole: `LEFT JOIN mentions … WHERE m.entry_id IS NULL` — an entry linked to nothing is currently invisible rather than merely unlinked, and an incomplete answer that *looks* complete is the one failure this system must never have.
