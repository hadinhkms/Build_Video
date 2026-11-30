# KẾ HOẠCH CHI TIẾT - PHASE 2
## Retention Leak Analyzer & Shorts Extractor
*(Mã tài liệu: PLAN_YT_OPT_P2 · rev 1.0 · 2026-11-29)*

## 1. MỤC TIÊU & PHẠM VI
- **Mục tiêu:** Khép kín vòng phản hồi sau khi đăng video lên YouTube bằng cách phân tích file Audience Retention CSV của YouTube Studio đối chiếu với `video.srt`, đồng thời trích xuất đoạn cao trào thành đề xuất YouTube Shorts.
- **In-Scope:**
  - Tạo `scripts/analyze_retention.py` (≤ 200 dòng): CLI nhận `--csv <retention.csv>` và tùy chọn `--srt <output/.../video.srt>` + `--json`.
  - Tạo `src/packaging/shorts_extractor.py` (≤ 180 dòng): đọc `render_props.json` (từ `output/<chapter_id>/`), lọc các phân đoạn `CLIMAX` / `CLIFFHANGER` có thời lượng 20s–58s, xuất `shorts_candidates.json` kèm gợi ý câu mở đầu (first-line hook) lấy từ `config/hooks_vi.json`.
  - Cập nhật `.agents/skills/create-story-video/SKILL.md`: bổ sung hướng dẫn chạy `analyze_retention.py` sau khi có số liệu YouTube Studio.
- **Out-of-Scope:** Không tự động gọi YouTube Analytics API / OAuth; không tự động render lại video Shorts (chỉ xuất EDL/candidates để user hoặc Remotion/FFmpeg dùng ở phase sau).

## 2. DANH MỤC TỆP & TRẦN KÍCH THƯỚC
| Tệp | Thao tác | Trần dòng | Ghi chú |
| :--- | :---: | :---: | :--- |
| `scripts/analyze_retention.py` | Tạo mới | ≤ 200 | CLI đọc CSV retention + ghép `video.srt` |
| `src/packaging/shorts_extractor.py` | Tạo mới | ≤ 180 | Trích đoạn `[CLIMAX]`/`[CLIFFHANGER]` 20–58s |
| `.agents/skills/create-story-video/SKILL.md` | Sửa nhẹ | ≤ 150 | Thêm mục kiểm tra retention sau đăng |
| `tests/test_retention_and_shorts.py` | Tạo mới | ≤ 800 | Unit + CLI integration test với fixture CSV/SRT |

## 3. THIẾT KẾ KỸ THUẬT CHI TIẾT
1. **Retention Leak Analyzer (`scripts/analyze_retention.py`):**
   - Parse CSV YouTube Studio (chấp nhận cột position dạng `%` hoặc giây, cột % người xem còn lại; xử lý UTF-8 BOM `utf-8-sig`).
   - Tính 3 chỉ số chuẩn:
     - **Hook Leak:** Độ sụt giảm retention trong 30s đầu (hoặc 10% đầu nếu CSV theo %).
     - **Cliffs:** Các điểm rơi dốc cục bộ vượt ngưỡng delta (ví dụ tụt ≥ 4% giữa 2 bước liên tiếp), xếp hạng top điểm rơi lớn nhất.
     - **Slide:** Tốc độ tụt trung bình ở phần giữa video (20%–80%).
   - Khi truyền `--srt output/<chapter_id>/video.srt`: map timestamp của từng Cliff sang đúng cue phụ đề tiếng Việt đang phát tại giây đó (và ±2s lân cận) để người viết kịch bản biết **câu nào làm khán giả thoát**.
2. **Shorts Extractor (`src/packaging/shorts_extractor.py`):**
   - Đọc `render_props.json` (`scenes` có `act`, `startFrame`, `durationInFrames`, `fps`, `dialogue`/`caption`).
   - Gom các scene liên tiếp thuộc `CLIMAX` hoặc `CLIFFHANGER` (hoặc scene có `tension_score` cao nhất) trong cửa sổ `20s..58s`.
   - Xuất `output/<chapter_id>/shorts_candidates.json` gồm `start_sec`, `end_sec`, `duration_sec`, `transcript_excerpt`, và `suggested_hook_formula` từ `hooks_vi.json`.

## 4. TIÊU CHÍ NGHIỆM THU (AC) & KIỂM THỬ
- **AC-P2.1:** `scripts/analyze_retention.py --csv <fixture.csv> --srt <fixture.srt> --json` chạy exit code 0, trả JSON hợp lệ chứa `hook_leak_pct`, `cliffs[]` (có `time_sec`, `drop_pct`, `subtitle_text`), và `slide_rate`.
- **AC-P2.2:** Input CSV lỗi/rỗng hoặc thiếu cột số → trả exit code khác 0 và thông báo lỗi rõ ràng (không crash traceback, không trả giả PASS).
- **AC-P2.3:** `shorts_extractor.py` xuất được ít nhất 1 candidate `20s <= duration <= 58s` từ `render_props.json` mẫu; video quá ngắn (< 20s) trả danh sách rỗng kèm lý do rõ ràng.
- **AC-P2.4:** `python -m unittest discover -s tests` PASS 100%.
