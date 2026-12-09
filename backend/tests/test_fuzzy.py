"""Unit tests for the generic fuzzy engine."""

import pytest

from fuzzy import Rule, System, Variable, trapezoid, triangle


def test_trapezoid_shape():
    function = trapezoid(0, 2, 6, 10)
    assert function(-1) == 0
    assert function(1) == 0.5      # rising side
    assert function(2) == 1        # flat top
    assert function(6) == 1
    assert function(8) == 0.5      # falling side
    assert function(11) == 0


def test_shoulders_stay_at_one_until_the_edge():
    assert trapezoid(0, 0, 2, 4)(0) == 1       # left shoulder
    assert trapezoid(6, 8, 10, 10)(10) == 1    # right shoulder


def test_triangle_peaks_in_the_middle():
    function = triangle(0, 5, 10)
    assert (function(0), function(2.5), function(5), function(10)) == (0, 0.5, 1, 0)


def test_fuzzify_gives_a_degree_for_every_term_and_clamps_the_value():
    variable = Variable("temperature", 0, 40, {
        "cold": trapezoid(0, 0, 10, 20),
        "hot": trapezoid(20, 30, 40, 40),
    })
    assert variable.fuzzify(15) == {"cold": 0.5, "hot": 0.0}
    assert variable.fuzzify(999) == {"cold": 0.0, "hot": 1.0}   # clamped to 40
    assert variable.best_term(15) == "cold"


# A tiny system to test inference: a fan controlled by temperature and humidity.
TEMPERATURE = Variable("temperature", 0, 40, {
    "cold": trapezoid(0, 0, 10, 20),
    "hot": trapezoid(20, 30, 40, 40),
})
HUMIDITY = Variable("humidity", 0, 100, {
    "dry": trapezoid(0, 0, 30, 60),
    "wet": trapezoid(40, 70, 100, 100),
})
SPEED = Variable("speed", 0, 100, {
    "slow": triangle(0, 25, 50),
    "fast": triangle(50, 75, 100),
})
FAN = System(
    [TEMPERATURE, HUMIDITY],
    SPEED,
    [
        Rule({"temperature": "cold"}, "slow"),
        Rule({"temperature": "hot", "humidity": "wet"}, "fast"),
    ],
)


def test_one_rule_fully_fired_gives_the_centre_of_its_output_term():
    result = FAN.infer({"temperature": 5, "humidity": 50})
    assert result["score"] == pytest.approx(25, abs=0.5)
    assert result["activations"] == {"slow": 1.0, "fast": 0.0}


def test_and_is_the_minimum_of_the_conditions():
    # hot = 1.0, wet = 0.5  ->  the rule fires with strength 0.5
    result = FAN.infer({"temperature": 35, "humidity": 55})
    assert result["fired"] == [
        {"rule": "IF temperature is hot AND humidity is wet THEN speed is fast", "strength": 0.5}
    ]
    assert result["score"] == pytest.approx(75, abs=0.5)   # still centred on "fast"


def test_a_missing_input_switches_off_the_rules_that_need_it():
    result = FAN.infer({"temperature": 35, "humidity": None})
    assert result["fired"] == []
    assert result["score"] is None


def test_two_rules_pull_the_score_between_their_terms():
    system = System([TEMPERATURE], SPEED, [
        Rule({"temperature": "cold"}, "slow"),
        Rule({"temperature": "hot"}, "fast"),
    ])
    # Ranges overlap nowhere at 20, so use two inputs' worth of evidence instead:
    low = system.infer({"temperature": 12})["score"]     # mostly cold
    high = system.infer({"temperature": 28})["score"]    # mostly hot
    assert low < 50 < high
