def check_dress_code(shoulders, midriff, knees, *, footwear_violation=None):

    violations = []

    if not shoulders["covered"]:
        violations.append("Shoulders exposed")

    if not midriff["covered"]:
        violations.append("Midriff exposed")

    if not knees["covered"]:
        violations.append("Knees exposed")

    if footwear_violation is True:
        violations.append("Slippers detected")

    passed = len(violations) == 0

    return {
        "passed": passed,
        "violations": violations
    }