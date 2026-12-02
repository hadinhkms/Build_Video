# Behavioral Pacing & Retention Timeline Analyzer — Plan Overview

> **Plan ID:** `PLAN-SHORTFILM-BEHAVIORAL-PACING-2026-12` · **Mốc Repo:** `8ed5d1a` (`main`) · **Cấp độ:** `L3`
> **Research:** `RES-49` (`D:\_Master_Process\research\RES-49-behavioral-psychology-repos\report.md`, Gate `PASS`, `IMP-1`, `IMP-3`, `IMP-5`, `F-2`, `F-7`, `F-10`)
> **Tác giả Nghiệp vụ:** `@ba` · **Tác giả Kỹ thuật:** `@tl` · **Ngân sách bổ sung:** `$0` (`0` LLM quota)
> **Trạng thái:** `DONE` (Gate 2 `PASS_WITH_NOTES` · Gate 3 `PASS_WITH_NOTES` · Gate 4 `READY` · Gate 4.5 `ACCEPTED` @ `f01b60e`)

---

## 1. Bối Cảnh, Mục Tiêu & Phạm Vi (`§A` BA)

`D:\_Short_film` (CineStory 2.5D Remotion Engine) đã hoàn thành 4 nhánh nền tảng (`Core P0–P6`, `Hardware OPT 1–4`, `YouTube OPT 1–2`, `3D Character Film P0–P4`, `276` Python tests + `29` Vitest tests) với `hook_scorer.py`, `timeline_linter.py`, `captions.py` và `scripts/analyze_retention.py`. Tuy nhiên, pipeline chưa có lớp **phân tích nhịp tâm lý hành vi tất định trên timeline** cho phim ngắn dài hơn 60s để tối ưu Audience Retention Rate mà không đốt quota AI.

### Mục Tiêu Cốt Lõi (Code-First Over AI Quota)
1. **Peak-End Rule & Zeigarnik Open Loops (Phase 1):** Tạo bộ phân tích tất định trên `storyboard.json` xác định đỉnh cảm xúc hồi 3–4, chất lượng kết chương (Peak-End) và mật độ vòng lặp mở Zeigarnik chống tụt retention đoạn giữa video.
2. **Attention Reset / Visual Rhythm & Subtitle Cognitive Load Guard (Phase 2):** Đo nhịp làm mới chú ý thị giác-âm thanh (shot/camera/foley/atmosphere beats) và kiểm soát tải nhận thức phụ đề (ký tự/giây CPS, từ/cụm, tốc độ cắt cảnh).
3. **Contract Parity (`D4`) & Non-Intrusive Reporting (Phase 3):** Xuất báo cáo sidecar `output/<chapterId>/pacing_report.json` và (nếu mở rộng `render_props.json`) giữ đồng bộ nghiêm ngặt hợp đồng kép **Pydantic ↔ Zod (`D4`)**, bảo toàn toàn bộ 5 bất biến kỹ thuật timeline.

### Non-Goals & Biên Pháp Lý (`IMP-1`, `IMP-3`)
- **KHÔNG** sao chép văn bản/template từ `rastian/behavioral-design-skills` (không có license) hay `dwmkerr/hacker-laws` (`CC-BY-SA-4.0`); **LOẠI BỎ** `lukasz-madon/awesome-concepts`. Chỉ phái sinh chọn lọc từ **MIT** (`Nuclear-Marmalade/ux-psychology-skill`, giữ MIT notice) và viết luật clean-room.
- **KHÔNG** nhồi logic mới vào các file Python legacy đã vượt trần `250L` (`hardware_profile.py` 615L, `stage_video_master.py` 592L, `cutout.py` 503L, `tts_service.py` 375L, `edge_client.py` 358L, `remotion_runner.py` 357L, `otio_exporter.py` 311L, `envelope.py` 307L, `capcut_exporter.py` 260L+, `stage_script_audio.py` 253L+).
- **KHÔNG** phá 5 bất biến kỹ thuật (`duration_frames` nguyên, sai số `<= 1` frame, `split_min_duration = 2.5s`, `shot_max_duration = 6.5s`, loudnorm `-14 LUFS`, render tất định không `Math.random()`/`Date.now()`).

---

## 2. Điều Kiện Tiên Quyết & Ràng Buộc (Prerequisites & Constraints)

| Mã | Điều Kiện / Ràng Buộc | Căn Cứ |
|---|---|---|
| `PRE-SF1` | Working tree hiện sạch (`0` dirty). Repo chưa có `research/` và `AGENTS.md`: chạy kiểm định qua `python D:\_Master_Process\master.py` với đường dẫn tuyệt đối (hoặc bootstrap `.ai/`/`research/` ở tác vụ riêng nếu Owner yêu cầu). | `repo_inventory.md §5.2` |
| `CON-SF1` | Mọi module Python mới bắt buộc tách riêng `<= 200L`; mọi schema/helper TS mới `<= 150L`. Tuyệt đối không mở rộng các file legacy `> 250L`. | `repo_inventory.md §5.4` |
| `CON-SF2` | **Hợp đồng kép Pydantic ↔ Zod (`D4`):** Mọi trường tùy chọn mới gắn vào `render_props.json` bắt buộc khai báo đồng bộ ở `src/core/contracts.py` và `remotion/src/schemas/render-props.ts` (`179L`, tách schema phụ nếu chạm `190L`) và kiểm định qua `test_render_props_contract.py`. | `_Plan_Implement/README.md §D4` |
| `CON-SF3` | 100% deterministic Python stdlib + Pydantic/Zod có sẵn (`$0`, `0` LLM call, `0` dependency mới); không ảnh hưởng tốc độ render Chromium trên Dual Xeon / GTX 1650. | `RES-49 F-7` · `IMP-2` |

---

## 3. Phân Rã Phase & Biểu Đồ Phụ Thuộc (`Phase 1..3`)

| Phase | Cấp Độ | File Kế Hoạch Chi Tiết | Trọng Tâm Kỹ Thuật | Phụ Thuộc | Trạng Thái |
|---|:---:|---|---|---|:---:|
| **Phase 1** | `L3` | [phase-1-peak-end-and-zeigarnik-timeline-analyzer.md](phase-1-peak-end-and-zeigarnik-timeline-analyzer.md) | `config/behavioral_pacing_rules.json` + `src/story/behavioral_pacing_analyzer.py` (Peak-End Rule & Zeigarnik Open Loops trên `storyboard.json`) | `8ed5d1a` | `DONE` (`8c5d7c2`) |
| **Phase 2** | `L3` | [phase-2-attention-reset-and-subtitle-cognitive-load.md](phase-2-attention-reset-and-subtitle-cognitive-load.md) | `src/story/cognitive_load_guard.py` + `src/core/pacing_linter.py` (Attention Reset cadence & Subtitle CPS/cut-rate guard) | `Phase 1` | `DONE` (`3a7e969`) |
| **Phase 3** | `L3` | [phase-3-contract-parity-and-pipeline-reporting.md](phase-3-contract-parity-and-pipeline-reporting.md) | Sidecar `pacing_report.json`, optional `D4` Pydantic ↔ Zod (`remotion/src/schemas/pacing-meta.ts`), wiring không phình file legacy | `Phase 1`, `Phase 2` | `DONE` (`f01b60e`) |

```text
Baseline (8ed5d1a, clean tree, 276 py + 29 ts tests)
  └──► Phase 1 (Peak-End Rule & Zeigarnik Open Loops Analyzer)
         └──► Phase 2 (Attention Reset Visual Rhythm & Subtitle Cognitive Load Guard)
                └──► Phase 3 (Pacing Report Sidecar + Optional D4 Pydantic↔Zod Contract Parity)
```

---

## 4. Tiêu Chí Nghiệm Thu Tổng Thể & Kiểm Chứng

1. `behavioral_pacing_analyzer.py` phát hiện chính xác sự thiếu hụt đỉnh cảm xúc/kết cụt (Peak-End) và khoảng rỗng vòng lặp Zeigarnik giữa video (`> 60s`) với `0` LLM token.
2. `cognitive_load_guard.py` & `pacing_linter.py` bắt chuẩn đoạn phẳng thị giác vượt chu kỳ Attention Reset và cảnh báo mật độ phụ đề CPS/nhịp cắt cảnh vượt ngưỡng nhận thức tiếng Việt.
3. Hợp đồng kép `D4` (Pydantic ↔ Zod) và toàn bộ `276+` Python tests (`python -m unittest discover -s tests`) + `29+` Remotion Vitest tests (`npm run typecheck && npm test`) PASS 100%, không thêm 1 dòng nào vào các file legacy `> 250L`.
4. `python D:\_Master_Process\master.py plan-check D:\_Short_film\_Plan_Implement\behavioral-pacing\plan-overview.md` đạt `PASS`, mọi file plan `<= 200L`.

- [x] Phase 1: Peak-End Rule & Zeigarnik Timeline Analyzer (`DONE` · `8c5d7c2`)
- [x] Phase 2: Attention Reset & Subtitle Cognitive Load Guard (`DONE` · `3a7e969`)
- [x] Phase 3: Contract Parity (`D4`) & Pipeline Reporting (`DONE` · `f01b60e`)

## 5. Bằng Chứng Nghiệm Thu & Gate Closeout

```yaml
Status: DONE (ARCHIVED)
BaseCommit: 8ed5d1a
MergedCommits:
  - 8c5d7c2 (Phase 1: Peak-End & Zeigarnik analyzer)
  - 3a7e969 (Phase 2: Cognitive load guard & pacing linter)
  - f01b60e (Phase 3: D4 Pydantic<->Zod parity & atomic pacing report)
Gates:
  Gate2_PrincipalBA: PASS_WITH_NOTES
  Gate3_CodeReviewer: PASS_WITH_NOTES (0 P0 / 0 P1 / 3 P2)
  Gate4_PrincipalQA: READY (pytest 294 passed, vitest 8 files / 32 tests passed, audit 13/0)
  Gate4_5_UAT: ACCEPTED @ f01b60e
```
