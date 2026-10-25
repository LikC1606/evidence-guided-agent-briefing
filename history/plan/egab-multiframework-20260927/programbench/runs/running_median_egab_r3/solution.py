def running_medians(arr):
    """Return the upper median of each prefix of arr.

    For prefix length n, the median is the element at index n // 2
    in the sorted prefix.
    """
    result = []
    for length in range(1, len(arr) + 1):
        result.append(sorted(arr[:length])[length // 2])
    return result