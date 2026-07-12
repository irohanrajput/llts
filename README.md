# llts

A business team sends short updates all day — *"order #4521 shipped"*, *"payment pending from Sharma"*, *"line 2 down for 2 hours"* — and the owner later asks questions and gets real answers, with the evidence attached.

FastAPI · PostgreSQL · Gemini.

## Run it

```bash
cp .env.example .env          # add GEMINI_API_KEY if you want the LLM passes
docker compose up --build     # migrates, seeds the lexicon, serves on :8000
```

`http://localhost:8000/docs` for the API. `llts-client.html` is a chat UI: send updates, then ask `@llm what is the status of order 4521`.

Without a Gemini key everything still runs — the deterministic core is the whole of Level 2's graded requirement, and the LLM passes simply no-op.

---

## The one idea

**The LLM is allowed only where the deterministic layer is structurally incapable. Not where it's inconvenient — where it's *impossible*.**

| | can code do it? | who does it |
|---|---|---|
| `order #4521`, `invoice 331`, `line 2` | **yes** — the identifier is right there | **a parser.** An LLM here is strictly worse: it can transpose a digit, it costs money, it isn't reproducible |
| `Sharma` | **no** — there is no identifier to canonicalize | **the LLM**, once, then a dictionary forever |
| *"summarise what's happening with 4521"* | no — that's language | **the LLM**, over evidence we chose, with every claim verified afterwards |

A single generic `extract_entities(text)` LLM call would mean **a language model can emit an order number**. That is the one thing this system exists to prevent, and it's why the AI surface is several narrow functions rather than one wide one — each with its own verification gate.

---

## Architecture

```mermaid
flowchart LR
    M[message] --> PARSE[parser<br/>cue + number]

    PARSE -->|order 4521| DB[(entities<br/>mentions)]
    PARSE -->|Sharma| LLM1[Gemini<br/>propose name] --> GATE1{in the text?} -->|yes| DB
    PARSE -->|shipment ?| LLM2[Gemini<br/>is it a cue?] -->|no| BIN[ignored]
    LLM2 -->|yes| TAP[ask the owner] -->|one tap| REPARSE[re-parse all history] --> DB

    GATE1 -->|no| BIN

    Q[question] --> PARSE2[the SAME parser] --> DB
    DB --> EV[only the messages<br/>that mention it] --> LLM3[Gemini<br/>summarise] --> GATE2{every number<br/>in a cited message?}
    GATE2 -->|yes| ANS[cited answer]
    GATE2 -->|no| BIN

    style GATE1 fill:#5b21b6,color:#fff
    style GATE2 fill:#5b21b6,color:#fff
    style PARSE fill:#166534,color:#fff
    style PARSE2 fill:#166534,color:#fff
    style BIN fill:#7f1d1d,color:#fff
```

Green is deterministic. Purple is a **gate** — code that verifies what a model said before it can persist or be shown.

---

## Schema

```mermaid
erDiagram
    businesses ||--o{ users : "one at a time"
    businesses ||--o{ entries : has
    businesses ||--o{ entities : has
    businesses ||--o{ lexicon : "learned terms"
    users      ||--o{ entries : authors
    entries    ||--o{ mentions : "is evidence for"
    entities   ||--o{ mentions : "is mentioned by"
    entries    ||--o{ unresolved_mentions : "the tap queue"

    businesses {
        uuid id PK
        text name
    }
    users {
        uuid id PK
        text username UK
        text password_hash
        uuid business_id FK "NULL until they join"
    }
    entries {
        uuid id PK
        uuid business_id FK
        uuid author_id FK
        text body "verbatim, immutable"
        timestamptz sent_at "the client CLAIM"
        timestamptz created_at "the server FACT"
    }
    entities {
        uuid id PK
        uuid business_id FK
        text type "order invoice machine party"
        text canonical_key "4521 · line:2 · sharma"
        text display_name
    }
    mentions {
        uuid business_id FK
        uuid entry_id FK
        uuid entity_id FK
        int span_start "the evidence anchor"
        int span_end
        text extractor "regex llm human"
    }
    unresolved_mentions {
        uuid id PK
        text text "shipment 3"
        text cluster_key "shipment"
        text reason "unknown_cue bare_number"
        timestamptz resolved_at
    }
    lexicon {
        uuid id PK
        uuid business_id FK "NULL = global seed"
        text term "order · rs · kg · shipment"
        text entity_type
        text polarity "positive guard"
        text source "seed learned"
    }
```

Three constraints do most of the work:

**`entities UNIQUE (business_id, type, canonical_key)`** — `4521` ≠ `4522` (key), `order 4521` ≠ `invoice 4521` (type), Acme's `4521` ≠ Bolt's (tenant). All three requirements, one constraint.

**`mentions` composite FKs** to `(business_id, id)` on *both* sides — a mention **physically cannot** link one business's entry to another's entity. Not a rule the code remembers; the foreign key has nothing to point at.

**`entries.sent_at` vs `created_at`** — a *claim* versus a *fact*. Phones go offline, history gets backfilled, clocks lie. That distinction is what makes reasoning over conflicting reports possible at all.

---

## The parser

It doesn't look for numbers. It looks for **`(cue, number)` pairs** — the same digits mean four different things depending on the word beside them:

```
"paid ₹2,550 for order 4521, 20 pcs, line 2 down for 2 hours"
        └─┬──┘      └──┬───┘  └─┬──┘  └─┬──┘          └─┬──┘
       amount        ORDER    quantity MACHINE       duration
       (guard)       :4521    (guard)  :line:2       (guard)

  → 2 entities. 3 numbers correctly refused. Zero LLM calls.
```

Rules: **a guard claims the number** (an amount is never an order) · **the nearest cue owns it** (`pcs` in `"20 pcs, line 2"` cannot reach past `line`) · **prefix beats suffix** (in `"order 4521 invoice 8892"`, each cue binds right) · **ambiguity → ask, never guess**.

And the rule that matters most: **fuzzy on the cue, never on the identifier.** `ordr` → `order` (a closed set of ~50 words, where a typo is recoverable). `4521` is matched by string equality only — an open set where one character means *a different real order*. Two problems that look identical and must be treated as opposites.

The same `parse()` runs on ingest **and** on the lookup query. That's why *"what is the status of order 4521"* finds the message someone typed as *"#4521 stuck"* — not by similarity, but because both reduce to the same key.

## The gates

Every LLM output is verified in code before it can persist or be shown.

**Party names** — the model returns *names only*, never spans, never ids. We locate each name in the source text ourselves. Not there → dropped. *A hallucinated party cannot become a row.*

**Answers** — every citation must point at an entry we actually retrieved, and **every number in a claim must appear verbatim in an entry that claim cites**. Fails → stripped, counted, and the owner is told. *A hallucinated order number is not unlikely; it is unrepresentable.*

The model is also forbidden to do arithmetic. *"pending 2,000"* after *"total pending 4,000"* might mean the balance is now 2,000, or that 2,000 *more* is owed — so it reports both, cited, and says it did not add them. Guessing wrong about money is worse than not answering.

**Because verification is deterministic, the prompt can afford to be generous.** Systems without a gate must write paranoid prompts, and paranoid prompts refuse questions they could plainly answer.

## The learning loop

The parser refuses to guess, so an unknown word (`shipment 3`, `floor 2`, `kaam 4521`) becomes a *question* — clustered by the **word**, not by the message.

```
GET  /v1/lexicon/pending    → "shipment" · 3 messages · e.g. "shipment 3"
POST /v1/lexicon              {"term": "shipment", "entity_type": "order"}
                            → {"linked": 3, "resolved": 3}
```

**One tap teaches a rule, not a row.** It writes one lexicon term and then **re-parses every message ever sent** — so the message that prompted the question links, *and so does every other one that used the word*. Friction that decays instead of a permanent tax.

That is only possible because `mentions` is **derived**: entries are immutable, so extraction is a pure function that can be replayed over history at any time. Being strict costs recall today, which is recoverable. Being loose costs correctness, which is not.

---

## Endpoints

```
POST   /v1/auth/signup · /login          username + password → JWT (identity only)
GET    /v1/users/me

POST   /v1/businesses                    creator auto-joins; one business per user
POST   /v1/businesses/{id}/users

POST   /v1/entries                       author + business from the token, never the body
GET    /v1/entries                       ?author_id= &from= &to= &q= &limit= &offset=
                                         append-only: no PUT, PATCH or DELETE exists

GET    /v1/entities?q=…                  the same parser reads the entity out of your question
       &summary=true                     …then answers from those messages, with citations

GET    /v1/lexicon/pending               words we saw next to a number and did not know
POST   /v1/lexicon                       teach one → re-parse all of history
POST   /v1/lexicon/ignore                "not a thing" → never asked again
```

## Tests

```bash
pytest -q
```

Deterministic, offline, free — the LLM is stubbed, so the suite asserts **when the model is *not* called** as much as what it returns. The adversarial parser table (`4521` / `4522` / `14521` / `₹4,521` / `20 pcs` / `2 hours`) and the citation gate are the parts worth reading.

## Not built

See [FUTURE.md](FUTURE.md) — free-form `/ask` (*"which shipment is delayed?"* is a **search**, not a lookup), the coverage view, and Level 3.
