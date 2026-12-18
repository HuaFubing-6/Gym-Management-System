"""
数据模型（MTV 中的 Model 层）
业务：健身房课程预约系统
表：课程分类 Category、健身教练 Coach、课程 Course、预约记录 Booking、操作日志 OperationLog
"""
from django.contrib.auth.models import User
from django.db import models


class Category(models.Model):
    """课程分类：瑜伽、力量、有氧……"""
    name = models.CharField('分类名称', max_length=30, unique=True)
    icon = models.CharField('图标', max_length=8, default='🏋')
    sort = models.PositiveIntegerField('排序号', default=0, help_text='数字越小越靠前')
    remark = models.CharField('备注', max_length=80, blank=True, default='')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        db_table = 'gym_category'
        ordering = ['sort', 'id']
        verbose_name = '课程分类'
        verbose_name_plural = '课程分类'

    def __str__(self):
        return self.name


class Coach(models.Model):
    """健身教练档案"""
    LEVEL_CHOICES = [
        ('senior', '高级教练'),
        ('middle', '中级教练'),
        ('junior', '初级教练'),
    ]
    name = models.CharField('教练姓名', max_length=20, unique=True)
    phone = models.CharField('联系电话', max_length=11)
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name='coaches', verbose_name='擅长分类')
    level = models.CharField('职级', max_length=10, choices=LEVEL_CHOICES, default='middle')
    specialty = models.CharField('专长项目', max_length=60, blank=True, default='')
    hire_date = models.DateField('入职日期')
    avatar = models.ImageField('教练照片', upload_to='coach/%Y%m/', blank=True, null=True)
    intro = models.TextField('个人简介', blank=True, default='')
    is_active = models.BooleanField('在职', default=True)
    user = models.OneToOneField(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='coach_profile', verbose_name='登录账号',
        help_text='给教练开登录账号后，他只能看到自己的课程和学员预约')
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        db_table = 'gym_coach'
        ordering = ['-id']
        verbose_name = '健身教练'
        verbose_name_plural = '健身教练'

    def __str__(self):
        return self.name


class Course(models.Model):
    """课程档案（业务主表）"""
    name = models.CharField('课程名称', max_length=40, unique=True)
    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name='courses', verbose_name='课程分类')
    coach = models.ForeignKey(
        Coach, on_delete=models.PROTECT, related_name='courses', verbose_name='授课教练')
    price = models.DecimalField('单次价格(元)', max_digits=8, decimal_places=2, default=0)
    duration = models.PositiveIntegerField('单课时长(分钟)', default=60)
    capacity = models.PositiveIntegerField('每场限员', default=20)
    start_date = models.DateField('开课日期')
    cover = models.ImageField('课程封面', upload_to='course/%Y%m/', blank=True, null=True)
    description = models.TextField('课程介绍', blank=True, default='')
    is_active = models.BooleanField('开放预约', default=True)
    created_at = models.DateTimeField('创建时间', auto_now_add=True)

    class Meta:
        db_table = 'gym_course'
        ordering = ['-id']
        verbose_name = '课程'
        verbose_name_plural = '课程'

    def __str__(self):
        return self.name


class Booking(models.Model):
    """预约记录：关联课程 + 自动关联登录用户"""
    STATUS_CHOICES = [
        ('booked', '已预约'),
        ('checked', '已签到'),
        ('finished', '已完成'),
        ('cancelled', '已取消'),
    ]
    course = models.ForeignKey(
        Course, on_delete=models.CASCADE, related_name='bookings', verbose_name='预约课程')
    member_name = models.CharField('会员姓名', max_length=20)
    member_phone = models.CharField('会员电话', max_length=11)
    booking_date = models.DateField('上课日期')
    status = models.CharField('预约状态', max_length=10, choices=STATUS_CHOICES, default='booked')
    cancel_reason = models.CharField('取消原因', max_length=100, blank=True, default='')
    note = models.CharField('备注', max_length=100, blank=True, default='')
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='bookings', verbose_name='登记人')
    created_at = models.DateTimeField('登记时间', auto_now_add=True)

    class Meta:
        db_table = 'gym_booking'
        ordering = ['-id']
        verbose_name = '预约记录'
        verbose_name_plural = '预约记录'

    def __str__(self):
        return f'{self.member_name} - {self.course.name}'


class MemberProfile(models.Model):
    """会员档案：与登录账号一对一，补充手机号、备注等运营信息"""
    CARD_CHOICES = [
        ('temp', '临时卡'),
        ('week', '周卡'),
        ('month', '月卡'),
        ('annual', '年卡'),
    ]
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name='profile', verbose_name='登录账号')
    phone = models.CharField('手机号', max_length=11, blank=True, default='')
    remark = models.CharField('备注', max_length=80, blank=True, default='')
    card_type = models.CharField('学员卡类型', max_length=10, choices=CARD_CHOICES, default='month')
    expire_date = models.DateField('到期日期', null=True, blank=True)
    created_at = models.DateTimeField('加入时间', auto_now_add=True)

    class Meta:
        db_table = 'gym_member_profile'
        verbose_name = '会员档案'
        verbose_name_plural = '会员档案'

    def __str__(self):
        return f'{self.user.username}（{self.user.first_name or "会员"}）'


class OperationLog(models.Model):
    """操作日志（扩展功能）"""
    ACTION_CHOICES = [
        ('create', '新增'),
        ('update', '修改'),
        ('delete', '删除'),
        ('import', '导入'),
        ('login', '登录'),
    ]
    username = models.CharField('操作人', max_length=30)
    action = models.CharField('动作', max_length=10, choices=ACTION_CHOICES)
    target = models.CharField('对象', max_length=60)
    detail = models.CharField('详情', max_length=200, blank=True, default='')
    ip = models.GenericIPAddressField('IP', null=True, blank=True)
    created_at = models.DateTimeField('操作时间', auto_now_add=True)

    class Meta:
        db_table = 'gym_operation_log'
        ordering = ['-id']
        verbose_name = '操作日志'
        verbose_name_plural = '操作日志'

class ClubNews(models.Model):
    """俱乐部动态：管理员发布，三种角色都能在「俱乐部动态」页看到"""
    title = models.CharField('标题', max_length=60)
    content = models.TextField('正文')
    cover = models.ImageField('封面图', upload_to='news/%Y%m', null=True, blank=True)
    is_pinned = models.BooleanField('置顶', default=False)
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='news_posts', verbose_name='发布人')
    created_at = models.DateTimeField('发布时间', auto_now_add=True)

    class Meta:
        db_table = 'gym_club_news'
        ordering = ['-is_pinned', '-id']
        verbose_name = '俱乐部动态'
        verbose_name_plural = '俱乐部动态'

    def __str__(self):
        return self.title

class Feedback(models.Model):
    """意见反馈：管理员、教练、学员都可以提交；管理员统一查看并回复处理"""
    TYPE_CHOICES = [
        ('course', '课程建议'),
        ('coach', '教练反馈'),
        ('facility', '场馆设施'),
        ('other', '其他'),
    ]
    STATUS_CHOICES = [
        ('pending', '待处理'),
        ('resolved', '已处理'),
    ]
    type = models.CharField('反馈类型', max_length=10, choices=TYPE_CHOICES, default='other')
    title = models.CharField('标题', max_length=60)
    content = models.TextField('具体内容')
    contact = models.CharField('联系方式', max_length=30, blank=True, default='')
    status = models.CharField('处理状态', max_length=10, choices=STATUS_CHOICES, default='pending')
    reply = models.CharField('管理员回复', max_length=200, blank=True, default='')
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='feedbacks', verbose_name='提交人')
    created_at = models.DateTimeField('提交时间', auto_now_add=True)

    class Meta:
        db_table = 'gym_feedback'
        ordering = ['-id']
        verbose_name = '意见反馈'
        verbose_name_plural = '意见反馈'

    def __str__(self):
        return f'{self.title}（{self.get_type_display()}）'
