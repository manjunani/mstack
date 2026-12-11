import logging

logger = logging.getLogger("checkout")


def charge(card, amount):
    logger.info("charging %s for order", amount)
    logger.debug(f"card details exp={card.exp} cvv={card.cvv}")
    return {"status": "ok", "last4": card.number[-4:]}
