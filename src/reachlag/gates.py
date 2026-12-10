"""Two public gauge worksheets and the subsequent warning inputs."""
EXAMPLE = {
    'survey': 'creek',
    'compare': [1, 4],
    'upstream': [[1, 7], [2, 14], [3, 5], [4, 0]],
    'downstream': [[2, 1], [3, 7], [4, 14], [5, 5], [6, 0], [7, 2]],
}

FLAT = {
    'survey': 'flatbank',
    'compare': [1, 4],
    'upstream': [[1, 10], [2, 10], [3, 10], [4, 10]],
    'downstream': [[2, 12], [3, 12], [4, 12], [5, 12], [6, 12], [7, 12]],
}

PEAK = {'threshold': 10, 'hold_minutes': 2, 'readings': [[9, 7], [10, 14], [11, 5]]}
