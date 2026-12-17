"""Shipping module."""

RATES = {"local": 5000, "national": 12000}


def calculate_total(weight_kg, zone):
    """Shipping cost: base rate for the zone plus a per-kilo surcharge."""
    return RATES[zone] + 800 * weight_kg
