@echo off
chcp 65001 >nul
cd /d D:\MIN\开放式任务\fitclub
echo ============================================
echo   FitPulse 健身房课程预约系统 - 启动中...
echo   浏览器访问：http://127.0.0.1:8000/
echo   管理员：盖亚 / 123（张应聪）
echo   教练：  胡泰华 / 123
echo   学员：  奶龙 / 123
echo   关闭本窗口即停止服务
echo ============================================
"D:\MIN\机械学习python\python.exe" manage.py runserver 127.0.0.1:8000
pause
