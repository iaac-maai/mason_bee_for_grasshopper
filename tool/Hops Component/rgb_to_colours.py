"""Grasshopper Python component: convert Hops RGB text to preview colours.
Input: rgb, List Access, strings such as 90,190,110. Output: colours.
"""
import System.Drawing as drawing
colours = []
for value in rgb or []:
    parts = str(value).split(",")
    if len(parts) != 3:
        raise ValueError("Expected R,G,B; got %r" % value)
    colours.append(drawing.Color.FromArgb(*[int(part.strip()) for part in parts]))
