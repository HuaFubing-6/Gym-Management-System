"""
表单层（T=Template 之外的关键层）
所有新增/编辑接口均使用 ModelForm 完成服务端校验，
校验失败时把 errors 以 JSON 返回，前端渲染到对应输入框下方。
"""
import re
from datetime import date

from django import forms
from django.contrib.auth.models import User

from .models import Booking, Category, ClubNews, Coach, Course, Feedback, MemberProfile

INPUT = 'form-input'


def _bootstrap_widgets(fields, placeholders=None):
    """统一给控件加上自定义前端所需的 class 与占位提示"""
    placeholders = placeholders or {}
    for name, field in fields.items():
        widget = field.widget
        if isinstance(widget, forms.CheckboxInput):
            widget.attrs.setdefault('class', 'switch-input')
        else:
            widget.attrs.setdefault('class', INPUT)
        if name in placeholders:
            widget.attrs.setdefault('placeholder', placeholders[name])


class CategoryForm(forms.ModelForm):
    """课程分类（基础数据模块 1）"""

    class Meta:
        model = Category
        fields = ['name', 'icon', 'sort', 'remark']
        widgets = {
            'name': forms.TextInput(attrs={'maxlength': 30}),
            'icon': forms.TextInput(attrs={'maxlength': 8}),
            'sort': forms.NumberInput(attrs={'min': 0}),
            'remark': forms.TextInput(attrs={'maxlength': 80}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap_widgets(self.fields, {
            'name': '如：瑜伽 / 力量训练', 'icon': '一个 emoji',
            'sort': '0 表示最靠前', 'remark': '选填，展示在列表备注列',
        })
        self.fields['sort'].required = False
        self.fields['remark'].required = False

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        qs = Category.objects.filter(name=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('该分类名称已存在，请换一个')
        return name


class CoachForm(forms.ModelForm):
    """健身教练（基础数据模块 2，含图片上传 + 日期控件）"""

    class Meta:
        model = Coach
        fields = ['name', 'phone', 'category', 'level', 'specialty',
                  'hire_date', 'avatar', 'intro', 'is_active']
        widgets = {
            'hire_date': forms.DateInput(
                attrs={'type': 'date', 'class': INPUT}, format='%Y-%m-%d'),
            'avatar': forms.ClearableFileInput(attrs={'accept': 'image/*', 'class': 'file-input', 'data-preview': 'avatar-preview'}),
            'intro': forms.Textarea(attrs={'rows': 3, 'maxlength': 200}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap_widgets(self.fields, {
            'name': '教练真实姓名', 'phone': '11 位手机号', 'specialty': '如：普拉提、产后修复',
            'intro': '选填，列表页可展开查看',
        })

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        qs = Coach.objects.filter(name=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('该教练已存在')
        return name

    def clean_phone(self):
        phone = self.cleaned_data['phone'].strip()
        if not re.fullmatch(r'1[3-9]\d{9}', phone):
            raise forms.ValidationError('手机号格式不正确（1 开头 11 位）')
        return phone

    def clean_hire_date(self):
        hire_date = self.cleaned_data['hire_date']
        if hire_date and hire_date > date.today():
            raise forms.ValidationError('入职日期不能晚于今天')
        return hire_date


class CourseForm(forms.ModelForm):
    """课程档案（含封面图片 + 开课日期控件）"""

    class Meta:
        model = Course
        fields = ['name', 'category', 'coach', 'price', 'duration',
                  'capacity', 'start_date', 'cover', 'description', 'is_active']
        widgets = {
            'start_date': forms.DateInput(
                attrs={'type': 'date', 'class': INPUT}, format='%Y-%m-%d'),
            'cover': forms.ClearableFileInput(attrs={'accept': 'image/*', 'class': 'file-input', 'data-preview': 'cover-preview'}),
            'description': forms.Textarea(attrs={'rows': 3, 'maxlength': 400}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap_widgets(self.fields, {
            'name': '如：燃脂搏击 45min', 'price': '如 88.00', 'duration': '单位：分钟',
            'capacity': '每场最多几人', 'description': '选填，展示在详情弹窗',
        })
        for f in ('category', 'coach'):
            self.fields[f].widget.attrs['class'] = INPUT

    def clean_price(self):
        price = self.cleaned_data['price']
        if price is not None and price <= 0:
            raise forms.ValidationError('价格必须大于 0')
        return price

    def clean_capacity(self):
        capacity = self.cleaned_data['capacity']
        if capacity is not None and not 1 <= capacity <= 60:
            raise forms.ValidationError('每场限员需在 1~60 之间')
        return capacity

    def clean_duration(self):
        duration = self.cleaned_data['duration']
        if duration is not None and not 15 <= duration <= 180:
            raise forms.ValidationError('单课时长需在 15~180 分钟之间')
        return duration


class BookingForm(forms.ModelForm):
    """预约记录（状态字段用 choices，登记人由后端自动写入；先选教练再选该教练的课）"""

    coach = forms.ModelChoiceField(
        label='教练', queryset=Coach.objects.filter(is_active=True),
        required=False, empty_label='全部教练',
        widget=forms.Select(attrs={'class': 'form-input'}))

    class Meta:
        model = Booking
        fields = ['course', 'member_name', 'member_phone', 'booking_date', 'status',
                  'cancel_reason', 'note']
        widgets = {
            'booking_date': forms.DateInput(
                attrs={'type': 'date', 'class': INPUT}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap_widgets(self.fields, {
            'member_name': '会员姓名', 'member_phone': '11 位手机号', 'note': '选填',
            'cancel_reason': '如：临时加班、身体不适',
        })
        self.fields['course'].widget.attrs['class'] = INPUT
        self.fields['status'].widget.attrs['class'] = INPUT
        self.fields['cancel_reason'].required = False
        self.fields['member_name'].label = '学员姓名'
        self.fields['member_name'].widget.attrs['placeholder'] = '学员姓名'
        self.fields['coach'].widget.attrs['class'] = INPUT
        # 教练排在课程前面：先选教练，课程下拉再按教练过滤
        self.order_fields(['coach', 'course', 'member_name', 'member_phone',
                           'booking_date', 'status', 'cancel_reason', 'note'])

    def clean(self):
        """状态为「已取消」时必须说明原因；改为其他状态时原因自动清空"""
        cleaned = super().clean()
        status = cleaned.get('status')
        reason = (cleaned.get('cancel_reason') or '').strip()
        if status == 'cancelled':
            if not reason:
                self.add_error('cancel_reason', '状态为「已取消」时，请填写取消原因')
        else:
            cleaned['cancel_reason'] = ''
        coach = cleaned.get('coach')
        course = cleaned.get('course')
        if coach and course and course.coach_id != coach.id:
            self.add_error('coach', '所选课程不是这位教练的课，请重新选择')
        return cleaned

    def clean_member_name(self):
        return self.cleaned_data['member_name'].strip()

    def clean_member_phone(self):
        phone = self.cleaned_data['member_phone'].strip()
        if not re.fullmatch(r'1[3-9]\d{9}', phone):
            raise forms.ValidationError('手机号格式不正确（1 开头 11 位）')
        return phone


class MemberForm(forms.Form):
    """会员账号：管理员新增/编辑会员登录账号（不是 ModelForm，因为要管密码）"""
    username = forms.CharField(label='登录用户名', max_length=30, required=True)
    first_name = forms.CharField(label='学员姓名', max_length=20, required=True)
    phone = forms.CharField(label='手机号', max_length=11, required=False)
    password = forms.CharField(label='登录密码', max_length=30, required=False,
                               widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))
    card_type = forms.ChoiceField(label='卡类型', choices=MemberProfile.CARD_CHOICES,
                                  required=False, initial='month')
    expire_date = forms.DateField(label='到期日期', required=False,
                                  widget=forms.DateInput(attrs={'type': 'date'}))
    remark = forms.CharField(label='备注', max_length=80, required=False)
    is_active = forms.BooleanField(label='账号启用', required=False, initial=True)

    def __init__(self, *args, instance=None, **kwargs):
        self.instance = instance
        super().__init__(*args, **kwargs)
        _bootstrap_widgets(self.fields, {
            'username': '登录用的账号名，如 wangwei',
            'first_name': '会员真实姓名',
            'phone': '11 位手机号，选填',
            'password': '新增必填，至少 3 位；编辑留空表示不修改',
            'card_type': '临时卡 / 周卡 / 月卡 / 年卡',
            'expire_date': '临时卡请填到期日，过期后不再能预约；其他卡种选填',
            'remark': '选填，如：年卡会员 / 企业团购',
        })

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if len(username) < 2:
            raise forms.ValidationError('用户名至少 2 个字符')
        if any(ch.isspace() for ch in username):
            raise forms.ValidationError('用户名不能包含空格')
        qs = User.objects.filter(username__iexact=username)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('该用户名已被占用，请换一个')
        return username

    def clean_first_name(self):
        return self.cleaned_data['first_name'].strip()

    def clean_phone(self):
        phone = (self.cleaned_data.get('phone') or '').strip()
        if phone and not re.fullmatch(r'1[3-9]\d{9}', phone):
            raise forms.ValidationError('手机号格式不正确（1 开头 11 位）')
        return phone

    def clean_password(self):
        password = (self.cleaned_data.get('password') or '').strip()
        if not self.instance and not password:
            raise forms.ValidationError('新增会员必须设置登录密码')
        if password and len(password) < 3:
            raise forms.ValidationError('密码至少 3 位')
        return password

    def clean(self):
        cleaned = super().clean()
        cleaned['card_type'] = cleaned.get('card_type') or 'month'
        if cleaned.get('card_type') == 'temp' and not cleaned.get('expire_date'):
            self.add_error('expire_date', '临时卡必须填写到期日期，否则无法判断是否过期')
        return cleaned

class NewsForm(forms.ModelForm):
    """俱乐部动态：管理员发布，封面可选"""

    class Meta:
        model = ClubNews
        fields = ['title', 'content', 'cover', 'is_pinned']
        widgets = {
            'content': forms.Textarea(attrs={'rows': 5}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap_widgets(self.fields, {
            'title': '如：12 月团课表更新、元旦闭馆通知',
            'content': '写清楚时间、地点、影响范围，学员一眼能看懂',
            'is_pinned': '置顶后排在动态列表最前面',
        })
        self.fields['content'].widget.attrs['class'] = INPUT
        self.fields['cover'].required = False

    def clean_title(self):
        return self.cleaned_data['title'].strip()

    def clean_content(self):
        content = self.cleaned_data['content'].strip()
        if len(content) < 6:
            raise forms.ValidationError('正文至少写 6 个字，避免只发一个标题')
        return content

class FeedbackForm(forms.ModelForm):
    """意见反馈：三种角色都能提交"""

    class Meta:
        model = Feedback
        fields = ['type', 'title', 'content', 'contact']
        widgets = {
            'content': forms.Textarea(attrs={'rows': 5}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap_widgets(self.fields, {
            'title': '一句话概括，如「希望增加晚间课程」',
            'content': '写清楚具体情况和建议，方便管理员跟进',
            'contact': '选填，方便管理员联系你',
        })
        self.fields['content'].widget.attrs['class'] = INPUT
        self.fields['type'].widget.attrs['class'] = INPUT
        self.fields['contact'].required = False

    def clean_title(self):
        return self.cleaned_data['title'].strip()

    def clean_content(self):
        content = self.cleaned_data['content'].strip()
        if len(content) < 5:
            raise forms.ValidationError('具体内容至少写 5 个字')
        return content
