import random

FAMILIES = {
    'invoice': {
        'base': 'Sum amount for rows where paid equals 1 and refund equals 0.',
        'changed': 'Sum amount for rows where paid equals 1, refund equals 0 and amount is at least 50.',
        'example': 'sum(r["amount"] for r in rows if r["paid"] == 1 and r["refund"] == 0)',
    },
    'eligibility': {
        'base': 'Count rows where age is at least 18, score is at least 60 and verified equals 1.',
        'changed': 'Count rows where age is at least 21, score is at least 75 and verified equals 1.',
        'example': 'sum(1 for r in rows if r["age"] >= 18 and r["score"] >= 60 and r["verified"] == 1)',
    },
    'validation': {
        'base': 'Count rows where quantity is negative OR quantity exceeds capacity OR active equals 0 and quantity is positive. Count each invalid row once.',
        'changed': 'Count rows where quantity is negative OR quantity exceeds capacity OR active equals 0 and quantity is positive OR active equals 1 and quantity equals 0. Count each invalid row once.',
        'example': 'sum(1 for r in rows if r["quantity"] < 0 or r["quantity"] > r["capacity"] or (r["active"] == 0 and r["quantity"] > 0))',
    },
}


def oracle(family, version, rows):
    result = 0
    for row in rows:
        if family == 'invoice':
            if row['paid'] and not row['refund']:
                if version == 'base' or row['amount'] >= 50:
                    result += row['amount']
        elif family == 'eligibility':
            age, score = (18, 60) if version == 'base' else (21, 75)
            if row['verified'] and row['age'] >= age and row['score'] >= score:
                result += 1
        elif family == 'validation':
            q, c, a = row['quantity'], row['capacity'], row['active']
            invalid = q < 0 or q > c or (not a and q > 0)
            if version == 'changed' and a and q == 0:
                invalid = True
            result += int(invalid)
        else:
            raise ValueError(f'Unknown family: {family}')
    return result


def generate_rows(family, rng, n):
    result = []
    for _ in range(n):
        if family == 'invoice':
            result.append(dict(amount=rng.choice([0, 1, 12, 49, 50, 51, 87, 100]), paid=rng.randrange(2), refund=rng.randrange(2)))
        elif family == 'eligibility':
            result.append(dict(age=rng.choice([17, 18, 19, 20, 21, 22, 35]), score=rng.choice([59, 60, 61, 74, 75, 76, 95]), verified=rng.randrange(2)))
        elif family == 'validation':
            capacity = rng.choice([0, 1, 5, 10])
            result.append(dict(quantity=rng.choice([-1, 0, 1, capacity, capacity + 1]), capacity=capacity, active=rng.randrange(2)))
        else:
            raise ValueError(f'Unknown family: {family}')
    return result


def public_cases(family, version='base'):
    """Fixed, visible validation inputs for a family and rule version; independent from held-out seeds."""
    if version not in ('base', 'changed'):
        raise ValueError(f'Unknown version: {version}')
    rng = random.Random(710 + list(FAMILIES).index(family))
    edge = {
        'invoice': [dict(amount=49, paid=1, refund=0), dict(amount=50, paid=1, refund=0), dict(amount=87, paid=1, refund=1), dict(amount=100, paid=0, refund=0)],
        'eligibility': [dict(age=18, score=60, verified=1), dict(age=17, score=90, verified=1), dict(age=25, score=59, verified=1), dict(age=21, score=75, verified=0), dict(age=21, score=75, verified=1)],
        'validation': [dict(quantity=-1, capacity=5, active=1), dict(quantity=5, capacity=5, active=1), dict(quantity=2, capacity=5, active=0), dict(quantity=0, capacity=5, active=1), dict(quantity=6, capacity=5, active=1)],
    }[family]
    rows = [[], edge] + [[r] for r in edge] + [generate_rows(family, rng, n) for n in (3, 6, 8)]
    return [{'rows': r, 'expected': oracle(family, version, r)} for r in rows]


def heldout(seed, stable=8, changed=2):
    result = []
    for i, family in enumerate(FAMILIES):
        rng = random.Random(seed + 100_003 * (i + 1))
        seen = {repr(x['rows']) for x in public_cases(family)}
        for index in range(stable + changed):
            version = 'base' if index < stable else 'changed'
            while True:
                rows = generate_rows(family, rng, rng.randint(4, 9))
                key = repr(rows)
                if key not in seen and (version == 'base' or oracle(family, 'base', rows) != oracle(family, 'changed', rows)):
                    seen.add(key)
                    break
            result.append(dict(case_id=f'{family}-{index+1:03}', family=family, version=version, index=index+1, rows=rows, expected=oracle(family, version, rows)))
    return result
