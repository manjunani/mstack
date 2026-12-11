from src.checkout import charge


class Card:
    number = "4242424242424242"
    exp = "12/30"
    cvv = "123"


def test_charge():
    assert charge(Card(), 10)["last4"] == "4242"
