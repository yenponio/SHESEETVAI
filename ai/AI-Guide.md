# SHESEETVAI AI inspection • 11 December 2026

## Run in VS Code

Open the inner SHESEETVAI-main folder that contains ai, backend, firmware and frontend. From the VS Code PowerShell terminal use one command at a time.

```powershell
cd "$HOME\Downloads\SHESEETVAI-main\SHESEETVAI-main\ai"
.\START_AI.cmd --check
.\START_AI.cmd --preview
.\START_AI.cmd --quick-test
.\START_AI.cmd
```

Use **--quick-test** for continuous offline practice. Center yourself, show shoulders through ankles and keep other people to the side. Each result stays up for one second, then a fresh round starts on the same camera. Q or Esc exits. No barcode, photo saving, Django post or gate command is involved. Overlapping clothing can affect practice results.

The check loads the real models, runs a blank image and checks the Flask status route. The preview opens camera 0, saves a completed inspection locally, displays the result for two seconds and closes. Q or Esc exits early. Preview never posts to Django. The last command starts the existing camera service on 127.0.0.1 port 5000. Start Django and the website separately as usual. Avoid running both camera modes together. The older backend/ai/camera_server.py is a different demo.

The copied backend virtual environment points to another PC. START_AI.cmd uses this laptop's Python 3.13 and run_ai.py imports the existing packages. On this machine the launcher also uses the Microsoft Visual C++ runtime in the local Codex runtime folder to resolve Torch DLL errors. A current Microsoft Visual C++ x64 runtime and a native Python environment are preferable for a new laptop. No packages were installed. The existing requirements omit fashn-human-parser 0.1.1. Keep the parser cache available offline. Polars is used only for retraining.

## What changed

The camera service owns OpenCV, streams annotated frames, exposes /inspection-live and posts completed PASS or VIOLATION decisions to Django. Django manages the existing USB gate bridge. Firmware, pins, database, kiosk and backend code were left unchanged. The hardware was never actuated.

* camera_integration.py and inspection_quality.py keep the 0.5 pose threshold, eight required points, adaptive wait and clothing vote. The kiosk follows one centered full pose and masks separated bystanders. Brief overlaps pause the vote in adaptive mode. Longer ambiguity or a sudden pose change clears it. The displacement limit of 15% of body span is provisional. Standing checks use vertical joint ordering. They cannot verify identity or reliably distinguish every seated pose. A camera distance cutoff has not been calibrated.
* parser_utils.py and the shoulder, knee and midriff detectors use correctly ordered RGB input, check mask alignment, use body-relative regions and count relevant labels. Insufficient evidence abstains. The midriff includes high-waisted pants, skirts and belts. Three matching votes are required. An unresolved region restarts the inspection and may cause repeated waits.
* camera_server.py adds stream cleanup and a two-second end delay. Existing evidence retains the pose overlay without text, with microsecond filenames in captures. This preserves the actual kiosk evidence convention. The separate preview displays decision text.
* footwear_detector.py, footwear_features.py, product_footwear.npz and train_footwear.py add an experimental gradient-based kernel classifier. Both ankles and two distinct FASHN feet regions are required. A feet label alone cannot prove footwear. The classifier compares flip-flops with sports and formal shoes. An absolute model margin below 0.5, missing evidence or conflicting product classes gives UNCERTAIN. A margin is a score, not a probability. Bare feet, socks, unfamiliar footwear and new backgrounds can fool this two-class model.
* dress_code_checker.py keeps all three positional arguments and accepts an optional footwear violation. Default preview mode exposes the footwear vote in /inspection-live and in standalone preview. The normal kiosk decision still covers the three clothing regions. A PASS does not indicate footwear approval. The existing website does not display the added field.
* run_ai.py, START_AI.cmd, preview.py and evaluate_gate.py support startup and offline validation. test_evidence_frame.py replaces the stale isolated class fixture with integration tests, retaining the evidence check.

## Measured results

17 offline tests passed. They use simulated predictions and camera or network interfaces, real region logic, JPEG writing and reading. The laptop webcam separately opened, read 640 × 480 and released. Real YOLO Pose and FASHN ran locally. No live student transaction or Django-to-Arduino test was performed.

A repeated single-person crop from the bundled Ultralytics bus.jpg completed a real five-pass clothing inspection in 21.63 s including the stability wait, with PASS, saved evidence and uncertain footwear. This is a slow CPU replay, not a live throughput guarantee. A separate run on the first saved inspection screenshot took 24.04 s originally and 19.96 s after the first body changes, excluding countdown. The original marked shoulders and knees exposed and the revised run abstained. Different outcomes and machine load prevent a speed or accuracy claim. Among 13 overlaid saved screenshots, only one met single-person and pose checks and it had unclear regions. No verified body-region labels exist.

### Product experiment

[ashraq/fashion-product-images-small](https://huggingface.co/datasets/ashraq/fashion-product-images-small) revision 3859c76db2f6f3d3b9a3863345e3ccdbff75879d supplied two parquet shards. From the first, 464 Flip Flops and 1,302 Sports Shoes or Formal Shoes were used with horizontal reflection. The second supplied 1,798 held-out products. Duplicate IDs and identical file hashes were excluded. Similar styles may remain across shards. These are catalog images. Gate accuracy remains unknown.

| Test | TP | TN | FP | FN | Uncertain | Accuracy | Precision | Recall | F1 | FPR | FNR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| All products |444|1342|6|6|0|99.33%|98.67%|98.67%|98.67%|0.45%|1.33%|
| Margin ≥ 0.5 |420|1328|0|1|49|99.94%|100%|99.76%|99.88%|0%|0.24%|

Flip-flops are positive. The second row excludes abstentions. Mean classification time was 1.49 ms per product, excluding image decoding, pose and parsing. In a separate simulation using 300 of the held-out products duplicated into two artificial foot regions, 74 of 100 flip-flop pairs were flagged and 26 abstained. Of 200 shoe pairs, 199 passed and one abstained. These simulated masks do not test real segmentation. The [YOLOE Objects365 export](https://huggingface.co/wide-video/yoloe-11-Objects365-v1.0.0) missed all 25 sampled flip-flops and was excluded.

## Gate validation

Record permission-cleared clips locally with both feet in view. Include lighting, color, distance, posture and occlusion variations. Include socks, bare feet, allowed shoes, flip-flops, slides, slippers and ambiguous sandals. Use different people, footwear pairs and recording sessions for training, validation and final testing. Keep adjacent frames together. For a dedicated YOLO detector label each visible item with one tight box and an agreed class. Treat blocked or unclear items as unresolved. The [Costumaker dataset](https://universe.roboflow.com/costumaker/clothing-detection-s4ioc-iurmw) lists Slipper and Sport Shoes but its labels and camera perspectives still need review.

For evaluation create a CSV next to raw clips with header `clip,shoulders,midriff,knees,footwear`. Use one relative filename per row and 1 for a violation, 0 for allowed and blank for unknown in each region. From ai run the following with a real CSV path.

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe" -B evaluate_gate.py C:\path\labels.csv
```

The evaluator simulates the clip clock, uses a temporary evidence directory, writes a sibling .results.json and makes no gate requests. It reports time, abstentions and metrics for resolved cases. Only the metrics calculation was unit-checked here. For retraining use train_footwear.py with the two parquet paths in order in a separate copy of ai. Training replaces the adjacent product_footwear.npz.

SHESEETVAI_FOOTWEAR_MODEL can point to trusted local YOLO detection weights with recognized restricted and permitted labels. Recognized restricted names include slippers, flip flops and slides. Permitted names include sneakers and closed shoes. Other categories abstain. Only after independent validation should SHESEETVAI_ENFORCE_FOOTWEAR be set to 1. In that mode an uncertain majority restarts the inspection. Rain exceptions remain with your separate process.

Original-AI-files.zip contains the eight original modified files. Restore by extracting them into ai after stopping the service. The update ZIP contains only updated and new files. Keep the original pose weights, dependencies and other project files.

