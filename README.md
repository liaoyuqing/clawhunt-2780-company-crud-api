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
| 数据库 | SQLite（测试）/ PostgreSQL 16（生产） | 测试用内存库；生产 DSN 由环境变量注入 |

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
scripts/                      OpenAPI 导出、截图、真实 HTTP 冒烟、schema 检查
tests/                        44 个接口测试（pytest + httpx）
docs/checks/                  实测日志；docs/screenshots/ 文档截图
static/swagger/               本地 Swagger UI 资源（5.17.14，Apache-2.0）
```

## 3. 安装

```powershell
python -m pip install -r requirements-dev.txt
```

实测 Python 3.11.9 下依赖均可安装；若依赖已存在，pip 输出全部为 `Requirement already satisfied`。

## 4. 运行

默认数据库是当前目录下的 SQLite 文件，无需外部服务。

```powershell
python -m alembic upgrade head
python -m uvicorn app.main:app --port 8000
```

预期输出：

```
INFO  [alembic.runtime.migration] Running upgrade  -> 0001, create companies table ...
INFO:     Uvicorn running on the configured port
INFO:     Application startup complete.
```

启动后访问 8000 端口的 `/docs` 查看 OpenAPI 文档（Swagger UI 资源随仓库分发，不依赖公网 CDN）。

环境变量：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `CRM_DATABASE_URL` | `sqlite+pysqlite:///./crm_companies.db` | SQLAlchemy DSN；生产填 PostgreSQL 16 的 DSN |
| `CRM_API_TITLE` | `Membership Space CRM - Company API` | OpenAPI 标题 |

PostgreSQL 16 示例（口令只从环境变量读取，不入库）：

```powershell
$env:CRM_DATABASE_URL = "postgresql+psycopg://<user>:<password>@<host>:5432/<database>"
python -m alembic upgrade head
```

迁移 0001 使用 `postgresql_where` 建部分唯一索引（`deleted_at IS NULL`），在本机 SQLite 上同样生效；
本单验收不要求 PostgreSQL 语义，测试与冒烟均使用 SQLite。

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

迁移命令：`python -m alembic upgrade head`。实测输出见 `docs/checks/alembic.log`，
其中 `required_columns_missing=[]` 由 `scripts/check_schema.py` 对迁移后的库实测。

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

```powershell
python -m pytest tests -v --cov=app.crm.api.companies --cov=app.crm.services.company_service --cov-report=term-missing --cov-fail-under=80
```

实测（2026-12-13，Python 3.11.9）：

```
44 passed in 7.98s

Name                                  Stmts   Miss  Cover
app\crm\api\companies.py                 41      0   100%
app\crm\services\company_service.py     102     15    85%
TOTAL                                   143     15    90%
Required test coverage of 80% reached. Total coverage: 89.51%
[exit code: 0]
```

router 与 service 两个文件均不低于 80%（100% / 85%）。service 未覆盖的 15 行是三处
`IntegrityError` 兜底分支（并发写入触发唯一约束时的回滚），正常路径由查重前置检查覆盖。

## 11. 证据清单

| 文件 | 内容 |
| --- | --- |
| `docs/checks/pytest.log` | 44 个用例逐条结果、覆盖率表、退出码 |
| `docs/checks/http-smoke.log` | 对真实 uvicorn 进程的 15 步 HTTP 冒烟（含 6 端点成功与失败） |
| `docs/checks/alembic.log` | 迁移 0001 执行与迁移后表/列/索引实测 |
| `docs/checks/openapi-operations.log` | OpenAPI 6 个 operation 的方法与路径 |
| `docs/checks/openapi-render.log` | Swagger UI 页面标题、渲染出的 operation 数、截图路径 |
| `docs/checks/environment.log` | 解释器与依赖实测版本 |
| `docs/openapi.json` | 导出的 OpenAPI 3.1 文档 |
| `docs/screenshots/openapi-docs.png` | 文档页截图（1440x1123，6 个 operation） |
| `docs/checks/ac-states.log` | 逐条 AC 的期望值与实测值对照 |
| `docs/checks/clean-clone.log` | 全新目录 clone 后建 venv、装依赖、44 用例、迁移与 OpenAPI 导出的退出码 |

## 12. 真实 HTTP 冒烟

先按第 4 节启动服务，再执行：

```powershell
python scripts/smoke_http.py <base-url>
```

脚本覆盖 6 个端点的成功与失败共 15 步，任何一步状态码或错误码不符即以非 0 退出；
实测输出 15 行 `OK` 与 `SMOKE RESULT: all checks passed`，见 `docs/checks/http-smoke.log`。

## 13. 数据与保密

仓库内全部企业名、统一社会信用代码、人员 ID 均为虚构；不含客户名称、真实个人信息、
任何密钥或令牌；不引入向境外发送数据的第三方 SDK。Swagger UI 静态资源随仓库分发，
文档页渲染不发起外部请求。

## 14. 已知边界

- IAM 为接口桩，scope 与 org 由网关头传入；真实鉴权在 S2-IAM 合入时替换，对接点见第 9 节。
- 30 天恢复窗口由 freezegun 冻结时间验证，未依赖真实等待。
- 健康分接口的“只允许服务调用方”由 `X-Caller-Type: service` 断言；生产应由网关签发该头。
- 测试与冒烟使用 SQLite；PostgreSQL 16 的连接与迁移配置已提供，但不在本单 AC 的实测范围内。
