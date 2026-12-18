"""
通用工具：统一 JSON 响应、分页组件、操作日志写入、CSRF 处理
所有接口统一返回：{"status": true/false, "data": ..., "error": ...}
"""
import math

from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.http import JsonResponse

from .models import OperationLog


def ok(data=None):
    return JsonResponse({'status': True, 'data': data, 'error': None})


def fail(error='操作失败', code=400):
    """error 可以是字符串，也可以是 {字段名: [错误信息]} 的字典"""
    return JsonResponse({'status': False, 'data': None, 'error': error}, status=code)


def form_errors(form):
    """把 ModelForm 的 errors 整理成 {字段: [提示]}，供前端逐字段展示"""
    result = {}
    for field, errors in form.errors.items():
        key = field if field != '__all__' else '__all__'
        result[key] = [str(e) for e in errors]
    return result


def client_ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def write_log(request, action, target, detail=''):
    """写操作日志：谁在什么时间对哪条数据做了什么"""
    OperationLog.objects.create(
        username=getattr(request.user, 'username', 'anonymous') or 'anonymous',
        action=action, target=target[:60], detail=(detail or '')[:200], ip=client_ip(request),
    )


class Pager:
    """
    自定义分页组件：
    - 支持页码导航
    - 页码过多时自动省略（1 2 … 6 7 8 … 20）
    """

    def __init__(self, queryset, page, per_page=8):
        self.per_page = per_page
        paginator = Paginator(queryset, per_page)
        try:
            self.page = paginator.page(page)
        except PageNotAnInteger:
            self.page = paginator.page(1)
        except EmptyPage:
            self.page = paginator.page(paginator.num_pages)

    @property
    def total(self):
        return self.page.paginator.count

    @property
    def total_pages(self):
        return self.page.paginator.num_pages

    @property
    def number(self):
        return self.page.number

    def numbers(self):
        """省略式页码窗口：首尾页保留，当前页左右各 2 页，其余用 ... 折叠"""
        total = self.total_pages
        current = self.number
        if total <= 7:
            return list(range(1, total + 1))
        pages = {1, total}
        for p in range(current - 2, current + 3):
            if 1 <= p <= total:
                pages.add(p)
        result, prev = [], 0
        for p in sorted(pages):
            if prev and p - prev > 1:
                result.append('...')
            result.append(p)
            prev = p
        return result

    @property
    def has_prev(self):
        return self.page.has_previous()

    @property
    def has_next(self):
        return self.page.has_next()

    def meta(self):
        return {
            'page': self.number,
            'total_pages': self.total_pages,
            'total': self.total,
            'per_page': self.per_page,
            'numbers': self.numbers(),
            'has_prev': self.has_prev,
            'has_next': self.has_next,
        }

    def __iter__(self):
        return iter(self.page.object_list)
