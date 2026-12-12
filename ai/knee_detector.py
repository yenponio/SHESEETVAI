from parser_utils import assess


COVERED_LABELS = {
    "pants",
    "skirt",
    "dress"
}


MIN_COVERAGE = 0.45


def detect_knees(mask, parser, body):

    def side(name):
        knee = body[name+" Knee"]
        length = body[name+" Ankle"]["y"] - knee["y"]
        x,y = knee["x"], knee["y"]
        r = max(2, round(length*.12))
        return assess(mask, parser, (x-r,y-r,x+r,y+r),
                      COVERED_LABELS, {"legs"}, MIN_COVERAGE, evidence="joint")

    left, lc, _ = side("Left")
    right, rc, _ = side("Right")
    return {"left_coverage": lc, "right_coverage": rc,
            "covered": None if None in (left,right) else left and right}
