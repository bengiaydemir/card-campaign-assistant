"""Finding catalog names in what a user wrote, with Turkish case rules.

Shared by the mock parser (which looks names up) and the grounding check (which makes sure
a model's merchant is one the text names), so both read a text the same way.
"""

import re


def turkish_lower(text: str) -> str:
    """Lower case with Turkish rules: "I" is "ı" and "İ" is "i" ("IŞIK" -> "ışık")."""
    return text.replace("I", "ı").replace("İ", "i").lower()


def named_in(name: str, text: str) -> bool:
    """Whether the first word of ``name`` starts a word of ``text``, with Turkish case
    rules: "Shell Recharge" is named in "Shell'de şarj", "Amazon.com.tr" in "Amazon'dan"."""
    first_word = re.split(r"[\W_]+", turkish_lower(name), maxsplit=1)[0]
    return (
        bool(first_word)
        and re.search(rf"(?<!\w){re.escape(first_word)}", turkish_lower(text)) is not None
    )
