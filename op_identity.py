def process(key, value, args):
    # Pre-test Identity Operator
    # Preserve payload but drop key so sink output matches source rows
    return [(None, value)]
