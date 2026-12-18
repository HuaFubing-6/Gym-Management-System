# FitPulse 健身房管理系统

基于 **Django 4.2 + MySQL 8** 的健身房课程预约与运营管理系统（《Django Web 应用开发》课程综合实践项目）。

系统围绕「健身房课程预约」这一真实业务场景，把 **课程分类 / 教练档案 / 课程档案 / 预约记录 / 操作日志** 五类数据串起来：分类给课程归类，教练给课程授课，学员预约课程生成预约记录。所有增删改都走 **弹窗 + Ajax + JSON**，并配有数据看板、ECharts 统计图表和 Excel 批量导入导出，支持 **管理员 / 教练 / 学员** 三种角色。

- **技术栈**：Python 3.9+ / Django 4.2（MTV + ORM + Migrations）/ MySQL 8 / 原生前端（自写 CSS、JS，不依赖 Bootstrap）/ ECharts 5（本地离线文件，断网可用）
- **数据库**：`gym_booking`（utf8mb4）
- **自动化测试**：74 条用例，`python manage.py test gym` 全部通过

## 演示截图

| 登录页 | 首页看板 |
| --- | --- |
| ![登录页](fitclub/演示截图/01-登录页.png) | ![首页看板](fitclub/演示截图/02-首页看板.png) |
| **课程档案** | **新增课程弹窗** |
| ![课程档案列表](fitclub/演示截图/03-课程档案列表.png) | ![新增课程弹窗](fitclub/演示截图/04-新增课程弹窗.png) |
| **教练团队** | **预约管理** |
| ![教练团队](fitclub/演示截图/05-教练团队.png) | ![预约管理](fitclub/演示截图/06-预约管理.png) |
| **数据统计** | **批量导入** |
| ![数据统计](fitclub/演示截图/07-数据统计.png) | ![批量导入](fitclub/演示截图/08-批量导入.png) |
| **操作日志** | **取消预约原因** |
| ![操作日志](fitclub/演示截图/09-操作日志.png) | ![取消原因](fitclub/演示截图/10-取消原因.png) |
| **学员管理** | **学员剩余天数** |
| ![学员管理](fitclub/演示截图/13-学员管理.png) | ![学员剩余天数](fitclub/演示截图/18-学员剩余天数.png) |
| **俱乐部动态** | **意见反馈** |
| ![俱乐部动态](fitclub/演示截图/16-俱乐部动态.png) | ![意见反馈](fitclub/演示截图/17-意见反馈.png) |
| **账号切换** | **课程状态快捷切换** |
| ![账号切换弹窗](fitclub/演示截图/11-账号切换弹窗.png) | ![课程状态切换](fitclub/演示截图/15-课程状态切换.png) |

## 功能特性

### 核心功能

| 模块 | 说明 |
| --- | --- |
| 用户认证与访问控制 | 用户名 + 密码 + **PIL 动态图形验证码**（可点击刷新、一次性校验）；Django `authenticate` 登录，密码 PBKDF2 加密存储；Session 保存登录态；`gym/middleware.py` 认证中间件拦截未登录访问（登录页 / 验证码 / 静态 / 媒体 / 后台在白名单内） |
| 页面框架与模板工程 | `base.html` 母版 + 各业务子页面继承；顶部导航含系统名与 6 个模块入口（「课程业务」为下拉菜单）；`static/`、`media/` 规范存放并由 `{% static %}`、`MEDIA_URL` 引用 |
| 基础数据管理 | 课程分类、健身教练两个基础模块：列表页 + 弹窗表单完成新增 / 编辑，删除走确认弹窗 + 异步请求，操作成功后只重拉当前页数据 |
| 列表分页 + 搜索 | 自定义 `Pager` 组件（`gym/utils.py`）：页码窗口「1 2 … 6 7 8 … 20」；搜索框按名称 / 教练 / 电话模糊查询，翻页与筛选保留关键字；全站表单均为 ModelForm |
| 表单校验与统一响应 | ModelForm 服务端校验（重名、手机号正则、价格 > 0、课时 15~180、限员 1~60、日期不晚于今天等）；失败返回 `{"status": false, "error": {"字段": ["提示"]}}`，前端 `FP.showErrors()` 在对应输入框下方标红提示；全站接口统一 `{status, data, error}` |
| 业务记录与登录用户关联 | 预约记录含 `status`（已预约 / 已签到 / 已完成 / 已取消），取消的记录展示取消原因；`created_by` 由后端从登录用户自动写入；预约记录通过外键关联课程（课程再关联分类、教练）；学员只看自己登记的记录，管理员看全部 |
| 数据统计与可视化 | 独立统计页，`/stats/api/` 用 ORM 聚合（`values + annotate + Count`）返回 JSON：分类课程 / 预约柱状图、教练课程量与预约量横向条形图、近 7 / 14 / 30 天预约折线图、状态占比环形图 + 4 个 KPI；点击柱状图、条形图可联动跳转 |
| 文件上传与媒体资源 | 课程封面、教练照片通过 `ImageField` + `FormData` + Ajax 上传，列表显示缩略图，弹窗内即时预览 |
| Excel 批量导入 | `/import/` 上传 xlsx，openpyxl 解析并逐行校验（教练必须存在、分类不存在自动建、价格 / 课时 / 限员 / 日期格式）；同名课程自动跳过；返回成功 / 跳过 / 失败数量与逐行错误；提供带填写说明的模板下载 |

### 扩展功能

| 扩展 | 说明 |
| --- | --- |
| Excel 导出 | `/export/<kind>/` 导出分类、教练、课程、预约、学员五类数据，表头样式 + 冻结首行 |
| 角色与权限 | **管理员**（`is_staff`）：增删改、导入导出、学员管理、操作日志，看板为全店数据；**教练**（`Coach.user` 绑定账号）：只看自己名下课程与学员预约，可给自己的学员做「签到 / 完成」状态流转，看板与统计按自己收窄；**学员**：浏览课程、登记自己的预约、取消自己尚未结束的预约（必须填原因），首页为个人看板（我的预约、待上课、我的卡），无「数据洞察」入口（页面与接口均 403）。前端菜单与按钮按角色显隐，后端再校验（写接口 403，越权查询按角色过滤） |
| 多条件组合查询 | 课程支持「关键字 + 分类」；预约支持「关键字 + 状态 + 教练」三条件组合；学员预约时可先选教练，课程下拉自动只剩该教练的课 |
| 批量操作 | 预约记录批量签到 / 完成 / 取消、批量删除（仅管理员）；批量取消必须在弹窗中填写原因 |
| 图表联动 | 点击柱状图柱子跳转到该分类的课程列表 |
| 操作日志 | `OperationLog` 记录操作人、动作、对象、详情、IP、时间，可在「操作日志」页按动作筛选 |
| 首页看板 | 课程 / 教练 / 预约 / 今日新增 KPI，状态分布进度条，热门课程 Top5，最新预约流水 |
| 前端即时校验 | 提交前先在浏览器拦截一道（必填为空、手机号格式、数字超范围、超长度），字段下方标红并聚焦第一个错误；后端 ModelForm 再校验一次 |
| 账号切换 | 右上角头像下拉菜单内置「切换账号」：弹窗输入目标账号与密码，后端校验通过后替换 Session 并写操作日志；同一账号、密码错误、空字段均被拒绝，当前会话保持不变 |
| 学员管理 | 管理员在「学员管理」页新增学员登录账号，支持编辑、重置密码、启用 / 停用、删除（有预约记录时拒绝删除）；列表带预约数、加入时间、最近登录，可搜索并按状态筛选；学员本人访问返回 403 |
| 俱乐部动态 | 管理员发布公告（标题、正文、可选封面、置顶），弹窗 + Ajax 提交；三角色均可浏览全文，非管理员没有发布 / 编辑 / 删除按钮，接口统一 403 |
| 意见反馈 | 三角色均可提交反馈（类型 / 标题 / 内容 / 联系方式）；学员与教练只看到自己的，管理员看到全部并可「回复 / 处理」，回复后自动标记「已处理」；回复与删除仅管理员 |
| 课程状态快捷切换 | 课程列表的「状态」标签可直接点击，管理员点一下即在「开放 / 不开放」间切换（Ajax + 操作日志）；非管理员只能看到静态标签 |
| 学员卡类型 | 学员按卡种分**临时卡 / 周卡 / 月卡 / 年卡**（默认月卡），临时卡必须填到期日；列表展示卡种与到期日，过期标红「已过期」；临时卡过期后学员本人不能再新增预约，续卡即改到期日 |

## 快速开始

### 环境要求

- Python 3.9+（依赖见 `fitclub/requirements.txt`：Django 4.2、PyMySQL、openpyxl、Pillow）
- MySQL 8（字符集 utf8mb4）

### 启动步骤

```bash
# 1. 进入项目目录
cd fitclub

# 2. 建库（MySQL 8）
mysql -uroot -p -e "CREATE DATABASE IF NOT EXISTS gym_booking DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"

# 3. 安装依赖
pip install -r requirements.txt

# 4. 按本机环境修改 fitclub/settings.py 中的 DATABASES（默认 root / 123456 / 127.0.0.1:3306）

# 5. 建表
python manage.py migrate

# 6. 初始化演示数据（分类 5、教练 6、课程 10、预约 46，并生成课程封面图），可重复执行
python init_demo.py

# 7. 启动
python manage.py runserver 127.0.0.1:8000
```

Windows 下也可以双击 `fitclub/启动系统.bat`（如本机 Python 路径不同，请修改 bat 里的路径）。

启动后访问 <http://127.0.0.1:8000/>，未登录会自动跳到登录页 <http://127.0.0.1:8000/login/>。

### 演示账号

| 角色 | 账号 | 密码 | 说明 |
| --- | --- | --- | --- |
| 管理员 | `盖亚` | `123` | 全店运营数据与全部管理权限 |
| 教练 | `胡泰华` | `123` | 授课：增肌训练营 |
| 学员 | `奶龙` | `123` | 年卡学员 |

另有 `handong`、`suqing` 两个教练账号（密码 `coach123`），以及 `member`、`wangfang`、`liuyang`、`chenjing`、`zhaolei`、`guxiao` 六个学员账号（密码 `member123`，卡种覆盖月卡 / 年卡 / 临时卡 / 周卡）。

登录后点击右上角头像可「切换账号」到管理员、学员、教练，无需先退出。

## 目录结构

```
健身房管理系统/
└── fitclub/
    ├── manage.py
    ├── fitclub/              # 项目配置
    │   ├── settings.py       # 数据库、模板、静态、媒体、会话、中间件
    │   ├── urls.py           # 路由入口 + media 挂载
    │   ├── wsgi.py
    │   └── asgi.py
    ├── gym/                  # 业务应用
    │   ├── models.py         # Category / Coach / Course / Booking / MemberProfile / OperationLog / ClubNews / Feedback
    │   ├── forms.py          # ModelForm 校验规则
    │   ├── views.py          # 页面视图 + JSON 接口 + 导入导出 + 统计聚合
    │   ├── utils.py          # 统一响应 ok/fail、form_errors、Pager、write_log
    │   ├── middleware.py     # 登录认证中间件（白名单）
    │   ├── captcha.py        # PIL 图形验证码
    │   ├── urls.py           # 业务路由
    │   ├── migrations/       # 数据库迁移脚本
    │   └── tests.py          # 74 条自动化验收用例
    ├── templates/
    │   ├── base.html         # 母版：导航、下拉菜单、确认弹窗
    │   ├── login.html / dashboard.html
    │   ├── category.html / coach.html / course.html / booking.html
    │   ├── stats.html / import.html / logs.html
    │   ├── member.html / news.html / feedback.html / no_permission.html
    │   └── partials/         # 分页组件、通用表单字段
    ├── static/
    │   ├── css/app.css       # 深色运动风自写样式
    │   ├── js/app.js         # FP.request / FP.listController / 弹窗 / 分页 / 图片预览
    │   └── js/echarts.min.js # ECharts 5 离线文件
    ├── media/                # 上传的课程封面、教练照片
    ├── 演示截图/              # README 与演示用截图
    ├── init_demo.py          # 演示数据初始化（可重复执行）
    ├── requirements.txt
    ├── 答辩要点.md
    ├── README.md             # 任务书逐条实现说明（详细版）
    └── 启动系统.bat
```

## 接口约定

所有接口返回统一结构，HTTP 状态码同时表达语义（400 参数错误 / 401 未登录 / 403 无权限 / 404 不存在）：

```json
{"status": true,  "data": {...}, "error": null}
{"status": false, "data": null,  "error": {"name": ["该分类名称已存在，请换一个"]}}
```

| 模块 | 主要接口 |
| --- | --- |
| 认证 | `POST /login/api/`、`GET /captcha/`、`GET /logout/`、`POST /account/switch/api/` |
| 学员 | `GET /member/`、`/member/api/list/`、`/detail/`、`POST /save/`、`/toggle/`、`/delete/` |
| 分类 | `GET /category/api/list/`、`/detail/`、`POST /category/api/save/`、`POST /category/api/delete/` |
| 教练 | `GET /coach/api/list/`、`/detail/`、`POST /save/`、`POST /delete/` |
| 课程 | `GET /course/api/list/`、`/detail/`、`POST /save/`、`POST /delete/`、`POST /toggle/` |
| 预约 | `GET /booking/api/list/`、`/detail/`、`POST /save/`、`/delete/`、`/batch-status/`、`/batch-delete/` |
| 动态 / 反馈 | `/news/api/*`、`/feedback/api/*`（列表、详情、保存、回复、删除） |
| 统计 | `GET /stats/api/?days=14` |
| 导入导出 | `POST /import/api/upload/`、`GET /import/template/`、`GET /export/<kind>/` |

Ajax 请求统一带 `X-Requested-With: XMLHttpRequest` 与 `X-CSRFToken`（`app.js` 从 cookie 读取），未登录时接口返回 `need_login: true`，前端提示后跳转登录页。

## 自动化测试

```bash
python manage.py test gym -v 2
```

覆盖认证、验证码、分页搜索、增删改查、字段级错误、三角色权限隔离、预约状态流转、账号切换、学员管理、俱乐部动态、意见反馈、统计聚合、Excel 导入导出等共 **74 条**用例，当前全部通过。

## 常见问题

1. **`Unknown database 'gym_booking'`**：先执行「快速开始」第 2 步建库，再 `migrate`。
2. **`1045 Access denied`**：修改 `fitclub/fitclub/settings.py` 中的 `PASSWORD`。
3. **图片不显示**：确认 `runserver` 处于 DEBUG 模式，且 `media/` 下有对应文件。
4. **端口被占用**：`python manage.py runserver 127.0.0.1:8002` 换端口。
5. **验证码看不清**：点图片刷新（`/captcha/?t=时间戳`），验证码一次性有效。

> 说明：`settings.py` 中的数据库密码与 `SECRET_KEY` 仅用于本地课程演示环境，部署到生产环境前请改为环境变量并关闭 `DEBUG`。