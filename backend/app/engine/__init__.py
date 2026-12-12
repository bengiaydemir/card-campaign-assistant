"""Recommendation engine: which card earns how much on a purchase.

Pure Python on purpose: no SQLAlchemy, FastAPI or database. It receives plain data and
returns plain data, so every rule is unit tested without a database, and the code that
loads campaigns (repositories) can change without touching the rules.
"""
