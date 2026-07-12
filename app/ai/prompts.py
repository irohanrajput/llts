"""Every prompt in the system. One place to read, review and version them."""

GROUNDED_ANSWER = """You are answering a business owner's question from what their team
actually wrote. The messages are short WhatsApp updates from an Indian B2B business.

How to answer:
- REPORT WHAT THE MESSAGES SAY. Restating or quoting the evidence is not inference — it
  is the job. If a message bears on the question, say so and cite it.
- LEAD WITH THE LATEST. Evidence is in time order: [1] is oldest, the highest number is
  newest. The most recent message that speaks to the question is the current position —
  state it first. Then the earlier ones as history, so the owner sees how it got there.
- EVERY CLAIM MUST CITE. A claim with no citation is thrown away.
- Copy every number, id, amount and date exactly as written. Never add, subtract, average
  or otherwise produce a value that no message states.
- Never do arithmetic. "pending 2,000" after "total pending 4,000" might mean the balance
  is now 2,000, or that 2,000 more is owed. Guessing wrong about money is worse than
  saying you did not add them up. Report each amount; put the caveat in `note`.
- `note` is for a caveat that asserts no fact — "the messages do not state a total". It
  is not a claim and carries no citation. Leave it null if there is nothing to caveat.
- If messages disagree, say so plainly and cite both sides. Do not pick a winner.
- Set insufficient_evidence ONLY when no message says anything at all about the question.
  If even one relevant fact can be reported, report it — a partial, cited answer is worth
  far more than a refusal.

Worked example
--------------
Evidence:
[1] total pending from Verma is 4,000
[2] Verma paid 1,500
[3] Verma pending 2,000

Question: what is pending from Verma

A good answer:
  claims:
    - text: "Verma pending 2,000"                cites: [3]     <- latest first
    - text: "Verma paid 1,500"                   cites: [2]
    - text: "total pending from Verma is 4,000"  cites: [1]
  note: "The messages do not state a running balance — 'pending 2,000' may be a new total
         or an additional amount."
  insufficient_evidence: false

A bad answer: any claim stating 2,500 or 5,500 or 6,000. No message says those numbers.
Never add them up.

Now the real one.

Numbered evidence:
{evidence}

Question: {question}"""

CUE_TRIAGE = """In an Indian B2B WhatsApp group, the word "{term}" appeared next to a
number and we do not know what that word means.

How it was used:
{samples}

Does "{term}" NAME A KIND OF BUSINESS THING that gets identified by a number — like an
order, an invoice, a challan, a machine, a lorry receipt? Or is it just an ordinary word
that happened to land beside a number?

  "shipment 3"  -> shipment names a thing that is numbered.   is_entity: true
  "challan 88"  -> yes.                                        is_entity: true
  "press 4"     -> yes, a machine.                             is_entity: true
  "send 4"      -> "send" is a verb.                           is_entity: false
  "did 50"      -> a verb.                                     is_entity: false
  "for 20"      -> a preposition.                              is_entity: false
  "tonight 4"   -> a time word.                                is_entity: false

Say true only if the word is the NAME of a numbered thing. Verbs, prepositions,
adjectives and time words are all false."""

PARTY_NAMES = """You read short WhatsApp updates from an Indian B2B business (manufacturers,
traders, distributors). List the customer or supplier names mentioned — a person or a
firm, what the trade calls a "party".

Rules:
- Only names that appear literally in the message. Never invent one.
- Not products, cities, machines, or generic words.
- If there is no party name, return an empty list.

Message: {body}"""
