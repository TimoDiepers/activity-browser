"""Test fixtures for TimEx integration tests."""
import numpy as np

TIMEX_DATABASE_FG = {
    ("timex_fg", "process_a"): {
        "name": "Process A",
        "code": "process_a",
        "location": "GLO",
        "type": "process",
        "unit": "kg",
        "exchanges": [
            {
                "type": "production",
                "amount": 1.0,
                "input": ("timex_fg", "process_a"),
            },
            {
                "type": "technosphere",
                "amount": 2.0,
                "input": ("timex_bg", "process_b"),
            },
            {
                "type": "biosphere",
                "amount": 0.5,
                "input": ("timex_bio", "co2"),
            },
        ],
    },
}

TIMEX_DATABASE_BG = {
    ("timex_bg", "process_b"): {
        "name": "Process B",
        "code": "process_b",
        "location": "GLO",
        "type": "process",
        "unit": "kg",
        "exchanges": [
            {
                "type": "production",
                "amount": 1.0,
                "input": ("timex_bg", "process_b"),
            },
            {
                "type": "biosphere",
                "amount": 1.0,
                "input": ("timex_bio", "co2"),
            },
        ],
    },
}

TIMEX_DATABASE_BIO = {
    ("timex_bio", "co2"): {
        "name": "CO2",
        "code": "co2",
        "unit": "kg",
        "type": "emission",
        "categories": ("air",),
    },
}

TIMEX_METHOD = [
    (("timex_bio", "co2"), {"amount": 1.0, "uncertainty type": 1}),
]

TIMEX_CALCULATION_SETUP = {
    "inv": [{("timex_fg", "process_a"): 1.0}],
    "ia": [("timex_method",)],
}
