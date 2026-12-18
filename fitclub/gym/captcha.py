"""
图片验证码生成（PIL 动态绘制，不依赖第三方验证码库）
"""
import io
import random

from PIL import Image, ImageDraw, ImageFont

# 去掉易混淆字符：0/O、1/I/l 等
CHAR_SET = '23456789ABCDEFGHJKLMNPQRSTUVWXYZ'
WIDTH, HEIGHT = 128, 44


def gen_code(length=4):
    return ''.join(random.choice(CHAR_SET) for _ in range(length))


def _font(size):
    for path in (r'C:\Windows\Fonts\arialbd.ttf', r'C:\Windows\Fonts\arial.ttf'):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def make_captcha_image(code):
    """按验证码字符串绘制干扰线、噪点、随机颜色与倾斜的字符"""
    image = Image.new('RGB', (WIDTH, HEIGHT), (18, 20, 26))
    draw = ImageDraw.Draw(image)
    font = _font(30)

    # 干扰线
    for _ in range(6):
        x1, y1 = random.randint(0, WIDTH), random.randint(0, HEIGHT)
        x2, y2 = random.randint(0, WIDTH), random.randint(0, HEIGHT)
        draw.line((x1, y1, x2, y2), fill=(random.randint(60, 110),) * 3, width=1)

    # 噪点
    for _ in range(90):
        draw.point((random.randint(0, WIDTH), random.randint(0, HEIGHT)),
                   fill=(random.randint(90, 160),) * 3)

    # 逐字符绘制：随机颜色 + 轻微旋转
    step = WIDTH // (len(code) + 1)
    for index, char in enumerate(code):
        color = random.choice([(255, 107, 53), (184, 255, 60), (120, 200, 255), (255, 214, 102)])
        char_img = Image.new('RGBA', (36, 40), (0, 0, 0, 0))
        char_draw = ImageDraw.Draw(char_img)
        char_draw.text((6, 2), char, font=font, fill=color + (255,))
        char_img = char_img.rotate(random.randint(-22, 22), expand=1, resample=Image.BICUBIC)
        x = step * (index + 1) - 20 + random.randint(-2, 2)
        y = random.randint(2, 6)
        image.paste(char_img, (x, y), char_img)

    buffer = io.BytesIO()
    image.save(buffer, 'PNG')
    return buffer.getvalue()
