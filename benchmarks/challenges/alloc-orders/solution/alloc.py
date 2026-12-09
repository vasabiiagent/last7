def allocate(orders, stock):
    stock = dict(stock)
    result = {}
    ranked = sorted(enumerate(orders), key=lambda p: (-p[1]["priority"], p[0]))
    for _, order in ranked:
        lines = order["lines"]
        if not order["allow_partial"] and any(stock.get(s, 0) < q for s, q in lines.items()):
            result[order["id"]] = {}
            continue
        filled = {}
        for sku, qty in lines.items():
            take = min(stock.get(sku, 0), qty)
            stock[sku] = stock.get(sku, 0) - take
            if take:
                filled[sku] = take
        result[order["id"]] = filled
    return {o["id"]: result[o["id"]] for o in orders}
