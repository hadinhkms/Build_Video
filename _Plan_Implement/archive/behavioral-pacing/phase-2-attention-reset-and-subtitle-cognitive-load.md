# Phase 2 — Attention Reset Visual Rhythm & Subtitle Cognitive Load Guard

> **Parent Plan:** [plan-overview.md](plan-overview.md) · **Mốc Repo:** `8ed5d1a` (`main`) · **Cấp độ:** `L3` (`$0`, `0` LLM)
> **Research:** `RES-49` (`IMP-1`, `IMP-2`, `IMP-5`) · **Tác giả Nghiệp vụ:** `@ba` · **Tác giả Kỹ thuật:** `@tl`
> **Trạng thái:** `DONE` (`3a7e969` · Gate 4.5 `ACCEPTED` @ `f01b60e`)

---

## A. Nghiệp Vụ (BA)

### A1. Mục Tiêu & Phạm Vi Phase
- **In-Scope:**
  - Tạo module `src/story/cognitive_load_guard.py` (`<= 180L`) đánh giá tất định **Subtitle Cognitive Load** (mật độ ký tự/giây CPS tiếng Việt NFC, số từ/cụm phụ đề, tốc độ cắt cảnh liên tiếp) dựa trên dữ liệu đã tính từ `src/text/captions.py` và `storyboard.json`.
  - Tạo module `src/core/pacing_linter.py` (`<= 180L`) đánh giá **Attention Reset / Visual Rhythm Cadence** (đo khoảng kéo dài tĩnh không đổi cỡ cảnh, góc camera, nhân vật hay sự kiện Foley/BGM) và tổng hợp phát hiện từ Phase 1 + Phase 2 thành một báo cáo lint thống nhất, đặt song song `src/core/timeline_linter.py` mà không làm phình linter hiện hữu.
- **Out-of-Scope:** Không sửa `src/audio/envelope.py` (307L), `src/visuals/cutout.py` (503L), `remotion/src/components/SubtitleBox.tsx`; chưa đổi `render_props.json` (Phase 3).

### A2. Yêu Cầu & Quy Tắc Nghiệp Vụ (`REQ-xx`, `BR-xx`)
- `REQ-SF2-1`: **Attention Reset / Visual Rhythm Guard** — phát hiện mọi chuỗi cảnh liên tiếp có tổng thời lượng `> 15.0s` (cấu hình trong `config/behavioral_pacing_rules.json`) mà không có bất kỳ thay đổi nào về cỡ cảnh (`shot_size`), chuyển động camera, nhân vật/plate hoặc sự kiện Foley/hiệu ứng môi trường -> báo `ATTENTION_STAGNATION`.
- `REQ-SF2-2`: **Subtitle Cognitive Load Guard** — kiểm tra từng cụm phụ đề tiếng Việt NFC: cảnh báo `SUBTITLE_CPS_OVERLOAD` khi vượt `18` ký tự/giây (ngưỡng đọc thoải mái cho video 2.5D), `SUBTITLE_CLUSTER_TOO_LONG` khi vượt `7` từ/cụm (chuẩn hệ thống 3–6 từ), và `HYPER_CUT_FATIGUE` khi có `>= 4` lần cắt cảnh liên tiếp sát ngưỡng `split_min_duration` (`2.5s`) gây mỏi mắt.
- `REQ-SF2-3`: **Unified Pacing Lint Report** — `src/core/pacing_linter.py` gom phát hiện từ Phase 1 (`Peak-End`, `Zeigarnik`) + Phase 2 (`Attention Reset`, `Cognitive Load`) theo 3 mức `INFO` / `WARN` / `ERROR`, tương thích phong cách `timeline_linter.py`.
- `BR-SF2-1`: Tôn trọng bất biến cắt cảnh (`split_min_duration = 2.5s`, `shot_max_duration = 6.5s`, giữ phụ đề `+0.3s` sau từ cuối) — bộ guard chỉ chẩn đoán và đề xuất, không tự ý cắt lẻ làm vỡ `duration_frames`.
- `BR-SF2-2`: Xử lý an toàn cảnh không có lời thoại (`title_card`, `end_screen`, cảnh im lặng nghệ thuật) — không chia cho 0 và không báo lỗi phụ đề giả trên cảnh không thoại.

### A3. Tiêu Chí Nghiệm Thu (`AC-xx`)
- `AC-SF2-1`: Chuỗi 3 cảnh tĩnh lặp cùng plate/camera/shot_size kéo dài `18s` không có Foley kích hoạt `ATTENTION_STAGNATION`; chuỗi có đổi cỡ cảnh/camera hoặc Foley mỗi `6–10s` đạt `0` cảnh báo (`BR-SF2-1`).
- `AC-SF2-2`: Cụm phụ đề 10 từ hiển thị trong `1.2s` (`> 18 CPS`) kích hoạt đồng thời `SUBTITLE_CPS_OVERLOAD` và `SUBTITLE_CLUSTER_TOO_LONG`; 4 shot liên tiếp `2.5s` kích hoạt `HYPER_CUT_FATIGUE`; cảnh `title_card`/`end_screen` không thoại trả `0` lỗi và không chia cho `0` (`BR-SF2-2`).
- `AC-SF2-3`: `lint_behavioral_pacing()` tổng hợp đủ kết quả Phase 1 + Phase 2 tất định trong `< 20ms`, không thay đổi hành vi của `timeline_linter.py` hiện có (`BR-SF2-1`).

### A6. Kịch Bản Nghiệm Thu Nghiệp Vụ (`UAT-xx`)
- `UAT-SF2-1`: Đạo diễn kiểm tra bản dựng chương mẫu có 1 đoạn lời dẫn đọc nhanh kèm 20s đứng yên 1 khung hình -> `pacing_linter.py` chỉ rõ mốc giây bị quá tải chữ đọc (`SUBTITLE_CPS_OVERLOAD`) và đoạn đứng hình (`ATTENTION_STAGNATION`) để tinh chỉnh trước bước render Remotion. **Truy vết:** `REQ-SF2-1`, `REQ-SF2-2`, `REQ-SF2-3`, `BR-SF2-1`, `BR-SF2-2`, phủ `AC-SF2-1`..`AC-SF2-3`.

---

## B. Kỹ Thuật (Tech Lead)

### B1. Quyết Định Kỹ Thuật (`TECH-xx`)
- `TECH-SF2-1`: Tách `src/story/cognitive_load_guard.py` (`<= 180L`) cho tính toán phụ đề/nhịp cắt và `src/core/pacing_linter.py` (`<= 180L`) cho bộ tổng hợp lint nhằm giữ mỗi module `<= 200L` và tách bạch trách nhiệm đọc dữ liệu văn bản vs kiểm định timeline (dẫn `REQ-SF2-1`, `REQ-SF2-2`, `REQ-SF2-3`, `BR-SF2-1`, `IMP-5`).
- `TECH-SF2-2`: Đọc toàn bộ ngưỡng CPS, max từ/cụm, chu kỳ stagnation từ `config/behavioral_pacing_rules.json` (tạo ở Phase 1) để dùng một nguồn sự thật duy nhất và tránh magic number phân tán (dẫn `REQ-SF2-2`, `BR-SF2-2`, `IMP-2`).

### B2. Bản Đồ File & Ngân Sách Dòng
| Path | Loại File | Thao Tác | Trần Số Dòng | Dự Kiến | Trách Nhiệm |
|---|---|:---:|:---:|:---:|---|
| `src/story/cognitive_load_guard.py` | Module | Tạo | 200 | 175 | Kiểm tra Subtitle CPS, từ/cụm NFC, hyper-cut fatigue |
| `src/core/pacing_linter.py` | Module | Tạo | 200 | 175 | Kiểm tra Attention Reset & tổng hợp báo cáo lint Phase 1+2 |
| `tests/test_cognitive_load_and_pacing_linter.py` | Test | Tạo | 800 | 250 | Unit/integration test CPS, hyper-cut, stagnation, cảnh không thoại |

### B3. Contract & Schemas
- `check_subtitle_cognitive_load(captions_by_shot: dict, shots: list[dict], rules: dict) -> list[dict]`.
- `lint_behavioral_pacing(storyboard: dict, captions_by_shot: dict | None = None, fps: int = 24) -> dict`.

### B4. Quản Lý Phụ Thuộc
Không phát sinh thư viện ngoài; chỉ dùng Python stdlib và tái sử dụng `config/behavioral_pacing_rules.json` + `src/story/behavioral_pacing_analyzer.py` từ Phase 1 (`RES-49`, `IMP-2`).

## C. Ma Trận Kiểm Thử (`AC-xx`)
| AC ID | TC ID | Mức | Critical? | File Test Dự Kiến | Phạm Vi & Ca Biên |
|---|---|:---:|:---:|---|---|
| `AC-SF2-1` | `TC-SF2-1` | `unit` | Yes | `tests/test_cognitive_load_and_pacing_linter.py` | Chuỗi `18s` không đổi visual/foley -> `ATTENTION_STAGNATION` vs đổi nhịp mỗi `7s` -> PASS |
| `AC-SF2-2` | `TC-SF2-2` | `unit` | Yes | `tests/test_cognitive_load_and_pacing_linter.py` | CPS `> 18`, cụm `> 7` từ, `4` shot `2.5s` liên tiếp, cảnh `title_card` duration `0`/không thoại |
| `AC-SF2-3` | `TC-SF2-3` | `integration` | Yes | `tests/test_cognitive_load_and_pacing_linter.py` | Tổng hợp đầy đủ Phase 1 + Phase 2 qua `lint_behavioral_pacing()`, latency `< 20ms` |

## D. Phạm Vi Dev Được Tự Quyết
- Quy tắc tính ký tự thực cho tiếng Việt NFC (loại bỏ khoảng trắng thừa đầu/cuối và dấu câu không phát âm nếu cần, nhất quán với `captions.py`).

## E. Câu Hỏi Mở & Giả Định
- 0 câu hỏi chặn (Zero blocking questions).

## F. Tiêu Chí Ra Phase (Exit Criteria)
- [x] `python -m unittest tests/test_cognitive_load_and_pacing_linter.py` và full suite PASS 100%.
- [x] Cả 2 module mới `<= 200L` (`174L`, `184L`); không sửa bất kỳ file legacy `> 250L`.

## H. Nhật Ký Thay Đổi Kế Hoạch (PDR)
| PDR ID | Loại | Nội Dung | Ảnh Hưởng | Trạng Thái |
|---|:---:|---|---|:---:|
| `PDR-SF2-01` | Khởi tạo | Khởi tạo Phase 2 từ `RES-49` (`IMP-2`, `IMP-5`) | Phase 2 | `DONE` |

## I. Bằng Chứng Thực Nghiệm (Evidence Block)
```yaml
Status: DONE
Commit: 3a7e969
Files:
  - src/story/cognitive_load_guard.py (174L <= 200L)
  - src/core/pacing_linter.py (184L <= 200L, dedicated PacingSeverity)
  - tests/test_cognitive_load_and_pacing_linter.py (129L, PASS)
Gates: Gate2 PASS_WITH_NOTES | Gate3 PASS_WITH_NOTES (0 P0/0 P1/3 P2) | Gate4 READY | Gate4.5 ACCEPTED @ f01b60e
```
