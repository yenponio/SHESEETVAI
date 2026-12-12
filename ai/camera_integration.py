import cv2
import time
import os
from inspection_quality import position, moved, majority, same_torso, primary_pose
from footwear_detector import load_detector, detect_footwear
from datetime import datetime

from ultralytics import YOLO
from fashn_human_parser import FashnHumanParser

from shoulder_detector import detect_shoulders
from pose_utils import build_body_keypoints
from midriff_detector import detect_midriff
from knee_detector import detect_knees
from dress_code_checker import check_dress_code


# ==========================================================
# PATHS
# ==========================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

POSE_MODEL_PATH = os.path.join(
    BASE_DIR,
    "yolov8n-pose.pt"
)

CAPTURE_FOLDER = os.path.join(
    BASE_DIR,
    "captures"
)

os.makedirs(
    CAPTURE_FOLDER,
    exist_ok=True
)


# ==========================================================
# LOAD AI MODELS
# ==========================================================

print("Loading YOLO Pose...")

pose_model = YOLO(
    POSE_MODEL_PATH
)

print("Loading Human Parser...")

parser = FashnHumanParser(device="cpu")
if isinstance(parser.device, str):
    try:
        from acceleration import enable
        enable(pose_model, parser)
    except Exception as error:
        print("Using native inference:", error)
footwear_model = load_detector()
ENFORCE_FOOTWEAR = os.getenv("SHESEETVAI_ENFORCE_FOOTWEAR") == "1"

print("All AI Models Loaded!")


# ==========================================================
# SETTINGS
# ==========================================================

CONF = 0.5

# Inspection text is no longer drawn on the video. The same information is
# published through get_live_status() and shown by the kiosk in its
# "Gate & passage" card. Pose skeleton/box drawing (YOLO plot) is unaffected.
# Set to True to restore the old on-video text.
DRAW_TEXT_OVERLAY = False


def overlay_text(frame, *args, **kwargs):
    if DRAW_TEXT_OVERLAY and frame is not None:
        cv2.putText(frame, *args, **kwargs)

REQUIRED_STABLE_TIME = 1.0

INSPECTION_FRAMES = 5
FAST = os.getenv("SHESEETVAI_CONFIRM","adaptive") != "five"
from itertools import count
TRACKS = count(1)


# ==========================================================
# YOLO KEYPOINTS
# ==========================================================

KEYPOINTS = {
    0: "Nose",
    1: "Left Eye",
    2: "Right Eye",
    3: "Left Ear",
    4: "Right Ear",
    5: "Left Shoulder",
    6: "Right Shoulder",
    7: "Left Elbow",
    8: "Right Elbow",
    9: "Left Wrist",
    10: "Right Wrist",
    11: "Left Hip",
    12: "Right Hip",
    13: "Left Knee",
    14: "Right Knee",
    15: "Left Ankle",
    16: "Right Ankle",
}


# ==========================================================
# AI INSPECTION ENGINE
# ==========================================================

class DressCodeInspection:

    def __init__(self, *, repeat_preview=False):
        self.repeat_preview = repeat_preview
        self.reset()


    # ======================================================
    # RESET FOR NEW STUDENT
    # ======================================================

    def reset(self):

        self.inspection_state = "WAITING"

        self.pose_view = None
        self.track_id = None
        self.timings = {}
        self.clothing_retries = 0
        self.anchor = None
        self.stable_start_time = None
        self.gap_start = None

        self.inspection_count = 0

        self.inspection_results = []

        self.final_result = None

        self.recorded_violations = []

        self.screenshot_saved = False

        self.screenshot_path = None

        self.printed_mask_info = False

        self.finished = False

        self.set_live(message="Waiting for student")

        print("")
        print("========================================")
        print("AI READY FOR NEW STUDENT")
        print("========================================")


    # ======================================================
    # LIVE STATUS (replaces the on-video text)
    # ======================================================
    #
    # Display only. Built as a new dict and assigned in one
    # step so the Flask status request never sees a partial
    # update from the video thread.
    #
    # ======================================================

    def set_live(self, **fields):

        status = {
            "state": self.inspection_state,
            "track_id": self.track_id,
            "footwear_enforced": ENFORCE_FOOTWEAR,
            "footwear_vote": majority(self.inspection_results, "footwear") if self.finished else None,
            "student_detected": False,
            "checks": None,
            "full_body": False,
            "message": "",
            "hint": "",
            "countdown": None,
            "parser_frame": None,
            "parser_total": INSPECTION_FRAMES,
            "frame_results": None,
            "final": self.final_result,
            "violations": list(self.recorded_violations),
            "updated_at": time.time(),
        }

        status.update(fields)

        self.live = status


    def get_live_status(self):

        return dict(self.live)


    # ======================================================
    # RETURN CURRENT RESULT
    # ======================================================

    def get_result(self):

        return {
            "finished": self.finished,
            "status": self.final_result,
            "violations": self.recorded_violations,
            "screenshot": self.screenshot_path,
        }


    # ======================================================
    # PROCESS ONE CAMERA FRAME
    # ======================================================

    def restart(self, frame, message):
        self.inspection_state = "WAITING"
        self.pose_view = None
        self.track_id = None
        self.anchor = self.stable_start_time = self.gap_start = None
        self.inspection_count = 0
        self.inspection_results.clear()
        self.draw_waiting_message(frame, message)
        return frame, self.get_result()

    def process_frame(self, frame):
        if self.finished:
            return frame, self.get_result()
        if frame is None:
            return self.restart(frame, "Waiting for camera")
        t = time.perf_counter()
        captured = time.monotonic()
        results = pose_model.predict(frame, verbose=False)
        self.timings = {"pose":round((time.perf_counter()-t)*1000,2)}
        if not results or results[0].keypoints is None:
            return self.restart(frame, "No student detected")
        result = results[0]
        data = result.keypoints.data.cpu().numpy()
        if not len(data):
            return self.restart(frame, "No student detected")
        if data.shape[1:] != (len(KEYPOINTS), 3):
            return self.restart(frame, "Incomplete pose")
        if len(data) > 1:
            boxes = result.boxes.xyxy.cpu().numpy() if result.boxes is not None else None
            index = None if boxes is None else primary_pose(
                data, boxes, self.anchor, frame.shape, KEYPOINTS, CONF, practice=self.repeat_preview)
            if index is None:
                message = "Stand in the center with space around you"
                # Skip a brief overlap without counting it as a vote or stable time.
                if self.anchor is not None and FAST:
                    if self.gap_start is None:
                        self.gap_start = captured
                    if captured - self.gap_start <= .35:
                        self.pose_view = None
                        self.draw_waiting_message(frame, message)
                        return frame, self.get_result()
                return self.restart(frame, message)
            result = result[index]
            person = data[index]
            # Keep original pixel coordinates for keypoints and the parser.
            original = frame
            frame = original.copy()
            for j, box in enumerate(boxes):
                if j != index:
                    x1, y1, x2, y2 = (max(0, int(value)) for value in box)
                    frame[y1:y2, x1:x2] = 114
            if self.repeat_preview:
                x1, y1, x2, y2 = (max(0, int(value)) for value in boxes[index])
                frame[y1:y2, x1:x2] = original[y1:y2, x1:x2]
            annotated = result.plot(img=frame.copy())
        else:
            person = data[0]
            annotated = result.plot()
        self.pose_view = (captured, result)

        body = build_body_keypoints(
            person,
            KEYPOINTS,
            CONF
        )


        # ==================================================
        # BODY VISIBILITY
        # ==================================================

        upper_body_visible = (
            body["Left Shoulder"]["visible"]
            and
            body["Right Shoulder"]["visible"]
        )

        hips_visible = (
            body["Left Hip"]["visible"]
            and
            body["Right Hip"]["visible"]
        )

        knees_visible = (
            body["Left Knee"]["visible"]
            and
            body["Right Knee"]["visible"]
        )

        ankles_visible = (
            body["Left Ankle"]["visible"]
            and
            body["Right Ankle"]["visible"]
        )

        full_body_visible = (
            upper_body_visible
            and hips_visible
            and knees_visible
            and ankles_visible
        )

        # Same checks as the old on-video list, for the kiosk card.
        visibility = {
            "shoulders": bool(upper_body_visible),
            "hips": bool(hips_visible),
            "knees": bool(knees_visible),
            "ankles": bool(ankles_visible),
        }

        live_base = {
            "student_detected": True,
            "checks": visibility,
            "full_body": bool(full_body_visible),
        }


        # ==================================================
        # DISPLAY BODY CHECKS
        # ==================================================

        points = position(body, frame.shape)
        # Only bridge a short lower-body dropout on a continuously visible torso.
        # Never inspect a partial frame or carry votes across a person change.
        if self.gap_start is not None and captured - self.gap_start > .35:
            self.restart(annotated, "Show both knees and ankles")
        if points is None:
            missing = [key for key, visible in visibility.items() if not visible]
            message = "Show both " + " and ".join(missing) if missing else "Face the camera and stand upright"
            if FAST and same_torso(self.anchor, body, frame.shape):
                if self.gap_start is None:
                    self.gap_start = captured
            else:
                self.restart(annotated, message)
            self.set_live(student_detected=True, checks=visibility, message=message)
            return annotated, self.get_result()
        if moved(self.anchor, points):
            return self.restart(annotated, "Step back into position")
        if self.gap_start is not None:
            self.stable_start_time += captured - self.gap_start
            self.gap_start = None
        if self.anchor is None:
            self.track_id = next(TRACKS)
        # Slow translation is allowed, sudden changes invalidate the entire track.
        self.anchor = points
        evidence_frame = annotated.copy() if (
            DRAW_TEXT_OVERLAY
        ) else annotated
        y_text = 30

        overlay_text(
            annotated,
            "AI Dress Code Inspection",
            (10, y_text),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2
        )

        y_text += 40


        checks = [
            ("Student Detected", True),
            (
                "Shoulders Visible",
                upper_body_visible
            ),
            (
                "Hips Visible",
                hips_visible
            ),
            (
                "Knees Visible",
                knees_visible
            ),
            (
                "Ankles Visible",
                ankles_visible
            ),
        ]


        for label, passed in checks:

            if passed:

                text = f"[OK] {label}"

                color = (
                    0,
                    255,
                    0
                )

            else:

                text = f"[X] {label}"

                color = (
                    0,
                    0,
                    255
                )


            overlay_text(
                annotated,
                text,
                (10, y_text),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                color,
                2
            )

            y_text += 27


        # ==================================================
        # WAITING FOR FULL BODY
        # ==================================================

        if self.inspection_state == "WAITING":

            if full_body_visible:

                if self.stable_start_time is None:
                    self.stable_start_time = captured
                wait = 0 if self.repeat_preview else (.35 if FAST else REQUIRED_STABLE_TIME)
                stable_time = captured - self.stable_start_time
                remaining = max(0, wait - stable_time)

                self.set_live(
                    **live_base,
                    message="Full body detected - hold still",
                    countdown=round(remaining, 1),
                )


                overlay_text(
                    annotated,
                    "Full body detected",
                    (10, y_text),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 255),
                    2
                )

                y_text += 30


                overlay_text(
                    annotated,
                    f"Preparing inspection: "
                    f"{remaining:.1f}s",
                    (10, y_text),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 255),
                    2
                )


                # ==========================================
                # FULL BODY STABLE
                # ==========================================

                if (
                    stable_time
                    >= wait
                ):

                    self.inspection_state = (
                        "INSPECTING"
                    )

                    self.inspection_count = 0

                    self.inspection_results = []


                    print("")
                    print(
                        "========================================"
                    )

                    print(
                        "FULL BODY POSITION CONFIRMED"
                    )

                    print(
                        "Starting Human Parser inspection..."
                    )

                    print(
                        "========================================"
                    )


            else:

                self.stable_start_time = None

                self.set_live(
                    **live_base,
                    message="Please show full body",
                    hint="Shoulders to ankles required",
                )

                overlay_text(
                    annotated,
                    "Please show full body",
                    (10, y_text),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (0, 0, 255),
                    2
                )

                y_text += 30

                overlay_text(
                    annotated,
                    "Shoulders to ankles required",
                    (10, y_text),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 0, 255),
                    2
                )


        # ==================================================
        # HUMAN PARSER INSPECTION
        # ==================================================

        if self.inspection_state == "INSPECTING":

            self.set_live(
                **live_base,
                message="Checking dress code - please stay still",
                parser_frame=self.inspection_count + 1,
                frame_results=self.live.get("frame_results"),
            )

            overlay_text(
                annotated,
                "Human Parser: ON",
                (10, y_text),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )

            y_text += 30


            overlay_text(
                annotated,
                (
                    f"Inspection: "
                    f"{self.inspection_count + 1}/"
                    f"{INSPECTION_FRAMES}"
                ),
                (10, y_text),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 255),
                2
            )

            y_text += 35


            print(
                f"Running Human Parser "
                f"{self.inspection_count + 1}/"
                f"{INSPECTION_FRAMES}..."
            )


            # ==============================================
            # HUMAN PARSING
            # ==============================================

            t = time.perf_counter()
            mask = parser.predict(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            self.timings["parser"] = round((time.perf_counter()-t)*1000,2)
            t = time.perf_counter()
            if mask.shape != frame.shape[:2] or mask.dtype.kind not in "iu":
                return self.restart(annotated, "Invalid parsing mask")

            if not self.printed_mask_info:

                print(
                    "Human Parsing Mask Shape:",
                    mask.shape
                )

                self.printed_mask_info = True


            # ==============================================
            # CLOTHING / BODY CHECKS
            # ==============================================

            shoulders = detect_shoulders(
                mask,
                parser,
                body
            )


            midriff = detect_midriff(
                mask,
                parser,
                body
            )


            knees = detect_knees(
                mask,
                parser,
                body
            )


            footwear = detect_footwear(frame, body, footwear_model, mask, parser)
            self.timings["rules"] = round((time.perf_counter()-t)*1000,2)
            current_result = {
                "clear": bool(min(person[i,2] for i in (5,6,11,12,13,14,15,16)) >= .8),
                "footwear": footwear["violation"],
                "shoulders":
                    shoulders["covered"],

                "midriff":
                    midriff["covered"],

                "knees":
                    knees["covered"],
            }


            self.inspection_results.append(
                current_result
            )


            self.inspection_count += 1

            # Per-frame readings (the final result is a majority vote).
            self.set_live(
                **live_base,
                message="Checking dress code - please stay still",
                parser_frame=self.inspection_count,
                frame_results=None if any(current_result[k] is None for k in
                    ("shoulders", "midriff", "knees")) else {
                    **current_result,
                    "footwear": footwear,
                    "midriff_coverage": round(midriff["coverage"] * 100, 1),
                },
                footwear=footwear,
            )

            keys = ["shoulders", "midriff", "knees"]
            if ENFORCE_FOOTWEAR:
                keys.append("footwear")
            needed = INSPECTION_FRAMES // 2 + 1
            remaining = INSPECTION_FRAMES - self.inspection_count
            rows = self.inspection_results
            locked = (
                FAST and self.inspection_count >= needed
                and all(current_result["clear"] and current_result[key] is not None
                        and sum(row["clear"] and row[key] is current_result[key]
                                for row in rows) >= needed for key in keys)
            )
            impossible = FAST and any(
                max(sum(row[key] is value for row in rows) for value in (True, False))
                + remaining < needed for key in keys
            )
            if locked or (remaining == 0 and not impossible):
                self.finish_inspection(evidence_frame)
            elif impossible:
                self.clothing_retries += 1
                unclear = [key for key in keys if majority(rows, key) is None]
                # Keep recent useful readings from this track within a five-frame window.
                if len(rows) == INSPECTION_FRAMES:
                    rows.pop(0)
                self.inspection_count = len(rows)
                self.set_live(**live_base, message="Adjust position to show " + ", ".join(unclear))


        # ==================================================
        # FINAL RESULT
        # ==================================================

        if self.inspection_state == "FINISHED":

            self.set_live(
                **live_base,
                message="Inspection complete",
                footwear=self.live.get("footwear"),
                parser_frame=self.inspection_count,
                frame_results=self.live.get("frame_results"),
            )

            self.draw_final_result(
                annotated
            )


        return (
            annotated,
            self.get_result()
        )


    # ======================================================
    # FINISH INSPECTION
    # ======================================================

    def finish_inspection(
        self,
        evidence_frame
    ):

        print("")
        print(
            "========================================"
        )

        print(
            "ALL INSPECTION FRAMES COMPLETE"
        )

        print(
            "========================================"
        )


        votes = [majority(self.inspection_results, key)
                 for key in ("shoulders", "midriff", "knees")]
        footwear = majority(self.inspection_results, "footwear")
        if None in votes or (ENFORCE_FOOTWEAR and footwear is None):
            self.restart(evidence_frame, "Unclear clothing or footwear - please reposition")
            return
        final_check = check_dress_code(
            *({"covered": value} for value in votes), footwear_violation=footwear if ENFORCE_FOOTWEAR else None
        )

        if final_check["passed"]:

            self.final_result = "PASS"

        else:

            self.final_result = (
                "VIOLATION"
            )


        self.recorded_violations = (
            final_check["violations"]
        )


        self.inspection_state = (
            "FINISHED"
        )


        # ==================================================
        # Display overlays are drawn separately in process_frame.
        # Evidence retains the actual camera image and pose overlays only.


        # ==================================================
        # SAVE SCREENSHOT
        # ==================================================

        if self.repeat_preview:
            # Offline practice rounds never create evidence files or submit to Django.
            self.finished = True
            return

        timestamp = (
            datetime.now().strftime(
                "%Y%m%d_%H%M%S_%f"
            )
        )


        filename = (
            f"inspection_{timestamp}.jpg"
        )


        screenshot_path = (
            os.path.join(
                CAPTURE_FOLDER,
                filename
            )
        )


        t = time.perf_counter()
        try:
            success = cv2.imwrite(screenshot_path, evidence_frame)
        except cv2.error:
            success = False


        self.timings["evidence"] = round((time.perf_counter()-t)*1000,2)
        if success:

            self.screenshot_saved = True

            self.screenshot_path = (
                screenshot_path
            )

            print(
                "Final inspection screenshot saved:"
            )

            print(
                screenshot_path
            )

        else:

            self.final_result = None
            self.recorded_violations = []
            self.restart(evidence_frame, "Could not save evidence - check captures folder")
            return


        # ==================================================
        # PRINT RESULT
        # ==================================================

        print("")
        print(
            "========================================"
        )

        print(
            f"Dress Code Result: "
            f"{self.final_result}"
        )


        if self.recorded_violations:

            print("Violations:")

            for violation in (
                self.recorded_violations
            ):

                print(
                    f"- {violation}"
                )

        else:

            print(
                "Violations: None"
            )


        print(
            "========================================"
        )


        # THIS IS THE IMPORTANT SIGNAL
        # camera_server.py will see this
        # and close the camera.

        self.finished = True


    # ======================================================
    # FINAL RESULT OVERLAY
    # ======================================================

    def draw_final_result(
        self,
        frame
    ):

        # The black result banner is text background; skip it with the text.
        if not DRAW_TEXT_OVERLAY:
            return

        if self.final_result == "PASS":

            final_text = (
                "DRESS CODE: PASS"
            )

            final_color = (
                0,
                255,
                0
            )

        else:

            final_text = (
                "DRESS CODE: VIOLATION"
            )

            final_color = (
                0,
                0,
                255
            )


        cv2.rectangle(
            frame,
            (5, 5),
            (500, 150),
            (0, 0, 0),
            -1
        )


        overlay_text(
            frame,
            final_text,
            (15, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            final_color,
            2
        )


        y = 75


        if self.recorded_violations:

            for violation in (
                self.recorded_violations
            ):

                overlay_text(
                    frame,
                    f"- {violation}",
                    (15, y),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (0, 0, 255),
                    2
                )

                y += 25

        else:

            overlay_text(
                frame,
                "Violations: None",
                (15, y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )


    # ======================================================
    # WAITING MESSAGE
    # ======================================================

    def draw_waiting_message(
        self,
        frame,
        message
    ):

        self.set_live(
            message=message,
            hint="Stand in front of the camera, shoulders to ankles visible",
        )

        overlay_text(
            frame,
            "AI Dress Code Inspection",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2
        )

        overlay_text(
            frame,
            message,
            (10, 70),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 0, 255),
            2
        )