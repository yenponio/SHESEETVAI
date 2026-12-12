# SHESEETVAI • performance measurements, 11 December 2026

## Outcome

The installed service used ONNX Runtime DirectML 1.24.4 on the Radeon RX 560X for both model graphs at 640 × 480. The machine also has AMD Vega 11 graphics, driver 31.0.21923.11000 for both adapters, and an AMD Ryzen 7 2700U with four cores. The old PyTorch build was 2.13.0+cpu and reported one inference thread. Startup calibration uses up to six physical CPU cores, four here. Startup, model downloads, warm-up and the final display hold are excluded from screening measurements. Start the service once before queueing students.

## Same-input comparison

A single-person crop of the Ultralytics bus.jpg sample was scaled and padded to 640 × 480. The replay fed copies of that same frame with a one-second pause after the initial pose check. This is a controlled execution comparison. It measures neither true walk-through performance nor accuracy on school footage. Repeated frames are used only by the offline benchmark. The live worker takes distinct capture sequence numbers.

| Measurement | Original | Optimized with five votes | Optimized adaptive |
|---|---:|---:|---:|
| Screening through saved evidence | 19.35 s | 2.87 s | 2.19 s |
| Mean full inspection pass | ~3,631 ms | 369 ms | 387 ms |
| Full inspection FPS | 0.28 | 2.71 | 2.58 |
| Parser passes | 5 | 5 | 3 |
| Result | PASS | PASS | PASS |

The adaptive installed-copy repeat measured 2.191 s. The tall 190 × 675 crop measured 18.66 s originally and 2.36 s optimized. Nonstandard shapes retain native pose inference when their letterboxed dimensions differ from the exported shape. No resolution reduction or quantization was required.

## Where the time went

* The original 640 × 480 trial spent 17.18 s in the parser, about 89% of the entire screening. Native RGB normalization and resize averaged 12.2 ms per pass. SegFormer forward averaged 3,305 ms, with mask interpolation, class selection and overhead bringing the average to 3,435 ms. The optimized installed run's last pass took 342 ms in the parser, including processing.
* Six original pose calls including the initial check averaged 181 ms. The last accelerated installed call was 26 ms including pre/postprocessing. In one separate native pose resolution sweep the model forward took 136, 92 and 64 ms at 640, 480 and 320 respectively. Minimum required landmark confidence dropped from about 0.962 to 0.910 at 320. This single sample was insufficient to validate smaller inputs. The original parser dimensions and 640 setting remain.
* Original shoulder, midriff and knee analysis together averaged about 0.6 ms per pass. The active pipeline uses semantic regions for exposure, with no separate skin-color stage. Footwear averaged 4.4 ms. The installed optimized last pass took 3.95 ms for combined rules. The original final checker measured 0.01 ms. Both versions kept a one-second positioning interval. JPEG evidence writing measured 3.64 ms originally and 3.09 ms in the optimized repeat.
* Capture-only read time averaged 32.97 ms over 30 webcam frames. The physical webcam check with the new worker handled 92 captures at 27.69 FPS and 90 pose-only processing calls at 27.09 FPS. Two frames were skipped. No full-body decision occurred in this short camera check.
* A synthetic moving replay shifted the sample horizontally in a 30 Hz source with real pose and parser inference. The worker finished in 2.948 s with five passes. It processed 33 of 84 frames and skipped 51. Capture throughput was 28.49 FPS and combined processing averaged 11.19 FPS including positioning. Full semantic inference remains about 2.6 FPS. The 10–15 FPS target for full inference was not achieved.
* Six local HTTP multipart violation requests used the actual Django endpoint, fictitious records, a test image, a temporary migrated SQLite database, isolated media and local-only email. The first request took 2.89 s including cold initialization. Warm median SQL execution was 3.89 ms, total Django processing 20.65 ms including SQL, and HTTP round trip 24.56 ms including Django. These timings overlap. They are measured separately from offline screening. The new upload worker waits for evidence and does not block camera preview. Production data, OSA actions and gate hardware were not exercised.

## Hardware verification and fidelity

The selector timed each graph after warm-up and verified execution using ONNX Runtime provider profiles. DirectML reported a fused GPU node on each tested graph. Warm pose medians were 42.32 ms on Vega 11, 15.14 ms on RX 560X, and 96.60 ms on ONNX CPU. Parser medians were 737.54, 274.82 and 2,633.27 ms respectively. These isolated graph times exclude image handling. The stored selection is specific to this hardware and runtime. The selector rechecks a cached GPU against the native CPU at startup.

Six 640 × 480 inputs derived from one public example covered original, darker, brighter, occluded, mirrored and reframed views. Five masks matched at every pixel. The occluded version differed at one pixel out of 307,200. Pose person counts matched on every view and maximum absolute keypoint confidence deviation was below 0.000003. These figures measure agreement with the previous models. They do not measure correctness. There were no labeled student videos covering varied skin tones, walking speeds, camera distances, clothing or lighting. No claim of unchanged field accuracy is possible. Review a diverse, permission-cleared holdout before relying on walk-through use.

22 regression tests passed, including evidence saving, uncertainty, vote disagreement, duplicate start/result protection, capture failure and release, dropped frames and simulated provider failure. NVIDIA CUDA, Intel GPUs, another CPU-only PC, native driver crashes, a fresh-machine install and simultaneous real student sessions were not tested.

## Files and recovery

Changed camera_integration.py, camera_server.py, preview.py, run_ai.py, START_AI.cmd, requirements.txt and test_evidence_frame.py. Added acceleration.py, hardware.py, live_pipeline.py, benchmark_ai.py, parser.onnx, pose.onnx, requirements-directml.txt, requirements-cuda.txt, SETUP_AI.cmd and the guides. The optional DirectML runtime lives under ai/.accelerator on this laptop. The original model weights, footwear implementation, existing body-region detectors, Django, database, website and firmware are unchanged. The Flask service now starts a single worker per scan, and the video endpoint subscribes to it. Use /start-camera with the existing student_number and attempt_id fields.

The update ZIP overlays the existing ai directory and requires the original project. Dependencies are installed separately. To roll back, stop the service and extract AI-before-performance.zip into ai, replacing the previous files. The additional modules and ONNX graphs are unused by the old launcher. Preserve captures and other user data. See PERFORMANCE.md for startup, settings and the offline benchmark.

