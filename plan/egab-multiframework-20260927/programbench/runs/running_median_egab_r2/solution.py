def running_medians(arr):
    """Return the running upper median for each prefix of arr."""
    medians = []
    for prefix_length in range(1, len(arr) + 1):
        sorted_prefix = sorted(arr[:prefix_length])
        medians.append(sorted_prefix[prefix_length // 2])
    return medians