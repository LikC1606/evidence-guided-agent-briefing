import heapq


def running_medians(arr):
    lower_half = []
    upper_half = []
    result = []

    for value in arr:
        heapq.heappush(lower_half, -value)
        heapq.heappush(upper_half, -heapq.heappop(lower_half))

        if len(upper_half) > len(lower_half) + 1:
            heapq.heappush(lower_half, -heapq.heappop(upper_half))

        result.append(upper_half[0])

    return result
