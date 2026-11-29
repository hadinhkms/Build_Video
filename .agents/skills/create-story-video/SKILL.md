---
name: create-story-video
description: Tự động biến văn bản chương truyện (.txt) thành video điện ảnh 2.5D YouTube hoàn chỉnh (âm thanh chuẩn hoá, foley, raccord, phụ đề, mastering -14 LUFS, gói YouTube). Kích hoạt khi người dùng gõ /create-story-video, "tạo video từ truyện", "làm video chương...", "dựng phim từ truyện".
---

# HƯỚNG DẪN KỸ NĂNG: TẠO VIDEO ĐIỆN ẢNH TỪ TRUYỆN (/create-story-video)

Kỹ năng này điều phối toàn bộ quy trình CineStory biến văn bản chương truyện thô thành video điện ảnh 2.5D chất lượng cao sẵn sàng đăng tải lên YouTube.

---

## 1. QUY TRÌNH THỰC THI (WORKFLOW 2 LƯỢT)

### Lượt 1: Chuẩn bị & Phân tích (Stage `prepare`)
1. **Đọc văn bản gốc** tại `input/<tên_chương>.txt`.
2. **Gắn nhãn chỉ dẫn kịch bản (Annotation)**:
   - Thêm thẻ hồi kịch bản: `[HOOK]`, `[SETUP]`, `[RISING]`, `[CLIMAX]`, `[CLIFFHANGER]`.
   - Gắn nhãn nhân vật nói và nhân vật trên hình: `[Tên nhân vật]: ...` hoặc `[ON: tên_nhân_vật]`.
   - Gắn bối cảnh: `[ENV: id_bối_cảnh]`.
   - Gắn từ khóa cảm xúc: `[EMO: từ_khóa_1, từ_khóa_2]`.
   - Lưu ra tệp: `input/<tên_chương>.annotated.txt` (không sửa tệp gốc).
3. **Chạy stage prepare**:
   ```powershell
   python run_pipeline.py --renderer remotion --stage prepare --input input/<tên_chương>.annotated.txt
   ```
4. **Kiểm tra và dừng lại hỏi người dùng**:
   - Mở và hiển thị bảng kiểm tài sản (Checklist) ảnh bối cảnh và nhân vật còn thiếu.
   - Chỉ dẫn người dùng đến thư mục gói prompt miễn phí 0đ tại `packages/<chapter_id>/`.
   - Hỏi người dùng:
     > *"Bạn muốn dừng lại để tạo ảnh chân dung và bối cảnh (0đ) theo gói prompt, hay muốn tôi tiếp tục render ngay với ảnh dự phòng?"*

---

### Lượt 2: Sản xuất & Hoàn thiện (Stage `render`)
5. **Chạy stage render**:
   Khi người dùng đã tạo ảnh xong (hoặc chọn render với ảnh dự phòng):
   ```powershell
   python run_pipeline.py --renderer remotion --stage render --input input/<tên_chương>.annotated.txt
   ```
   Pipeline sẽ:
   - Tự động tách nền các ảnh nhân vật mới bằng `rembg` thành `base_cutout.png`.
   - Dựng phân cảnh 2.5D Parallax trong Remotion.
   - Render video trung gian chất lượng cao (H.264 + PCM 16-bit).
   - Đo và cân bằng âm lượng (Mastering 2-pass EBU R128: -14 LUFS, True Peak <= -1.5 dBTP).
   - Xuất phụ đề rời `video.srt`.
   - Xuất siêu dữ liệu YouTube `youtube_metadata.json` (kèm timestamps theo hồi kịch bản).
   - Xuất ảnh nền thumbnail chuẩn 1280x720 `thumbnail_base.png`.

6. **Báo cáo kết quả**:
   - Đường dẫn video hoàn thiện: `output/<chapter_id>/final_chapter_video.mp4`.
   - Thông số âm lượng thực tế (Integrated LUFS, True Peak, LRA).
   - Danh sách mốc thời gian (Chapters) và thẻ Tags gợi ý.

---

## 2. CẤU HÌNH TỐI ƯU PHẦN CỨNG & BENCHMARK

Các tùy chọn quan trọng trong `config/settings.json` (tự động fallback an toàn về CPU nếu không có GPU/NVMe):
- `render.encoder`: `"auto"` (ưu tiên GPU `h264_nvenc`, fallback `libx264`), `"nvenc"`, hoặc `"libx264"`.
- `render.scratch_dir`: `"auto"` (tự đẩy bundle cache & file tạm sang ổ NVMe `%LOCALAPPDATA%\CineStory\scratch`, tự dọn `work/<chapterId>/` sau khi master xong).
- `audio.tts_concurrency`: `5` (chạy Edge-TTS song song có giới hạn; Vbee giới hạn tối đa `2`).
- `visuals.rembg_threads` / `visuals.rembg_device`: `"auto"` (ghim luồng ONNX trong 1 socket NUMA, hỗ trợ `"cpu" | "cuda" | "dml"`).

Lệnh benchmark phần cứng & nghiệm thu E2E:
```powershell
# Quét cấu hình tốt nhất (gl × concurrency × preset) và ghi vào settings.json
python scripts/benchmark_hardware.py --input input/sample_chapter.txt --frames 0-239 --apply

# Chạy & kiểm chứng E2E 7 stage + 5 bất biến kỹ thuật, xuất e2e_perf_report.json
python scripts/benchmark_e2e_report.py --inputs input/sample_chapter.txt input/chapter_02.txt
```

---

## 3. BẢNG XỬ LÝ LỖI THƯỜNG GẶP (TROUBLESHOOTING)

| Lỗi gặp phải | Nguyên nhân | Cách khắc phục |
| :--- | :--- | :--- |
| **Edge-TTS lỗi kết nối** | Mạng chập chờn hoặc timeout WebSocket | Chạy lại lệnh; các audio đã sinh thành công đều có cache sha1 nên không bị mất. |
| **Thiếu thư viện Node** | Thư mục `remotion/node_modules` chưa được cài đặt | Chạy `cd remotion; npm install` trong terminal. |
| **Thiếu ffmpeg / ffprobe** | Máy chưa cài đặt hoặc chưa thêm vào PATH | Tải ffmpeg và thêm vào biến môi trường hệ thống PATH. |
| **Chưa có ảnh bối cảnh/nhân vật** | Người dùng chưa kịp tạo ảnh | Pipeline tự động fallback sang ảnh nền mặc định mà không làm gãy luồng render. |
| **Render hết RAM / VRAM** | Concurrency quá cao so với GPU/RAM | Chạy `python scripts/benchmark_hardware.py --apply` hoặc giảm `"concurrency"` trong `config/settings.json`. |

---

## 4. LỆNH XÁC MINH NHANH

```powershell
python -m unittest discover -s tests
cd remotion; npm test
```


---

## 5. WAVE 1: CAPCUT DRAFT, OTIO, LINTER, DOCTOR & OFFLINE AI CO-PILOT

### 5.1. Xuất dự án CapCut Desktop & OpenTimelineIO (.otio)
- **Xuất thẳng CapCut Desktop Draft** (tự tìm `%LOCALAPPDATA%\CapCut\User Data\Projects\com.lveditor.draft\`, fallback về `output/<chapter_id>/capcut_draft/` nếu máy chưa cài):
  ```powershell
  python run_pipeline.py --renderer capcut --stage all --input input/<tên_chương>.txt
  # Hoặc xuất kèm sau stage props/render:
  python run_pipeline.py --stage props --export-capcut --export-otio --input input/<tên_chương>.txt
  ```
- **Xuất chuẩn mở OpenTimelineIO (`.otio`)** cho DaVinci Resolve / Premiere (thuần Python, giữ `Marker.1` kèm `Resolve_OTIO.Note` và `video.srt` độc lập):
  ```powershell
  python run_pipeline.py --stage otio --input input/<tên_chương>.txt
  ```

### 5.2. Chẩn đoán môi trường & Kiểm tra Timeline (Offline-safe)
- **Kiểm tra toolchain local** (`python`, `ffmpeg`/`ffprobe`, `h264_nvenc`, `node`/Remotion, dung lượng ổ đĩa, CapCut draft path):
  ```powershell
  python run_pipeline.py doctor
  ```
- **Kiểm tra & tự sửa an toàn Timeline** (`src/core/timeline_linter.py`):
  - Bắt 4 nhóm lỗi: khoảng lặng `> 1.5s` thiếu BGM/Foley, chồng lấn thoại, subtitle vượt biên/không đơn điệu, thiếu file asset.
  - Dùng `autofix_render_props(props)` để chuẩn hóa subtitle/word timestamps mà không phá dữ liệu gốc.

### 5.3. Lệnh AI Co-pilot Offline (Deterministic)
Khi người dùng yêu cầu tinh chỉnh cục bộ trên `render_props.json` (không cần chạy lại toàn bộ pipeline hay gọi LLM trả phí):
- *"Tăng/giảm âm lượng nhạc nền (BGM)"*: cập nhật `bgm.volume` / `bgm.ducked_volume` qua `atomic_write_json` và chạy lại `lint_render_props`.
- *"Đổi ảnh bối cảnh cảnh X"*: cập nhật `scenes[i].visual.background_src` (kiểm tra `Path.exists()`), xuất lại CapCut/OTIO nếu cần.
- *"Chuẩn hóa phụ đề / kiểm tra lệch nhịp"*: chạy `lint_render_props` + `autofix_render_props` rồi ghi an toàn bằng `atomic_write_json`.

---

## 6. WAVE 2: YOUTUBE PACKAGING LINT, HOOK SCORER, RETENTION ANALYZER & SHORTS

### 6.1. Packaging Lint & 21 Hook Formulas (0đ Offline)
- Stage `package` (đã mở cho cả `--renderer remotion` và `--renderer ffmpeg` ở mode `all`) tự động chạy:
  - `src/packaging/title_lint.py`: kiểm tra Title (`> 40` mobile / `> 60` desktop / `> 100` hard limit), `thumbnail_text` (`> max_text_words` từ `config/youtube_template.json`), và tỷ lệ trùng từ Title–Thumbnail (`> 50%`).
  - `src/story/hook_scorer.py` + `config/hooks_vi.json`: chấm điểm `[HOOK]` theo 21 công thức tiếng Việt và mô hình Weakest-Link (`0.6 * mean + 0.4 * min`).
  - Kết quả được gắn dạng advisory (`lint_warnings`, `title_lint`, `hook_score`) vào `youtube_metadata.json` qua `atomic_write_json`, đảm bảo chapters luôn neo tại `00:00`.

### 6.2. Phân tích Audience Retention sau khi đăng (`scripts/analyze_retention.py`)
- Tải file CSV Audience Retention từ YouTube Studio và đối chiếu trực tiếp với `output/<chapter_id>/video.srt`:
  ```powershell
  python scripts/analyze_retention.py --csv path/to/retention.csv --srt output/<chapter_id>/video.srt --json
  ```
- Báo cáo gồm `hook_leak_pct` (độ tụt 30s/10% đầu), `cliffs` (mốc giây + độ tụt + câu thoại tiếng Việt tại điểm rơi), và `slide_rate` (tốc độ tụt giữa video).

### 6.3. Trích xuất ứng viên YouTube Shorts 9:16 (`src/packaging/shorts_extractor.py`)
- Stage `package` tự động xuất metadata/EDL `output/<chapter_id>/shorts_candidates.json` (các phân đoạn `CLIMAX` / `CLIFFHANGER` từ `20s`–`58s`, không re-encode video/AAC).
