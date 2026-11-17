# ARCHITECT ROUND 01 — Chốt phạm vi & nhiệm vụ (ScoreLocal V5.4)

## 1. Mục tiêu
Triển khai ScoreLocal V5.4 từ codebase hiện tại (V5.2) theo mô hình frontend-refactor + multi-engine audio pipeline, đồng bộ timestamp ↔ hợp âm ↔ nốt nhạc ↔ từ bài hát, sửa lỗi SheetSage2 token limit, chuẩn hóa FE theo Denoise Design System qua NextJS 14.

## 2. Phân công 8 Agent
| Agent | Khối | Vòng | Reviewer | Báo cáo |
|-------|------|------|----------|---------|
| Architect | Tổng thể | 5 bổ sung + rà soát | BA/Data, QC, Security, Platform | docs/plan/architect/roundXX.md |
| BA + Data | Khối C (mô hình dữ liệu) | 5 bổ sung + rà soát | Architect, Data, BE/FE, Security, Platform | docs/plan/BAData/roundXX.md |
| Data Agent | Schema, migration | 2 thực thi + recheck | QC, Security, Platform | docs/execute/DataAgent/roundXX.md |
| BE Dev | Khối B (SheetSage2) + Endpoints | 2 thực thi + recheck | QC, Security, Platform, FE | docs/execute/BEAgent/roundXX.md |
| FE Dev | Khối D (NextJS + Denoise) | 2 thực thi + recheck | QC, Security, Platform | docs/execute/FEAgent/roundXX.md |
| QC/QC | Tất cả blocks | 10 vòng xác nhận | Agent thực thi | docs/execute/QCAgent/roundXX.md |
| Security | Threat model, tenant/secret | Theo cổng | QC, Architect | docs/execute/SecurityAgent/roundXX.md |
| Platform | CI/CD, deploy, monitoring | Theo cổng | QC, Security, Data, Architect | docs/execute/PlatformAgent/roundXX.md |

## 3. Dependency chain
Architect → BA+Data → Data → BE → FE → QC → Security → Platform

## 4. Cổng chất lượng
10 vòng QC PASS liên tiếp → green_bug_free → production_release_approved (Architect).
