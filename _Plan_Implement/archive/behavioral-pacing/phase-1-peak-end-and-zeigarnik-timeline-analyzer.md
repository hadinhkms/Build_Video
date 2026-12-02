# Phase 1 — Peak-End Rule & Zeigarnik Open Loops Timeline Analyzer

> **Parent Plan:** [plan-overview.md](plan-overview.md) · **Mốc Repo:** `8ed5d1a` (`main`) · **Cấp độ:** `L3` (`$0`, `0` LLM)
> **Research:** `RES-49` (`IMP-1`, `IMP-3`, `IMP-5`) · **Tác giả Nghiệp vụ:** `@ba` · **Tác giả Kỹ thuật:** `@tl`
> **Trạng thái:** `DONE` (`8c5d7c2` · Gate 4.5 `ACCEPTED` @ `f01b60e`)

---

## A. Nghiệp Vụ (BA)

### A1. Mục Tiêu & Phạm Vi Phase
- **In-Scope:**
  - Tạo catalog ngưỡng tĩnh `config/behavioral_pacing_rules.json` (`<= 90L`, kèm MIT copyright notice cho `Nuclear-Marmalade/ux-psychology-skill` + ghi chú clean-room).
  - Tạo module độc lập `src/story/behavioral_pacing_analyzer.py` (`<= 190L`) đọc dữ liệu `storyboard.json` (các hồi, thời lượng frame, lời thoại, mood/foley cues) để chấm 2 trục tâm lý cốt lõi cho phim ngắn CineStory 2.5D: **Peak-End Rule** và **Zeigarnik Open Loops**.
- **Out-of-Scope:** Không sửa `src/pipeline/stage_script_audio.py` (253L+), `src/pipeline/stage_video_master.py` (592L), `src/audio/envelope.py` (307L); chưa đụng `render_props.json` (Phase 3).

### A2. Yêu Cầu & Quy Tắc Nghiệp Vụ (`REQ-xx`, `BR-xx`)
- `REQ-SF1-1`: **Peak-End Rule Analyzer** — xác định vị trí đỉnh cảm xúc (dựa trên nhãn hồi/act, mật độ dramatic pause, foley intensity, emotional tags trong shots) nằm trong vùng hồi 3–4 (`60%–90%` timeline) và kiểm tra 1–2 cảnh cuối trước `end_screen` có độ cộng hưởng kết chương thay vì cắt cụt đột ngột.
- `REQ-SF1-2`: **Zeigarnik Open Loops Tracker** — với chương có tổng thời lượng `> 60s`, kiểm tra có ít nhất 1 vòng lặp tò mò/câu hỏi treo ở `0–15%` timeline (cold-open/hook) và ít nhất 1 vòng lặp giữ chân đoạn giữa (`35%–70%` timeline) chống tụt retention bụng video.
- `REQ-SF1-3`: **Ethical Pacing Guard** — cảnh báo `FALSE_CLIFFHANGER_BAIT` nếu mở quá nhiều câu hỏi treo mà không đóng/giải tỏa bất kỳ mạch chính nào trong chương (counter-metric chống Goodhart's Law làm khán giả ức chế).
- `BR-SF1-1`: Tính toán thời gian hoàn toàn trên lưới `duration_frames` và `fps` từ `config/settings.json` (tôn trọng bất biến `D5`/`D6`, không làm tròn ngược từ giây).
- `BR-SF1-2`: Tường lửa pháp lý (`IMP-1`) & 0-LLM deterministic — cùng một `storyboard.json` luôn xuất cùng kết quả trong `< 15ms`, kèm MIT attribution hợp lệ.

### A3. Tiêu Chí Nghiệm Thu (`AC-xx`)
- `AC-SF1-1`: Storyboard có đỉnh cảm xúc tại 75% timeline và kết chương trọn vẹn đạt `peak_end_ok=True`; storyboard phẳng hoàn toàn hoặc kết cụt trả cảnh báo `MISSING_EMOTIONAL_PEAK` / `ABRUPT_ENDING` (`BR-SF1-1`).
- `AC-SF1-2`: Storyboard dài 120s không có điểm mở vòng lặp giữa video trả cảnh báo `MID_VIDEO_ZEIGARNIK_GAP` kèm khoảng giây/frame cụ thể; chương ngắn `<= 60s` tự điều chỉnh ngưỡng không báo giả (`BR-SF1-1`).
- `AC-SF1-3`: Storyboard mở 4+ câu hỏi treo nhưng đóng `0` mạch bị gắn cờ `FALSE_CLIFFHANGER_BAIT`; kiểm tra tĩnh xác nhận MIT header, `0` nguồn cấm và `0` LLM call (`BR-SF1-2`).

### A6. Kịch Bản Nghiệm Thu Nghiệp Vụ (`UAT-xx`)
- `UAT-SF1-1`: Đạo diễn chạy bộ phân tích trên `storyboard.json` của 1 chương truyện 3 phút (có đỉnh cảm xúc hồi 3 và 1 câu hỏi treo giữa chương) so với bản nháp phẳng 1 màu -> nhận báo cáo rõ điểm Peak-End, vị trí Zeigarnik gap theo frame/giây và khuyến nghị sửa nhịp trước khi render tốn CPU. **Truy vết:** `REQ-SF1-1`, `REQ-SF1-2`, `REQ-SF1-3`, `BR-SF1-1`, `BR-SF1-2`, phủ `AC-SF1-1`..`AC-SF1-3`.

---

## B. Kỹ Thuật (Tech Lead)

### B1. Quyết Định Kỹ Thuật (`TECH-xx`)
- `TECH-SF1-1`: Đặt bộ phân tích trong module độc lập `src/story/behavioral_pacing_analyzer.py` (`<= 190L`) đọc thẳng dict/model `Storyboard` vì cần tách hoàn toàn khỏi các file pipeline legacy `> 250L` và tái sử dụng cho cả `--renderer remotion` lẫn `--renderer ffmpeg` (dẫn `REQ-SF1-1`, `REQ-SF1-2`, `BR-SF1-1`, `IMP-5`).
- `TECH-SF1-2`: Lưu mọi ngưỡng tỷ lệ timeline (vùng Peak, cửa sổ Zeigarnik, ngưỡng chương ngắn `60s`) vào `config/behavioral_pacing_rules.json` nhằm cho phép hiệu chỉnh không cần sửa code và gắn kèm MIT attribution tường minh (dẫn `REQ-SF1-3`, `BR-SF1-2`, `IMP-1`).

### B2. Bản Đồ File & Ngân Sách Dòng
| Path | Loại File | Thao Tác | Trần Số Dòng | Dự Kiến | Trách Nhiệm |
|---|---|:---:|:---:|:---:|---|
| `config/behavioral_pacing_rules.json` | Module | Tạo | 120 | 85 | Ngưỡng Peak-End, Zeigarnik, Attention Reset, CPS & MIT notice |
| `src/story/behavioral_pacing_analyzer.py` | Module | Tạo | 200 | 185 | Phân tích Peak-End, Zeigarnik Open Loops, Ethical bait guard |
| `tests/test_behavioral_pacing_analyzer.py` | Test | Tạo | 800 | 240 | Unit tests Peak-End, Zeigarnik (`<=60s` vs `>60s`), frame math, MIT notice |

### B3. Contract & Schemas
- `PacingFinding` (`dataclass`): `code: str`, `severity: str`, `start_frame: int`, `end_frame: int`, `message: str`.
- `analyze_storyboard_pacing(storyboard: dict, fps: int = 24, rules: dict | None = None) -> dict`.

### B4. Quản Lý Phụ Thuộc
Không phát sinh thư viện ngoài; chỉ dùng Python stdlib (`json`, `re`, `dataclasses`, `pathlib`) (`RES-49`, `IMP-1`, `IMP-2`).

## C. Ma Trận Kiểm Thử (`AC-xx`)
| AC ID | TC ID | Mức | Critical? | File Test Dự Kiến | Phạm Vi & Ca Biên |
|---|---|:---:|:---:|---|---|
| `AC-SF1-1` | `TC-SF1-1` | `unit` | Yes | `tests/test_behavioral_pacing_analyzer.py` | Storyboard có đỉnh hồi 3–4 + kết trọn vs phẳng/kết cụt; kiểm tra tính frame chuẩn `fps=24` |
| `AC-SF1-2` | `TC-SF1-2` | `unit` | Yes | `tests/test_behavioral_pacing_analyzer.py` | Video `120s` thiếu mid-loop -> `MID_VIDEO_ZEIGARNIK_GAP`; video `45s` không false-positive |
| `AC-SF1-3` | `TC-SF1-3` | `unit` | Yes | `tests/test_behavioral_pacing_analyzer.py` | Mở `>=4` vòng lặp không đóng -> `FALSE_CLIFFHANGER_BAIT`; xác minh MIT notice & determinism |

## D. Phạm Vi Dev Được Tự Quyết
- Bảng từ khóa dấu hiệu câu hỏi mở/chuyển ngoặt tiếng Việt trong `config/behavioral_pacing_rules.json` (miễn dễ mở rộng và không chứa nội dung sao chép từ nguồn bị cấm).

## E. Câu Hỏi Mở & Giả Định
- 0 câu hỏi chặn (Zero blocking questions).

## F. Tiêu Chí Ra Phase (Exit Criteria)
- [x] `python -m unittest tests/test_behavioral_pacing_analyzer.py` và full suite (`294` tests) PASS 100%.
- [x] `src/story/behavioral_pacing_analyzer.py <= 200L` (`195L`); `0` dòng thêm vào bất kỳ file legacy `> 250L`.

## H. Nhật Ký Thay Đổi Kế Hoạch (PDR)
| PDR ID | Loại | Nội Dung | Ảnh Hưởng | Trạng Thái |
|---|:---:|---|---|:---:|
| `PDR-SF1-01` | Khởi tạo | Khởi tạo Phase 1 từ `RES-49` (`IMP-1`, `IMP-3`, `IMP-5`) | Phase 1 | `DONE` |

## I. Bằng Chứng Thực Nghiệm (Evidence Block)
```yaml
Status: DONE
Commit: 8c5d7c2
Files:
  - config/behavioral_pacing_rules.json (60L, MIT attribution Nuclear-Marmalade/ux-psychology-skill)
  - src/story/behavioral_pacing_analyzer.py (195L <= 200L)
  - tests/test_behavioral_pacing_analyzer.py (162L, 6/6 PASS)
Gates: Gate2 PASS_WITH_NOTES | Gate3 PASS_WITH_NOTES (0 P0/0 P1/3 P2) | Gate4 READY | Gate4.5 ACCEPTED @ f01b60e
```
