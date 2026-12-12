from parser_utils import assess

VALID_UPPER_CLOTHING = [
    "top",
    "dress"
]


def detect_shoulders(mask, parser, body):

    width = abs(body["Left Shoulder"]["x"] - body["Right Shoulder"]["x"])
    radius = max(2, round(width*.10))
    def side(key):
        x,y = body[key]["x"],body[key]["y"]
        return assess(mask, parser, (x-radius,y-radius,x+radius+1,y+radius+1),
                      VALID_UPPER_CLOTHING, {"arms","torso"}, .5, evidence="joint")
    left_covered, _, left_name = side("Left Shoulder")
    right_covered, _, right_name = side("Right Shoulder")

    return {
        "left_label": left_name,
        "right_label": right_name,
        "left_covered": left_covered,
        "right_covered": right_covered,
        "covered": None if None in (left_covered,right_covered) else left_covered and right_covered
    }