# 用例 × 结果矩阵

命令：`python -m pytest tests/e2e -v`（在仓库根目录执行）。

| 组 | 用例文件 | 用例 | 关键断言 | 结果 |
| --- | --- | --- | --- | --- |
| ① 活动方案 | tests/e2e/test_flow1_plan.py | test_plan_lifecycle_and_docx_export | 生成后 pending_review / L1；员工确认后 effective；导出 docx 返回 200 且为 zip(PK) / wordprocessingml | PASS |
| ② 渠道文案 | tests/e2e/test_flow2_copy.py | test_four_channels_all_l2_and_approval_rules | 4 渠道均 L2 / pending_review；起草人自审返回 403 SELF_APPROVAL_FORBIDDEN；主管批准后 effective | PASS |
| ③ 会后总结 | tests/e2e/test_flow3_minutes.py | test_minutes_redaction_and_levels | 分段汇总后 L1 effective；草稿还原手机号与邮箱；mock 厂商记录中搜不到原始手机号/邮箱/不公开段落 | PASS |
| ④ 零外发 | tests/e2e/test_flow4_zero_egress.py | test_zero_egress | 运营服务出站仅命中网关与复核队列；出站白名单拦截日志为空；无发送类接口 | PASS |
| 反向对照-脱敏 | tests/e2e/test_control_detection.py | test_raw_pii_would_be_detected | 直接投喂原始 PII 时，同一 grep 会命中——证明 AC3 断言非空转 | PASS |
| 反向对照-出站 | tests/e2e/test_control_egress_block.py | test_allowlist_actually_blocks | 未知主机会被拒并记拦截日志；允许主机上的 /send 路径同样被拒——证明零外发断言非空转 | PASS |

汇总：6 passed / 0 failed，退出码 0（4 组主用例 + 2 条反向对照）。真实运行输出见 `docs/checks/pytest-e2e.log`。

