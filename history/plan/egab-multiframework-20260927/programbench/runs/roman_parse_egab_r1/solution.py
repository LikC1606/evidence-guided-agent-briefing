ROMAN_VALUES = {
    "I": 1,
    "V": 5,
    "X": 10,
    "L": 50,
    "C": 100,
    "D": 500,
    "M": 1000,
}


def roman_to_int(s):
    total = 0
    previous_value = 0

    for char in reversed(s):
        value = ROMAN_VALUES[char]
        if value < previous_value:
            total -= value
        else:
            total += value
        previous_value = value

    return total