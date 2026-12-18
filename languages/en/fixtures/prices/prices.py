"""Computation of the final price the customer pays."""
from config import VAT_RATE, LOYAL_CUSTOMER_DISCOUNT


def final_price(base, loyal_customer=False):
    """Applies the discount (loyal customers only) and then VAT. Rounds to an integer."""
    if loyal_customer:
        base = base * (1 - LOYAL_CUSTOMER_DISCOUNT)
    return round(base * (1 + VAT_RATE))
