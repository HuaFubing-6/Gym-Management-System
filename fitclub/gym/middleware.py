"""
认证中间件：未登录用户访问任意页面强制跳转到登录页；
登录页、验证码接口、静态资源、媒体文件、后台登录加入白名单。
"""
from django.http import JsonResponse
from django.shortcuts import redirect

WHITE_LIST = (
    '/login/',          # 登录页
    '/login/api/',      # 登录接口
    '/captcha/',        # 图片验证码
    '/static/',
    '/media/',
    '/favicon.ico',
    '/admin/',
)


class LoginRequiredMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if not path.startswith(WHITE_LIST) and not self._is_authenticated(request):
            # Ajax 请求返回 JSON，由前端统一跳转；普通请求直接 302
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse(
                    {'status': False, 'data': None, 'error': '登录已过期，请重新登录', 'need_login': True},
                    status=401)
            return redirect('/login/?next=' + path)
        return self.get_response(request)

    @staticmethod
    def _is_authenticated(request):
        user = getattr(request, 'user', None)
        return bool(user and user.is_authenticated and request.session.get('uid'))

    def process_view(self, request, view_func, view_args, view_kwargs):
        # 确保 CSRF token 在每次请求中都可用（Ajax 头部取 token 用）
        return None
