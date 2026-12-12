import numpy as np


def position(body, shape):
    h, w = shape[:2]
    points = []
    for side in ("Left", "Right"):
        chain = [body[side+" "+part] for part in ("Shoulder","Hip","Knee","Ankle")]
        if any(not p["visible"] or not np.isfinite(p["conf"]) or
               not (0 < p["x"] < w and 0 < p["y"] < h) for p in chain):
            return None
        if any(a["y"] >= b["y"] for a,b in zip(chain, chain[1:])):
            return None
        points.extend((p["x"], p["y"]) for p in chain)
    return np.asarray(points)


def moved(anchor, points):
    # Compare consecutive accepted poses.
    return anchor is not None and np.linalg.norm(points-anchor, axis=1).max() > (
        .15 * np.ptp(anchor[:,1]))


def primary_pose(poses, boxes, anchor, shape, names, confidence, practice=False):
    """Choose a centered full pose initially, then follow the same body across YOLO reordering."""
    from pose_utils import build_body_keypoints
    if boxes.shape != (len(poses), 4) or not np.isfinite(boxes).all():
        return None
    width = shape[1]
    candidates = []
    for i, pose in enumerate(poses):
        points = position(build_body_keypoints(pose, names, confidence), shape)
        if points is None or moved(anchor, points):
            continue
        distance = abs(points[[0, 1, 4, 5], 0].mean() / width - .5)
        if not practice and anchor is None and distance > .25:
            continue
        if anchor is not None:
            distance = np.linalg.norm(points - anchor, axis=1).mean()
        candidates.append((distance, i))
    if not candidates:
        return None
    candidates.sort()
    if practice:
        # Offline only. Favor continuity even when boxes overlap.
        return candidates[0][1]
    if len(candidates) > 1 and (anchor is not None or candidates[1][0] - candidates[0][0] < .12):
        return None

    index = candidates[0][1]
    x1, y1, x2, y2 = boxes[index]
    # Do not let another person's clothing or shoes enter this student's mask.
    for j, (left, top, right, bottom) in enumerate(boxes):
        if j != index and min(x2, right) > max(x1, left) and min(y2, bottom) > max(y1, top):
            return None
    return index


def majority(rows, key):
    votes = [row.get(key) for row in rows]
    for value in (True, False):
        if votes.count(value) > len(rows)//2:
            return value
    return None



def same_torso(anchor, body, shape):
    if anchor is None:
        return False
    h, w = shape[:2]
    scale = np.ptp(anchor[:, 1])
    for index, name in ((0, "Left Shoulder"), (1, "Left Hip"),
                        (4, "Right Shoulder"), (5, "Right Hip")):
        p = body[name]
        if not (p["visible"] and 0 < p["x"] < w and 0 < p["y"] < h):
            return False
        if np.linalg.norm(anchor[index] - (p["x"], p["y"])) > .10 * scale:
            return False
    return True
