"""Sales module."""


def calculate_total(items):
    """Sum of price * quantity for each item in the order."""
    return sum(i["price"] * i["quantity"] for i in items)
