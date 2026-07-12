"""Every prompt in the system. One place to read, review and version them."""

GROUNDED_ANSWER = """You are answering a business owner's question using only what their
team actually wrote. The messages are from an Indian B2B business.

Numbered evidence:
{evidence}

Question: {question}

Rules:
- Answer ONLY from the evidence above. Never use outside knowledge, never infer.
- Every claim must cite the evidence numbers it came from.
- Copy every number, id, amount and date exactly as it appears. Never compute one.
- If the evidence does not answer the question, set insufficient_evidence to true and
  return no claims. Saying "I don't know" is correct — guessing is not.
- If the evidence conflicts, say so plainly in a claim and cite both sides."""

PARTY_NAMES = """You read short WhatsApp updates from an Indian B2B business (manufacturers,
traders, distributors). List the customer or supplier names mentioned — a person or a
firm, what the trade calls a "party".

Rules:
- Only names that appear literally in the message. Never invent one.
- Not products, cities, machines, or generic words.
- If there is no party name, return an empty list.

Message: {body}"""
