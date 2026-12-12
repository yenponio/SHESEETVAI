from flask import (
    Flask,
    Response,
    jsonify,
    request,
)

from flask_cors import CORS

import cv2
import threading
import time
import os
import json
import requests

from camera_integration import DressCodeInspection, overlay_text


# =====================================================
# FLASK
# =====================================================

app = Flask(__name__)
CORS(app)


# =====================================================
# DJANGO
# =====================================================

DJANGO_AI_RESULT_URL = (
    "http://127.0.0.1:8000/"
    "api/students/ai-result/"
)


# =====================================================
# CAMERA VARIABLES
# =====================================================

camera = None
camera_active = False

camera_lock = threading.Lock()


# =====================================================
# CURRENT STUDENT SESSION
# =====================================================
#
# These values are received from StudentPage.jsx
# when a valid barcode is scanned.
#
# =====================================================

current_student_number = None
current_attempt_id = None


# =====================================================
# AI INSPECTION
# =====================================================

inspection = DressCodeInspection()


latest_result = {

    "finished": False,

    "status": None,

    "violations": [],

    "screenshot": None,

    "sent_to_django": False,

    "django_inspection_id": None,

}


# =====================================================
# SEND AI RESULT TO DJANGO
# =====================================================

from live_pipeline import LivePipeline,debug_overlay
from acceleration import INFO
from concurrent.futures import ThreadPoolExecutor

sessions=threading.RLock()
uploads=ThreadPoolExecutor(max_workers=1,thread_name_prefix='django')
pipeline=None
submitted=set()


def send_result_to_django(result, current_student_number, current_attempt_id, latest_result):
    """OSA reviews the same captured frame for both PASS and VIOLATION."""
    latest_result["sent_to_django"] = False
    status = result.get("status")
    path = result.get("screenshot")
    if not current_student_number or current_attempt_id is None or status not in ("PASS", "VIOLATION") or not path:
        print("Incomplete inspection or missing evidence. Submission stopped.")
        return False
    data = {
        "student_number": str(current_student_number),
        "attempt_id": str(current_attempt_id),
        "status": status,
        "violations": json.dumps(result.get("violations", [])),
    }
    try:
        with open(path, "rb") as image:
            if not os.fstat(image.fileno()).st_size:
                return False
            response = requests.post(
                DJANGO_AI_RESULT_URL, data=data,
                files={"screenshot": (os.path.basename(path), image, "image/jpeg")},
                timeout=30,
            )
        response.raise_for_status()
        payload = response.json()
    except (OSError, requests.RequestException, ValueError) as exc:
        print("Inspection submission failed:", type(exc).__name__)
        return False
    if not payload.get("success") or not payload.get("inspection_id"):
        print("Django did not accept a new inspection.")
        return False
    latest_result.update(sent_to_django=True, django_inspection_id=payload["inspection_id"])
    return True


def deliver(result,student,attempt,target):
    t=time.perf_counter()
    try:
        ok=send_result_to_django(result,student,attempt,target)
    except Exception as exc:
        print('Submission error:',exc)
        ok=False
    target['website_ms']=round((time.perf_counter()-t)*1000,2)
    if ok:
        target.update(result)
    else:
        target['finished']=False
        target['submission_failed']=True
        with sessions:
            if target is latest_result:
                inspection.set_live(message='Could not submit inspection. Contact operator.')


def completed(source,result):
    global camera_active,camera
    with sessions:
        if pipeline is not source or source.closed:
            return
        camera_active=False
        camera=None
        key=(str(current_student_number),str(current_attempt_id))
        if key in submitted:
            return
        submitted.add(key)
        uploads.submit(deliver,dict(result),current_student_number,current_attempt_id,latest_result)


def release_camera():
    global camera,camera_active,pipeline
    with sessions:
        old=pipeline
        pipeline=None
        camera_active=False
        camera=None
        if old is not None:
            old.close()


@app.route("/start-camera",methods=["POST"])
def start_camera():
    global camera,camera_active,inspection,pipeline,latest_result
    global current_student_number,current_attempt_id
    data=request.get_json(silent=True) or {}
    student,attempt=data.get('student_number'),data.get('attempt_id')
    if not student or not str(attempt).isdigit():
        return jsonify(success=False,message="student_number and attempt_id are required"),400
    with sessions:
        same=(str(student),str(attempt))==(str(current_student_number),str(current_attempt_id))
        if same and pipeline and not pipeline.error:
            return jsonify(success=True,student_number=student,attempt_id=attempt,message='Existing session')
        if (str(student),str(attempt)) in submitted:
            return jsonify(success=False,message='Inspection already submitted'),409
        if pipeline and not pipeline.closed and pipeline.result is None:
            return jsonify(success=False,message='A screening is already running'),409
        release_camera()
        device=cv2.VideoCapture(0,cv2.CAP_DSHOW)
        if not device.isOpened():
            device.release()
            return jsonify(success=False,message="Could not open webcam"),500
        device.set(cv2.CAP_PROP_FRAME_WIDTH,640)
        device.set(cv2.CAP_PROP_FRAME_HEIGHT,480)
        inspection=DressCodeInspection()
        latest_result=dict(inspection.get_result(),sent_to_django=False,django_inspection_id=None)
        current_student_number,current_attempt_id=student,attempt
        camera,camera_active=device,True
        pipeline=LivePipeline(device,inspection,completed)
        pipeline.launch()
    return jsonify(success=True,student_number=student,attempt_id=attempt,message='Camera and AI started')


def generate_frames(source):
    seq=0
    while True:
        seq,frame=source.next(seq)
        if frame is None:
            return
        final=source.result is not None and frame is source.final
        frame=source.render(frame)
        if os.getenv('SHESEETVAI_DEBUG')=='1':
            debug_overlay(frame,source.metrics())
        ok,data=cv2.imencode('.jpg',frame)
        if ok:
            yield b'--frame\r\nContent-Type: image/jpeg\r\n\r\n'+data.tobytes()+b'\r\n'
        if final:
            return


@app.route('/video_feed')
def video_feed():
    source=pipeline
    if source is None:
        return 'Start an inspection first',409
    return Response(generate_frames(source),mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/stop-camera',methods=['POST'])
def stop_camera():
    release_camera()
    return jsonify(success=True,message='Camera stopped')


def performance_data():
    source=pipeline
    return dict(source.metrics() if source else INFO,website_ms=latest_result.get('website_ms'))


@app.route('/performance')
def performance():
    return jsonify(performance_data())


@app.route(
    "/camera-status"
)
def camera_status():

    return jsonify({

        "active":
            camera_active,

        "student_number":
            current_student_number,

        "attempt_id":
            current_attempt_id,

        "inspection_finished":
            latest_result.get(
                "finished",
                False
            ),

        "status":
            latest_result.get(
                "status"
            ),

        "violations":
            latest_result.get(
                "violations",
                []
            ),

        "screenshot":
            latest_result.get(
                "screenshot"
            ),

        "sent_to_django":
            latest_result.get(
                "sent_to_django",
                False
            ),

        "django_inspection_id":
            latest_result.get(
                "django_inspection_id"
            ),

    })


# =====================================================
# INSPECTION RESULT
# =====================================================

@app.route(
    "/inspection-result"
)
def inspection_result():

    result = dict(
        latest_result
    )


    result[
        "student_number"
    ] = current_student_number


    result[
        "attempt_id"
    ] = current_attempt_id


    return jsonify(
        result
    )


# =====================================================
# LIVE INSPECTION DETAILS (read-only)
# =====================================================
#
# The messages that used to be drawn on the video:
# student detection, body visibility checks, full-body
# instructions, parser progress and the final result.
# The kiosk shows them in its "Gate & passage" card.
#
# =====================================================

@app.route(
    "/inspection-live"
)
def inspection_live():

    live = inspection.get_live_status()

    live["camera_active"] = camera_active

    live["student_number"] = current_student_number

    live["attempt_id"] = current_attempt_id

    live["performance"]=performance_data()
    return jsonify(live)


# =====================================================
# HOME TEST
# =====================================================

@app.route("/")
def home():

    return jsonify({

        "server":
            "SheSeeTV AI Camera Server",

        "camera_active":
            camera_active,

        "student_number":
            current_student_number,

        "inspection_finished":
            latest_result.get(
                "finished",
                False
            ),

    })



# =====================================================
# RESET STUDENT SESSION AFTER OSA REVIEW
# =====================================================


@app.route('/reset-session',methods=['POST'])
def reset_session():
    global current_student_number,current_attempt_id,latest_result,inspection
    with sessions:
        release_camera()
        inspection=DressCodeInspection()
        current_student_number=current_attempt_id=None
        latest_result=dict(inspection.get_result(),sent_to_django=False,django_inspection_id=None)
    return jsonify(success=True,message="Session reset. Ready for next student.")


if __name__ == "__main__":

    print("")
    print(
        "========================================"
    )

    print(
        "SHESEETV AI CAMERA SERVER"
    )

    print(
        "========================================"
    )

    print(
        "Waiting for student ID scan..."
    )

    print(
        "Camera is currently OFF."
    )

    print(
        "========================================"
    )


    app.run(

        host="127.0.0.1",

        port=5000,

        debug=False,

        threaded=True,

        use_reloader=False

    )