from typing import List


def running_medians(arr: List[int]) -> List[int]:
    """
    Return the running upper median for each prefix of `arr`.

    For even-length prefixes, the upper median is the (n // 2)-th element
    (0-indexed) of the sorted prefix.
    """
    result = []
    sorted_prefix = []

    for value in arr:
        left, right = 0, len(sorted_prefix)
        while left < right:
            middle = (left + right) // 2
            if sorted_prefix[middle] <= value:
                left = middle + 1
            else:
                right = middle

        sorted_prefix.insert(left, value)
        result.append(sorted_prefix[len(sorted_prefix) // 2])

    return result