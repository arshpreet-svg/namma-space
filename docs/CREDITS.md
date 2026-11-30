# Credits and licences

Third-party models, libraries and data used. Check each licence before any commercial use.

| Component | Use | Licence note |
|---|---|---|
| VGGT-1B (Meta / Oxford VGG) | feed-forward camera + depth | check the checkpoint licence on its Hugging Face page (the original release has non-commercial terms) |
| Depth Anything V2 Small | optional fine-detail depth | Apache-2.0 (Base/Large are CC-BY-NC-4.0) |
| Ultralytics YOLO11 (yolo11s-seg) | object detection for POIs | **AGPL-3.0** - network use of a modified app has source-disclosure obligations |
| Open3D | TSDF fusion, point-cloud tools | MIT |
| three.js, rbush, Vite | web viewer | MIT |
| OpenCV, SciPy, NumPy, PyTorch | pipeline | BSD / Apache-style |
| TUM RGB-D dataset | benchmark only (not shipped) | CC BY 4.0 |
| Pexels stock clip (walkthrough) | demo footage only (not shipped) | Pexels licence; replace with own capture for any release |

Published numbers quoted in `docs/BENCHMARK.md` come from the MASt3R-SLAM, Pow3R-SLAM and VGGT-SLAM++ papers and were not re-run here.
