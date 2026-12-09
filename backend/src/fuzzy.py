"""A small fuzzy inference engine (Mamdani type), written from scratch.

No libraries: about 100 lines of plain Python, so every step can be explained.

The four steps of Mamdani inference
-----------------------------------
1. FUZZIFY     Turn each crisp input into degrees of membership.
               ripeness = 6.5  ->  ripe: 0.33, overripe: 0.25
2. APPLY RULES Each rule "IF a AND b THEN c" fires with a strength equal to
               the MINIMUM of its conditions (min is the fuzzy AND).
3. AGGREGATE   Each output term is cut ("clipped") at the strength of the
               strongest rule that points to it; the clipped shapes are
               joined with MAXIMUM (the fuzzy OR).
4. DEFUZZIFY   The centroid (centre of gravity) of the joined shape is the
               crisp output: one number.
"""


def trapezoid(a, b, c, d):
    """Membership function shaped like a trapezoid.

        1 |      ________
          |     /        \\
        0 |____/          \\____
              a  b        c  d

    Use a == b for a left shoulder, c == d for a right shoulder.
    """
    def membership(x):
        if x < a or x > d:
            return 0.0
        if b <= x <= c:
            return 1.0
        if x < b:
            return (x - a) / (b - a)
        return (d - x) / (d - c)
    return membership


def triangle(a, b, c):
    """Membership function shaped like a triangle with its peak at b."""
    return trapezoid(a, b, b, c)


class Variable:
    """A linguistic variable: a name, a range and its terms.

    Example: Variable("ripeness", 0, 10, {"unripe": ..., "ripe": ..., "overripe": ...})
    """

    def __init__(self, name, low, high, terms):
        self.name = name
        self.low = low
        self.high = high
        self.terms = terms  # {term name: membership function}

    def fuzzify(self, value):
        """Step 1: crisp value -> {term: degree between 0 and 1}."""
        value = min(max(value, self.low), self.high)  # keep it inside the range
        return {term: function(value) for term, function in self.terms.items()}

    def best_term(self, value):
        """The term that describes this value best (highest membership)."""
        degrees = self.fuzzify(value)
        return max(degrees, key=degrees.get)


class Rule:
    """IF <variable> is <term> AND ... THEN <output> is <term>."""

    def __init__(self, conditions, result):
        self.conditions = conditions  # {"ripeness": "ripe", "damage": "low"}
        self.result = result          # "good"

    def describe(self, output_name):
        conditions = " AND ".join(f"{name} is {term}" for name, term in self.conditions.items())
        return f"IF {conditions} THEN {output_name} is {self.result}"


class System:
    def __init__(self, inputs, output, rules, steps=200):
        self.inputs = {variable.name: variable for variable in inputs}
        self.output = output
        self.rules = rules
        self.steps = steps  # how many points we sample to compute the centroid

    def infer(self, values):
        """Run the four steps.

        `values` is {"ripeness": 6.5, "damage": 2.0, ...}. An input may be
        None (not measured): rules that need it simply do not fire.

        Returns {"score", "memberships", "activations", "fired"}; the last
        three explain HOW the score was reached.
        """
        # Step 1: fuzzify.
        memberships = {
            name: self.inputs[name].fuzzify(value)
            for name, value in values.items()
            if value is not None
        }

        # Step 2: rule strength = min of its conditions (fuzzy AND).
        activations = {term: 0.0 for term in self.output.terms}
        fired = []
        for rule in self.rules:
            if any(name not in memberships for name in rule.conditions):
                continue
            strength = min(memberships[name][term] for name, term in rule.conditions.items())
            if strength > 0:
                fired.append({"rule": rule.describe(self.output.name),
                              "strength": round(strength, 2)})
                # Step 3a: keep the strongest rule for each output term.
                activations[rule.result] = max(activations[rule.result], strength)

        # Steps 3b and 4: build the joined shape point by point and compute
        # its centroid = sum(x * height) / sum(height).
        width = self.output.high - self.output.low
        total_height = 0.0
        total_moment = 0.0
        for index in range(self.steps + 1):
            x = self.output.low + width * index / self.steps
            height = max(
                min(activations[term], function(x))      # clip (min), then join (max)
                for term, function in self.output.terms.items()
            )
            total_height += height
            total_moment += x * height

        score = total_moment / total_height if total_height > 0 else None
        fired.sort(key=lambda item: item["strength"], reverse=True)
        return {
            "score": score,
            "memberships": memberships,
            "activations": activations,
            "fired": fired,
        }
