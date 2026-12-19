"""What a client picks from before asking for a recommendation: the ids it must send.

Only these fields leave the API: a column added to a model later stays private until it is
added here on purpose.
"""

from pydantic import BaseModel


class CategoryItem(BaseModel):
    id: int
    name: str


class MerchantItem(BaseModel):
    id: int
    name: str
    category_id: int


class CardItem(BaseModel):
    id: int
    name: str
    bank: str
