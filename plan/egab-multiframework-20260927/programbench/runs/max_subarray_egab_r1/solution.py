def max_subarray_sum(arr):
    if not arr:
        raise ValueError("arr must contain at least one integer")

    current_sum = arr[0]
    max_sum = arr[0]

    for value in arr[1:]:
        current_sum = max(value, current_sum + value)
        max_sum = max(max_sum, current_sum)

    return max_sum