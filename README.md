# clawhunt-2511-ops-assist-e2e

运营辅助端到端集成测试：生成 → 复核 → 生效，且模型厂商零外发 / 敏感字段脱敏。

## 两种跑法（先看这张表）

| 跑法 | 命令 | 是否验收证据 |
| --- | --- | --- |
| **真栈（验收路径）** | `bash scripts/e2e-stack.sh` | **是**。docker compose 拉起 PostgreSQL 16、Redis、模型网关、复核队列、mock 厂商与运营服务共 6 个容器，用例经由 HTTP 打在运营服务容器上，证据落 `docs/checks/compose/` |
| 离线自检 | `pip install -r requirements.txt && python -m pytest tests/e2e -v` | **否**。不依赖 Docker，持久层用 SQLite，只是快速确认代码能跑 |

> 本机若没有容器引擎，可在 GitHub Actions 的 `e2e-compose` job（ubuntu-latest，真实 docker）上跑同一条命令；该 job 的结果与本机跑完全等价，产物以 artifact 形式下载后入库。

## 一、真栈：一条命令拉起来并跑完

```
bash scripts/e2e-stack.sh
```

这条命令依次做六件事，并把过程输出留档：

1. `docker compose up -d --build`（6 个服务各自独立容器）
2. 等 6 个服务全部 healthy（postgres/redis/mock-vendor/gateway/review-queue/ops-assist 都有 healthcheck）
3. 记录容器清单 `containers.txt`（服务名 | 容器名 | 容器 ID | 镜像 | 状态 | 健康），并**断言恰 6 个服务且全部 running**，不满足则把 `docker compose ps -a` 与日志写进 `failure-*.txt` 后 exit 1
4. 容器内读出 `postgres-version.txt`（`select version()` 原文）与 `redis-version.txt`（`redis-server --version` 原文）
5. 以 `COMPOSE_MODE=1` 对真栈跑 `pytest tests/e2e -v -s`，用例经 HTTP 打 `http://127.0.0.1:8080`（运营服务容器），完整输出落 `pytest-e2e-compose.log`
6. 汇总各容器出站记录到 `egress-summary.txt`（每段打印 `requests=N`，N=0 时明确写 0），写 `run-summary.txt`（pytest 退出码 + run id + commit + docker 版本 + 两条版本行 + 末行），然后 `docker compose down -v`

证据文件（`docs/checks/compose/`）：

```
containers.txt           6 个服务每个都是独立容器（名字、ID、镜像、状态、健康）
postgres-version.txt     PostgreSQL 16.x …（容器内 select version() 原文）
redis-version.txt        Redis server v=7.x（容器内 redis-server --version 原文）
pytest-e2e-compose.log   对真栈跑出来的完整 pytest 输出
egress-summary.txt       运营服务出站访问日志 / 拦截日志 / 网关出站日志 / 厂商收到请求，各段带 requests=N
run-summary.txt          pytest 退出码 + run id + commit + docker 版本 + 版本行 + 末行
```

CI（`.github/workflows/e2e.yml`）的 `e2e-compose` job 走的就是这条命令；push 到 main 或手动 `workflow_dispatch` 即触发，产物为 artifact `e2e-compose-evidence`。

## 二、用例覆盖（10 条）

4 组主用例 + 2 条反向对照 + 4 条后端证据：

1. 活动方案：生成 → `pending_review` → 员工确认 → `effective` → 导出 Word 返回 200。
2. 渠道文案 4 渠道：均为 L2，起草人自审返回 `SELF_APPROVAL_FORBIDDEN`，主管批准后 `effective`。
3. 会后总结：上传含虚构手机号、邮箱与不公开段落的纪要 → 分段与汇总 → L1 生效 → 回顾稿（L2）；断言 mock 厂商收到的请求里**没有**原始手机号、邮箱与不公开段落原文，而草稿里手机号与邮箱已还原。
4. 零外发：汇总运营辅助服务的出站请求，断言它只访问了网关与复核队列，出站白名单拦截日志为空，且无任何发送类接口被调用。
5. `test_control_detection.py`：未脱敏时同一 grep 必然命中（证明 AC3 的断言不是空转）。
6. `test_control_egress_block.py`：未知主机与 `/send` 路径确实被 `EgressClient` 拒绝并写拦截日志。
7. `test_db_backend.py`（4 条）：报出这次运行真正连到的数据库版本；同一行数据在 SQLite 与 PostgreSQL 16 上读回同一时刻（时间列走 `UtcDateTime`）；重复主键由数据库拒绝；配了 `REDIS_URL` 就断言 Redis 读写可用。

合计 **10 passed**。

## 三、运行机制

运营辅助服务的出站只走 `EgressClient`，白名单仅含「模型网关」与「复核队列」两个 host；命中白名单外或 `/send`、`/sms`、`/email`、`/notify`、`/webhook`、`/push` 等发送类路径一律拒绝并写拦截日志。模型网关是唯一能访问 mock 厂商的组件；mock 厂商把收到的每个请求体原样写入 `MOCK_VENDOR_RECORD` 指向的 JSONL，这是 AC3 判定的 ground truth。

`tests/conftest.py` 在 `COMPOSE_MODE=1` 时把 `ops_client` 指向真容器 `http://127.0.0.1:8080`，证据日志从宿主侧 `./data` 挂载目录读取；离线模式下则用真实子进程拉起厂商/网关/队列，运营服务挂在进程内的 ASGI。两条路径调用 `EgressClient` 的方式相同，所以出站断言在两种模式下一致有效。

## 四、目录

```
ops_assist/        运营辅助服务（生成/复核/生效、脱敏、出站白名单）
gateway/           模型网关（唯一可访问模型厂商的组件，记录自身出站）
review_queue/      复核队列桩（S5-GW 依赖的接口桩）
mock_vendor/       记录全部请求的 mock 模型厂商
tests/e2e/         4 组 E2E 用例 + 2 条反向对照 + 后端证据用例
tests/conftest.py  夹具（COMPOSE_MODE 指向真容器；离线：子进程栈 + 进程内 ASGI）
scripts/           e2e-stack.sh（拉起 compose 栈 → 跑用例 → 收证据 → 拆栈）
docs/checks/       结果矩阵、AC 状态日志、真栈证据（compose/）
.github/workflows/  CI（e2e-compose 真栈 job + e2e-offline 离线 job）
```

## 五、逐条 AC 与证据

| AC | 做法 | 证据 |
| --- | --- | --- |
| AC1 一条命令 | `bash scripts/e2e-stack.sh` 一次拉起 6 容器全栈并跑完 10 条用例 | `docs/checks/compose/run-summary.txt`、`pytest-e2e-compose.log`、`containers.txt` |
| AC2 4 组全通过 | flow1/2/3/4 各一条用例，全部 PASS | `docs/checks/result-matrix.md` |
| AC3 脱敏断言 | 用例 3 直接 grep mock 厂商 JSONL，断言原始手机号/邮箱/不公开段落缺席；反向对照证明检测非空转 | `tests/e2e/test_flow3_minutes.py`、`tests/e2e/test_control_detection.py` |

## 六、依赖与对接点

- 依赖：FastAPI / Uvicorn / httpx / pydantic / SQLAlchemy / psycopg / redis / python-docx / pytest，见 `requirements.txt`。
- 生产与真栈用 PostgreSQL 16（compose 注入 psycopg URL 与 `REDIS_URL`）；离线自检回落 SQLite，不构成验收证据。
- S5-GW「模型网关与 AI 复核队列」本单以接口桩 `gateway/`、`review_queue/` 实现；对接点为 `POST /v1/chat`（网关）与 `POST /api/review/enqueue`（队列），后续替换为真实 S5-GW 时保持这两个契约即可。
- 全部测试数据为虚构，不含任何真实个人信息或企业信息。
