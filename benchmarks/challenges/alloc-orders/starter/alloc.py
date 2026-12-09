def allocate(orders, stock):
    """orders: list of dicts {id, priority, allow_partial, lines: {sku: qty}}; stock: {sku: qty}."""
    result = {}
    for order in orders:
        filled = {}
        for sku, qty in order["lines"].items():
            have = stock.get(sku, 0)
            take = min(have, qty)
            stock[sku] = have - take
            if take:
                filled[sku] = take
        result[order["id"]] = filled
    return result
