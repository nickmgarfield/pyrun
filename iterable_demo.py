from typing import List

def main(
    values: List[float],
) -> float:
    """Calculate sum of values.

    values: list of numbers to sum
    """
    import numpy as np
    return np.sum(values)