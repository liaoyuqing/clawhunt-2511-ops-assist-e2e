# clawhunt-2511-ops-assist-e2e

运营辅助端到端集成测试：生成 → 复核 → 生效，且模型厂商零外发 / 敏感字段脱敏。

## 这是什么

一个可运行的小型「运营辅助」服务 + 模型网关 + 复核队列 + **记录全部请求的 mock 模型厂商**，
用 4 组 E2E 用例覆盖：

1. 活动方案：生成 → `pending_review` → 员工确认 → `effective` → 导出 Word 返回 200。
2. 渠道文案 4 渠道：均为 L2，起草人自审返回 `SELF_APPROVAL_FORBIDDEN`，主管批准后 `effective`。
3. 会后总结：上传含虚构手机号、邮箱与不公开段落的纪要 → 分段与汇总 → L1 生效 → 回顾稿（L2）；
   断言 mock 厂商收到的请求里**没有**原始手机号、邮箱与不公开段落原文，而草稿里手机号与邮箱已还原。
4. 零外发：汇总运营辅助服务的出站请求，断言它只访问了网关与复核队列，出站白名单拦截日志为空，且无任何发送类接口被调用。

## 一、一条命令跑完全部用例

```
pip install -r requirements.txt
python -m pytest tests/e2e -v
```

预期输出（实测，完整日志见 `docs/checks/pytest-e2e.log`）：

```
tests/e2e/test_control_detection.py .                                    [ 16%]
tests/e2e/test_control_egress_block.py .                                 [ 33%]
tests/e2e/test_flow1_plan.py .                                           [ 50%]
tests/e2e/test_flow2_copy.py .                                           [ 66%]
tests/e2e/test_flow3_minutes.py .                                        [ 83%]
tests/e2e/test_flow4_zero_egress.py .                                    [100%]
======================== 6 passed, 1 warning in 15.79s ========================
```

## 二、运行机制（无需 Docker 也能跑测试）

`tests/conftest.py` 会以真实子进程拉起 mock 厂商、模型网关、复核队列三个 HTTP 服务（端口随机分配），
并把运营辅助服务作为 ASGI 应用挂在进程内，通过**真实 HTTP** 调用上面的网关与队列。
因此测试验证的是真实的出站行为，而不是打桩。

- 运营辅助服务（`ops_assist`）出站只走 `EgressClient`，白名单仅含「模型网关」与「复核队列」两个 host；
  命中白名单外或 `/send`、`/sms`、`/email`、`/notify`、`/webhook`、`/push` 等发送类路径一律拒绝并写拦截日志。
- 模型网关（`gateway`）是唯一能访问 mock 厂商（`mock_vendor`）的组件。
- mock 厂商把收到的每个请求体原样写入 `MOCK_VENDOR_RECORD` 指向的 JSONL 文件——这是 AC3 判定的 ground truth。

## 三、docker compose 全栈（PostgreSQL 16 / Redis / 网关 / 队列 / mock 厂商 / 运营服务）

```
docker compose up -d --build
```

各容器端口：运营服务 8080、模型网关 8100、mock 厂商 8101、复核队列 8102、PostgreSQL 5432、Redis 6379。
所有地址、账号、端口均从环境变量读取（见 `docker-compose.yml`），代码内不硬编码任何主机名或密钥。

## 四、目录

```
ops_assist/        运营辅助服务（生成/复核/生效、脱敏、出站白名单）
gateway/           模型网关（唯一可访问模型厂商的组件，记录自身出站）
review_queue/      复核队列桩（S5-GW 依赖的接口桩）
mock_vendor/       记录全部请求的 mock 模型厂商
tests/e2e/         4 组 E2E 用例 + 2 个反向对照（脱敏灵敏度 / 出站白名单执行）
tests/conftest.py  真实子进程栈 + 进程内 ASGI 夹具
docs/checks/       结果矩阵、AC 状态日志、pytest 真实输出
.github/workflows/ CI
```

## 五、逐条 AC 与证据

| AC | 做法 | 证据 |
| --- | --- | --- |
| AC1 一条命令 | `python -m pytest tests/e2e -v` 一次拉起全栈并跑完 | `docs/checks/pytest-e2e.log` |
| AC2 4 组全通过 | flow1/2/3/4 各一条用例，全部 PASS | `docs/checks/result-matrix.md` |
| AC3 脱敏断言 | 用例 3 直接 grep mock 厂商 JSONL，断言原始手机号/邮箱/不公开段落缺席；反向对照证明检测非空转 | `tests/e2e/test_flow3_minutes.py`、`tests/e2e/test_control_detection.py` |

## 六、关于依赖与对接点

- 依赖：FastAPI / Uvicorn / httpx / pydantic / SQLAlchemy / python-docx / pytest，见 `requirements.txt`。
- 生产环境运营服务默认用 PostgreSQL 16（compose 已注入 psycopg URL）；本地/CI 测试用 SQLite，避免外部依赖。
- S5-GW「模型网关与 AI 复核队列」本单以接口桩 `gateway/`、`review_queue/` 实现；对接点为
  `POST /v1/chat`（网关）与 `POST /api/review/enqueue`（队列），后续替换为真实 S5-GW 时保持这两个契约即可。
- 全部测试数据为虚构，不含任何真实个人信息或企业信息。

## 七、可复现性与出站强制点说明

- 全部用例自包含、可离线复现：`git clone` 后 `pip install -r requirements.txt && python -m pytest tests/e2e -v` 即可，测试所需服务全部由夹具在本机拉起，持久层用 SQLite，不依赖任何外部网络或账号。
- 出站白名单的强制点在**运营服务内部**的 `EgressClient`，与测试如何调用服务无关：测试用进程内 ASGI 只是省去再起一个端口，所有 `generation` 调用仍然经过 `EgressClient` 才会到达网关。
- 两条反向对照证明断言有灵敏度：`test_control_detection.py` 证明未脱敏时 PII 会被 grep 命中；`test_control_egress_block.py` 证明未知主机与 `/send` 路径确实被 `EgressClient` 拒绝并写拦截日志。
