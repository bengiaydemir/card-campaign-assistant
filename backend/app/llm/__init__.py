"""Turning a free-text purchase description into structured fields with a language model.

Everything provider-specific lives here. The rest of the app sees only ``PurchaseParser``
and ``ParsedPurchase``, so a provider can be swapped without touching the engine or the API.
"""
