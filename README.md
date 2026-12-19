# 会员空间平台 CRM · 企业单条读写接口

工单 **S2-CRM-009 / #2780**。实现企业对象 6 个端点的单条读写，router 只做参数解析，
校验、查重、乐观锁、软删除与恢复全部放在 service 层；全部数据为虚构测试数据。

## 1. 技术栈与实测版本

| 组件 | 版本 | 说明 |
| --- | --- | --- |
| Python | 3.11.9 | 本机实测解释器（Windows x64） |
| FastAPI | 0.115.6 | 应用与 OpenAPI |
| SQLAlchemy | 2.0.36 | ORM 与迁移元数据 |
| Pydantic | 2.10.4 | CompanyCreate / CompanyUpdate / CompanyRead |
| Alembic | 1.14.0 | 迁移 0001_create_companies |
| pytest / pytest-cov / pytest-asyncio | 8.4.2 / 6.0.0 / 1.5.0 | 接口测试、行覆盖率与 async 用例 |
| httpx | 0.28.1 | 异步 ASGI 客户端 |
| freezegun | 1.5.5 | 冻结时间测试（30 天恢复窗口） |
| 数据库 | PostgreSQL 16.16（验收，psycopg 3.2.3）/ SQLite（本地快速回退） | 设置 TEST_DATABASE_URL 即连 PostgreSQL 16 并用 Alembic 建表；无需连接串时用内存 SQLite |

## 2. 目录结构

```
app/
  main.py                     FastAPI 装配、统一异常处理、本地 Swagger UI
  core/config.py              环境变量配置
  core/errors.py              {code, message, details} 错误体与 422 处理器
  core/time.py                UTC 时钟与 updated_at 单调递增
  db/base.py                  engine / Session / get_db 依赖
  db/models.py                Company 模型（含平台统一字段）
  iam/context.py              IAM 依赖桩（S2-IAM 对接点）
  crm/api/companies.py        6 个端点，只做参数解析与提交事务
  crm/schemas/company.py      Pydantic v2 schema 与只读字段约束
  crm/services/company_service.py  校验、查重、乐观锁、软删除、恢复
alembic/versions/0001_create_companies.py
scripts/                      OpenAPI 导出、截图、真实 HTTP 冒烟、schema 检查、PG16 语义检查
tests/                        44 个接口测试（pytest + httpx）
docs/checks/                  实测日志；docs/screenshots/ 文档截图
static/swagger/               本地 Swagger UI 资源（5.17.14，Apache-2.0）
```

## 3. 安装

```powershell
python -m pip install -r requirements-dev.txt
```

实测 Python 3.11.9 下依赖均可安装；若依赖已存在，pip 输出全部为 `Requirement already satisfied`。

## 4. 运行与验收数据库（PostgreSQL 16）

**本单验收数据库是 PostgreSQL 16**（实测 16.16）。连接信息只从环境变量读取，仓库里没有任何 DSN、口令或地址。
应用、迁移、pytest 与冒烟共用同一个 URL 模板
`postgresql+psycopg://<user>:<password>@<host>:<port>/<database>`；口令中的特殊字符按 URL 规则编码
（例如 `#` 写成 `%23`）。`alembic/env.py` 从 `CRM_DATABASE_URL` 读 DSN，并在交给 ConfigParser
之前把 `%` 再转义成 `%%`，因此百分号编码的口令可以直接放在环境变量里。

准备一个空库；或者用有权限的账号建一个专用空 schema（本单实测方式），并在 URL 查询串里指定 search_path：

```sql
CREATE SCHEMA crm2780_pg16;
```

```powershell
$env:CRM_DATABASE_URL = "postgresql+psycopg://<user>:<password>@<host>:<port>/<database>?options=-csearch_path%3Dcrm2780_pg16"
$env:TEST_DATABASE_URL = $env:CRM_DATABASE_URL   # pytest 用；优先于 DATABASE_URL
python -m alembic upgrade head
python -m uvicorn app.main:app --port 8000
```

`alembic upgrade head` 预期输出 `Context impl PostgresqlImpl.`、`Will assume transactional DDL.`、
`Running upgrade  -> 0001, create companies table ...` 并 exit 0；表与部分唯一索引都建在该 schema 下。
启动后访问 8000 端口的 `/docs` 查看 OpenAPI 文档（Swagger UI 资源随仓库分发，不依赖公网 CDN）。

环境变量：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `CRM_DATABASE_URL` | `sqlite+pysqlite:///./crm_companies.db` | 应用、Alembic、uvicorn 与冒烟使用的 DSN；验收填 PostgreSQL 16 DSN |
| `TEST_DATABASE_URL` | 未设置 | pytest 专用 DSN；设置且为 PostgreSQL 时走 PG16 分支（Alembic 建表 + 每用例 TRUNCATE） |
| `DATABASE_URL` | 未设置 | pytest 的备用变量名，仅在 TEST_DATABASE_URL 未设置时生效 |
| `CRM_API_TITLE` | `Membership Space CRM - Company API` | OpenAPI 标题 |

**测试连接串优先级：`TEST_DATABASE_URL` > `DATABASE_URL` > 本地 SQLite 内存回退。**
pytest 不直接读 `CRM_DATABASE_URL`，避免误把测试指向应用库；但 PG 分支执行 `alembic upgrade head` 时会把
同一个测试 DSN 通过子进程的 `CRM_DATABASE_URL` 传给 Alembic。上述两个测试变量若设置了非 PostgreSQL 连接串，
fixture 直接报错，不会静默改用 SQLite。两者都未设置时，才使用内存 SQLite（`create_all`）做本地快速回退。

不设置连接串时的 SQLite 回退只用于本机快速跑测；**本单验收以 PostgreSQL 16 的日志为准**：迁移 0001 用
`postgresql_where` 建的部分唯一索引、软删后同 USCC 重建与恢复冲突、乐观锁的 `updated_at` 比较与写回
都在 PostgreSQL 16 上实际执行，见第 10–12 节与 `docs/checks/*-pg16.log`。

## 5. 端点表

| 方法 | 路径 | 权限（IAM scope） | 成功 | 主要失败 |
| --- | --- | --- | --- | --- |
| POST | `/api/crm/companies` | `crm.company.write` | 201 + 完整对象 | 422 校验 / 409 重复 USCC / 401 / 403 |
| GET | `/api/crm/companies/{id}` | `crm.company.read` | 200 + 完整对象 | 404 不存在或已删除 / 404 跨 org / 422 / 403 |
| PATCH | `/api/crm/companies/{id}` | `crm.company.write` | 200 + 完整对象 | 409 CRM_CONFLICT / 422 只读字段 / 404 / 403 |
| DELETE | `/api/crm/companies/{id}` | `crm.company.delete` | 204 无响应体 | 404 不存在或已删除 / 403 |
| POST | `/api/crm/companies/{id}/restore` | `crm.company.delete` | 200 + 完整对象 | 409 CRM_RESTORE_EXPIRED / 409 未删除 / 404 |
| PUT | `/api/crm/companies/{id}/health-score` | `crm.company.health_write` 且 `X-Caller-Type: service` | 200 + 完整对象 | 422 越界 / 403 非服务调用方 / 404 |

## 6. 业务规则

- 可写字段只有 `name`、`short_name`、`uscc`、`industry_code`、`staff_size`、`owner_user_id`；
  `lifecycle_status`、`health_score`、`health_score_at`、`site_id`、`org_id` 等经 PATCH 传入一律 422。
- `org_id` 只取自登录上下文，`CompanyCreate` 使用 `extra="forbid"`，请求体带 `org_id` 返回 422。
- `site_id` 创建时必填。
- 乐观锁：PATCH 必须带读取时的 `updated_at`，与库中值不一致返回 409 `CRM_CONFLICT`，且在比较前不写库；
  成功写入后 `updated_at` 严格递增。
- 软删除只写 `deleted_at`（与 `updated_at` 同值），记录保留；已删除或跨 org 的记录统一 404 `CRM_COMPANY_NOT_FOUND`。
- 恢复窗口 30 天：`deleted_at` 超过 30 天返回 409 `CRM_RESTORE_EXPIRED`；未删除的记录调用恢复返回 409 `CRM_COMPANY_NOT_DELETED`。
- 健康分只接受 0-100 整数，服务端同时写 `health_score_at`；接口只允许 `X-Caller-Type: service`。
- 错误体统一为 `{"code", "message", "details"}`，422 也走同一结构（`CRM_VALIDATION_ERROR`）。
- 时间统一按 UTC 存储（naive UTC），保证 GET 读到的 `updated_at` 原样回传即可通过乐观锁比较。

## 7. 错误码表

| code | HTTP | 触发条件 |
| --- | --- | --- |
| `CRM_VALIDATION_ERROR` | 422 | 请求体或路径参数校验失败，含 PATCH 传入只读字段 |
| `CRM_COMPANY_NOT_FOUND` | 404 | 记录不存在、已软删除或属于其他 org |
| `CRM_COMPANY_DUPLICATE` | 409 | 同一 org 下活跃企业 USCC 重复（含恢复时 USCC 已被占用） |
| `CRM_CONFLICT` | 409 | PATCH 的 `updated_at` 与库中不一致 |
| `CRM_RESTORE_EXPIRED` | 409 | 软删除超过 30 天 |
| `CRM_COMPANY_NOT_DELETED` | 409 | 对未删除记录调用恢复 |
| `IAM_CONTEXT_MISSING` | 401 | 缺少 `X-Actor-Id` / `X-Org-Id` / `X-Scopes` |
| `IAM_CONTEXT_INVALID` | 401 | 上述 UUID 头格式错误 |
| `IAM_FORBIDDEN` | 403 | 缺少 scope，或健康分接口的调用方不是 service |
| `HTTP_<status>` | 其他 | 框架层 HTTP 错误（如 405），同样使用统一错误体 |

## 8. 数据模型与迁移

`companies` 表含平台统一字段：`id(UUID)`、`org_id`、`site_id`、`created_at`、`created_by`、
`updated_at`、`deleted_at`，主键 UUID 由应用生成。USCC 唯一性只在活跃记录内生效：
`uq_companies_org_uscc_active` 是带 `deleted_at IS NULL` 条件的分部唯一索引，
因此软删除后可以用同一 USCC 重新创建，恢复时若 USCC 已被占用返回 409。

迁移命令：`python -m alembic upgrade head`。**PostgreSQL 16 实测**见 `docs/checks/alembic-pg16.log`：
`Context impl PostgresqlImpl.`、`Running upgrade  -> 0001`、`alembic_version -> ['0001']`、
`required_columns_missing -> []`、`partial_unique_index_deleted_at_is_null -> True`，索引原文为
`CREATE UNIQUE INDEX uq_companies_org_uscc_active ON ... USING btree (org_id, uscc) WHERE (deleted_at IS NULL)`。
同一日志还记录了 PostgreSQL 上直接执行 SQL 的约束探针：重复活跃 USCC 被数据库以
`sqlstate=23505 constraint=uq_companies_org_uscc_active` 拒绝；同 USCC 的软删除行可插入且可多条；
另一 org 的活跃同 USCC 可插入；探针事务回滚后残留 0 行。`scripts/pg16_semantics_check.py` 只读检查结构、
写探针全部回滚。`docs/checks/alembic.log` 是上一版无连接串的 SQLite 回退记录（`SQLiteImpl`），仅留作对照。

## 9. IAM 对接点

`app/iam/context.py` 是 S2-IAM 的接口桩：网关注入 `X-Actor-Id`、`X-Org-Id`、`X-Scopes`、
`X-Caller-Type` 四个头，桩把它们解析为 `AuthContext`。S2-IAM 合入后只需替换
`get_auth_context`（或把 `require_scope` 指向真实鉴权中间件），6 个端点与 service 层无需改动。

| scope | 使用端点 |
| --- | --- |
| `crm.company.read` | GET 详情 |
| `crm.company.write` | POST 创建、PATCH 更新 |
| `crm.company.delete` | DELETE 软删除、POST restore |
| `crm.company.health_write` | PUT health-score（另加 service 调用方限制） |

## 10. 测试与覆盖率

### 10.1 PostgreSQL 16（验收）

数据库已按第 4 节准备好（空库/空 schema），设置 `TEST_DATABASE_URL` 与 `CRM_DATABASE_URL` 指向同一 PG16 实例后：

```powershell
python -m pytest tests -v -s --cov=app.crm.api.companies --cov=app.crm.services.company_service --cov-report=term-missing --cov-fail-under=80
```

`tests/conftest.py` 的 PostgreSQL 分支：会话级 fixture 先执行真实的 `python -m alembic upgrade head` 建表
（PG 分支绝不调用 `create_all`）；随后每个用例前后各执行一次 `TRUNCATE TABLE companies` 做隔离；
`session_factory`、`db`、`client` 与 FastAPI 的 `get_db` 覆盖全部绑定同一个 PostgreSQL engine。
`-s` 让 fixture 打印的 Alembic 原始输出出现在日志里（省略亦可）。

实测（2026-12-19 20:45 UTC+8，Python 3.11.9 / pytest 8.4.2 / psycopg 3.2.3 / PostgreSQL 16.16，
在按 requirements-dev.txt 装的干净 venv 里运行；全新空 schema，由 fixture 调 Alembic 建表）：

```
[pg fixture] alembic upgrade head -> exit 0
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> 0001, create companies table ...
44 passed in 47.83s

Name                                  Stmts   Miss  Cover
app\crm\api\companies.py                 41      0   100%
app\crm\services\company_service.py     102     15    85%
TOTAL                                   143     15    90%
Required test coverage of 80% reached. Total coverage: 89.51%
[exit code: 0]
```

原始输出：`docs/checks/pytest-pg16.log`（44 passed、EXIT 0）。在同一已迁移 schema 上再跑一次，原始输出
`docs/checks/pytest-pg16-rerun.log` 仍为 44 passed、EXIT 0（Alembic 已在 head 时不再 Running upgrade），
证明用例之间数据隔离、套件可重复运行。

### 10.2 本地 SQLite 回退（无连接串时）

不设置 `TEST_DATABASE_URL` / `DATABASE_URL` 时，每个用例各自创建并销毁一个内存 SQLite 库
（`create_all`），命令同上（可省 `-s`）。`docs/checks/pytest.log` 是 2026-12-13 的历史实测
（44 passed，100% / 85% / 89.51%，exit code 0）。SQLite 回退只用于无数据库的快速本地跑测，不是验收数据库。

router 与 service 两个文件均不低于 80%（100% / 85%）。service 未覆盖的 15 行是三处
`IntegrityError` 兜底分支（并发写入触发唯一约束时的回滚），正常路径由查重前置检查覆盖。

## 11. 证据清单

| 文件 | 内容 |
| --- | --- |
| `docs/checks/pytest-pg16.log` | **PostgreSQL 16 验收**：fixture 调 Alembic 建表、44 个用例逐条 PASSED、覆盖率表、EXIT 0 |
| `docs/checks/pytest-pg16-rerun.log` | PostgreSQL 16 同一 schema 重跑：44 passed、EXIT 0（可重复性） |
| `docs/checks/http-smoke-pg16.log` | **PostgreSQL 16 验收**：真实 uvicorn + PG16，15 步 HTTP 冒烟、EXIT 0、库内行数 0→1 与字段核对 |
| `docs/checks/alembic-pg16.log` | **PostgreSQL 16 验收**：PostgresqlImpl 迁移 0001 输出、版本/列/索引定义、部分唯一索引与约束探针 |
| `docs/checks/pytest.log` | 上一版本地 SQLite 回退历史记录：44 个用例逐条结果、覆盖率表、退出码 |
| `docs/checks/http-smoke.log` | 上一版 SQLite 回退历史记录：对真实 uvicorn 进程的 15 步 HTTP 冒烟 |
| `docs/checks/alembic.log` | 上一版 SQLite 回退历史记录：迁移 0001 与表/列/索引实测（SQLiteImpl） |
| `docs/checks/openapi-operations.log` | OpenAPI 6 个 operation 的方法与路径 |
| `docs/checks/openapi-render.log` | Swagger UI 页面标题、渲染出的 operation 数、截图路径 |
| `docs/checks/environment.log` | 解释器与依赖实测版本 |
| `docs/openapi.json` | 导出的 OpenAPI 3.1 文档 |
| `docs/screenshots/openapi-docs.png` | 文档页截图（1440x1123，6 个 operation） |
| `docs/checks/ac-states.log` | 逐条 AC 的期望值与实测值对照 |
| `docs/checks/clean-clone.log` | 全新目录 clone 后建 venv、装依赖、44 用例、迁移与 OpenAPI 导出的退出码 |

## 12. 真实 HTTP 冒烟

先按第 4 节在 PostgreSQL 16 上迁移并把 `CRM_DATABASE_URL` 指向该库，启动 uvicorn；再执行真正的 HTTP 客户端脚本：

```powershell
python scripts/smoke_http.py <base-url>
```

脚本只是 `httpx` 客户端，接口与 service 语义未改动；应用是否连 PG16 完全由 uvicorn 进程的
`CRM_DATABASE_URL` 决定。本次实测（2026-12-19，`docs/checks/http-smoke-pg16.log`）：

- 冒烟前 DB 侧：`select version() -> PostgreSQL 16.16 ...`，`current_schema() -> crm2780_pg16`，
  `alembic_version -> ['0001']`，`companies_row_count -> 0`；
- `python scripts/smoke_http.py <base-url>`：6 个端点成功与失败共 15 步全部 `OK`，末行
  `SMOKE RESULT: all checks passed`，`[exit code: 0]`；
- 冒烟后同一 schema 的 DB 侧：`companies_row_count -> 1`，该行 `staff_size=260`、`health_score=88`、
  `deleted_at=None`、`lifecycle_status=active`（即经由真实 HTTP 创建→更新→删→恢复后的终态）。

脚本会以固定虚构 USCC 创建 1 条记录；在同一 schema 上重跑冒烟前，请先清空 `companies`
（例如用数据库客户端执行 `TRUNCATE TABLE companies`，或重建 schema）。上一版 SQLite 回退的
15 步历史输出见 `docs/checks/http-smoke.log`。

## 13. 数据与保密

仓库内全部企业名、统一社会信用代码、人员 ID 均为虚构；不含客户名称、真实个人信息、
任何密钥或令牌；不引入向境外发送数据的第三方 SDK。Swagger UI 静态资源随仓库分发，
文档页渲染不发起外部请求。

## 14. 已知边界

- IAM 为接口桩，scope 与 org 由网关头传入；真实鉴权在 S2-IAM 合入时替换，对接点见第 9 节。
- 30 天恢复窗口由 freezegun 冻结时间验证，未依赖真实等待。
- 健康分接口的“只允许服务调用方”由 `X-Caller-Type: service` 断言；生产应由网关签发该头。
- 本单验收库为 PostgreSQL 16.16：Alembic 迁移、44 个 pytest 用例与 15 步真实 HTTP 冒烟均在 PostgreSQL 16 上实跑（见第 10–12 节日志）；无连接串时的 SQLite 内存库仅是本地快速回退，不代表验收数据库。本单业务表无向量列，未使用 pgvector。
