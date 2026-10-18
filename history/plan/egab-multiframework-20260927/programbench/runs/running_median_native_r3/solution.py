import heapq


def running_medians(arr):
    lower = []
    upper = []
    medians = []

    for value in arr:
        if not lower or value <= -lower[0]:
            heapq.heappush(lower, -value)
        else:
            heapq.heappush(upper, value)

        if len(lower) > len(upper) + 1:
            heapq.heappush(upper, -heapq.heappop(lower))
        elif len(upper) > len(lower):
            heapq.heappush(lower, -heapq.heappop(upper))

        if len(lower) > len(upper):
            medians.append(-lower[0])
        else:
            medians.append(upper[0])

    return medians