"""Every prompt in the system. One place to read, review and version them."""

PARTY_NAMES = """You read short WhatsApp updates from an Indian B2B business (manufacturers,
traders, distributors). List the customer or supplier names mentioned — a person or a
firm, what the trade calls a "party".

Rules:
- Only names that appear literally in the message. Never invent one.
- Not products, cities, machines, or generic words.
- If there is no party name, return an empty list.

Message: {body}"""
