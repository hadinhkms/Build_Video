# KẾ HOẠCH CHI TIẾT - PHASE 1
## Packaging Lint, 21 Hook Formulas & Pipeline Wiring
*(Mã tài liệu: PLAN_YT_OPT_P1 · rev 1.0 · 2026-11-29)*

## 1. MỤC TIÊU & PHẠM VI
- **Mục tiêu:** Nâng cấp chất lượng đóng gói YouTube (`src/packaging/youtube.py`, `src/packaging/timestamps.py`) và chấm điểm câu mở đầu `[HOOK]` (`src/story/shot_builder.py`) ngay trong pipeline hiện tại với chi phí `$0`.
- **In-Scope:**
  - Tạo `config/hooks_vi.json` (21 công thức hook chuẩn hóa cho truyện/kể chuyện tiếng Việt).
  - Tạo `src/packaging/title_lint.py` (≤ 180 dòng): kiểm tra cặp Title + Thumbnail text (40 ký tự mobile, 60 ký tự desktop, 100 hard limit, tỷ lệ trùng từ giữa Title và Thumbnail, kiểm `max_text_words` từ `config/youtube_template.json`).
  - Tạo `src/story/hook_scorer.py` (≤ 200 dòng): chấm điểm 5 thuộc tính (Specificity, Curiosity Gap, Stake/Urgency, Directness, Clarity/Anti-Filler) theo công thức Weakest-Link (`0.6 * mean + 0.4 * min`), hỗ trợ Unicode tiếng Việt.
  - Cập nhật `src/packaging/timestamps.py`: đảm bảo segment đầu tiên luôn neo `00:00` khi hợp lệ (theo luật render chapters của YouTube).
  - Cập nhật `src/packaging/youtube.py`: gắn kết quả `title_lint` và `hook_score` vào `youtube_metadata.json` (dạng advisory `lint_warnings`, không làm gãy render).
  - Cập nhật `src/pipeline/runner.py`: cho phép `run_stage_package` chạy ở mode `all` ngay cả khi `ctx.renderer == "ffmpeg"` (khi có `render_props.json`).
- **Out-of-Scope:** Không gọi API LLM ngoài; không tự động sửa cứng tiêu đề của user (chỉ cảnh báo + gợi ý).

## 2. DANH MỤC TỆP & TRẦN KÍCH THƯỚC
| Tệp | Thao tác | Trần dòng | Ghi chú |
| :--- | :---: | :---: | :--- |
| `config/hooks_vi.json` | Tạo mới | — | 21 hook patterns + từ khóa kích hoạt VN/EN |
| `src/packaging/title_lint.py` | Tạo mới | ≤ 180 | Pure Python Unicode-safe linter |
| `src/story/hook_scorer.py` | Tạo mới | ≤ 200 | Weakest-link 5-axis scorer + formula matcher |
| `src/packaging/timestamps.py` | Sửa nhẹ | ≤ 150 | Enforce `00:00` start invariant |
| `src/packaging/youtube.py` | Sửa nhẹ | ≤ 200 | Tích hợp `lint_package()` & `max_text_words` |
| `src/pipeline/runner.py` | Sửa nhẹ | ≤ 250 | Bật `run_stage_package` cho `ffmpeg` |
| `tests/test_youtube_packaging.py` | Mở rộng | ≤ 800 | Thêm test lint, `00:00`, `max_text_words`, `hook_scorer` |

## 3. THIẾT KẾ KỸ THUẬT CHI TIẾT
1. **Title + Thumbnail Pairing (`src/packaging/title_lint.py`):**
   - Tách token bằng `re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text.lower()), re.UNICODE)`.
   - Loại stopword tiếng Việt (`của`, `và`, `là`, `trong`, `một`, `những`, `cho`, `với`, `này`, `đó`, `bị`, `được`...).
   - Cảnh báo nếu: `len(title) > 60` (cắt desktop), `len(title) > 40` (cảnh báo chủ ngữ trên mobile), `len(thumb_words) > max_text_words` (`5` từ theo `youtube_template.json`), hoặc độ trùng từ giữa `title` và `thumbnail_text` > `50%`.
2. **Hook Scorer (`src/story/hook_scorer.py`):**
   - Kết hợp `score_tension` hiện có với 5 trục `0..100` (có từ điển filler/vague tiếng Việt như `thực sự`, `kiểu như`, `hôm nay`, `video này`, `siêu phẩm`, `cực kỳ`, `không thể tin`).
   - Công thức tổng: `round(0.6 * mean(scores) + 0.4 * min(scores))` để phát hiện điểm nghẽn yếu nhất của câu `[HOOK]`.
3. **Timestamps `00:00` (`src/packaging/timestamps.py`):**
   - Trước khi trả về list chapters, kiểm tra entry đầu tiên bắt đầu tại `00:00` (nếu `start_sec > 0` do bỏ qua intro ngắn, snap entry đầu về `00:00`).

## 4. TIÊU CHÍ NGHIỆM THU (AC) & KIỂM THỬ
- **AC-P1.1:** `title_lint.py` phát hiện chính xác Title > 40/60/100 ký tự, `thumbnail_text` > 5 từ, và Title trùng > 50% từ với Thumbnail tiếng Việt có dấu.
- **AC-P1.2:** `hook_scorer.py` chấm điểm thấp hơn rõ rệt cho hook rỗng/filler (`"Hôm nay video này thực sự rất hay"`) so với hook có con số/xung đột (`"3 giây trước khi cánh cửa sập xuống, Minh nhận ra chiếc chìa khóa đã biến mất"`).
- **AC-P1.3:** `generate_youtube_timestamps` luôn bắt đầu từ `00:00`, ≥ 3 chapters, mỗi chapter ≥ 10s; nếu không đủ trả `None`.
- **AC-P1.4:** `python -m unittest discover -s tests` PASS 100%.
