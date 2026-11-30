# KẾ HOẠCH TÍCH HỢP YOUTUBE OPTIMIZATION — CINESTORY
*(Mã tài liệu: PLAN_YT_OPT_OVERVIEW · rev 1.0 · 2026-11-29 · Nguồn tham khảo: `Jakeschincariol/youtube-agent-skill` MIT)*

## 1. BỐI CẢNH & KHOẢNG TRỐNG HIỆN TẠI
Hệ thống CineStory (`D:\_Short_film`) đã có pipeline tạo video 2.5D YouTube hoàn chỉnh (`run_pipeline.py` → `src/pipeline/runner.py`), xuất `video.srt` (`src/export/srt.py`), `youtube_metadata.json` (`src/packaging/youtube.py`), `thumbnail_base.png`, và tính `timestamps` theo hồi (`src/packaging/timestamps.py`). Tuy nhiên, đối chiếu với `Jakeschincariol/youtube-agent-skill` (MIT, Python 3 thuần 0-dependency), CineStory đang thiếu **4 mảnh ghép tối ưu CTR & Audience Retention**:

1. **Chưa lint cặp Title + Thumbnail Text:** `src/packaging/youtube.py` mới cắt chuỗi `[:70]`, chưa kiểm tra ngưỡng cắt chữ trên Mobile (`40` ký tự) / Desktop (`60` ký tự), chưa phát hiện **trùng lặp từ** giữa Title và chữ trên Thumbnail, và chưa thực thi `thumbnail_guidelines.max_text_words` (`5` từ) đã khai báo trong `config/youtube_template.json`.
2. **Chưa có thư viện công thức Hook & chấm điểm Hook (`[HOOK]`):** `src/story/shot_builder.py` (`build_initial_shots`) chọn câu `[HOOK]` dựa trên `score_tension` (`config/story_rules.json`), chưa có bộ phân loại **21 Hook Formulas** và chấm điểm **Weakest-Link** (`0.6 * mean + 0.4 * min` trên 5 tiêu chí) cho câu mở đầu.
3. **Stage `package` bị khóa theo `remotion`:** Trong `src/pipeline/runner.py`, `run_stage_package` ở mode `all` chỉ chạy khi `ctx.renderer == "remotion"`, trong khi `config/settings.json` đang đặt mặc định `render.renderer = "ffmpeg"`.
4. **Chưa có vòng đo Retention sau đăng & tái chế Shorts:** Chưa có công cụ đọc file CSV Audience Retention từ YouTube Studio ghép với `video.srt` để chỉ ra đúng câu thoại gây tụt view, và chưa có luồng trích đoạn `[CLIMAX]`/`[CLIFFHANGER]` thành kịch bản YouTube Shorts.

## 2. NGUYÊN TẮC TRIỂN KHAI (CLEAN-ROOM & CODE-FIRST)
- **0đ Chi Phí & 0 Dependency Ngoài:** Toàn bộ module mới dùng Python 3 thuần (stdlib), không thêm thư viện ML/API trả phí.
- **Việt Hóa Thuật Toán (Unicode-Safe):** Không copy regex ASCII (`[a-z0-9']`) từ upstream; mọi bộ tách từ/từ điển filler/vague phải hỗ trợ tiếng Việt NFC có dấu (`\w+`, `unicodedata.normalize("NFC", ...)`).
- **Không Trùng Lặp Logic Cũ:** Tái sử dụng `src/packaging/timestamps.py` (chỉ bổ sung invariant bắt đầu `00:00`), không viết lại bộ sinh timestamps mới.
- **Giới Hạn Kích Thước File:** Module mới ≤ 250 dòng; test mới ≤ 800 dòng; chạy kiểm thử qua `python -m unittest discover -s tests`.

## 3. LỘ TRÌNH CHIA PHASE

| Phase | Tên Phase | Phạm Vi Chính | Tài Liệu Chi Tiết | Trạng Thái |
| :---: | :--- | :--- | :--- | :---: |
| **Phase 1** | Packaging Lint, Hook Formulas & Pipeline Wiring | `title_lint.py`, `hook_scorer.py`, `config/hooks_vi.json`, `timestamps.py` (`00:00`), bật `run_stage_package` cho `ffmpeg` | [PHASE_1_PACKAGING_LINT_AND_HOOKS.md](PHASE_1_PACKAGING_LINT_AND_HOOKS.md) | ✅ `DONE (Wave 2)` |
| **Phase 2** | Retention Analyzer & Shorts Extractor | `scripts/analyze_retention.py` (CSV + `video.srt`), `src/packaging/shorts_extractor.py` (`[CLIMAX]`/`[CLIFFHANGER]`) | [PHASE_2_RETENTION_ANALYZER_AND_SHORTS.md](PHASE_2_RETENTION_ANALYZER_AND_SHORTS.md) | ✅ `DONE (Wave 2)` |

## 4. TIÊU CHÍ NGHIỆM THU TỔNG THỂ
1. Mọi video xuất từ `run_pipeline.py` (cả `remotion` lẫn `ffmpeg`) đều sinh `youtube_metadata.json` kèm cảnh báo lint Title/Thumbnail + `hook_score` và chapters hợp lệ bắt đầu từ `00:00`.
2. Đưa 1 file CSV Audience Retention mẫu + `tests/fixtures/sample_chapter/` qua `scripts/analyze_retention.py` xuất đúng báo cáo `Hook Leak`, `Cliffs`, `Slide` kèm câu thoại tiếng Việt tại mỗi điểm rơi.
3. Toàn bộ `python -m unittest discover -s tests` PASS không regression.
