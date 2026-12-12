import numpy as np
from collections import Counter

def get_majority_label(mask, parser, x, y, radius=7):

    h, w = mask.shape

    x = int(x)
    y = int(y)

    x1 = max(0, x - radius)
    x2 = min(w, x + radius + 1)

    y1 = max(0, y - radius)
    y2 = min(h, y + radius + 1)

    region = mask[y1:y2, x1:x2]

    if not region.size:
        return None, "background"
    labels = region.flatten().tolist()

    majority_id = Counter(labels).most_common(1)[0][0]

    return majority_id, parser.get_label_name(majority_id)


def get_majority_label_in_region(mask, parser, x1, y1, x2, y2):

    h, w = mask.shape

    x1 = max(0, int(x1))
    y1 = max(0, int(y1))
    x2 = min(w, int(x2))
    y2 = min(h, int(y2))

    region = mask[y1:y2, x1:x2]

    if region.size == 0:
        return None, "background"

    labels = region.flatten().tolist()

    majority_id = Counter(labels).most_common(1)[0][0]

    return majority_id, parser.get_label_name(majority_id)

def get_label_percentage_in_region(
    mask,
    parser,
    x1,
    y1,
    x2,
    y2,
    valid_labels
):

    h, w = mask.shape

    x1 = max(0, int(x1))
    y1 = max(0, int(y1))
    x2 = min(w, int(x2))
    y2 = min(h, int(y2))

    region = mask[y1:y2, x1:x2]

    if region.size == 0:
        return 0

    ids, counts = np.unique(region, return_counts=True)
    return sum(int(n) for i,n in zip(ids, counts)
               if parser.get_label_name(int(i)) in valid_labels) / region.size


def assess(mask, parser, bounds, clothing, exposed, minimum, *, evidence=None):
    """Occluders and background are neither skin nor clothing."""
    x1,y1,x2,y2 = map(int, bounds)
    h,w = mask.shape
    if not (0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h):
        return None, 0.0, "unknown"
    region = mask[y1:y2, x1:x2]
    ids, counts = np.unique(region, return_counts=True)
    labels = {parser.get_label_name(int(i)): int(n) for i,n in zip(ids,counts)}
    covered = sum(labels.get(k,0) for k in clothing)
    bare = sum(labels.get(k,0) for k in exposed)
    known = covered + bare
    ratio = covered / known if known else 0.0
    status = ratio >= minimum if known > region.size/2 else None
    if status is False and evidence:
        # Only veto a suspected violation. Occluded pixels may hide clothing.
        if (region.size - bare) / region.size >= minimum:
            status = None
        else:
            bare_ids = [i for i in ids if parser.get_label_name(int(i)) in exposed]
            pixels = np.isin(region, bare_ids)
            if evidence == "joint":
                # Require exposure at the joint itself as well as in the wider patch.
                dy, dx = (n // 4 for n in region.shape)
                center = pixels[dy:region.shape[0]-dy, dx:region.shape[1]-dx]
                if (center.size - center.sum()) / center.size >= minimum:
                    status = None
            elif evidence == "band":
                # Isolated parsing errors should not add up to an exposed midriff.
                import cv2
                _, _, stats, _ = cv2.connectedComponentsWithStats(
                    pixels.astype(np.uint8), connectivity=4)
                largest = int(stats[1:, cv2.CC_STAT_AREA].max(initial=0))
                if (region.size - largest) / region.size >= minimum:
                    status = None
    return status, ratio, max(labels,key=labels.get)
