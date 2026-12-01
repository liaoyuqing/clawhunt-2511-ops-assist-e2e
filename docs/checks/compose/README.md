# docs/checks/compose — 容器形态证据（真跑，非模拟）

这六份文件由 GitHub Actions 的 `e2e-compose` job 在 ubuntu-latest（真实 docker 引擎）上
执行 `bash scripts/e2e-stack.sh` 生成，随后用 actions/upload-artifact 打包为 `e2e-compose-evidence`。

- 来源 run id：46589436148
- run URL：https://github.com/liaoyuqing/clawhunt-2511-ops-assist-e2e/actions/runs/46589436148
- 生成时的 commit：680fa3a3a860c40eaf657c791fdf8072860b9290
- docker 版本：29.4.2

| 文件 | 内容 |
| --- | --- |
| containers.txt | `docker compose ps -a`，6 个服务各为独立容器且 State=running / Health=healthy |
| postgres-version.txt | 容器内 `select version()` 原文：PostgreSQL 16.16 (Debian ...) |
| redis-version.txt | 容器内 `redis-server --version` 原文：Redis server v=7.4.12 ... |
| pytest-e2e-compose.log | 对真栈跑的完整 pytest 输出：10 passed，首行打印 BACKEND=PostgreSQL 16.16 |
| egress-summary.txt | 各容器出站记录，逐段带 requests=N（ops-assist 访问 15、BLOCK 0、网关 8、厂商 8） |
| run-summary.txt | pytest exit=0 + run id + run URL + commit + docker 版本 + 两条版本行 + 末行 |

复跑：push 到 main 或手动 `workflow_dispatch` 触发 `.github/workflows/e2e.yml` 的 e2e-compose job，
下载 artifact `e2e-compose-evidence` 即得同样六份文件。
