from django import template


register = template.Library()

# Each contour uses the same view box so content can share an inset safe area.
STAMP_BORDERS = (
    ("rounded", "M23 5H193Q212 5 212 24V96Q212 115 193 115H23Q4 115 4 96V24Q4 5 23 5Z"),
    ("rectangular", "M4 5H212V115H4Z"),
    ("ellipse", "M108 5C166 5 212 28 212 60S166 115 108 115 4 92 4 60 50 5 108 5Z"),
    ("hexagonal", "M37 5H179L212 60 179 115H37L4 60Z"),
    ("vintage-ticket", "M22 5H194Q194 21 212 21V99Q194 99 194 115H22Q22 99 4 99V21Q22 21 22 5Z"),
    ("octagonal", "M32 5H184L212 32V88L184 115H32L4 88V32Z"),
    ("barrel", "M22 10Q108 -1 194 10Q212 29 212 60T194 110Q108 121 22 110Q4 91 4 60T22 10Z"),
    ("capsule", "M59 5H157A55 55 0 0 1 157 115H59A55 55 0 0 1 59 5Z"),
)


@register.simple_tag
def stamp_border(cafe_id):
    """A café's permanent stamp variant, independent of visit or spread position."""
    return STAMP_BORDERS[cafe_id % len(STAMP_BORDERS)]
