"""
自动化验收用例：覆盖任务书 9 大功能 + 扩展功能
运行：python manage.py test gym -v 2
"""
import io
from datetime import date, timedelta

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from openpyxl import Workbook
from PIL import Image

from .models import Booking, Category, ClubNews, Coach, Course, Feedback, MemberProfile, OperationLog


def png_file(name='x.png'):
    buf = io.BytesIO()
    Image.new('RGB', (32, 32), (255, 107, 53)).save(buf, 'PNG')
    return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')


def xlsx_file(rows):
    wb = Workbook()
    ws = wb.active
    ws.append(['课程名称', '课程分类', '授课教练', '单次价格', '课时(分钟)', '每场限员', '开课日期', '课程介绍'])
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return SimpleUploadedFile('courses.xlsx', buf.getvalue(),
                              content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


class GymBaseTest(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('admin', password='admin123',
                                              is_staff=True, is_superuser=True)
        self.member = User.objects.create_user('member', password='member123')
        self.category = Category.objects.create(name='瑜伽', sort=1)
        self.coach = Coach.objects.create(
            name='韩梅梅', phone='13800000001', category=self.category,
            hire_date=date.today())
        self.course = Course.objects.create(
            name='晨间流瑜伽', category=self.category, coach=self.coach,
            price=88, duration=60, capacity=20, start_date=date.today())
        self.booking = Booking.objects.create(
            course=self.course, member_name='张应聪', member_phone='13900000002',
            booking_date=date.today(), status='booked', created_by=self.member)

    def login(self, username, password):
        """走真实的登录接口：先取验证码，再用 Session 里的正确验证码提交"""
        client = Client()
        client.get('/captcha/')
        code = client.session['captcha_code']
        resp = client.post('/login/api/', {
            'username': username, 'password': password, 'captcha': code})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['status'])
        return client


class AuthTest(GymBaseTest):
    """功能 1：用户认证与访问控制"""

    def test_anonymous_redirected_to_login(self):
        resp = Client().get('/course/')
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/login/', resp['Location'])

    def test_ajax_anonymous_gets_json_401(self):
        resp = Client(headers={'X-Requested-With': 'XMLHttpRequest'}).get('/course/api/list/')
        self.assertEqual(resp.status_code, 401)
        self.assertFalse(resp.json()['status'])
        self.assertTrue(resp.json()['need_login'])

    def test_captcha_endpoint_returns_png(self):
        resp = Client().get('/captcha/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'image/png')
        self.assertGreater(len(resp.content), 1000)

    def test_login_rejects_wrong_captcha_and_password(self):
        client = Client()
        client.get('/captcha/')
        code = client.session['captcha_code']
        # 错误验证码
        bad = client.post('/login/api/', {'username': 'admin', 'password': 'admin123', 'captcha': 'ZZZZ'})
        self.assertEqual(bad.status_code, 400)
        self.assertIn('captcha', bad.json()['error'])
        # 验证码已失效（一次性），密码错误
        client.get('/captcha/')
        wrong = client.post('/login/api/', {
            'username': 'admin', 'password': 'badpass',
            'captcha': client.session['captcha_code']})
        self.assertEqual(wrong.status_code, 400)
        self.assertIn('username', wrong.json()['error'])

    def test_password_is_hashed(self):
        from django.contrib.auth.hashers import identify_hasher
        user = User.objects.get(username='admin')
        self.assertTrue(identify_hasher(user.password))
        self.assertNotIn('admin123', user.password)

    def test_logout_clears_session(self):
        client = self.login('admin', 'admin123')
        client.get('/logout/')
        self.assertEqual(client.get('/').status_code, 302)


class PageRenderTest(GymBaseTest):
    """功能 2：模板继承、导航、页面可访问"""

    def test_all_pages_render(self):
        client = self.login('admin', 'admin123')
        for url in ['/', '/category/', '/coach/', '/course/', '/booking/',
                    '/stats/', '/import/', '/logs/']:
            resp = client.get(url, follow=True)
            self.assertEqual(resp.status_code, 200, url)
            self.assertContains(resp, 'class="topbar"')

    def test_navbar_has_dropdown(self):
        resp = self.login('admin', 'admin123').get('/')
        self.assertContains(resp, 'dropdown-menu')


class CategoryApiTest(GymBaseTest):
    """功能 3/4/5：基础数据弹窗 Ajax 增删改查 + 校验 + 统一 JSON"""

    def setUp(self):
        super().setUp()
        self.client = self.login('admin', 'admin123')

    def test_list_json_structure(self):
        data = self.client.get('/category/api/list/?kw=瑜').json()
        self.assertTrue(data['status'])
        self.assertEqual(data['error'], None)
        self.assertEqual(data['data']['pager']['total'], 1)
        self.assertEqual(data['data']['rows'][0]['name'], '瑜伽')

    def test_create_and_update(self):
        resp = self.client.post('/category/api/save/', {'name': '力量训练', 'sort': 2, 'icon': '💪'})
        body = resp.json()
        self.assertTrue(body['status'])
        new_id = body['data']['id']
        self.assertTrue(Category.objects.filter(name='力量训练').exists())
        # 编辑
        resp = self.client.post('/category/api/save/', {
            'id': new_id, 'name': '力量塑形', 'sort': 3, 'icon': '💪'})
        self.assertTrue(resp.json()['status'])
        self.assertEqual(Category.objects.get(pk=new_id).name, '力量塑形')
        # 操作日志有记录
        self.assertTrue(OperationLog.objects.filter(action='update').exists())

    def test_field_errors_returned_as_json(self):
        resp = self.client.post('/category/api/save/', {'name': '瑜伽'})  # 重名
        self.assertEqual(resp.status_code, 400)
        self.assertIn('name', resp.json()['error'])
        self.assertIn('已存在', resp.json()['error']['name'][0])

    def test_delete_protected_category_fails(self):
        resp = self.client.post('/category/api/delete/', {'id': self.category.id})
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.json()['status'])
        self.assertTrue(Category.objects.filter(pk=self.category.id).exists())

    def test_member_cannot_write(self):
        member = self.login('member', 'member123')
        resp = member.post('/category/api/save/', {'name': '有氧'})
        self.assertEqual(resp.status_code, 403)
        self.assertIn('权限', resp.json()['error'])

    def test_member_cannot_view_logs_and_import_pages(self):
        """操作日志、批量导入属于管理员菜单，会员直接访问也要 403"""
        member = self.login('member', 'member123')
        self.assertEqual(member.get('/logs/').status_code, 403)
        self.assertEqual(member.get('/import/').status_code, 403)
        admin = self.login('admin', 'admin123')
        self.assertEqual(admin.get('/logs/').status_code, 200)
        self.assertEqual(admin.get('/import/').status_code, 200)


class CourseToggleTest(GymBaseTest):
    """管理员在课程列表上直接切换开放 / 不开放"""

    def test_admin_toggles_course_status(self):
        admin = self.login('admin', 'admin123')
        resp = admin.post('/course/api/toggle/', {'id': self.course.id})
        self.assertTrue(resp.json()['status'])
        self.assertFalse(resp.json()['data']['is_active'])
        self.assertEqual(resp.json()['data']['state'], '不开放')
        self.course.refresh_from_db()
        self.assertFalse(self.course.is_active)
        resp2 = admin.post('/course/api/toggle/', {'id': self.course.id})
        self.assertTrue(resp2.json()['data']['is_active'])
        self.course.refresh_from_db()
        self.assertTrue(self.course.is_active)

    def test_member_cannot_toggle_course(self):
        member = self.login('member', 'member123')
        resp = member.post('/course/api/toggle/', {'id': self.course.id})
        self.assertEqual(resp.status_code, 403)
        self.course.refresh_from_db()
        self.assertTrue(self.course.is_active)


class PaginationSearchTest(GymBaseTest):
    """功能 4：自定义分页 + 搜索保留"""

    def test_pagination_and_ellipsis(self):
        for i in range(60):
            Category.objects.create(name=f'分类{i:02d}', sort=50 + i)
        # 共 61 条，每页 8 条 -> 8 页，中间页触发省略号
        data = self.login('admin', 'admin123').get('/category/api/list/?page=5').json()
        pager = data['data']['pager']
        self.assertEqual(pager['total'], 61)
        self.assertEqual(pager['total_pages'], 8)
        self.assertEqual(pager['page'], 5)
        self.assertIn('...', pager['numbers'])
        self.assertEqual(pager['numbers'][0], 1)
        self.assertEqual(pager['numbers'][-1], 8)

    def test_search_keeps_keyword(self):
        resp = self.login('admin', 'admin123').get('/course/?kw=瑜伽&page=1')
        self.assertContains(resp, 'value="瑜伽"')


class BookingTest(GymBaseTest):
    """功能 6：业务记录、状态 choices、自动关联登录用户、外键关联"""

    def test_created_by_is_current_user(self):
        member = self.login('member', 'member123')
        resp = member.post('/booking/api/save/', {
            'course': self.course.id, 'member_name': '李四', 'member_phone': '13700000003',
            'booking_date': date.today().isoformat(), 'status': 'booked', 'note': ''})
        self.assertTrue(resp.json()['status'])
        obj = Booking.objects.get(member_name='李四')
        self.assertEqual(obj.created_by, self.member)

    def test_status_display_and_choices(self):
        data = self.login('admin', 'admin123').get('/booking/api/list/').json()
        self.assertEqual(data['data']['rows'][0]['status_display'], '已预约')

    def test_member_cancels_own_booking_with_reason(self):
        member = self.login('member', 'member123')
        resp = member.post('/booking/api/status/', {
            'id': self.booking.id, 'status': 'cancelled', 'reason': '临时加班'})
        self.assertTrue(resp.json()['status'])
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, 'cancelled')
        self.assertEqual(self.booking.cancel_reason, '临时加班')

    def test_member_cancel_requires_reason(self):
        member = self.login('member', 'member123')
        resp = member.post('/booking/api/status/', {'id': self.booking.id, 'status': 'cancelled'})
        self.assertEqual(resp.status_code, 400)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, 'booked')

    def test_member_cannot_cancel_others_booking(self):
        member = self.login('member', 'member123')
        other = Booking.objects.create(course=self.course, member_name='他人', member_phone='13600000007',
                                       booking_date=date.today(), created_by=self.admin)
        resp = member.post('/booking/api/status/', {
            'id': other.id, 'status': 'cancelled', 'reason': '随便'})
        self.assertEqual(resp.status_code, 403)

    def test_coach_filter_on_booking_list(self):
        coach2 = Coach.objects.create(name='胡泰华', phone='13800000002',
                                      category=self.category, hire_date=date.today())
        course2 = Course.objects.create(name='增肌训练营', category=self.category, coach=coach2,
                                        price=128, duration=75, capacity=16, start_date=date.today())
        Booking.objects.create(course=course2, member_name='王五', member_phone='13500000005',
                               booking_date=date.today(), created_by=self.member)
        admin = self.login('admin', 'admin123')
        rows = admin.get('/booking/api/list/?coach=%d' % coach2.id).json()['data']['rows']
        self.assertEqual({r['member_name'] for r in rows}, {'王五'})
        self.assertEqual({r['coach_name'] for r in rows}, {'胡泰华'})
        all_rows = admin.get('/booking/api/list/').json()['data']['rows']
        self.assertEqual(len(all_rows), 2)

    def test_booking_coach_must_match_course(self):
        coach2 = Coach.objects.create(name='赵教练', phone='13800000003',
                                      category=self.category, hire_date=date.today())
        member = self.login('member', 'member123')
        resp = member.post('/booking/api/save/', {
            'coach': coach2.id, 'course': self.course.id, 'member_name': '李四',
            'member_phone': '13700000003', 'booking_date': date.today().isoformat(),
            'status': 'booked', 'note': ''})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('coach', resp.json()['error'])

    def test_member_only_sees_own_records(self):
        member = self.login('member', 'member123')
        Booking.objects.create(course=self.course, member_name='他人', member_phone='13600000004',
                               booking_date=date.today(), created_by=self.admin)
        data = member.get('/booking/api/list/').json()
        names = [r['member_name'] for r in data['data']['rows']]
        self.assertIn('张应聪', names)
        self.assertNotIn('他人', names)

    def test_member_cannot_delete(self):
        member = self.login('member', 'member123')
        resp = member.post('/booking/api/delete/', {'id': self.booking.id})
        self.assertEqual(resp.status_code, 403)

    def test_batch_status_update(self):
        admin = self.login('admin', 'admin123')
        resp = admin.post('/booking/api/batch-status/', {'ids[]': [self.booking.id], 'status': 'checked'})
        self.assertTrue(resp.json()['status'])
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, 'checked')

    def test_invalid_phone_rejected(self):
        admin = self.login('admin', 'admin123')
        resp = admin.post('/booking/api/save/', {
            'course': self.course.id, 'member_name': '王五', 'member_phone': '123',
            'booking_date': date.today().isoformat(), 'status': 'booked'})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('member_phone', resp.json()['error'])

    def test_cancel_requires_reason_and_clears_on_reopen(self):
        admin = self.login('admin', 'admin123')
        payload = {
            'id': self.booking.id, 'course': self.course.id, 'member_name': '张应聪',
            'member_phone': '13900000002', 'booking_date': date.today().isoformat()}
        # 取消但没写原因 -> 字段级错误
        bad = admin.post('/booking/api/save/', dict(payload, status='cancelled', cancel_reason=''))
        self.assertEqual(bad.status_code, 400)
        self.assertIn('cancel_reason', bad.json()['error'])
        # 填了原因 -> 保存成功，列表里带原因
        good = admin.post('/booking/api/save/', dict(payload, status='cancelled', cancel_reason='临时加班'))
        self.assertTrue(good.json()['status'])
        row = admin.get('/booking/api/list/').json()['data']['rows'][0]
        self.assertEqual(row['cancel_reason'], '临时加班')
        # 改回「已预约」后原因自动清空，避免脏数据
        admin.post('/booking/api/save/', dict(payload, status='booked', cancel_reason='临时加班'))
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.cancel_reason, '')

    def test_batch_cancel_requires_reason(self):
        admin = self.login('admin', 'admin123')
        bad = admin.post('/booking/api/batch-status/', {'ids[]': [self.booking.id], 'status': 'cancelled'})
        self.assertEqual(bad.status_code, 400)
        good = admin.post('/booking/api/batch-status/', {
            'ids[]': [self.booking.id], 'status': 'cancelled', 'reason': '场地检修'})
        self.assertTrue(good.json()['status'])
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, 'cancelled')
        self.assertEqual(self.booking.cancel_reason, '场地检修')


class UploadTest(GymBaseTest):
    """功能 8：图片上传 + 列表预览"""

    def test_course_cover_upload_and_preview_url(self):
        admin = self.login('admin', 'admin123')
        resp = admin.post('/course/api/save/', {
            'name': '夜跑燃脂', 'category': self.category.id, 'coach': self.coach.id,
            'price': '66.00', 'duration': 45, 'capacity': 30,
            'start_date': date.today().isoformat(), 'description': '测试',
            'cover': png_file('cover.png')})
        self.assertTrue(resp.json()['status'])
        obj = Course.objects.get(name='夜跑燃脂')
        self.assertTrue(obj.cover)
        rows = admin.get('/course/api/list/').json()['data']['rows']
        row = [r for r in rows if r['name'] == '夜跑燃脂'][0]
        self.assertIn('/media/course/', row['cover'])

    def test_coach_avatar_upload(self):
        admin = self.login('admin', 'admin123')
        resp = admin.post('/coach/api/save/', {
            'name': '李雷', 'phone': '13500000005', 'category': self.category.id,
            'level': 'senior', 'specialty': '搏击', 'hire_date': date.today().isoformat(),
            'avatar': png_file('avatar.png')})
        self.assertTrue(resp.json()['status'])
        self.assertTrue(Coach.objects.get(name='李雷').avatar)


class StatsTest(GymBaseTest):
    """功能 7：统计图表接口（真实聚合）"""

    def test_stats_api_aggregation(self):
        Booking.objects.create(course=self.course, member_name='A', member_phone='13100000001',
                               booking_date=date.today(), status='checked', created_by=self.admin)
        data = self.login('admin', 'admin123').get('/stats/api/?days=14').json()
        self.assertTrue(data['status'])
        bar = data['data']['bar']
        self.assertIn('瑜伽', bar['categories'])
        line = data['data']['line']
        self.assertEqual(len(line['dates']), 14)
        self.assertEqual(sum(line['counts']), 2)  # 两笔今日预约
        pie = {i['name']: i['value'] for i in data['data']['pie']['data']}
        self.assertEqual(pie['已签到'], 1)

    def test_coach_dimension_aggregation(self):
        coach_data = self.login('admin', 'admin123').get('/stats/api/').json()['data']['coach']
        self.assertIn('韩梅梅', coach_data['names'])
        self.assertEqual(len(coach_data['names']), len(coach_data['courses']))
        index = coach_data['names'].index('韩梅梅')
        self.assertEqual(coach_data['courses'][index], 1)
        self.assertEqual(coach_data['bookings'][index], 1)
        self.assertEqual(sum(coach_data['bookings']), Booking.objects.count())


class SwitchAccountTest(GymBaseTest):
    """扩展功能：登录状态下切换账号"""

    def test_switch_to_member_changes_session_and_permission(self):
        admin = self.login('admin', 'admin123')
        resp = admin.post('/account/switch/api/', {'username': 'member', 'password': 'member123'})
        self.assertTrue(resp.json()['status'])
        self.assertEqual(resp.json()['data']['role'], 'member')
        home = admin.get('/').content.decode()
        self.assertIn('member', home)  # 顶栏已换成新账号
        denied = admin.post('/category/api/save/', {'name': '切换后新增'})
        self.assertEqual(denied.status_code, 403)

    def test_switch_back_to_admin(self):
        member = self.login('member', 'member123')
        resp = member.post('/account/switch/api/', {'username': 'admin', 'password': 'admin123'})
        self.assertTrue(resp.json()['status'])
        self.assertEqual(resp.json()['data']['role'], 'manager')

    def test_wrong_password_keeps_current_account(self):
        admin = self.login('admin', 'admin123')
        resp = admin.post('/account/switch/api/', {'username': 'member', 'password': 'bad'})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('username', resp.json()['error'])
        still_admin = admin.post('/category/api/save/', {'name': '切换失败后新增', 'icon': '💪', 'sort': 9})
        self.assertTrue(still_admin.json()['status'])

    def test_switch_same_account_and_empty_fields_rejected(self):
        admin = self.login('admin', 'admin123')
        same = admin.post('/account/switch/api/', {'username': 'admin', 'password': 'admin123'})
        self.assertEqual(same.status_code, 400)
        self.assertIn('当前已登录', same.json()['error']['username'][0])
        empty = admin.post('/account/switch/api/', {'username': '', 'password': ''})
        self.assertEqual(empty.status_code, 400)
        self.assertIn('password', empty.json()['error'])


class MemberManagementTest(GymBaseTest):
    """扩展功能：管理员新增/管理会员账号"""

    def test_manager_creates_member_who_can_login(self):
        c = self.login('admin', 'admin123')
        resp = c.post('/member/api/save/', {
            'username': 'wangwei', 'first_name': '王伟', 'phone': '13700000003',
            'password': 'abc123', 'remark': '年卡会员', 'is_active': 'on'})
        self.assertTrue(resp.json()['status'])
        user = User.objects.get(username='wangwei')
        self.assertFalse(user.is_staff)
        self.assertEqual(user.first_name, '王伟')
        self.assertTrue(user.check_password('abc123'))
        self.assertEqual(user.profile.phone, '13700000003')

        member_client = self.login('wangwei', 'abc123')  # 新账号可直接登录
        self.assertEqual(member_client.get('/member/').status_code, 403)
        denied = member_client.post('/member/api/save/', {
            'username': 'hacker', 'first_name': '越权', 'password': '123'})
        self.assertEqual(denied.status_code, 403)

    def test_duplicate_username_and_bad_fields_rejected(self):
        c = self.login('admin', 'admin123')
        dup = c.post('/member/api/save/', {'username': 'member', 'first_name': '重复', 'password': '123'})
        self.assertEqual(dup.status_code, 400)
        self.assertIn('username', dup.json()['error'])
        bad = c.post('/member/api/save/', {
            'username': 'okname', 'first_name': '', 'phone': '123456', 'password': '1'})
        errors = bad.json()['error']
        self.assertIn('first_name', errors)
        self.assertIn('phone', errors)
        self.assertIn('password', errors)
        # 会员接口不能碰管理员账号
        self.assertEqual(c.post('/member/api/save/', {
            'id': self.admin.id, 'username': 'admin', 'first_name': '改管理员',
            'password': 'x'}).status_code, 404)

    def test_edit_member_and_reset_password(self):
        target = User.objects.create_user('liumin', password='old123', first_name='刘')
        c = self.login('admin', 'admin123')
        resp = c.post('/member/api/save/', {
            'id': target.id, 'username': 'liumin', 'first_name': '刘敏', 'phone': '13600000004',
            'password': 'new123', 'remark': '私教客户', 'is_active': 'on'})
        self.assertTrue(resp.json()['status'])
        target.refresh_from_db()
        self.assertEqual(target.first_name, '刘敏')
        self.assertTrue(target.check_password('new123'))
        self.assertFalse(target.check_password('old123'))
        self.assertEqual(target.profile.remark, '私教客户')

        # 编辑时密码留空 = 不修改
        c.post('/member/api/save/', {
            'id': target.id, 'username': 'liumin', 'first_name': '刘敏', 'password': '', 'is_active': 'on'})
        target.refresh_from_db()
        self.assertTrue(target.check_password('new123'))

    def test_card_type_and_expire_date(self):
        c = self.login('admin', 'admin123')
        resp = c.post('/member/api/save/', {
            'username': 'tempuser', 'first_name': '临时卡会员', 'password': '123456',
            'card_type': 'temp', 'expire_date': '2026-12-31'})
        self.assertTrue(resp.json()['status'])
        target = User.objects.get(username='tempuser')
        self.assertEqual(target.profile.card_type, 'temp')
        self.assertEqual(str(target.profile.expire_date), '2026-12-31')

        # 临时卡不填到期日 → 字段级错误
        bad = c.post('/member/api/save/', {
            'username': 'temp2', 'first_name': '缺日期', 'password': '123456', 'card_type': 'temp'})
        self.assertEqual(bad.status_code, 400)
        self.assertIn('expire_date', bad.json()['error'])

        # 不选卡种时默认月卡（兼容旧调用）
        c.post('/member/api/save/', {'username': 'plainuser', 'first_name': '普通学员', 'password': '123456'})
        self.assertEqual(User.objects.get(username='plainuser').profile.card_type, 'month')

    def test_expired_temp_card_flagged_in_list(self):
        target = User.objects.create_user('oldtimer', password='123456', first_name='过期会员')
        MemberProfile.objects.create(user=target, card_type='temp', expire_date=date(2026, 1, 1))
        data = self.login('admin', 'admin123').get('/member/api/list/?kw=oldtimer').json()['data']
        row = data['rows'][0]
        self.assertEqual(row['card_label'], '临时卡')
        self.assertTrue(row['is_expired'])
        self.assertEqual(row['expire_date'], '2026-01-01')

    def test_expired_card_blocks_new_booking(self):
        target = User.objects.create_user('expiredguy', password='123456', first_name='过期会员')
        MemberProfile.objects.create(user=target, card_type='temp', expire_date=date(2026, 1, 1))
        c = self.login('expiredguy', '123456')
        resp = c.post('/booking/api/save/', {
            'course': self.course.id, 'member_name': '过期会员', 'member_phone': '13500000006',
            'booking_date': date.today().isoformat(), 'status': 'booked'})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('过期', resp.json()['error'])
        # 管理员不受会员卡限制（线下帮登记）
        admin = self.login('admin', 'admin123')
        ok_resp = admin.post('/booking/api/save/', {
            'course': self.course.id, 'member_name': '过期会员', 'member_phone': '13500000006',
            'booking_date': date.today().isoformat(), 'status': 'booked'})
        self.assertTrue(ok_resp.json()['status'])

    def test_member_dashboard_shows_remaining_days(self):
        MemberProfile.objects.create(user=self.member, card_type='annual',
                                     expire_date=date.today() + timedelta(days=10))
        member = self.login('member', 'member123')
        html = member.get('/').content.decode()
        self.assertIn('剩余天数', html)
        self.assertIn('card-days', html)
        self.assertIn('>10</b>', html)

    def test_member_dashboard_shows_overdue_days(self):
        MemberProfile.objects.create(user=self.member, card_type='temp',
                                     expire_date=date.today() - timedelta(days=3))
        member = self.login('member', 'member123')
        html = member.get('/').content.decode()
        self.assertIn('已过期 3 天', html)

    def test_member_dashboard_long_term_card(self):
        MemberProfile.objects.create(user=self.member, card_type='annual')
        member = self.login('member', 'member123')
        html = member.get('/').content.decode()
        self.assertIn('长期有效', html)

    def test_member_cannot_view_stats(self):
        c = self.login('member', 'member123')
        self.assertEqual(c.get('/stats/').status_code, 403)
        self.assertEqual(c.get('/stats/api/?days=7').status_code, 403)

    def test_member_dashboard_is_personal(self):
        c = self.login('member', 'member123')
        html = c.get('/').content.decode('utf-8')
        self.assertIn('我的健身看板', html)
        self.assertNotIn('今日健身运营看板', html)

    def test_coach_account_not_listed_as_student(self):
        coach_user = User.objects.create_user('coachacc', password='x123456')
        Coach.objects.create(name='测试教练', phone='13800000010', category=self.category,
                             hire_date=date.today(), user=coach_user)
        c = self.login('admin', 'admin123')
        rows = c.get('/member/api/list/').json()['data']['rows']
        self.assertNotIn('coachacc', [r['username'] for r in rows])

    def test_week_card_label(self):
        c = self.login('admin', 'admin123')
        c.post('/member/api/save/', {'username': 'weekly', 'first_name': '周卡学员',
                                     'password': '123456', 'card_type': 'week'})
        rows = c.get('/member/api/list/?kw=weekly').json()['data']['rows']
        self.assertEqual(rows[0]['card_label'], '周卡')

    def test_toggle_disable_blocks_login(self):
        target = User.objects.create_user('zhaolei', password='lei123', first_name='赵磊')
        c = self.login('admin', 'admin123')
        resp = c.post('/member/api/toggle/', {'id': target.id})
        self.assertFalse(resp.json()['data']['is_active'])
        target.refresh_from_db()
        self.assertFalse(target.is_active)
        self.assertIsNone(authenticate(username='zhaolei', password='lei123'))
        c.post('/member/api/toggle/', {'id': target.id})
        target.refresh_from_db()
        self.assertTrue(target.is_active)

    def test_delete_member_keeps_bookings(self):
        c = self.login('admin', 'admin123')
        resp = c.post('/member/api/delete/', {'id': self.member.id})
        self.assertTrue(resp.json()['status'])
        self.assertFalse(User.objects.filter(username='member').exists())
        self.booking.refresh_from_db()
        self.assertIsNone(self.booking.created_by)  # 历史预约保留，登记人置空


class CoachAccountTest(GymBaseTest):
    """扩展功能：教练登录账号（低于管理员一级，看自己课程与学员）"""

    def setUp(self):
        super().setUp()
        self.coach2 = Coach.objects.create(
            name='林薇', phone='13800000009', category=self.category, hire_date=date.today())
        self.course2 = Course.objects.create(
            name='晚间普拉提', category=self.category, coach=self.coach2,
            price=99, duration=45, capacity=15, start_date=date.today())
        self.booking2 = Booking.objects.create(
            course=self.course2, member_name='别人家的学员', member_phone='13700000009',
            booking_date=date.today(), status='booked')
        self.coach_user = User.objects.create_user(
            'handong', password='coach123', first_name='韩梅梅')
        self.coach.user = self.coach_user
        self.coach.save(update_fields=['user'])

    def test_coach_marks_own_booking_checked_then_finished(self):
        c = self.login('handong', 'coach123')
        resp = c.post('/booking/api/status/', {'id': self.booking.id, 'status': 'checked'})
        self.assertTrue(resp.json()['status'])
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, 'checked')
        resp2 = c.post('/booking/api/status/', {'id': self.booking.id, 'status': 'finished'})
        self.assertTrue(resp2.json()['status'])
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, 'finished')

    def test_coach_cannot_touch_other_coach_booking(self):
        c = self.login('handong', 'coach123')
        resp = c.post('/booking/api/status/', {'id': self.booking2.id, 'status': 'checked'})
        self.assertEqual(resp.status_code, 403)
        self.booking2.refresh_from_db()
        self.assertEqual(self.booking2.status, 'booked')

    def test_coach_cannot_cancel_booking(self):
        c = self.login('handong', 'coach123')
        resp = c.post('/booking/api/status/', {'id': self.booking.id, 'status': 'cancelled'})
        self.assertEqual(resp.status_code, 403)

    def test_coach_only_sees_own_courses(self):
        c = self.login('handong', 'coach123')
        rows = c.get('/course/api/list/').json()['data']['rows']
        self.assertEqual([r['name'] for r in rows], ['晨间流瑜伽'])
        page = c.get('/course/').content.decode()
        self.assertIn('晨间流瑜伽', page)
        self.assertNotIn('晚间普拉提', page)
        self.assertEqual(c.get('/course/api/detail/?id=%s' % self.course2.id).status_code, 403)

    def test_coach_only_sees_own_students_bookings(self):
        c = self.login('handong', 'coach123')
        rows = c.get('/booking/api/list/').json()['data']['rows']
        self.assertEqual([r['member_name'] for r in rows], ['张应聪'])
        self.assertEqual(
            c.get('/booking/api/detail/?id=%s' % self.booking2.id).status_code, 403)

    def test_coach_is_readonly_and_has_no_admin_pages(self):
        c = self.login('handong', 'coach123')
        self.assertEqual(c.post('/course/api/save/', {'name': '教练改课'}).status_code, 403)
        self.assertEqual(c.post('/booking/api/save/', {
            'course': self.course.id, 'member_name': '教练登记', 'member_phone': '13800000000',
            'booking_date': date.today().isoformat(), 'status': 'booked'}).status_code, 403)
        self.assertEqual(c.get('/member/').status_code, 403)
        self.assertEqual(c.get('/logs/').status_code, 403)
        self.assertEqual(c.get('/import/').status_code, 403)
        data = c.get('/stats/api/?days=7').json()['data']
        self.assertEqual(data['kpi']['course'], 1)
        self.assertEqual(len(data['coach']['names']), 1)


class NewsTest(GymBaseTest):
    """俱乐部动态：管理员发布，三种角色都能看"""

    def test_admin_publishes_news(self):
        admin = self.login('admin', 'admin123')
        resp = admin.post('/news/api/save/', {
            'title': '元旦闭馆通知', 'content': '1 月 1 日全天闭馆，1 月 2 日恢复排课。', 'is_pinned': 'on'})
        self.assertTrue(resp.json()['status'])
        obj = ClubNews.objects.get(title='元旦闭馆通知')
        self.assertEqual(obj.created_by, self.admin)
        self.assertTrue(obj.is_pinned)

    def test_news_content_too_short_rejected(self):
        admin = self.login('admin', 'admin123')
        resp = admin.post('/news/api/save/', {'title': '短', 'content': '太短'})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('content', resp.json()['error'])

    def test_all_roles_can_read_news(self):
        ClubNews.objects.create(title='全员可见', content='教练和学员都能看到这条动态。',
                                created_by=self.admin)
        for name, pwd in (('admin', 'admin123'), ('member', 'member123')):
            c = self.login(name, pwd)
            self.assertEqual(c.get('/news/').status_code, 200)
            rows = c.get('/news/api/list/').json()['data']['rows']
            self.assertEqual(rows[0]['title'], '全员可见')

    def test_member_cannot_publish_or_delete_news(self):
        member = self.login('member', 'member123')
        resp = member.post('/news/api/save/', {'title': '学员发的', 'content': '这条不应该发出去。'})
        self.assertEqual(resp.status_code, 403)
        ClubNews.objects.create(title='管理员发的', content='正常动态内容。', created_by=self.admin)
        item = ClubNews.objects.get(title='管理员发的')
        resp2 = member.post('/news/api/delete/', {'id': item.id})
        self.assertEqual(resp2.status_code, 403)
        self.assertEqual(member.get('/news/api/detail/?id=%d' % item.id).status_code, 403)


class FeedbackTest(GymBaseTest):
    """意见反馈：三种角色都能发布，管理员统一处理"""

    def test_member_and_coach_can_submit(self):
        member = self.login('member', 'member123')
        resp = member.post('/feedback/api/save/', {
            'type': 'course', 'title': '希望增加晚间课程', 'content': '晚上 20 点后没有团课，下班赶不上。', 'contact': '13900000001'})
        self.assertTrue(resp.json()['status'])
        self.assertEqual(Feedback.objects.get(title='希望增加晚间课程').created_by, self.member)

        coach_user = User.objects.create_user('coachfeed', password='c12345')
        self.coach.user = coach_user
        self.coach.save(update_fields=['user'])
        coach = self.login('coachfeed', 'c12345')
        resp2 = coach.post('/feedback/api/save/', {
            'type': 'facility', 'title': '更衣室热水不稳', 'content': '淋浴热水忽冷忽热，建议检修。'})
        self.assertTrue(resp2.json()['status'])

    def test_feedback_content_too_short_rejected(self):
        member = self.login('member', 'member123')
        resp = member.post('/feedback/api/save/', {'type': 'other', 'title': '短', 'content': '太短'})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('content', resp.json()['error'])

    def test_member_only_sees_own_feedback_admin_sees_all(self):
        Feedback.objects.create(type='other', title='学员的反馈', content='学员自己写的反馈内容。',
                                created_by=self.member)
        others = Feedback.objects.create(type='other', title='教练的反馈', content='教练写的反馈内容。',
                                         created_by=self.admin)
        member = self.login('member', 'member123')
        rows = member.get('/feedback/api/list/').json()['data']['rows']
        self.assertEqual([r['title'] for r in rows], ['学员的反馈'])
        admin = self.login('admin', 'admin123')
        rows2 = admin.get('/feedback/api/list/').json()['data']['rows']
        self.assertEqual({r['title'] for r in rows2}, {'学员的反馈', '教练的反馈'})
        resp = member.get('/feedback/api/detail/?id=%d' % others.id)
        self.assertEqual(resp.status_code, 403)

    def test_admin_reply_marks_resolved(self):
        item = Feedback.objects.create(type='facility', title='热水不稳', content='淋浴忽冷忽热。',
                                       created_by=self.member)
        admin = self.login('admin', 'admin123')
        resp = admin.post('/feedback/api/reply/', {'id': item.id, 'reply': '已安排师傅检修'})
        self.assertTrue(resp.json()['status'])
        item.refresh_from_db()
        self.assertEqual(item.status, 'resolved')
        self.assertEqual(item.reply, '已安排师傅检修')

    def test_member_cannot_reply_or_delete(self):
        item = Feedback.objects.create(type='other', title='自己的反馈', content='内容够长了吧。',
                                       created_by=self.member)
        member = self.login('member', 'member123')
        self.assertEqual(member.post('/feedback/api/reply/', {'id': item.id, 'reply': '自己回复'}).status_code, 403)
        self.assertEqual(member.post('/feedback/api/delete/', {'id': item.id}).status_code, 403)


class ExcelTest(GymBaseTest):
    """功能 9：Excel 批量导入 + 扩展导出"""

    def test_import_skips_duplicates_and_reports_errors(self):
        admin = self.login('admin', 'admin123')
        upload = xlsx_file([
            ['晨间流瑜伽', '瑜伽', '韩梅梅', 88, 60, 20, date.today().isoformat(), '重复课程'],
            ['燃脂搏击', '搏击格斗', '韩梅梅', 99, 45, 18, date.today().isoformat(), '新课程'],
            ['错误课程', '瑜伽', '不存在教练', 50, 30, 10, date.today().isoformat(), ''],
        ])
        resp = admin.post('/import/api/upload/', {'file': upload})
        data = resp.json()['data']
        self.assertTrue(resp.json()['status'])
        self.assertEqual(data['success'], 1)
        self.assertEqual(data['skipped'], 1)
        self.assertEqual(data['failed'], 1)
        self.assertTrue(Category.objects.filter(name='搏击格斗').exists())

    def test_template_download(self):
        admin = self.login('admin', 'admin123')
        resp = admin.get('/import/template/')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('spreadsheetml', resp['Content-Type'])

    def test_export_course_excel(self):
        admin = self.login('admin', 'admin123')
        resp = admin.get('/export/course/')
        self.assertEqual(resp.status_code, 200)
        wb = Workbook()
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(resp.content))
        self.assertEqual(wb.active.max_row, 2)  # 表头 + 1 条课程

    def test_export_member_excel(self):
        from openpyxl import load_workbook
        admin = self.login('admin', 'admin123')
        resp = admin.get('/export/member/')
        self.assertEqual(resp.status_code, 200)
        wb = load_workbook(io.BytesIO(resp.content))
        self.assertEqual(wb.active.max_row, 2)  # 表头 + 1 个会员（member）
        self.assertIn('会员卡', [c.value for c in wb.active[1]])

    def test_member_cannot_export(self):
        member = self.login('member', 'member123')
        self.assertEqual(member.get('/export/booking/').status_code, 403)
