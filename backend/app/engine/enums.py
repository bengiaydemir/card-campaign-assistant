import enum


# How the reward is computed and how it is paid are independent: banks offer "%10 bonus"
# (percent, paid in points), "%10 nakit iade" (percent, cashback), "400 TL chip-para"
# (fixed, points) and "600 TL indirim" (fixed, discount).
class RewardCalc(enum.StrEnum):
    PERCENT = "percent"
    FIXED = "fixed"


class Payout(enum.StrEnum):
    # Bonus, MaxiPuan, chip-para. Campaign pages state the reward in TL ("300 TL MaxiPuan"),
    # so the value is that TL amount; but points are not cash: they cannot be withdrawn,
    # are spent only at member merchants and expire.
    POINTS = "points"
    # Credited to the card balance or the statement.
    CASHBACK = "cashback"
    # Taken off the price at checkout.
    DISCOUNT = "discount"


class Channel(enum.StrEnum):
    ONLINE = "online"
    IN_STORE = "in_store"
    # Campaigns only: a purchase happens either online or in a store.
    ANY = "any"
