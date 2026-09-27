from bisect import insort


def running_medians(arr):
    """Return the upper median of each prefix of arr."""
    result = []
    sorted_prefix = []

    for value in arr:
        insort(sorted_prefix, value)
        median_index = (len(sorted_prefix) - 1) // 2
        result.append(sorted_prefix[median_index])

    return result