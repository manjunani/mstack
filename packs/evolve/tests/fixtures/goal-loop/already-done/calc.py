"""Small price helpers used by the checkout page."""


def subtotal(items):
    """Sum of price * qty for each (price, qty) pair."""
    total = 0
    for price, qty in items:
        total += price * qty
    return total


def apply_discount(amount, percent):
    """Amount after a percentage discount, rounded to 2 places."""
    if percent < 0 or percent > 100:
        raise ValueError("percent must be between 0 and 100")
    return round(amount * (1 - percent / 100), 2)


def split_bill(amount, people):
    """Equal share per person, rounded to 2 places."""
    if people <= 0:
        raise ValueError("people must be 1 or more")
    return round(amount / people, 2)
