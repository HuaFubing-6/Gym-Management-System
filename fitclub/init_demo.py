"""
初始化演示数据（可重复执行，已存在的数据会跳过）
用法：python init_demo.py
"""
import os
import random
from datetime import date, datetime, timedelta
from decimal import Decimal

import django
from PIL import Image, ImageDraw, ImageFont

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'fitclub.settings')
django.setup()

from django.conf import settings
from django.contrib.auth.models import User

from gym.models import Booking, Category, ClubNews, Coach, Course, Feedback, MemberProfile, OperationLog

random.seed(20261126)

COVER_COLORS = [
    ((255, 106, 43), (255, 47, 109)),
    ((109, 183, 255), (63, 94, 251)),
    ((201, 255, 77), (46, 230, 168)),
    ((255, 214, 102), (255, 106, 43)),
    ((155, 89, 255), (255, 47, 109)),
    ((46, 230, 168), (32, 178, 170)),
]


def font(size, bold=False):
    candidates = [r'C:\Windows\Fonts\msyhbd.ttc', r'C:\Windows\Fonts\msyh.ttc', r'C:\Windows\Fonts\arial.ttf']
    if not bold:
        candidates = [r'C:\Windows\Fonts\msyh.ttc', r'C:\Windows\Fonts\arial.ttf']
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def make_cover(name, label, filename):
    """生成课程封面：渐变色块 + 课程名 + 分类标签"""
    width, height = 720, 480
    c1, c2 = random.choice(COVER_COLORS)
    image = Image.new('RGB', (width, height), c1)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        ratio = y / height
        draw.line([(0, y), (width, y)],
                  fill=(int(c1[0] + (c2[0] - c1[0]) * ratio),
                        int(c1[1] + (c2[1] - c1[1]) * ratio),
                        int(c1[2] + (c2[2] - c1[2]) * ratio)))
    # 深色遮罩 + 装饰斜线
    overlay = Image.new('RGBA', (width, height), (10, 12, 16, 120))
    image = Image.alpha_composite(image.convert('RGBA'), overlay)
    draw = ImageDraw.Draw(image)
    for i in range(-height, width, 110):
        draw.line([(i, height), (i + height, 0)], fill=(255, 255, 255, 18), width=2)
    draw.rectangle([(48, 62), (58, 168)], fill=(255, 106, 43))
    draw.text((78, 78), label, font=font(24), fill=(255, 255, 255, 210))
    title_font = font(52, bold=True)
    text = name
    draw.text((78, 128), text, font=title_font, fill=(255, 255, 255, 255))
    draw.text((78, height - 74), 'FITPULSE  ·  COURSE', font=font(20), fill=(255, 255, 255, 160))
    path = os.path.join(settings.MEDIA_ROOT, f'course/202611/{filename}.jpg')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    image.convert('RGB').save(path, quality=88)
    return f'course/202611/{filename}.jpg'


def make_avatar(name, filename):
    """生成教练头像：圆形渐变 + 姓氏"""
    size = 320
    c1, c2 = random.choice(COVER_COLORS)
    image = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for y in range(size):
        ratio = y / size
        draw.line([(0, y), (size, y)],
                  fill=(int(c1[0] + (c2[0] - c1[0]) * ratio),
                        int(c1[1] + (c2[1] - c1[1]) * ratio),
                        int(c1[2] + (c2[2] - c1[2]) * ratio), 255))
    mask = Image.new('L', (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size, size], fill=255)
    image.putalpha(mask)
    draw = ImageDraw.Draw(image)
    initial = name[0]
    draw.text((size // 2 - 52, size // 2 - 70), initial, font=font(110, bold=True),
              fill=(255, 255, 255, 240))
    path = os.path.join(settings.MEDIA_ROOT, f'coach/202611/{filename}.png')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    image.save(path)
    return f'coach/202611/{filename}.png'


# ------------------------- 1. 账号 -------------------------
def ensure_user(username, password, first_name, is_staff=False):
    user = User.objects.filter(username=username).first()
    if user is None:
        user = User.objects.create_user(username=username, password=password, first_name=first_name)
    user.first_name = first_name
    user.is_staff = is_staff
    user.is_superuser = is_staff
    user.set_password(password)
    user.save()
    return user


admin = ensure_user('盖亚', '123', '张应聪', True)
member = ensure_user('member', 'member123', '李会员', False)

# 会员档案（会员管理页展示手机号 / 备注 / 卡种）
MemberProfile.objects.get_or_create(
    user=member, defaults={'phone': '13800001111', 'remark': '年卡会员', 'card_type': 'annual'})

# 另外几个会员账号，便于演示「管理员新增会员」后的列表效果
DEMO_MEMBERS = [
    ('wangfang', '王芳', '13800002222', '月卡转长期', 'month', None),
    ('liuyang', '刘洋', '13900003333', '年卡会员', 'annual', None),
    ('chenjing', '陈静', '13700004444', '体验课转正', 'temp', date(2026, 12, 5)),
    ('zhaolei', '赵磊', '13600005555', '临时卡已过期', 'temp', date(2026, 11, 10)),
    ('guxiao', '顾晓', '13500006666', '周边上班族', 'week', None),
]
for username, name, phone, remark, card_type, expire in DEMO_MEMBERS:
    u = ensure_user(username, 'member123', name, False)
    MemberProfile.objects.get_or_create(user=u, defaults={
        'phone': phone, 'remark': remark,
        'card_type': card_type, 'expire_date': expire})

# 演示学员账号「奶龙 / 123」（年卡），与 README 中的三个演示角色保持一致
nailong = ensure_user('奶龙', '123', '沈', False)
MemberProfile.objects.get_or_create(
    user=nailong, defaults={'phone': '13800009999', 'remark': '年卡会员', 'card_type': 'annual'})

# ------------------------- 2. 分类 -------------------------
CATEGORIES = [
    ('瑜伽', '🧘', 1, '柔韧、呼吸与体态'),
    ('力量训练', '🏋', 2, '增肌、塑形与力量提升'),
    ('有氧燃脂', '🚴', 3, '心肺与减脂'),
    ('搏击格斗', '🥊', 4, '拳击、搏击与体能'),
    ('普拉提', '🤸', 5, '核心控制与产后修复'),
]
categories = {}
for name, icon, sort, remark in CATEGORIES:
    obj, _ = Category.objects.get_or_create(name=name, defaults={
        'icon': icon, 'sort': sort, 'remark': remark})
    categories[name] = obj

# ------------------------- 3. 教练 -------------------------
COACHES = [
    ('林薇', '13800001111', '瑜伽', 'senior', '哈他瑜伽、阴瑜伽', '2021-03-08', '十年瑜伽教学经验，擅长体态评估与一对一私教。'),
    ('陈子豪', '13900002222', '力量训练', 'senior', '增肌、体态矫正', '2020-07-15', '国家健身教练认证，带过多期增肌训练营。'),
    ('赵一鸣', '13700003333', '有氧燃脂', 'middle', '燃脂操、动感单车', '2022-05-20', '课堂氛围活跃，擅长小班燃脂课。'),
    ('苏晴', '13600004444', '普拉提', 'middle', '普拉提器械、产后修复', '2023-02-14', '专注女性核心训练与产后康复。'),
    ('韩东', '13500005555', '搏击格斗', 'senior', '拳击、自由搏击', '2019-11-01', '前职业拳手，注重动作规范与体能储备。'),
    ('许安然', '13400006666', '瑜伽', 'junior', '流瑜伽、冥想', '2024-06-03', '新人教练，课程节奏轻快，适合零基础会员。'),
    # 补充：演示账号「胡泰华」对应的教练档案，主授增肌训练营
    ('胡泰华', '13300007777', '力量训练', 'senior', '增肌训练营、力量提升', '2022-09-01', '团队项目负责人，主授增肌训练营与力量课程。'),
]
coaches = {}
for name, phone, cat, level, specialty, hire, intro in COACHES:
    obj, created = Coach.objects.get_or_create(name=name, defaults={
        'phone': phone, 'category': categories[cat], 'level': level,
        'specialty': specialty, 'hire_date': hire, 'intro': intro, 'is_active': True})
    if created and not obj.avatar:
        obj.avatar = make_avatar(name, f'coach_{name}')
        obj.save()
    coaches[name] = obj

# 教练登录账号：只能看自己的课程和自己课程的学员预约
COACH_ACCOUNTS = [
    ('胡泰华', '胡泰华', '123'),
    ('handong', '韩东', 'coach123'),
    ('suqing', '苏晴', 'coach123'),
]
for username, coach_name, password in COACH_ACCOUNTS:
    coach = coaches[coach_name]
    user = ensure_user(username, password, coach_name, False)
    coach.user = user
    coach.save(update_fields=['user'])

# ------------------------- 4. 课程 -------------------------
COURSES = [
    ('晨间流瑜伽', '瑜伽', '许安然', '68.00', 60, 20, '唤醒身体的流动序列，适合零基础。'),
    ('空中瑜伽进阶', '瑜伽', '林薇', '98.00', 60, 12, '借助吊床完成倒置与核心控制，需有基础。'),
    ('增肌训练营', '力量训练', '胡泰华', '128.00', 75, 16, '分化训练 + 饮食建议，8 周进阶计划。'),
    ('硬拉技术精讲', '力量训练', '陈子豪', '158.00', 90, 10, '从髋铰链到锁定，逐帧纠正动作。'),
    ('燃脂搏击 45min', '搏击格斗', '韩东', '88.00', 45, 18, '高强度间歇拳击，燃脂效率高。'),
    ('动感单车燃脂', '有氧燃脂', '赵一鸣', '58.00', 45, 24, '音乐骑行 + 阻力间歇，心肺提升明显。'),
    ('HIIT 极限燃脂', '有氧燃脂', '赵一鸣', '78.00', 30, 20, '30 分钟高强度循环，适合时间紧张的上班族。'),
    ('普拉提塑形', '普拉提', '苏晴', '108.00', 60, 15, '核心床器械课，改善圆肩驼背。'),
    ('产后修复小班', '普拉提', '苏晴', '168.00', 60, 8, '呼吸重建 + 盆底肌训练，小班精细化。'),
    ('拳击基础', '搏击格斗', '韩东', '98.00', 60, 14, '站架、直拳、闪躲，从零学拳击。'),
]
courses = []
for name, cat, coach, price, duration, capacity, desc in COURSES:
    obj, created = Course.objects.get_or_create(name=name, defaults={
        'category': categories[cat], 'coach': coaches[coach], 'price': Decimal(price),
        'duration': duration, 'capacity': capacity,
        'start_date': date.today() + timedelta(days=random.randint(0, 12)),
        'description': desc, 'is_active': True})
    if created and not obj.cover:
        obj.cover = make_cover(name, cat, f'course_{obj.id}')
        obj.save()
    courses.append(obj)

# ------------------------- 5. 预约记录 -------------------------
MEMBER_NAMES = ['张梓涵', '刘一诺', '王思远', '陈可欣', '周子豪', '李沐橙', '赵安琪',
                '孙嘉懿', '吴亦然', '郑雨桐', '冯乐言', '蒋书瑶']
STATUS_WEIGHT = [('booked', 42), ('checked', 24), ('finished', 24), ('cancelled', 10)]


def pick_status():
    pool = []
    for status, weight in STATUS_WEIGHT:
        pool.extend([status] * weight)
    return random.choice(pool)


if Booking.objects.count() < 20:
    now = datetime.now()
    for index in range(46):
        course = random.choice(courses)
        booking_date = date.today() + timedelta(days=random.randint(-18, 8))
        booking = Booking.objects.create(
            course=course,
            member_name=random.choice(MEMBER_NAMES),
            member_phone='1' + str(random.randint(30, 99)) + str(random.randint(10000000, 99999999)),
            booking_date=booking_date,
            status=pick_status(),
            note=random.choice(['', '', '', '首次体验', '需要瑜伽垫', '带朋友一起']),
            created_by=random.choice([admin, member, member]),
        )
        created_at = now - timedelta(days=random.randint(0, 24), hours=random.randint(0, 10))
        Booking.objects.filter(pk=booking.pk).update(created_at=created_at)

# ------------------------- 6. 俱乐部动态 -------------------------
NEWS = [
    ('12 月团课表更新，新增周三晚空中瑜伽',
     '12 月起每周三 19:30 新增「空中瑜伽进阶」，由林薇教练带课，限 12 人，学员可直接在预约管理里选课登记。', True),
    ('元旦闭馆通知：1 月 1 日全天闭馆',
     '1 月 1 日（元旦）全场闭馆一天，团课与私教暂停，1 月 2 日恢复正常排课。', False),
    ('冬季增肌营开始招募，胡泰华教练带队',
     '增肌训练营第 4 期开始招募，8 周分化训练 + 饮食建议，限 16 人。', False),
]
for title, content, pinned in NEWS:
    ClubNews.objects.update_or_create(title=title, defaults={
        'content': content, 'is_pinned': pinned, 'created_by': admin})

# ------------------------- 7. 意见反馈 -------------------------
if Feedback.objects.count() == 0:
    Feedback.objects.create(
        type='course', title='希望增加晚间课程',
        content='晚上 20:00 之后基本没有团课，下班赶不过来，希望增加周三、周五晚间的燃脂课。',
        contact='13800001111', created_by=member)
    Feedback.objects.create(
        type='facility', title='更衣室热水不稳定',
        content='更衣室第二排淋浴热水时冷时热，建议检修一下热水器。',
        status='resolved', reply='已联系师傅检修，本周五前更换混水阀，感谢反馈。',
        created_by=coaches['胡泰华'].user)

# ------------------------- 8. 操作日志 -------------------------
if OperationLog.objects.count() == 0:
    samples = [
        ('王店长', 'create', '课程 晨间流瑜伽', '瑜伽 / 许安然 / ¥68.00'),
        ('王店长', 'create', '教练 林薇', '高级教练 / 瑜伽'),
        ('李会员', 'create', '预约 张梓涵-晨间流瑜伽', '状态 已预约'),
        ('王店长', 'update', '课程 燃脂搏击 45min', '价格调整'),
        ('王店长', 'import', '课程批量导入', '成功 6，跳过 2，失败 0'),
        ('张应聪', 'login', '账号 盖亚', '登录系统成功'),
    ]
    now = datetime.now()
    for offset, (user, action, target, detail) in enumerate(samples):
        OperationLog.objects.create(
            username=user, action=action, target=target, detail=detail,
            ip='127.0.0.1', created_at=now - timedelta(hours=offset * 3))

print('初始化完成：分类 %d、教练 %d、课程 %d、预约 %d、动态 %d、日志 %d' % (
    Category.objects.count(), Coach.objects.count(), Course.objects.count(),
    Booking.objects.count(), ClubNews.objects.count(), OperationLog.objects.count()))
print('账号：盖亚/123（管理员）、胡泰华/123（教练）、奶龙/123（学员）')
