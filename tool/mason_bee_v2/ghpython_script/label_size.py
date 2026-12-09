"""Convert a 0.3 m label size into the current Rhino model units.
Inputs: scale (metres per model unit). Output: size (model units).
"""
size = 0.3 / float(scale) if scale and float(scale) > 0 else 0.3
