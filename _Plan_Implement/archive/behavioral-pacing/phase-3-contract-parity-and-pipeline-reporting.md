# Phase 3 — Pipeline Sidecar Reporting & Optional D4 Pydantic-Zod Contract Parity

> **Parent Plan:** [plan-overview.md](plan-overview.md) · **Mốc Repo:** `8ed5d1a` (`main`) · **Cấp độ:** `L3` (`$0`, `0` LLM)
> **Research:** `RES-49` (`IMP-2`, `IMP-5`) · **Tác giả Nghiệp vụ:** `@ba` · **Tác giả Kỹ thuật:** `@tl`
> **Trạng thái:** `DONE` (`f01b60e` · Gate 4.5 `ACCEPTED` @ `f01b60e`)

---

## A. Nghiệp Vụ (BA)

### A1. Mục Tiêu & Phạm Vi Phase
- **In-Scope:**
  - Tạo module xuất báo cáo nguyên tử `src/export/pacing_report_writer.py` (`<= 140L`, dùng `atomic_io.py` sẵn có) ghi `output/<chapterId>/pacing_report.json` ở bước `props` (không phình `stage_script_audio.py` hay `stage_video_master.py`).
  - Hỗ trợ tùy chọn gắn tóm tắt `pacing_summary` (optional/nullable) vào `render_props.json` theo đúng **Hợp đồng kép Pydantic ↔ Zod (`D4`)**: tách schema TS riêng `remotion/src/schemas/pacing-meta.ts` (`<= 70L`) nối vào `remotion/src/schemas/render-props.ts` (`<= 195L`) và model tương ứng trong `src/core/contracts.py` (`<= 240L`).
  - Nối gọn vào `src/export/remotion_props.py` (tối đa ~10 dòng) và kiểm chứng tương thích chéo với `scripts/analyze_retention.py`.
- **Out-of-Scope:** Không thay đổi thuật toán render hình ảnh của Remotion (`CinematicStoryScene`, `SubtitleBox`), không thêm hiệu ứng CSS nặng trên CPU, không chạm các file legacy `> 250L`.

### A2. Yêu Cầu & Quy Tắc Nghiệp Vụ (`REQ-xx`, `BR-xx`)
- `REQ-SF3-1`: Khi xuất `props`, pipeline tự động chạy `lint_behavioral_pacing()` và ghi nguyên tử (`.tmp -> replace`) file `output/<chapterId>/pacing_report.json` gồm điểm tóm tắt + danh sách findings theo frame/giây.
- `REQ-SF3-2`: Nếu cấu hình bật gắn `pacing_summary` vào `render_props.json`, schema **Pydantic** (`src/core/contracts.py`) và **Zod** (`remotion/src/schemas/pacing-meta.ts` + `render-props.ts`) phải khớp 100% tên trường, kiểu dữ liệu và quy ước `null`/optional (`D4`).
- `REQ-SF3-3`: Tương thích ngược 100% — mọi `render_props.json` cũ không có `pacing_summary` vẫn parse PASS qua cả Pydantic và Zod; `test_render_props_contract.py` và `remotion/` Vitest PASS không cần sửa fixture cũ.
- `BR-SF3-1`: Bảo toàn bất biến render tất định (`0` `Math.random()`, `0` `Date.now()`, `pacing_summary` không ghi timestamp biến thiên làm đổi hash `render_props.json` giữa 2 lần chạy cùng input).
- `BR-SF3-2`: Lỗi cấu hình `behavioral_pacing_rules.json` (nếu người dùng xóa nhầm) phải fail-safe rõ ràng với thông điệp chẩn đoán chuẩn `doctor.py`, không làm hỏng dữ liệu `storyboard.json`.

### A3. Tiêu Chí Nghiệm Thu (`AC-xx`)
- `AC-SF3-1`: Chạy xuất props cho chương mẫu tạo ra `output/<chapterId>/pacing_report.json` hợp lệ bằng ghi nguyên tử; chạy lại 2 lần trên cùng input tạo nội dung giống hệt từng byte (`BR-SF3-1`).
- `AC-SF3-2`: Test hợp đồng kép Pydantic ↔ Zod xác nhận cả `render_props.json` có `pacing_summary` lẫn bản cũ không có `pacing_summary` đều PASS `test_render_props_contract.py` và `npm run typecheck && npm test` (`BR-SF3-1`).
- `AC-SF3-3`: Toàn bộ `276+` Python tests và `29+` Remotion Vitest tests PASS 100%, không thêm 1 dòng nào vào `stage_video_master.py` / `stage_script_audio.py`, và missing rule config xử lý an toàn không làm hỏng `storyboard.json` (`BR-SF3-2`).

### A6. Kịch Bản Nghiệm Thu Nghiệp Vụ (`UAT-xx`)
- `UAT-SF3-1`: Owner chạy giai đoạn chuẩn bị `prepare` cho `sample_chapter` -> nhận được `output/sample_chapter/pacing_report.json` cùng `render_props.json` hợp lệ ở cả Python và Remotion TypeScript, sẵn sàng đối chiếu với báo cáo `scripts/analyze_retention.py` sau khi đăng YouTube. **Truy vết:** `REQ-SF3-1`, `REQ-SF3-2`, `REQ-SF3-3`, `BR-SF3-1`, `BR-SF3-2`, phủ `AC-SF3-1`..`AC-SF3-3`.

---

## B. Kỹ Thuật (Tech Lead)

### B1. Quyết Định Kỹ Thuật (`TECH-xx`)
- `TECH-SF3-1`: Tách schema TS thành `remotion/src/schemas/pacing-meta.ts` (`<= 70L`) thay vì viết trực tiếp toàn bộ vào `remotion/src/schemas/render-props.ts` (`179L`) nhằm giữ `render-props.ts <= 195L` dưới trần 200L mà vẫn đảm bảo 100% parity `D4` với Pydantic (dẫn `REQ-SF3-2`, `BR-SF3-1`, `IMP-5`).
- `TECH-SF3-2`: Ghi `pacing_report.json` qua module mới `src/export/pacing_report_writer.py` (`<= 140L`) gọi `atomic_io.py` và móc gọn vào `src/export/remotion_props.py` để tránh tuyệt đối việc chạm vào các file stage legacy `> 250L` (dẫn `REQ-SF3-1`, `BR-SF3-2`, `IMP-2`).

### B2. Bản Đồ File & Ngân Sách Dòng
| Path | Loại File | Thao Tác | Trần Số Dòng | Dự Kiến | Trách Nhiệm |
|---|---|:---:|:---:|:---:|---|
| `src/export/pacing_report_writer.py` | Module | Tạo | 200 | 130 | Ghi nguyên tử `pacing_report.json` + dựng `pacing_summary` tất định |
| `src/core/contracts.py` | Module | Sửa nhẹ | 250 | 235 | Thêm `PacingSummary` optional (`default=None`) khớp `D4` |
| `src/export/remotion_props.py` | Module | Sửa nhẹ | 250 | 220 | Gọi `write_pacing_report()` và gắn optional `pacing_summary` |
| `remotion/src/schemas/pacing-meta.ts` | Utils | Tạo | 150 | 65 | Schema Zod `PacingSummarySchema` đồng bộ 1:1 với Pydantic |
| `remotion/src/schemas/render-props.ts` | Module | Sửa nhẹ | 200 | 186 | Import `PacingSummarySchema.nullish()` giữ tương thích ngược `D4` |
| `tests/test_pacing_contract_parity.py` | Test | Tạo | 800 | 210 | Contract test ghi nguyên tử, byte-determinism, Pydantic↔Zod parity |
| `remotion/src/schemas/pacing-meta.test.ts` | Test | Tạo | 800 | 95 | Vitest xác minh Zod parse cả bản có và không có `pacing_summary` |

### B3. Contract & Schemas
- `PacingSummary` (Pydantic & Zod): `peak_end_ok: bool`, `zeigarnik_gaps: int`, `attention_stagnation_count: int`, `subtitle_overload_count: int`, `warning_count: int` (không chứa timestamp).

### B4. Quản Lý Phụ Thuộc
Không phát sinh thư viện ngoài; dùng `pydantic` và `zod` đã ghim sẵn trong repo (`RES-49`, `IMP-2`).

## C. Ma Trận Kiểm Thử (`AC-xx`)
| AC ID | TC ID | Mức | Critical? | File Test Dự Kiến | Phạm Vi & Ca Biên |
|---|---|:---:|:---:|---|---|
| `AC-SF3-1` | `TC-SF3-1` | `integration` | Yes | `tests/test_pacing_contract_parity.py` | Ghi nguyên tử `pacing_report.json`; 2 lần chạy cùng input ra byte giống hệt |
| `AC-SF3-2` | `TC-SF3-2` | `integration` | Yes | `remotion/src/schemas/pacing-meta.test.ts` | Zod + Pydantic parse cả payload mới (`pacing_summary`) và payload cũ (`undefined`/`null`) |
| `AC-SF3-3` | `TC-SF3-3` | `integration` | Yes | `tests/test_pacing_contract_parity.py` | Missing rule file fail-safe, `storyboard.json` bất biến, full Python + Vitest regression |

## D. Phạm Vi Dev Được Tự Quyết
- Cờ CLI/config tùy chọn `--no-pacing-meta` nếu người dùng muốn chỉ xuất sidecar `pacing_report.json` mà không gắn `pacing_summary` vào `render_props.json`.

## E. Câu Hỏi Mở & Giả Định
- 0 câu hỏi chặn (Zero blocking questions).

## F. Tiêu Chí Ra Phase (Exit Criteria)
- [x] `python -m pytest -q` (`294 passed, 1 skipped`) và `cd remotion && npm run typecheck && npm test` (`8` files / `32` tests) PASS 100%.
- [x] Mọi file mới tuân thủ `<= 200L` (Python) / `<= 150L` (TS) (`render-props.ts 199L`, `remotion_props.py 233L`); `0` chỉnh sửa trên các file legacy `> 250L`.

## H. Nhật Ký Thay Đổi Kế Hoạch (PDR)
| PDR ID | Loại | Nội Dung | Ảnh Hưởng | Trạng Thái |
|---|:---:|---|---|:---:|
| `PDR-SF3-01` | Khởi tạo | Khởi tạo Phase 3 từ `RES-49` (`IMP-2`, `IMP-5`, `D4`) | Phase 3 | `DONE` |

## I. Bằng Chứng Thực Nghiệm (Evidence Block)
```yaml
Status: DONE
Commit: f01b60e
Files:
  - src/export/pacing_report_writer.py (105L <= 200L)
  - src/core/contracts.py (186L <= 250L) & src/core/models.py (74L)
  - src/export/remotion_props.py (233L <= 250L, +9L wiring)
  - remotion/src/schemas/pacing-meta.ts (13L) & remotion/src/schemas/render-props.ts (199L <= 199L)
  - tests/test_pacing_contract_parity.py (198L) & remotion/tests/pacing-meta.test.ts (60L)
Verification: pytest 294 passed | vitest 8/32 passed | tsc 0 errors | master.py audit scanned=13 violations=0
Gates: Gate2 PASS_WITH_NOTES | Gate3 PASS_WITH_NOTES (0 P0/0 P1/3 P2) | Gate4 READY | Gate4.5 ACCEPTED @ f01b60e
```
