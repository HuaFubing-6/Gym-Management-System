from django.urls import path

from . import views

urlpatterns = [
    # 首页看板
    path('', views.dashboard, name='dashboard'),

    # 认证
    path('login/', views.login_page, name='login'),
    path('login/api/', views.login_api, name='login_api'),
    path('captcha/', views.captcha_image, name='captcha'),
    path('logout/', views.logout_view, name='logout'),
    path('account/switch/api/', views.switch_account_api),

    # 课程分类
    path('category/', views.category_page, name='category_page'),
    path('category/api/list/', views.category_api_list),
    path('category/api/detail/', views.category_api_detail),
    path('category/api/save/', views.category_api_save),
    path('category/api/delete/', views.category_api_delete),

    # 健身教练
    path('coach/', views.coach_page, name='coach_page'),
    path('coach/api/list/', views.coach_api_list),
    path('coach/api/detail/', views.coach_api_detail),
    path('coach/api/save/', views.coach_api_save),
    path('coach/api/delete/', views.coach_api_delete),

    # 课程档案
    path('course/', views.course_page, name='course_page'),
    path('course/api/list/', views.course_api_list),
    path('course/api/detail/', views.course_api_detail),
    path('course/api/save/', views.course_api_save),
    path('course/api/delete/', views.course_api_delete),
    path('course/api/toggle/', views.course_api_toggle),

    # 预约记录
    path('booking/', views.booking_page, name='booking_page'),
    path('booking/api/list/', views.booking_api_list),
    path('booking/api/detail/', views.booking_api_detail),
    path('booking/api/save/', views.booking_api_save),
    path('booking/api/delete/', views.booking_api_delete),
    path('booking/api/status/', views.booking_api_status),
    path('booking/api/batch-status/', views.booking_api_batch_status),
    path('booking/api/batch-delete/', views.booking_api_batch_delete),

    # 俱乐部动态（管理员发布，全员可见）
    path('news/', views.news_page, name='news_page'),
    path('news/api/list/', views.news_api_list),
    path('news/api/detail/', views.news_api_detail),
    path('news/api/save/', views.news_api_save),
    path('news/api/delete/', views.news_api_delete),

    # 意见反馈（三种角色都能提交，管理员处理）
    path('feedback/', views.feedback_page, name='feedback_page'),
    path('feedback/api/list/', views.feedback_api_list),
    path('feedback/api/detail/', views.feedback_api_detail),
    path('feedback/api/save/', views.feedback_api_save),
    path('feedback/api/reply/', views.feedback_api_reply),
    path('feedback/api/delete/', views.feedback_api_delete),

    # 统计图表
    path('stats/', views.stats_page, name='stats_page'),
    path('stats/api/', views.stats_api),

    # Excel 导入 / 导出
    path('import/', views.import_page, name='import_page'),
    path('import/api/upload/', views.import_courses),
    path('import/template/', views.import_template),
    path('export/<str:kind>/', views.export_excel),

    # 会员管理（扩展功能，仅管理员）
    path('member/', views.member_page, name='member_page'),
    path('member/api/list/', views.member_api_list),
    path('member/api/detail/', views.member_api_detail),
    path('member/api/save/', views.member_api_save),
    path('member/api/toggle/', views.member_api_toggle),
    path('member/api/delete/', views.member_api_delete),

    # 操作日志
    path('logs/', views.log_page, name='log_page'),
]
