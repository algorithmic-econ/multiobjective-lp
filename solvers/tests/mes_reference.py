"""Exact-rational reference MES (fixed budget, additive cardinal utilities).

Literature rule (Peters, Pierczyński, Skowron 2021; pabutools
`method_of_equal_shares` w/ `Additive_Cardinal_Sat`, sat = utility): each
round pick the affordable candidate with minimal price per unit of utility
ρ (supporters pay min(ρ·u, budget), payments sum to cost). Ties: cheaper ->
larger total utility -> smallest name (native bindings rule). No pruning:
every remaining candidate is re-priced each round.

Cross-checked vs pabutools 1.2.2 (sat = u, tie-free instances) in
cleanup-07 scratch; kept dependency-free here (solvers has no pabutools).
"""

from fractions import Fraction

# voter -> (weight, {candidate: utility}), costs, budget
Spec = tuple[dict[str, tuple[float, dict[str, int]]], dict[str, int], int]


def rho(
    cost: Fraction,
    supporters: list[tuple[Fraction, int, Fraction]],
) -> Fraction | None:
    """Min ρ s.t. Σ w·min(ρ·u, b) = cost; None if unaffordable.
    supporters: (weight, utility, budget)."""
    if sum(w * b for w, _, b in supporters) < cost:
        return None
    paid, denominator = Fraction(0), sum(w * u for w, u, _ in supporters)
    for w, u, b in sorted(supporters, key=lambda s: s[2] / s[1]):
        price = (cost - paid) / denominator
        if price * u <= b:
            return price
        paid += w * b
        denominator -= w * u
    raise AssertionError("affordable candidate without a price")


class _Election:
    def __init__(self, spec: Spec):
        ballots, self.costs, self.budget = spec
        self.weight = {v: Fraction(w) for v, (w, _) in ballots.items()}
        self.supporters: dict[str, list[tuple[str, int]]] = {}
        for voter, (_, utilities) in ballots.items():
            for candidate, utility in utilities.items():
                self.supporters.setdefault(candidate, []).append((
                    voter,
                    utility,
                ))
        self.total = {
            c: sum(self.weight[v] * u for v, u in s)
            for c, s in self.supporters.items()
        }
        self.candidates = {
            c
            for c in self.supporters
            if self.costs[c] > 0 and self.total[c] > 0
        }

    def prices(
        self, remaining: set[str], money: dict[str, Fraction]
    ) -> dict[str, Fraction]:
        """ρ of every affordable remaining candidate."""
        prices = {}
        for c in sorted(remaining):
            price = rho(
                Fraction(self.costs[c]),
                [(self.weight[v], u, money[v]) for v, u in self.supporters[c]],
            )
            if price is not None:
                prices[c] = price
        return prices

    def pick(self, prices: dict[str, Fraction]) -> tuple[str, Fraction]:
        best = min(prices.values())
        winner = min(
            (c for c, p in prices.items() if p == best),
            key=lambda c: (self.costs[c], -self.total[c], c),
        )
        return winner, best

    def charge(
        self, winner: str, price: Fraction, money: dict[str, Fraction]
    ) -> None:
        for voter, utility in self.supporters[winner]:
            money[voter] -= min(price * utility, money[voter])


def mes_min_rho(spec: Spec, budget: Fraction | None = None) -> list[str]:
    """Ordered winners of MES (MES_UTILS core); budget overrides spec's."""
    e = _Election(spec)
    total = Fraction(e.budget) if budget is None else budget
    share = total / sum(e.weight.values())
    money = {v: share for v in e.weight}
    remaining = set(e.candidates)
    winners: list[str] = []
    while prices := e.prices(remaining, money):
        winner, price = e.pick(prices)
        winners.append(winner)
        remaining.discard(winner)
        e.charge(winner, price, money)
    return winners


def mes_exponential_min_rho(spec: Spec, budget_init: int) -> list[str]:
    """Ordered winners of MES_EXPONENTIAL, PB budget as the only constraint:
    per-voter money starts at budget_init; each outer round doubles the
    increment and adds it, then runs MES rounds until nothing is
    affordable. A winner exceeding the PB budget is dropped uncharged."""
    e = _Election(spec)
    increment = Fraction(budget_init)
    money = {v: increment for v in e.weight}
    remaining = set(e.candidates)
    winners: list[str] = []
    spent = 0
    while remaining:
        increment *= 2
        for voter in money:
            money[voter] += increment
        while prices := e.prices(remaining, money):
            winner, price = e.pick(prices)
            remaining.discard(winner)
            if spent + e.costs[winner] > e.budget:
                continue
            winners.append(winner)
            spent += e.costs[winner]
            e.charge(winner, price, money)
    return winners


def mes_add1_min_rho(spec: Spec) -> list[str]:
    """MES_ADD1: virtual budget floor(B/W)·W raised by W (Σ weights) while
    the outcome is not exhaustive and the next one stays within B."""
    e = _Election(spec)
    weight = sum(e.weight.values())
    winners = mes_min_rho(spec)
    virtual = Fraction((e.budget / weight).__floor__()) * weight
    while any(
        c not in winners
        and sum(e.costs[w] for w in winners) + e.costs[c] <= e.budget
        for c in e.supporters
    ):
        virtual += weight
        candidate = mes_min_rho(spec, virtual)
        if sum(e.costs[c] for c in candidate) > e.budget:
            break
        winners = candidate
    return winners
