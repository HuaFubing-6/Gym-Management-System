# FitPulse 健身房课程预约系统

《Django Web 应用开发》开放式任务 —— 基于 Django 的信息管理系统综合实践。

系统围绕「健身房课程预约」这一真实业务场景，把 **课程分类 / 教练档案 / 课程档案 / 预约记录 / 操作日志** 五类数据串起来：分类给课程归类，教练给课程授课，学员预约课程生成预约记录，所有增删改都走 **弹窗 + Ajax + JSON**，并配有数据看板、ECharts 统计和 Excel 批量导入导出。

- 技术栈：Python 3.9 + Django 4.2（MTV / ORM / migrations）+ MySQL 8 + 原生前端（自写 CSS/JS，不引 Bootstrap）+ ECharts 5（离线）
- 项目代码：`D:\MIN\开放式任务\fitclub`
- 数据库：`gym_booking`（utf8mb4）
- 演示账号（三个角色各一个，密码统一 `123`）：管理员 `盖亚 / 123`（张应聪）、教练 `胡泰华 / 123`（授课：增肌训练营）、学员 `奶龙 / 123`（沈，年卡）；另有 `handong / coach123`（韩东）、`suqing / coach123`（苏晴）两个教练账号，以及 `member`、`wangfang`、`liuyang`、`chenjing`、`zhaolei`、`guxiao` 六个学员账号（密码 `member123`，卡种覆盖月卡/年卡/临时卡/周卡）
- 登录后在右上角头像处点开菜单，可直接「切换账号」到管理员、学员、教练（无需先退出）
- 自动化测试：74 条用例，`python manage.py test gym` 全部通过

## 一、快速启动

```bash
# 1. 建库（MySQL 8）
mysql -uroot -p -e "CREATE DATABASE IF NOT EXISTS gym_booking DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"

# 2. 安装依赖
pip install -r requirements.txt

# 3. 建表
python manage.py migrate

# 4. 初始化演示数据（分类 5、教练 6、课程 10、预约 46，并生成课程封面图）
python init_demo.py

# 5. 启动
python manage.py runserver 127.0.0.1:8000
```

也可以直接双击 `启动系统.bat`（脚本里已固定本机 Python 路径 `D:\MIN\机械学习python\python.exe` 和 8000 端口）。

启动后访问 <http://127.0.0.1:8000/>，未登录会自动跳到登录页 <http://127.0.0.1:8000/login/>。

> 数据库账号写在 `fitclub/settings.py` 的 `DATABASES`：root / 123456 / 127.0.0.1:3306，换了环境只需改这一处。

## 二、任务书 9 大功能对照

| # | 任务要求 | 本项目实现 | 演示入口 |
| --- | --- | --- | --- |
| 1 | 用户认证与访问控制 | 用户名+密码+**PIL 动态图形验证码**（可点击刷新、一次性校验）；Django `authenticate` 登录，密码 PBKDF2 加密存储；Session 保存登录态，`/logout/` 注销；`gym/middleware.py` 认证中间件拦截未登录访问，登录页/验证码/静态/媒体/后台进白名单 | `/login/` |
| 2 | 页面框架与模板工程 | `base.html` 母版 + 各业务子页面继承；顶部导航含系统名、6 个模块入口，其中「课程业务」为下拉菜单；`static/css`、`static/js`、`media` 规范存放并由 `{% static %}`、`MEDIA_URL` 引用 | 任意页面 |
| 3 | 基础数据管理（弹窗+Ajax） | 课程分类、健身教练两个基础模块；列表页 + 同一个弹窗表单完成新增/编辑（Hidden id 区分），删除走确认弹窗 + 异步请求；操作成功后只重拉当前页数据，不整页跳转 | `/category/`、`/coach/` |
| 4 | 列表分页 + 搜索 | 自定义 `Pager` 组件（`gym/utils.py`）：页码窗口「1 2 … 6 7 8 … 20」，首尾页固定、当前页左右各 2 页；搜索框按名称/教练/电话模糊查询，翻页与筛选都保留关键字（前端把 `kw` 一起带上）；全站表单均为 ModelForm；教练入职日期、课程开课日期、预约上课日期用日期选择控件 | `/category/`、`/course/`、`/booking/` |
| 5 | 表单校验与统一响应 | 新增/编辑一律 ModelForm 服务端校验（重名、手机号正则、价格>0、课时 15~180、限员 1~60、日期不晚于今天等）；失败返回 `{"status":false,"error":{"字段":["提示"]}}`，前端 `FP.showErrors()` 把提示渲染到对应输入框下方并标红；全站接口统一 `{status, data, error}`，公共请求逻辑封装在 `static/js/app.js` 的 `FP.request()` | 新增课程时故意留空/填错 |
| 6 | 业务记录与登录用户关联 | 预约记录含 `status` 字段（`choices`：已预约/已签到/已完成/已取消），列表显示中文，取消的记录会在状态下方展示**取消原因**；`BookForm.clean()` 联动校验「已取消必须填原因」，改回其他状态自动清空；批量取消走弹窗强制填原因；新增时 `created_by` 由后端从登录用户自动写入，不由用户选择；预约记录通过外键关联课程（课程再关联分类、教练）；学员登录只看自己登记的记录，管理员看全部 | `/booking/` |
| 7 | 数据统计与可视化 | 独立统计页，`/stats/api/` 用 ORM 聚合（`values + annotate + Count`）返回 JSON：分类课程/预约柱状图、**教练课程量与预约量横向条形图**、近 7/14/30 天预约折线图、状态占比环形图，另加 4 个 KPI；ECharts 本地文件 `static/js/echarts.min.js`，断网可用；柱状图点分类、条形图点教练都能联动到对应课程列表 | `/stats/` |
| 8 | 文件上传与媒体资源 | `MEDIA_ROOT=media/`、`MEDIA_URL=/media/`，DEBUG 下由 `urls.py` 挂载；课程封面 `ImageField`、教练照片 `ImageField` 均随弹窗表单用 `FormData` + Ajax 上传；列表页直接显示缩略图，弹窗内还有本地即时预览 | `/course/` 新增课程时选图 |
| 9 | Excel 批量导入 | `/import/` 上传 xlsx，openpyxl 解析，逐行校验（教练必须已存在、分类不存在自动建、价格/课时/限员/日期格式）；**同名课程自动跳过**；返回成功/跳过/失败数量与逐行错误；提供带填写说明的模板下载 | `/import/` |

## 三、扩展功能

| 扩展 | 说明 |
| --- | --- |
| Excel 导出 | `/export/<kind>/` 导出分类、教练、课程、预约、学员五类数据，表头带深色样式与冻结首行 |
| 角色与权限 | 三种角色权限逐级不同：**管理员**（`is_staff`）可增删改、导入导出、看学员管理与操作日志，看板为全店运营数据；**教练**（`Coach.user` 绑定账号）只看自己名下课程与自己课程的学员预约，并可给自己课程的学员做「签到 / 完成」状态流转，看板与统计按自己收窄，进不了学员管理/导入/日志；**学员**课程可浏览、可登记自己的预约，也能取消自己尚未结束的预约（必须填原因），但预约列表只显示自己登记的记录，首页换成就个人看板（我的预约、待上课、我的卡：卡种 / 有效期 / 剩余天数 / 是否过期），没有「数据洞察」入口（页面与接口均 403）。前端菜单与按钮按角色显隐，后端再校验（写接口 403，越权查询按角色过滤） |
| 多条件组合查询 | 课程支持「关键字 + 分类」组合；预约支持「关键字 + 状态 + 教练」三条件组合，学员预约时可先选教练，课程下拉自动只剩该教练的课 |
| 批量操作 | 预约记录批量签到/完成/取消、批量删除（仅管理员）；批量取消必须先在弹窗里填写原因，写回每条记录 |
| 图表联动 | 点击柱状图柱子跳转到该分类的课程列表 |
| 操作日志 | `OperationLog` 记录操作人、动作、对象、详情、IP、时间，可在「操作日志」页按动作筛选 |
| 首页看板 | 课程/教练/预约/今日新增 KPI，状态分布进度条，热门课程 Top5，最新预约流水 |
| 前端即时校验 | 提交前先在浏览器拦一道：必填为空、手机号格式不对、数字超范围、超长度立刻在字段下方标红并聚焦第一个错误，不发请求；后端 ModelForm 再校验一次，防绕过 |
| 账号切换 | 右上角头像下拉菜单内置「切换账号」：弹窗输入目标账号与密码，后端校验通过后替换 Session（角色、显示名一并切换）并写操作日志；同一账号、密码错误、空字段均被拒绝，当前会话保持不变 |
| 学员管理 | 管理员在「学员管理」页新增学员登录账号（登录名、姓名、手机号、密码、备注），建好即可登录；支持编辑、重置密码（编辑时密码留空即不改）、启用/停用（停用后无法登录）、删除（有预约记录时拒绝删除，避免误删业务数据）；列表带预约数、加入时间、最近登录，可搜索姓名/用户名/手机号并按状态筛选，学员本人访问该页返回 403 |
| 俱乐部动态 | 管理员在「俱乐部动态」页发布公告（标题、正文、可选封面、置顶），弹窗 + Ajax 提交；管理员、教练、学员三种角色都能浏览并点「查看全文」，非管理员没有发布/编辑/删除按钮，接口统一 403 | `/news/` |
| 意见反馈 | 管理员、教练、学员三种角色都能「发表反馈」（类型 / 标题 / 内容 / 联系方式）；学员与教练只看到自己提交的，管理员看到全部并可「回复 / 处理」，回复后自动标记「已处理」；提交接口不限制角色，回复与删除仅管理员 | `/feedback/` |
| 课程状态快捷切换 | 课程列表的「状态」标签可直接点击，管理员点一下即在**开放 / 不开放**之间切换（Ajax + 操作日志），不用打开编辑弹窗；非管理员只能看到静态标签 | `/course/api/toggle/` |
| 学员卡类型 | 全站只有三种账号：管理员、教练、学员；学员再按卡种分**临时卡 / 周卡 / 月卡 / 年卡**四类（默认为月卡），临时卡必须填到期日；列表展示卡种与到期日，过期标红「已过期」；临时卡过期后学员本人不能再新增预约（管理员仍可代为登记），续卡即改到期日 |

## 四、目录结构

```
fitclub/
├── manage.py
├── fitclub/            # 项目配置
│   ├── settings.py     # 数据库、模板、静态、媒体、会话、中间件
│   └── urls.py         # 路由入口 + media 挂载
├── gym/                # 业务应用
│   ├── models.py       # Category / Coach / Course / Booking / OperationLog
│   ├── forms.py        # 4 个 ModelForm（校验规则都在这里）
│   ├── views.py        # 页面视图 + JSON 接口 + 导入导出 + 统计聚合
│   ├── utils.py        # 统一响应 ok/fail、form_errors、Pager、write_log
│   ├── middleware.py   # 登录认证中间件（白名单）
│   ├── captcha.py      # PIL 图形验证码
│   ├── urls.py         # 业务路由
│   └── tests.py        # 27 条自动化验收用例
├── templates/
│   ├── base.html       # 母版：导航、下拉菜单、确认弹窗
│   ├── login.html
│   ├── dashboard.html
│   ├── category.html / coach.html / course.html / booking.html
│   ├── stats.html / import.html / logs.html
│   └── partials/       # 分页组件、通用表单字段
├── static/
│   ├── css/app.css     # 深色运动风，自写样式（未使用 Bootstrap）
│   └── js/app.js       # FP.request / FP.listController / 弹窗 / 分页 / 图片预览
├── media/              # 上传的课程封面、教练照片
├── init_demo.py        # 演示数据初始化（可重复执行）
├── requirements.txt
└── 启动系统.bat
```

## 五、接口约定

所有接口返回同一结构，HTTP 状态码同时表达语义（400 参数错误 / 401 未登录 / 403 无权限 / 404 不存在）：

```json
{"status": true,  "data": {...}, "error": null}
{"status": false, "data": null,  "error": {"name": ["该分类名称已存在，请换一个"]}}
```

| 模块 | 接口 |
| --- | --- |
| 认证 | `POST /login/api/`、`GET /captcha/`、`GET /logout/`、`POST /account/switch/api/` |
| 学员 | `GET /member/`、`GET /member/api/list/`、`/detail/`、`POST /save/`、`/toggle/`、`/delete/` |
| 分类 | `GET /category/api/list/`、`GET /category/api/detail/`、`POST /category/api/save/`、`POST /category/api/delete/` |
| 教练 | `GET /coach/api/list/`、`/detail/`、`POST /save/`、`POST /delete/` |
| 课程 | `GET /course/api/list/`、`/detail/`、`POST /save/`、`POST /delete/` |
| 预约 | `GET /booking/api/list/`、`/detail/`、`POST /save/`、`/delete/`、`/batch-status/`、`/batch-delete/` |
| 统计 | `GET /stats/api/?days=14` |
| 导入导出 | `POST /import/api/upload/`、`GET /import/template/`、`GET /export/<kind>/` |

Ajax 请求统一带 `X-Requested-With: XMLHttpRequest` 与 `X-CSRFToken`（`app.js` 从 cookie 读取），未登录时接口返回 `need_login: true`，前端提示后跳转登录页。

## 六、自测

```bash
python manage.py test gym -v 2
```

覆盖：未登录跳转、Ajax 401、验证码接口与一次性校验、密码哈希、注销、9 个页面渲染、分类/教练/课程增改删、字段级错误 JSON、保护性外键删除失败、学员越权 403、分页省略号、搜索保留、预约自动登记人、状态中文、学员数据隔离、批量状态、取消原因必填与自动清空、批量取消原因校验、手机号校验、图片上传与列表预览、统计聚合数值（含教练维度）、教练账号（只看自己课程、只看自己学员、只能签到/完成、不能登记与编辑、无管理页）、账号切换（切到学员后写操作被拒、切回管理员、密码错误保留原会话、同账号与空字段被拒）、学员管理（新增账号可登录、学员列表导出、重名/弱密码被拦、学员无权限、编辑资料与重置密码、停用后无法登录、卡种与到期日、周卡显示、教练账号不进学员列表、学员看板为个人视角、学员看数据洞察被拒、预约按教练筛选、课程与教练不匹配被拒、教练签到与完成、教练跨教练操作被拒、学员取消自己的预约、无原因取消被拒、学员取消他人被拒、管理员切换课程开放状态、学员切换被拒、管理员发布动态、正文过短被拒、三角色都能看动态、学员发布/删除/编辑动态被拒、学员与教练都能提交反馈、正文过短被拒、学员只看自己的反馈、管理员回复后自动已处理、学员回复与删除被拒、学员看板显示剩余天数、过期显示已过期天数、无到期日显示长期有效、过期临时卡拦截预约）、Excel 导入重复跳过与逐行报错、模板下载、导出内容。当前结果：**74 passed**。

## 七、常见问题

1. **`Unknown database 'gym_booking'`**：先执行第一节第 1 步建库，再 `migrate`。
2. **`1045 Access denied`**：改 `fitclub/settings.py` 里的 `PASSWORD`。
3. **图片不显示**：确认 `runserver` 处于 DEBUG，且 `media/` 下有对应文件；换机器后 media 目录需一起拷走。
4. **端口被占用**：`python manage.py runserver 127.0.0.1:8002` 换端口。
5. **验证码看不清**：点图片刷新（`/captcha/?t=时间戳`），验证码一次性有效。
