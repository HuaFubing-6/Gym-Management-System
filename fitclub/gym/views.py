"""
视图层（MTV 中的 View）：页面渲染 + 统一 JSON 接口
约定响应结构：{"status": true/false, "data": ..., "error": ...}
"""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
import json
from urllib.parse import quote

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.db.models import Count, Q
from django.db.models.deletion import ProtectedError
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .captcha import gen_code, make_captcha_image
from .forms import BookingForm, CategoryForm, CoachForm, CourseForm, FeedbackForm, MemberForm, NewsForm
from .models import Booking, Category, ClubNews, Coach, Course, Feedback, MemberProfile, OperationLog
from .utils import Pager, fail, form_errors, ok, write_log


# ============================ 权限小工具 ============================
def is_manager(user):
    """管理员（is_staff）拥有全部增删改/导入导出权限"""
    return bool(user.is_authenticated and (user.is_staff or user.is_superuser))


def coach_of(user):
    """教练账号对应的教练档案；管理员 / 普通会员返回 None"""
    if not user.is_authenticated or is_manager(user):
        return None
    return getattr(user, 'coach_profile', None)


def role_of(user):
    if is_manager(user):
        return 'manager'
    return 'coach' if coach_of(user) else 'member'


def manager_required(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not is_manager(request.user):
            return fail('当前账号无此操作权限（需管理员）', 403)
        return view_func(request, *args, **kwargs)
    return wrapper


# ============================ 序列化 ============================
def _url(image_field):
    return image_field.url if image_field else ''


def category_row(obj):
    return {
        'id': obj.id, 'name': obj.name, 'icon': obj.icon, 'sort': obj.sort,
        'remark': obj.remark, 'created_at': obj.created_at.strftime('%Y-%m-%d %H:%M'),
        'course_count': getattr(obj, 'course_count', 0),
    }


def coach_row(obj):
    return {
        'id': obj.id, 'name': obj.name, 'phone': obj.phone,
        'category': obj.category_id, 'category_name': obj.category.name,
        'level': obj.level, 'level_display': obj.get_level_display(),
        'specialty': obj.specialty, 'hire_date': obj.hire_date.isoformat(),
        'avatar': _url(obj.avatar), 'intro': obj.intro, 'is_active': obj.is_active,
    }


def course_row(obj):
    return {
        'id': obj.id, 'name': obj.name,
        'category': obj.category_id, 'category_name': obj.category.name,
        'coach': obj.coach_id, 'coach_name': obj.coach.name,
        'price': str(obj.price), 'duration': obj.duration, 'capacity': obj.capacity,
        'start_date': obj.start_date.isoformat(), 'cover': _url(obj.cover),
        'description': obj.description, 'is_active': obj.is_active,
        'booking_count': getattr(obj, 'booking_count', 0),
    }


def booking_row(obj):
    return {
        'id': obj.id, 'course': obj.course_id, 'course_name': obj.course.name,
        'coach': obj.course.coach_id, 'coach_name': obj.course.coach.name,
        'member_name': obj.member_name, 'member_phone': obj.member_phone,
        'booking_date': obj.booking_date.isoformat(),
        'status': obj.status, 'status_display': obj.get_status_display(),
        'cancel_reason': obj.cancel_reason,
        'note': obj.note, 'created_by': obj.created_by.username if obj.created_by else '-',
        'created_at': obj.created_at.strftime('%Y-%m-%d %H:%M'),
    }


def base_context(request, active):
    role = role_of(request.user)
    return {
        'active': active,
        'can_manage': role == 'manager',
        'is_coach': role == 'coach',
        'display_name': request.session.get('display_name') or request.user.username,
        'role_label': {'manager': '管理员', 'coach': '教练'}.get(role, '学员'),
        'today': date.today(),
    }


# ============================ 登录 / 验证码 / 注销 ============================
def login_page(request):
    if request.user.is_authenticated and request.session.get('uid'):
        return redirect('/')
    return render(request, 'login.html', {'next': request.GET.get('next', '/')})


def captcha_image(request):
    """动态生成图片验证码：内容存 Session，接口直接返回 PNG 二进制"""
    code = gen_code()
    request.session['captcha_code'] = code
    response = HttpResponse(make_captcha_image(code), content_type='image/png')
    response['Cache-Control'] = 'no-store, no-cache, must-revalidate'
    response['Pragma'] = 'no-cache'
    return response


@require_POST
def login_api(request):
    username = request.POST.get('username', '').strip()
    password = request.POST.get('password', '').strip()
    captcha = request.POST.get('captcha', '').strip().upper()
    errors = {}

    if not username:
        errors['username'] = ['请输入用户名']
    if not password:
        errors['password'] = ['请输入密码']
    right_code = request.session.get('captcha_code', '')
    if not captcha:
        errors['captcha'] = ['请输入验证码']
    elif captcha != right_code:
        errors['captcha'] = ['验证码不正确，请点击图片刷新后重试']
    request.session.pop('captcha_code', None)  # 验证码一次性使用

    if errors:
        return fail(errors, 400)

    user = authenticate(request, username=username, password=password)
    if user is None:
        return fail({'username': ['用户名或密码错误']}, 400)

    login(request, user)
    request.session['uid'] = user.id
    request.session['display_name'] = user.first_name or user.username
    request.session['role'] = role_of(user)
    write_log(request, 'login', f'账号 {username}', '登录系统成功')
    return ok({'redirect': request.POST.get('next') or '/', 'role': request.session['role']})


def logout_view(request):
    logout(request)
    request.session.flush()
    return redirect('/login/')


@require_POST
def switch_account_api(request):
    """登录状态下切换账号：校验新账号密码，成功后替换当前会话"""
    username = (request.POST.get('username') or '').strip()
    password = (request.POST.get('password') or '').strip()
    errors = {}
    if not username:
        errors['username'] = ['请输入要切换的账号']
    if not password:
        errors['password'] = ['请输入密码']
    if errors:
        return fail(errors, 400)
    if username == request.user.username:
        return fail({'username': ['当前已登录该账号，无需切换']}, 400)

    user = authenticate(request, username=username, password=password)
    if user is None:
        return fail({'username': ['用户名或密码错误，切换失败']}, 400)

    old_name = request.user.username
    logout(request)  # 先清掉旧会话，避免两个账号状态混在一起
    login(request, user)
    request.session['uid'] = user.pk
    request.session['display_name'] = user.first_name or user.username
    request.session['role'] = role_of(user)
    write_log(request, 'login', f'账号 {user.username}', f'从 {old_name} 切换登录')
    return ok({'name': request.session['display_name'], 'role': request.session['role']})


# ============================ 首页数据看板 ============================
def dashboard(request):
    today = date.today()
    coach = coach_of(request.user)
    is_member_view = (not request.user.is_staff) and (coach is None)
    context = base_context(request, 'dashboard')

    if is_member_view:
        # 学员看板：只统计自己的预约与自己的卡，不展示全店经营数据
        mine = Booking.objects.select_related('course', 'course__coach').filter(created_by=request.user)
        my_counter = {row['status']: row['c'] for row in mine.values('status').annotate(c=Count('id'))}
        upcoming = mine.filter(status='booked', booking_date__gte=today).order_by('booking_date')[:3]
        profile = getattr(request.user, 'profile', None)
        expired = bool(profile and profile.expire_date and profile.expire_date < today)
        days_left = (profile.expire_date - today).days if (profile and profile.expire_date) else None
        context.update({
            'is_member_view': True,
            'my_total': mine.count(),
            'my_booked': my_counter.get('booked', 0),
            'my_done': my_counter.get('checked', 0) + my_counter.get('finished', 0),
            'my_cancelled': my_counter.get('cancelled', 0),
            'my_upcoming': upcoming,
            'my_card': dict(MemberProfile.CARD_CHOICES).get(profile.card_type, '月卡') if profile else '月卡',
            'my_expire': profile.expire_date if profile else None,
            'my_expired': expired,
            'my_days_left': max(days_left, 0) if days_left is not None else None,
            'my_overdue': (-days_left) if (days_left is not None and days_left < 0) else 0,
            'my_recent': mine.order_by('-id')[:6],
        })
        return render(request, 'dashboard.html', context)

    bookings = Booking.objects.all()
    courses = Course.objects.all()
    if coach:
        # 教练账号看板只统计自己名下课程与学员预约
        bookings = bookings.filter(course__coach=coach)
        courses = courses.filter(coach=coach)

    status_counter = {row['status']: row['c'] for row in
                      bookings.values('status').annotate(c=Count('id'))}
    total_booking = bookings.count() or 1
    status_list = []
    for key, label in Booking.STATUS_CHOICES:
        count = status_counter.get(key, 0)
        status_list.append({'key': key, 'label': label, 'count': count,
                            'pct': round(count * 100 / total_booking)})

    top = list(courses.select_related('coach').annotate(c=Count('bookings')).order_by('-c', 'name')[:5])
    top_max = max([t.c for t in top] or [1]) or 1
    top_courses = [{'name': t.name, 'coach': t.coach.name, 'count': t.c,
                    'pct': round(t.c * 100 / top_max)} for t in top]
    recent = bookings.select_related('course', 'created_by').order_by('-id')[:8]
    context.update({
        'is_member_view': False,
        'stat_course': courses.count(),
        'stat_coach': 1 if coach else Coach.objects.filter(is_active=True).count(),
        'stat_booking': bookings.count(),
        'stat_today': bookings.filter(created_at__date=today).count(),
        'stat_active_course': courses.filter(is_active=True).count(),
        'status_counter': status_counter,
        'status_list': status_list,
        'top_courses': top_courses,
        'recent_bookings': recent,
    })
    return render(request, 'dashboard.html', context)


# ============================ 课程分类（基础数据 1） ============================
def category_page(request):
    kw = request.GET.get('kw', '').strip()
    qs = Category.objects.annotate(course_count=Count('courses')).order_by('sort', 'id')
    if kw:
        qs = qs.filter(Q(name__icontains=kw) | Q(remark__icontains=kw))
    pager = Pager(qs, request.GET.get('page', 1), 8)
    context = base_context(request, 'category')
    context.update({
        'kw': kw, 'pager': pager,
        'rows': [category_row(o) for o in pager],
        'form': CategoryForm(),
    })
    return render(request, 'category.html', context)


def category_api_list(request):
    kw = request.GET.get('kw', '').strip()
    qs = Category.objects.annotate(course_count=Count('courses')).order_by('sort', 'id')
    if kw:
        qs = qs.filter(Q(name__icontains=kw) | Q(remark__icontains=kw))
    pager = Pager(qs, request.GET.get('page', 1), 8)
    return ok({'rows': [category_row(o) for o in pager], 'pager': pager.meta()})


def category_api_detail(request):
    obj = Category.objects.filter(pk=request.GET.get('id')).first()
    if not obj:
        return fail('记录不存在', 404)
    return ok(category_row(obj))


@require_POST
@manager_required
def category_api_save(request):
    pk = request.POST.get('id')
    instance = Category.objects.filter(pk=pk).first() if pk else None
    form = CategoryForm(request.POST, instance=instance)
    if not form.is_valid():
        return fail(form_errors(form), 400)
    obj = form.save()
    write_log(request, 'update' if instance else 'create', f'课程分类 {obj.name}',
              f'排序 {obj.sort}')
    return ok({'id': obj.id})


@require_POST
@manager_required
def category_api_delete(request):
    obj = Category.objects.filter(pk=request.POST.get('id')).first()
    if not obj:
        return fail('记录不存在', 404)
    try:
        name = obj.name
        obj.delete()
    except ProtectedError:
        return fail('该分类已被教练或课程引用，无法删除', 400)
    write_log(request, 'delete', f'课程分类 {name}', '删除分类记录')
    return ok()


# ============================ 健身教练（基础数据 2） ============================
def coach_page(request):
    kw = request.GET.get('kw', '').strip()
    qs = Coach.objects.select_related('category')
    if kw:
        qs = qs.filter(Q(name__icontains=kw) | Q(phone__icontains=kw) | Q(specialty__icontains=kw))
    pager = Pager(qs, request.GET.get('page', 1), 8)
    context = base_context(request, 'coach')
    context.update({
        'kw': kw, 'pager': pager,
        'rows': [coach_row(o) for o in pager],
        'form': CoachForm(),
        'categories': Category.objects.all(),
    })
    return render(request, 'coach.html', context)


def coach_api_list(request):
    kw = request.GET.get('kw', '').strip()
    qs = Coach.objects.select_related('category')
    if kw:
        qs = qs.filter(Q(name__icontains=kw) | Q(phone__icontains=kw) | Q(specialty__icontains=kw))
    pager = Pager(qs, request.GET.get('page', 1), 8)
    return ok({'rows': [coach_row(o) for o in pager], 'pager': pager.meta()})


def coach_api_detail(request):
    obj = Coach.objects.filter(pk=request.GET.get('id')).first()
    if not obj:
        return fail('记录不存在', 404)
    return ok(coach_row(obj))


@require_POST
@manager_required
def coach_api_save(request):
    pk = request.POST.get('id')
    instance = Coach.objects.filter(pk=pk).first() if pk else None
    form = CoachForm(request.POST, request.FILES, instance=instance)
    if not form.is_valid():
        return fail(form_errors(form), 400)
    obj = form.save()
    write_log(request, 'update' if instance else 'create', f'教练 {obj.name}',
              f'{obj.get_level_display()} / {obj.category.name}')
    return ok({'id': obj.id})


@require_POST
@manager_required
def coach_api_delete(request):
    obj = Coach.objects.filter(pk=request.POST.get('id')).first()
    if not obj:
        return fail('记录不存在', 404)
    try:
        name = obj.name
        obj.delete()
    except ProtectedError:
        return fail('该教练名下还有课程，请先处理课程', 400)
    write_log(request, 'delete', f'教练 {name}', '删除教练档案')
    return ok()


# ============================ 课程档案 ============================
def course_page(request):
    kw = request.GET.get('kw', '').strip()
    category_id = request.GET.get('category', '')
    qs = Course.objects.select_related('category', 'coach').annotate(booking_count=Count('bookings')).order_by('-id')
    coach = coach_of(request.user)
    if coach:
        # 教练账号只能看到自己带的课，看不到别人的课
        qs = qs.filter(coach=coach)
    if kw:
        qs = qs.filter(Q(name__icontains=kw) | Q(coach__name__icontains=kw))
    if category_id:
        qs = qs.filter(category_id=category_id)
    pager = Pager(qs, request.GET.get('page', 1), 8)
    context = base_context(request, 'course')
    context.update({
        'kw': kw, 'category_id': category_id, 'pager': pager,
        'rows': [course_row(o) for o in pager],
        'form': CourseForm(),
        'categories': Category.objects.all(),
        'coaches': Coach.objects.filter(is_active=True),
    })
    return render(request, 'course.html', context)


def course_api_list(request):
    kw = request.GET.get('kw', '').strip()
    category_id = request.GET.get('category', '')
    qs = Course.objects.select_related('category', 'coach').annotate(booking_count=Count('bookings')).order_by('-id')
    coach = coach_of(request.user)
    if coach:
        qs = qs.filter(coach=coach)
    if kw:
        qs = qs.filter(Q(name__icontains=kw) | Q(coach__name__icontains=kw))
    if category_id:
        qs = qs.filter(category_id=category_id)
    pager = Pager(qs, request.GET.get('page', 1), 8)
    return ok({'rows': [course_row(o) for o in pager], 'pager': pager.meta()})


def course_api_detail(request):
    obj = Course.objects.filter(pk=request.GET.get('id')).first()
    if not obj:
        return fail('记录不存在', 404)
    coach = coach_of(request.user)
    if coach and obj.coach_id != coach.id:
        return fail('教练账号不能查看其他教练的课程', 403)
    return ok(course_row(obj))


@require_POST
@manager_required
def course_api_save(request):
    pk = request.POST.get('id')
    instance = Course.objects.filter(pk=pk).first() if pk else None
    form = CourseForm(request.POST, request.FILES, instance=instance)
    if not form.is_valid():
        return fail(form_errors(form), 400)
    obj = form.save()
    write_log(request, 'update' if instance else 'create', f'课程 {obj.name}',
              f'{obj.category.name} / {obj.coach.name} / ¥{obj.price}')
    return ok({'id': obj.id})


@require_POST
@manager_required
def course_api_delete(request):
    obj = Course.objects.filter(pk=request.POST.get('id')).first()
    if not obj:
        return fail('记录不存在', 404)
    name = obj.name
    obj.delete()
    write_log(request, 'delete', f'课程 {name}', '删除课程及其预约记录')
    return ok()


@require_POST
@manager_required
def course_api_toggle(request):
    """管理员在列表上直接切换课程状态（开放 / 不开放），不必进编辑弹窗"""
    obj = Course.objects.filter(pk=request.POST.get('id')).first()
    if not obj:
        return fail('课程不存在', 404)
    obj.is_active = not obj.is_active
    obj.save(update_fields=['is_active'])
    state = '开放' if obj.is_active else '不开放'
    write_log(request, 'update', f'课程 {obj.name}', f'状态改为{state}')
    return ok({'id': obj.id, 'is_active': obj.is_active, 'state': state})


# ============================ 预约记录（业务记录） ============================
def booking_page(request):
    kw = request.GET.get('kw', '').strip()
    status = request.GET.get('status', '')
    qs = Booking.objects.select_related('course', 'created_by')
    if kw:
        qs = qs.filter(Q(member_name__icontains=kw) | Q(member_phone__icontains=kw)
                       | Q(course__name__icontains=kw))
    if status:
        qs = qs.filter(status=status)
    coach = coach_of(request.user)
    if coach:
        # 教练只看自己课程的预约（也就是自己的学员）
        qs = qs.filter(course__coach=coach)
    elif not is_manager(request.user):
        # 会员只看自己登记的预约：体现登录用户与业务记录关联
        qs = qs.filter(created_by=request.user)
    coach_filter = request.GET.get('coach', '').strip()
    if coach_filter.isdigit() and not coach:
        qs = qs.filter(course__coach_id=int(coach_filter))
    pager = Pager(qs, request.GET.get('page', 1), 8)
    context = base_context(request, 'booking')
    context.update({
        'kw': kw, 'status': status, 'pager': pager,
        'coach_filter': coach_filter,
        'coach_options': Coach.objects.filter(is_active=True).order_by('id'),
        'rows': [booking_row(o) for o in pager],
        'form': BookingForm(),
        'courses': Course.objects.filter(is_active=True),
        'course_coach': json.dumps({str(c.id): c.coach_id for c in Course.objects.all()}),
        'status_choices': Booking.STATUS_CHOICES,
    })
    return render(request, 'booking.html', context)


def booking_api_list(request):
    kw = request.GET.get('kw', '').strip()
    status = request.GET.get('status', '')
    qs = Booking.objects.select_related('course', 'created_by')
    if kw:
        qs = qs.filter(Q(member_name__icontains=kw) | Q(member_phone__icontains=kw)
                       | Q(course__name__icontains=kw))
    if status:
        qs = qs.filter(status=status)
    coach = coach_of(request.user)
    if coach:
        qs = qs.filter(course__coach=coach)
    elif not is_manager(request.user):
        qs = qs.filter(created_by=request.user)
    coach_filter = request.GET.get('coach', '').strip()
    if coach_filter.isdigit() and not coach:
        qs = qs.filter(course__coach_id=int(coach_filter))
    pager = Pager(qs, request.GET.get('page', 1), 8)
    return ok({'rows': [booking_row(o) for o in pager], 'pager': pager.meta()})


def booking_api_detail(request):
    obj = Booking.objects.filter(pk=request.GET.get('id')).first()
    if not obj:
        return fail('记录不存在', 404)
    coach = coach_of(request.user)
    if coach and obj.course.coach_id != coach.id:
        return fail('教练账号不能查看其他教练的学员预约', 403)
    return ok(booking_row(obj))


@require_POST
def booking_api_save(request):
    if coach_of(request.user):
        return fail('教练账号为只读，不能登记或修改预约', 403)
    pk = request.POST.get('id')
    instance = Booking.objects.filter(pk=pk).first() if pk else None
    if instance and not is_manager(request.user):
        return fail('会员无权修改他人预约记录', 403)
    if not instance and not is_manager(request.user) and member_card_expired(request.user):
        return fail('您的临时卡已过期，无法新增预约，请联系管理员续卡', 400)
    form = BookingForm(request.POST, instance=instance)
    if not form.is_valid():
        return fail(form_errors(form), 400)
    obj = form.save(commit=False)
    if not instance:
        # 登记人自动取当前登录用户（Session 中），不由用户手动选择
        obj.created_by = request.user
    obj.save()
    write_log(request, 'update' if instance else 'create',
              f'预约 {obj.member_name}-{obj.course.name}', f'状态 {obj.get_status_display()}')
    return ok({'id': obj.id})


@require_POST
def booking_api_delete(request):
    obj = Booking.objects.filter(pk=request.POST.get('id')).first()
    if not obj:
        return fail('记录不存在', 404)
    if not is_manager(request.user):
        return fail('会员无权删除预约记录', 403)
    label = f'{obj.member_name}-{obj.course.name}'
    obj.delete()
    write_log(request, 'delete', f'预约 {label}', '删除预约记录')
    return ok()


@require_POST
@manager_required
def booking_api_batch_status(request):
    ids = request.POST.getlist('ids[]') or request.POST.getlist('ids')
    status = request.POST.get('status')
    valid = dict(Booking.STATUS_CHOICES)
    if status not in valid:
        return fail('状态值不合法', 400)
    reason = (request.POST.get('reason') or '').strip()
    if status == 'cancelled' and not reason:
        return fail('批量取消时必须填写取消原因', 400)
    count = Booking.objects.filter(id__in=ids).update(
        status=status,
        cancel_reason=reason[:100] if status == 'cancelled' else '')
    write_log(request, 'update', f'批量预约记录 x{count}',
              f'批量改为 {valid[status]}' + (f'，原因：{reason}' if reason else ''))
    return ok({'count': count})


@require_POST
@manager_required
def booking_api_batch_delete(request):
    ids = request.POST.getlist('ids[]') or request.POST.getlist('ids')
    count = Booking.objects.filter(id__in=ids).delete()[0]
    write_log(request, 'delete', f'批量预约记录 x{count}', '批量删除')
    return ok({'count': count})


@require_POST
def booking_api_status(request):
    """单条预约的状态流转：
    教练 → 给自己课程的学员签到/完成；学员 → 取消自己登记的预约（必须填原因）；管理员 → 任意状态。
    """
    obj = Booking.objects.select_related('course').filter(pk=request.POST.get('id')).first()
    if not obj:
        return fail('预约记录不存在', 404)
    status = request.POST.get('status', '')
    reason = (request.POST.get('reason') or '').strip()
    coach = coach_of(request.user)

    if coach:
        if obj.course.coach_id != coach.id:
            return fail('只能操作自己课程的学员预约', 403)
        if status not in ('checked', 'finished'):
            return fail('教练只能把预约标记为「已签到」或「已完成」', 403)
        if obj.status in ('finished', 'cancelled'):
            return fail('该预约已结束，不能再改状态', 400)
        if obj.status == status:
            return fail('该预约已经是这个状态了', 400)
        obj.status = status
        obj.save(update_fields=['status'])
        write_log(request, 'update', f'预约 {obj.member_name}-{obj.course.name}',
                  f'教练标记为 {obj.get_status_display()}')
        return ok({'id': obj.id, 'status': obj.status, 'status_display': obj.get_status_display()})

    if is_manager(request.user):
        if status not in dict(Booking.STATUS_CHOICES):
            return fail('未知的预约状态', 400)
        if status == 'cancelled' and not reason:
            return fail('取消时必须填写取消原因', 400)
        obj.status = status
        obj.cancel_reason = reason[:100] if status == 'cancelled' else ''
        obj.save(update_fields=['status', 'cancel_reason'])
        write_log(request, 'update', f'预约 {obj.member_name}-{obj.course.name}',
                  f'改为 {obj.get_status_display()}' + (f'，原因：{reason}' if reason else ''))
        return ok({'id': obj.id, 'status': obj.status, 'status_display': obj.get_status_display()})

    # 学员：只能取消自己登记、且尚未结束的预约
    if obj.created_by_id != request.user.id:
        return fail('只能取消自己登记的预约', 403)
    if status != 'cancelled':
        return fail('学员只能取消预约，其他状态由前台或教练操作', 403)
    if not reason:
        return fail('取消预约需要填写取消原因', 400)
    if obj.status not in ('booked', 'checked'):
        return fail('该预约已结束，不能取消', 400)
    obj.status = 'cancelled'
    obj.cancel_reason = reason[:100]
    obj.save(update_fields=['status', 'cancel_reason'])
    write_log(request, 'update', f'预约 {obj.member_name}-{obj.course.name}', f'学员取消，原因：{reason}')
    return ok({'id': obj.id, 'status': obj.status, 'status_display': obj.get_status_display()})


# ============================ 俱乐部动态（管理员发布，全员可见） ============================
def news_row(obj):
    return {
        'id': obj.id, 'title': obj.title, 'content': obj.content,
        'cover': _url(obj.cover),
        'is_pinned': obj.is_pinned,
        'created_by': obj.created_by.first_name or obj.created_by.username if obj.created_by else '管理员',
        'created_at': obj.created_at.strftime('%Y-%m-%d %H:%M'),
    }


def news_page(request):
    kw = request.GET.get('kw', '').strip()
    qs = ClubNews.objects.select_related('created_by')
    if kw:
        qs = qs.filter(Q(title__icontains=kw) | Q(content__icontains=kw))
    pager = Pager(qs, request.GET.get('page', 1), 4)
    context = base_context(request, 'news')
    context.update({
        'kw': kw, 'pager': pager,
        'rows': [news_row(o) for o in pager],
        'form': NewsForm(),
    })
    return render(request, 'news.html', context)


def news_api_list(request):
    kw = request.GET.get('kw', '').strip()
    qs = ClubNews.objects.select_related('created_by')
    if kw:
        qs = qs.filter(Q(title__icontains=kw) | Q(content__icontains=kw))
    pager = Pager(qs, request.GET.get('page', 1), 4)
    return ok({'rows': [news_row(o) for o in pager], 'pager': pager.meta()})


def news_api_detail(request):
    if not is_manager(request.user):
        return fail('只有管理员可以编辑动态', 403)
    obj = ClubNews.objects.filter(pk=request.GET.get('id')).first()
    if not obj:
        return fail('动态不存在', 404)
    return ok(news_row(obj))


@require_POST
@manager_required
def news_api_save(request):
    pk = request.POST.get('id')
    instance = ClubNews.objects.filter(pk=pk).first() if pk else None
    form = NewsForm(request.POST, request.FILES, instance=instance)
    if not form.is_valid():
        return fail(form_errors(form), 400)
    obj = form.save(commit=False)
    if not instance:
        obj.created_by = request.user
    obj.save()
    write_log(request, 'update' if instance else 'create',
              f'俱乐部动态 {obj.title}', '发布/修改动态')
    return ok({'id': obj.id})


@require_POST
@manager_required
def news_api_delete(request):
    obj = ClubNews.objects.filter(pk=request.POST.get('id')).first()
    if not obj:
        return fail('动态不存在', 404)
    title = obj.title
    obj.delete()
    write_log(request, 'delete', f'俱乐部动态 {title}', '删除动态')
    return ok()


# ============================ 意见反馈（所有人都能发，管理员处理） ============================
def feedback_row(obj):
    return {
        'id': obj.id, 'type': obj.type, 'type_display': obj.get_type_display(),
        'title': obj.title, 'content': obj.content, 'contact': obj.contact,
        'status': obj.status, 'status_display': obj.get_status_display(),
        'reply': obj.reply,
        'created_by': (obj.created_by.first_name or obj.created_by.username) if obj.created_by else '已注销用户',
        'created_at': obj.created_at.strftime('%Y-%m-%d %H:%M'),
    }


def _feedback_queryset(request, kw=''):
    qs = Feedback.objects.select_related('created_by')
    if not is_manager(request.user):
        # 教练与学员只看自己提交的反馈；管理员看全部
        qs = qs.filter(created_by=request.user)
    if kw:
        qs = qs.filter(Q(title__icontains=kw) | Q(content__icontains=kw))
    return qs


def feedback_page(request):
    kw = request.GET.get('kw', '').strip()
    qs = _feedback_queryset(request, kw)
    pager = Pager(qs, request.GET.get('page', 1), 5)
    context = base_context(request, 'feedback')
    context.update({
        'kw': kw, 'pager': pager,
        'rows': [feedback_row(o) for o in pager],
        'form': FeedbackForm(),
    })
    return render(request, 'feedback.html', context)


def feedback_api_list(request):
    kw = request.GET.get('kw', '').strip()
    qs = _feedback_queryset(request, kw)
    pager = Pager(qs, request.GET.get('page', 1), 5)
    return ok({'rows': [feedback_row(o) for o in pager], 'pager': pager.meta()})


def feedback_api_detail(request):
    obj = Feedback.objects.filter(pk=request.GET.get('id')).first()
    if not obj:
        return fail('反馈不存在', 404)
    if not is_manager(request.user) and obj.created_by_id != request.user.id:
        return fail('只能查看自己提交的反馈', 403)
    return ok(feedback_row(obj))


@require_POST
def feedback_api_save(request):
    """三种角色都能提交反馈（不需要 manager 权限）"""
    form = FeedbackForm(request.POST)
    if not form.is_valid():
        return fail(form_errors(form), 400)
    obj = form.save(commit=False)
    obj.created_by = request.user
    obj.save()
    write_log(request, 'create', f'意见反馈 {obj.title}', f'类型 {obj.get_type_display()}')
    return ok({'id': obj.id})


@require_POST
@manager_required
def feedback_api_reply(request):
    obj = Feedback.objects.filter(pk=request.POST.get('id')).first()
    if not obj:
        return fail('反馈不存在', 404)
    reply = (request.POST.get('reply') or '').strip()
    if len(reply) < 2:
        return fail('回复内容至少写 2 个字', 400)
    obj.reply = reply[:200]
    obj.status = 'resolved'
    obj.save(update_fields=['reply', 'status'])
    write_log(request, 'update', f'意见反馈 {obj.title}', f'回复并标记已处理：{reply[:40]}')
    return ok({'id': obj.id, 'status': obj.status, 'status_display': obj.get_status_display()})


@require_POST
@manager_required
def feedback_api_delete(request):
    obj = Feedback.objects.filter(pk=request.POST.get('id')).first()
    if not obj:
        return fail('反馈不存在', 404)
    title = obj.title
    obj.delete()
    write_log(request, 'delete', f'意见反馈 {title}', '删除反馈')
    return ok()


# ============================ 统计图表 ============================
def stats_page(request):
    if (not request.user.is_staff) and coach_of(request.user) is None:
        context = base_context(request, 'stats')
        context.update({'need': '数据洞察'})
        return render(request, 'no_permission.html', context, status=403)
    context = base_context(request, 'stats')
    return render(request, 'stats.html', context)


def stats_api(request):
    """真实数据库聚合：柱状图（分类课程/预约）、折线图（近 N 天预约）、饼图（状态占比）"""
    if (not request.user.is_staff) and coach_of(request.user) is None:
        return fail('只有管理员和教练可以查看经营数据', 403)
    try:
        days = int(request.GET.get('days', 14))
    except (TypeError, ValueError):
        days = 14
    days = max(7, min(days, 60))

    coach = coach_of(request.user)
    courses = Course.objects.all()
    bookings = Booking.objects.all()
    if coach:
        # 教练只看自己名下课程与学员预约的统计
        courses = courses.filter(coach=coach)
        bookings = bookings.filter(course__coach=coach)

    # 分类维度从课程出发聚合，天然支持按教练过滤
    cat_rows = list(courses.values('category__id', 'category__name')
                    .annotate(course_count=Count('id', distinct=True),
                              booking_count=Count('bookings', distinct=True))
                    .order_by('category__id'))

    start = date.today() - timedelta(days=days - 1)
    daily = {start + timedelta(days=i): 0 for i in range(days)}
    for item in bookings.filter(booking_date__gte=start).values('booking_date').annotate(c=Count('id')):
        if item['booking_date'] in daily:
            daily[item['booking_date']] = item['c']

    status_rows = {row['status']: row['c'] for row in
                   bookings.values('status').annotate(c=Count('id'))}
    pie_data = [{'name': label, 'value': status_rows.get(key, 0)}
                for key, label in Booking.STATUS_CHOICES]

    # 教练维度：每位教练名下课程数、被预约次数（真实聚合）；教练账号只看自己
    coaches = Coach.objects.annotate(
        course_count=Count('courses', distinct=True),
        booking_count=Count('courses__bookings', distinct=True),
    ).order_by('-booking_count', '-course_count', 'name')
    if coach:
        coaches = coaches.filter(pk=coach.pk)

    return ok({
        'bar': {
            'categories': [c['category__name'] for c in cat_rows],
            'ids': [c['category__id'] for c in cat_rows],
            'courses': [c['course_count'] for c in cat_rows],
            'bookings': [c['booking_count'] for c in cat_rows],
        },
        'coach': {
            'names': [c.name for c in coaches],
            'levels': [c.get_level_display() for c in coaches],
            'category_names': [c.category.name for c in coaches],
            'courses': [c.course_count for c in coaches],
            'bookings': [c.booking_count for c in coaches],
            'ids': [c.id for c in coaches],
        },
        'line': {
            'dates': [d.strftime('%m-%d') for d in daily],
            'counts': list(daily.values()),
            'days': days,
        },
        'pie': {'data': pie_data},
        'kpi': {
            'course': courses.count(),
            'booking': bookings.count(),
            'coach': 1 if coach else Coach.objects.filter(is_active=True).count(),
            'today': bookings.filter(created_at__date=date.today()).count(),
        },
    })


# ============================ Excel 导出（扩展功能） ============================
EXPORT_CONF = {
    'category': {
        'title': '课程分类', 'model': Category,
        'headers': ['ID', '分类名称', '图标', '排序', '备注', '课程数'],
    },
    'coach': {
        'title': '教练档案', 'model': Coach,
        'headers': ['ID', '姓名', '电话', '擅长分类', '职级', '专长', '入职日期', '在职'],
    },
    'course': {
        'title': '课程档案', 'model': Course,
        'headers': ['ID', '课程名称', '分类', '教练', '价格', '时长(分钟)', '限员', '开课日期', '预约数', '状态'],
    },
    'booking': {
        'title': '预约记录', 'model': Booking,
        'headers': ['ID', '会员', '电话', '课程', '上课日期', '状态', '登记人', '登记时间', '备注'],
    },
    'member': {
        'title': '会员账号', 'model': User,
        'headers': ['ID', '登录账号', '姓名', '手机号', '会员卡', '到期日', '预约数', '状态', '加入时间', '最近登录'],
    },
}


def _export_rows(kind):
    if kind == 'category':
        for o in Category.objects.annotate(n=Count('courses')).order_by('sort', 'id'):
            yield [o.id, o.name, o.icon, o.sort, o.remark, o.n]
    elif kind == 'coach':
        for o in Coach.objects.select_related('category'):
            yield [o.id, o.name, o.phone, o.category.name, o.get_level_display(),
                   o.specialty, o.hire_date.strftime('%Y-%m-%d'), '在职' if o.is_active else '离职']
    elif kind == 'course':
        for o in Course.objects.select_related('category', 'coach').annotate(n=Count('bookings')):
            yield [o.id, o.name, o.category.name, o.coach.name, float(o.price), o.duration,
                   o.capacity, o.start_date.strftime('%Y-%m-%d'), o.n,
                   '开放' if o.is_active else '关闭']
    elif kind == 'booking':
        for o in Booking.objects.select_related('course', 'created_by'):
            yield [o.id, o.member_name, o.member_phone, o.course.name,
                   o.booking_date.strftime('%Y-%m-%d'), o.get_status_display(),
                   o.created_by.username if o.created_by else '-',
                   o.created_at.strftime('%Y-%m-%d %H:%M'), o.note]
    elif kind == 'member':
        for o in _member_queryset().order_by('-id'):
            p = getattr(o, 'profile', None)
            yield [o.id, o.username, o.first_name or o.username, p.phone if p else '',
                   p.get_card_type_display() if p else '普通会员',
                   p.expire_date.strftime('%Y-%m-%d') if p and p.expire_date else '-',
                   getattr(o, 'booking_count', 0), '启用' if o.is_active else '停用',
                   (p.created_at if p else o.date_joined).strftime('%Y-%m-%d'),
                   o.last_login.strftime('%Y-%m-%d %H:%M') if o.last_login else '-']


def _style_sheet(ws, headers):
    ws.append(headers)
    fill = PatternFill('solid', fgColor='1F2430')
    for index, _ in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=index)
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = fill
        cell.alignment = Alignment(horizontal='center')
        ws.column_dimensions[cell.column_letter].width = 16
    ws.freeze_panes = 'A2'


@manager_required
def export_excel(request, kind):
    conf = EXPORT_CONF.get(kind)
    if not conf:
        return fail('不支持的数据类型', 404)
    wb = Workbook()
    ws = wb.active
    ws.title = conf['title']
    _style_sheet(ws, conf['headers'])
    for row in _export_rows(kind):
        ws.append(row)
    from io import BytesIO
    stream = BytesIO()
    wb.save(stream)
    stream.seek(0)
    filename = f'{conf["title"]}_{datetime.now():%Y%m%d%H%M}.xlsx'
    response = HttpResponse(
        stream.read(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f"attachment; filename*=UTF-8''{quote(filename)}"
    write_log(request, 'import', f'导出 {conf["title"]}', '导出 Excel 成功')
    return response


# ============================ Excel 批量导入 ============================
IMPORT_HEADERS = ['课程名称', '课程分类', '授课教练', '单次价格', '课时(分钟)', '每场限员', '开课日期', '课程介绍']


def import_page(request):
    if not is_manager(request.user):
        context = base_context(request, 'import')
        context.update({'need': '批量导入'})
        return render(request, 'no_permission.html', context, status=403)
    context = base_context(request, 'import')
    context.update({'headers': IMPORT_HEADERS})
    return render(request, 'import.html', context)


def import_template(request):
    wb = Workbook()
    ws = wb.active
    ws.title = '课程导入模板'
    _style_sheet(ws, IMPORT_HEADERS)
    ws.append(['燃脂搏击 45min', '搏击格斗', '李雷', 88, 45, 18, date.today().strftime('%Y-%m-%d'),
               '高强度间歇，燃脂效率高'])
    ws.append(['晨间流瑜伽', '瑜伽', '韩梅梅', 68, 60, 20, date.today().strftime('%Y-%m-%d'),
               '适合零基础，改善体态'])
    note = wb.create_sheet('填写说明')
    tips = [
        '1. 第一行表头请勿修改、删除，从第二行开始填写数据。',
        '2. 课程名称不可重复，已存在的课程导入时会自动跳过。',
        '3. 课程分类不存在时会自动创建；授课教练必须是系统中已有的教练。',
        '4. 开课日期推荐写成 2026-11-26 这种格式，也可直接在 Excel 里用日期单元格。',
        '5. 价格填数字（不要带￥），课时 15~180，限员 1~60。',
    ]
    for tip in tips:
        note.append([tip])
    note.column_dimensions['A'].width = 80
    from io import BytesIO
    stream = BytesIO()
    wb.save(stream)
    stream.seek(0)
    response = HttpResponse(
        stream.read(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f"attachment; filename*=UTF-8''{quote('课程导入模板.xlsx')}"
    return response


def _parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or '').strip().replace('/', '-').replace('.', '-')
    for fmt in ('%Y-%m-%d', '%Y-%m-%d %H:%M:%S', '%Y%m%d'):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError('日期格式无法识别')


@require_POST
@manager_required
def import_courses(request):
    upload = request.FILES.get('file')
    if not upload:
        return fail('请选择要导入的 Excel 文件', 400)
    if not upload.name.lower().endswith('.xlsx'):
        return fail('仅支持 .xlsx 格式（openpyxl 不支持旧版 .xls）', 400)
    try:
        wb = load_workbook(upload, data_only=True)
    except Exception:  # noqa: BLE001
        return fail('文件解析失败，请确认是有效的 xlsx 文件', 400)

    ws = wb.active
    header = [str(c.value).strip() if c.value is not None else '' for c in ws[1]]
    missing = [h for h in IMPORT_HEADERS if h not in header]
    if missing:
        return fail('缺少必要列：' + '、'.join(missing), 400)
    idx = {h: header.index(h) for h in IMPORT_HEADERS}

    success, skipped, failed, errors = 0, 0, 0, []
    for row_no, values in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if values is None or all(v in (None, '') for v in values):
            continue
        try:
            name = str(values[idx['课程名称']] or '').strip()
            category_name = str(values[idx['课程分类']] or '').strip()
            coach_name = str(values[idx['授课教练']] or '').strip()
            if not name:
                raise ValueError('课程名称为空')
            if not category_name:
                raise ValueError('课程分类为空')
            if not coach_name:
                raise ValueError('授课教练为空')
            if Course.objects.filter(name=name).exists():
                skipped += 1
                continue

            coach = Coach.objects.filter(name=coach_name).first()
            if not coach:
                raise ValueError(f'教练「{coach_name}」不存在，请先在教练管理中创建')
            category, _ = Category.objects.get_or_create(
                name=category_name, defaults={'sort': 99})

            price_raw = values[idx['单次价格']]
            try:
                price = Decimal(str(price_raw)).quantize(Decimal('0.01'))
            except (InvalidOperation, TypeError):
                raise ValueError('价格必须为数字')
            if price <= 0:
                raise ValueError('价格必须大于 0')

            duration = int(values[idx['课时(分钟)']] or 0)
            capacity = int(values[idx['每场限员']] or 0)
            if not 15 <= duration <= 180:
                raise ValueError('课时需在 15~180 分钟之间')
            if not 1 <= capacity <= 60:
                raise ValueError('限员需在 1~60 之间')
            start_date = _parse_date(values[idx['开课日期']])
            description = str(values[idx['课程介绍']] or '').strip()

            Course.objects.create(
                name=name, category=category, coach=coach, price=price, duration=duration,
                capacity=capacity, start_date=start_date, description=description)
            success += 1
        except Exception as exc:  # noqa: BLE001  逐行捕获，避免一行出错中断整批
            failed += 1
            if len(errors) < 20:
                errors.append({'row': row_no, 'msg': str(exc)})

    write_log(request, 'import', '课程批量导入',
              f'成功 {success}，跳过 {skipped}，失败 {failed}')
    return ok({'success': success, 'skipped': skipped, 'failed': failed, 'errors': errors})


# ============================ 会员管理（扩展功能） ============================
def member_card_expired(user):
    """会员卡是否过期（只有临时卡 / 设置了到期日的卡会过期）"""
    profile = getattr(user, 'profile', None)
    return bool(profile and profile.expire_date and profile.expire_date < date.today())


def member_row(user):
    """会员账号序列化：登录账号 + 档案信息 + 预约数"""
    profile = getattr(user, 'profile', None)
    expire = profile.expire_date if profile else None
    card_type = profile.card_type if profile else 'month'
    return {
        'id': user.id,
        'username': user.username,
        'name': user.first_name or user.username,
        'phone': profile.phone if profile else '',
        'remark': profile.remark if profile else '',
        'card_type': card_type,
        'card_label': dict(MemberProfile.CARD_CHOICES).get(card_type, '月卡'),
        'expire_date': expire.strftime('%Y-%m-%d') if expire else '',
        'is_expired': bool(expire and expire < date.today()),
        'is_active': user.is_active,
        'booking_count': getattr(user, 'booking_count', 0),
        'joined_at': (profile.created_at if profile else user.date_joined).strftime('%Y-%m-%d'),
        'last_login': user.last_login.strftime('%Y-%m-%d %H:%M') if user.last_login else '—',
    }


def _member_queryset():
    """只包含学员账号（排除管理员与教练账号，避免误改/误删管理员或教练）"""
    return (User.objects.filter(is_staff=False, is_superuser=False, coach_profile__isnull=True)
            .select_related('profile').annotate(booking_count=Count('bookings')))


def member_page(request):
    if not is_manager(request.user):
        context = base_context(request, 'member')
        context.update({'need': '会员管理'})
        return render(request, 'no_permission.html', context, status=403)
    kw = request.GET.get('kw', '').strip()
    state = request.GET.get('state', '')
    qs = _member_queryset().order_by('-id')
    if kw:
        qs = qs.filter(Q(username__icontains=kw) | Q(first_name__icontains=kw)
                       | Q(profile__phone__icontains=kw))
    if state == 'on':
        qs = qs.filter(is_active=True)
    elif state == 'off':
        qs = qs.filter(is_active=False)
    pager = Pager(qs, request.GET.get('page', 1), 8)
    context = base_context(request, 'member')
    context.update({
        'kw': kw, 'state': state, 'pager': pager,
        'rows': [member_row(o) for o in pager],
        'form': MemberForm(),
        'member_total': _member_queryset().count(),
        'active_total': _member_queryset().filter(is_active=True).count(),
    })
    return render(request, 'member.html', context)


def member_api_list(request):
    if not is_manager(request.user):
        return fail('当前账号无此操作权限（需管理员）', 403)
    kw = request.GET.get('kw', '').strip()
    state = request.GET.get('state', '')
    qs = _member_queryset().order_by('-id')
    if kw:
        qs = qs.filter(Q(username__icontains=kw) | Q(first_name__icontains=kw)
                       | Q(profile__phone__icontains=kw))
    if state == 'on':
        qs = qs.filter(is_active=True)
    elif state == 'off':
        qs = qs.filter(is_active=False)
    pager = Pager(qs, request.GET.get('page', 1), 8)
    return ok({'rows': [member_row(o) for o in pager], 'pager': pager.meta()})


def member_api_detail(request):
    if not is_manager(request.user):
        return fail('当前账号无此操作权限（需管理员）', 403)
    obj = User.objects.filter(pk=request.GET.get('id'), is_staff=False).first()
    if not obj:
        return fail('会员不存在', 404)
    return ok(member_row(obj))


@require_POST
@manager_required
def member_api_save(request):
    pk = request.POST.get('id')
    instance = User.objects.filter(pk=pk, is_staff=False, is_superuser=False).first() if pk else None
    if pk and not instance:
        return fail('会员不存在或无权限修改该账号', 404)
    form = MemberForm(request.POST, instance=instance)
    if not form.is_valid():
        return fail(form_errors(form), 400)
    data = form.cleaned_data

    if instance:
        instance.username = data['username']
        instance.first_name = data['first_name']
        instance.is_active = data['is_active']
        if data['password']:
            instance.set_password(data['password'])
        instance.save()
        profile, _ = MemberProfile.objects.get_or_create(user=instance)
        profile.phone = data['phone']
        profile.remark = data['remark']
        profile.card_type = data['card_type']
        profile.expire_date = data['expire_date']
        profile.save()
        write_log(request, 'update', f'会员 {instance.username}',
                  '修改资料' + ('，重置密码' if data['password'] else ''))
        return ok({'id': instance.id})

    user = User.objects.create_user(
        username=data['username'], password=data['password'], first_name=data['first_name'])
    user.is_active = data['is_active']
    user.save(update_fields=['is_active'])
    MemberProfile.objects.create(
        user=user, phone=data['phone'], remark=data['remark'],
        card_type=data['card_type'], expire_date=data['expire_date'])
    write_log(request, 'create', f'会员 {user.username}',
              f'新增会员账号，姓名 {user.first_name}，卡种 '
              f'{dict(MemberProfile.CARD_CHOICES).get(data["card_type"], "普通会员")}')
    return ok({'id': user.id})


@require_POST
@manager_required
def member_api_toggle(request):
    obj = User.objects.filter(pk=request.POST.get('id'), is_staff=False, is_superuser=False).first()
    if not obj:
        return fail('会员不存在', 404)
    obj.is_active = not obj.is_active
    obj.save(update_fields=['is_active'])
    write_log(request, 'update', f'会员 {obj.username}', '启用账号' if obj.is_active else '停用账号')
    return ok({'is_active': obj.is_active})


@require_POST
@manager_required
def member_api_delete(request):
    obj = User.objects.filter(pk=request.POST.get('id'), is_staff=False, is_superuser=False).first()
    if not obj:
        return fail('会员不存在', 404)
    username, booking_count = obj.username, obj.bookings.count()
    obj.delete()  # 预约记录保留，登记人由 SET_NULL 置空
    write_log(request, 'delete', f'会员 {username}',
              f'删除账号，保留历史预约 {booking_count} 条（登记人置空）')
    return ok({'booking_count': booking_count})


# ============================ 操作日志 ============================
def log_page(request):
    if not is_manager(request.user):
        context = base_context(request, 'log')
        context.update({'need': '操作日志'})
        return render(request, 'no_permission.html', context, status=403)
    action = request.GET.get('action', '')
    qs = OperationLog.objects.all()
    if action:
        qs = qs.filter(action=action)
    pager = Pager(qs, request.GET.get('page', 1), 10)
    context = base_context(request, 'log')
    context.update({
        'action': action, 'pager': pager, 'rows': pager.page.object_list,
        'choices': OperationLog.ACTION_CHOICES,
        'action_map': dict(OperationLog.ACTION_CHOICES),
    })
    return render(request, 'logs.html', context)
