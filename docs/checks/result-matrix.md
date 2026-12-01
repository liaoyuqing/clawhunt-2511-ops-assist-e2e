# 用例 × 结果矩阵

命令：真栈 `bash scripts/e2e-stack.sh`。本表数字来自 GitHub Actions 的 `e2e-compose` job（ubuntu-latest，真实 docker 29.4.2），run id 46589436148；产物见 `docs/checks/compose/`，完整日志 `docs/checks/compose/pytest-e2e-compose.log`。

| 组 | 用例文件 | 用例 | 关键断言 | 结果 |
| --- | --- | --- | --- | --- |
| ① 活动方案 | tests/e2e/test_flow1_plan.py | test_plan_lifecycle_and_docx_export | 生成后 pending_review / L1；员工确认后 effective；导出 docx 返回 200 且为 zip(PK) / wordprocessingml | PASS |
| ② 渠道文案 | tests/e2e/test_flow2_copy.py | test_four_channels_all_l2_and_approval_rules | 4 渠道均 L2 / pending_review；起草人自审返回 403 SELF_APPROVAL_FORBIDDEN；主管批准后 effective | PASS |
| ③ 会后总结 | tests/e2e/test_flow3_minutes.py | test_minutes_redaction_and_levels | 分段汇总后 L1 effective；草稿还原手机号与邮箱；mock 厂商记录中搜不到原始手机号/邮箱/不公开段落 | PASS |
| ④ 零外发 | tests/e2e/test_flow4_zero_egress.py | test_zero_egress | 运营服务出站仅命中网关与复核队列；出站白名单拦截日志为空；无发送类接口 | PASS |
| 反向对照-脱敏 | tests/e2e/test_control_detection.py | test_raw_pii_would_be_detected | 直接投喂原始 PII 时，同一 grep 会命中——证明 AC3 断言非空转 | PASS |
| 反向对照-出站 | tests/e2e/test_control_egress_block.py | test_allowlist_actually_blocks | 未知主机会被拒并记拦截日志；允许主机上的 /send 路径同样被拒——证明零外发断言非空转 | PASS |
| 后端证据 | tests/e2e/test_db_backend.py | test_backend_banner_is_reported / test_sqlite_and_postgres_agree_on_the_round_trip / test_unique_constraint_is_enforced_on_the_live_backend / test_redis_is_reachable_when_the_stack_provides_one | 打印本次真正连到的数据库版本（PG 16 断言含 “PostgreSQL 16”）；同一行数据读回同一时刻且 created_at 带时区；重复主键被数据库拒绝；REDIS_URL 存在时 ping/set/get 通过 | PASS |

汇总：**10 passed / 0 failed**，退出码 0（4 组主用例 + 2 条反向对照 + 4 条后端证据用例）。

真栈真实运行（GitHub Actions，ubuntu-latest + docker 29.4.2，run 46589436148）：

- 容器：6 个服务各为独立容器且 running/healthy（`docs/checks/compose/containers.txt`）。
- 版本：容器内读出 `PostgreSQL 16.16 ...` 与 `Redis server v=7.4.12 ...`（`postgres-version.txt` / `redis-version.txt`）。
- 用例：`pytest-e2e-compose.log` 首行 `BACKEND=PostgreSQL 16.16 ...`，末行 `10 passed, 1 warning in 1.06s`。
- 出站：`egress-summary.txt` 中 ops-assist 访问 requests=15（仅 `/v1/chat` 与 `/api/review/enqueue`）、BLOCK requests=0、网关 requests=8、厂商 requests=8。

离线自检（`python -m pytest tests/e2e -v`，SQLite）为 9 passed + 1 skipped，不是验收证据。
