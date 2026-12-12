# SHESEETVAI performance update

## On this laptop

Run the following in the VS Code PowerShell terminal.

```powershell
cd "$HOME\Downloads\SHESEETVAI-main\SHESEETVAI-main\ai"
.\START_AI.cmd --preview --debug
```

Wait for startup and warm-up before stepping into the camera view. Keep both shoulders, hips, knees and ankles in view. One person at a time. Q or Esc exits. Preview never posts to Django. The final JPEG goes in captures. The debug text stays off the evidence. With the website, use `.\START_AI.cmd --debug` and inspect [live performance](http://127.0.0.1:5000/performance). Omit --debug to hide diagnostics. Website startup still requires the usual Django and frontend processes.

Use `.\START_AI.cmd --check` to load models and check the local status endpoint without opening the camera. Use `.\START_AI.cmd --benchmark` for the same offline repeatable sample at two shapes. It writes benchmark-results.json and temporary evidence only. No real student data is needed. Use evaluate_gate.py with independently labeled video as described in AI-Guide.md to measure actual accuracy.

## On a new Windows machine

Copy the project, including the two .onnx files, yolov8n-pose.pt and product_footwear.npz. Exclude .venv, .accelerator and .runtime when transferring. Use 64-bit Python 3.13 with the Windows py launcher, a current x64 Microsoft Visual C++ runtime and the GPU manufacturer's driver. From ai run one setup command in a clean environment. Setup downloads packages and the original FASHN weights on first use. This laptop already has the necessary files.

* `.\SETUP_AI.cmd` installs DirectML for compatible Windows AMD, Intel and NVIDIA adapters.
* `.\SETUP_AI.cmd cpu` uses native PyTorch without a GPU dependency.
* `.\SETUP_AI.cmd cuda` uses the NVIDIA ONNX Runtime package. Use matching CUDA and cuDNN libraries. Do not combine ONNX Runtime distributions in one environment.

START_AI prefers the project-local .venv if present. The existing laptop can also use its Python 3.13, copied backend packages and local .accelerator directory. ONNX and the exporter are not needed for inference. ONNX Runtime is optional. The auto selector tries each provider exposed by the installed package. CUDA and DirectML are alternatives. Linux and new-machine setup were not tested.

## Controls

Set optional variables in the same PowerShell terminal before starting the service. Restart the process for changes to take effect.

```powershell
$env:SHESEETVAI_DEVICE="auto"
$env:SHESEETVAI_CONFIRM="adaptive"
$env:SHESEETVAI_REBENCH="1"
.\START_AI.cmd --benchmark
Remove-Item Env:SHESEETVAI_REBENCH
```

* auto benchmarks compatible devices. gpu also requires a faster verified result and never forces an unsafe provider. cpu excludes GPU providers. Set SHESEETVAI_CONFIRM to five to always use five readings. Adaptive mode can finish after three or four readings if three clear votes support the current reading for every enforced region. A clear vote requires all eight pose scores to be at least 0.8. Adaptive mode waits 0.35 seconds and keeps up to five recent votes on the same track. Brief lower-body gaps of up to 0.35 seconds pause sampling while the torso stays visible and aligned. Loss of the person, sudden movement or multiple people clear the votes. Five-reading mode retains the original one-second wait. An interruption after early completion cannot be observed.
* A temporary sequence number tracks a single person's pose through small translations. Missing joints, a large step or multiple people clear votes. There is no biometric identification. The system cannot guarantee correct tracking when people exchange positions between observations. It is not certified for unrestricted walk-through use.
* One capture thread replaces a single frame slot. A model worker consumes the newest frame after each result. Preview can skip stale overlays. A separate upload worker posts the final decision bound to the scan and attempt ID. Evidence writing stays on the inference worker after the decision to ensure the JPEG exists before submission. No camera or Django worker shares a mutable student result across scans. An interrupted viewer can reconnect without triggering a second submission. Use stop-camera or reset-session to cancel, since disconnecting one browser no longer owns camera shutdown.
* Ambiguous votes restart inspection. Django still accepts only PASS or VIOLATION for human review, so unresolved frames do not create records. If the service reports submission_failed, have the operator check Django and start a new scan if needed. The AI never automatically issues a final offense. Footwear stays in its prior preview mode.
* GPU selection uses FP32 output agreement, provider profiling and warm execution time. The [DirectML runtime requirements](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html) are applied. A cached winner is checked against PyTorch again at startup. Set REBENCH as shown after a hardware change. If graphs are missing, incompatible or fail, native inference remains available. Driver process crashes cannot be recovered inside Python.
* Dashboard camera_fps counts captures per second. ai_fps counts processed frames per second including pose-only frames during positioning. inference_ms includes the complete processing call. detection_s runs from session launch to the decision and saved evidence. website_ms is separate. Skipped counts overwritten frames. Clothing retries count vote windows that could no longer reach a majority. profile_nodes records actual ONNX provider execution. One fused node can represent a whole GPU graph. last_device shows dynamic input fallback.

## Settings by computer

Keep the default native FASHN dimensions of 384 × 576, pose at 640 × 480 for webcam use, and FP32 throughout. Low-end PCs should use auto and adaptive mode, keeping one preview open. Mid-range Windows PCs can benchmark DirectML with both adapters enabled. High-end NVIDIA PCs can benchmark the CUDA install in a separate environment. Keep the fastest verified setup and use five-vote mode for controlled comparisons. No FP16, retraining or lower parser resolution is required.

