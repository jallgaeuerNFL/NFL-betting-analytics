def american_to_decimal(odds):
    odds = float(odds)
    if odds == 0:
        raise ValueError("American odds cannot be zero.")
    return 1 + (odds / 100 if odds > 0 else 100 / abs(odds))

def implied_probability(odds):
    return 1 / american_to_decimal(odds)

def expected_profit_per_unit(model_probability, odds):
    dec = american_to_decimal(odds)
    p = float(model_probability)
    return p * (dec - 1) - (1 - p)
