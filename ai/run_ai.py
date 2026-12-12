"""Windows launcher for the existing copied environment. No installation needed."""
import os
from pathlib import Path
import sys
import runpy

ROOT = Path(__file__).resolve().parent
def configure():
    packages = ROOT.parent / "backend/venv/Lib/site-packages"
    if packages.exists() and sys.version_info[:2] == (3,13) and sys.prefix == sys.base_prefix:
        sys.path.insert(0,str(packages))
    optional = ROOT/".accelerator"
    if optional.is_dir() and sys.prefix == sys.base_prefix:
        sys.path.insert(0,str(optional))
    if os.name=="nt":
        import ctypes
        # Prefer a current system VC runtime. Use a local Microsoft runtime on this laptop.
        runtime = Path(os.environ.get("SHESEETVAI_VC_DIR",
            Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin"))
        if (runtime/"msvcp140_atomic_wait.dll").is_file() and (
            "SHESEETVAI_VC_DIR" in os.environ or not
            (Path(os.environ["SystemRoot"])/"System32/msvcp140_atomic_wait.dll").exists()):
            global dll_directory, vc_runtime
            dll_directory = os.add_dll_directory(str(runtime))
            vc_runtime = ctypes.WinDLL(str(runtime/"msvcp140.dll"))
    os.environ.setdefault("YOLO_CONFIG_DIR",str(ROOT/".runtime"))
    os.environ.setdefault("MPLCONFIGDIR",str(ROOT/".runtime"))
    sys.dont_write_bytecode=True

if __name__ == "__main__":
    configure()
    if "--debug" in sys.argv:
        os.environ["SHESEETVAI_DEBUG"]="1"
    if "--benchmark" in sys.argv:
        from benchmark_ai import run
        run()
    elif "--preview" in sys.argv or "--quick-test" in sys.argv:
        from preview import run
        run(repeat="--quick-test" in sys.argv)
    elif "--check" in sys.argv:
        import camera_server as server
        import camera_integration as engine
        import numpy as np
        image=np.zeros((480,640,3),np.uint8)
        assert engine.pose_model.predict(image,verbose=False)[0].keypoints is not None
        assert engine.parser.predict(image).shape == image.shape[:2]
        assert server.app.test_client().get("/inspection-live").status_code==200
        print("AI startup check passed",type(engine.footwear_model).__name__)
    else:
        runpy.run_path(str(ROOT/"camera_server.py"), run_name="__main__")

