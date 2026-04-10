"""
Example script for PYRUN — demonstrates auto-GUI generation from type hints.
"""

def main(
    width: float,
    height: float,
    rounded_rectangle: bool = True
):
    """Calculate bead cross-sectional area.

    width: Total bead width (mm)
    height: Bead height (mm)
    rounded_rectangle: Use rounded-rectangle profile (semicircular caps)

    """
    import numpy as np
    
    if rounded_rectangle:
        return np.pi / 4 * height**2 + height * (width - height)
    else:
        return height*width