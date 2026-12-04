#!/usr/bin/env python3
"""Render a 1080x1920 reel from original book pages (no redrawing).

Layout: blurred page as background, the full original page (unaltered art)
in a box under a top text band with the hook card and a subtitle line.
Usage: render.py spec.json pages_dir out.mp4
"""
import json, sys, subprocess, math, wave, struct, random
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
BAND_TOP, BAND_BOT = 210, 500          # text band (safe zone starts ~230)
BOX_Y = 505                             # page box top
FADE = 0.35                             # crossfade seconds
NAVY, GOLD, CREAM = (22, 51, 111), (217, 129, 26), (255, 246, 232)

F_CARD = ImageFont.truetype('/usr/share/fonts/opentype/inter/InterDisplay-Black.otf', 62) \
    if __import__('os').path.exists('/usr/share/fonts/opentype/inter/InterDisplay-Black.otf') \
    else ImageFont.truetype('/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf', 62)
F_SUB = ImageFont.truetype('/usr/share/fonts/opentype/inter/Inter-SemiBold.otf', 36)
F_END = ImageFont.truetype('/usr/share/fonts/opentype/inter/Inter-Bold.otf', 34)

spec = json.load(open(sys.argv[1]))
pages_dir, out = sys.argv[2], sys.argv[3]
pages = {}


def page(n):
    if n not in pages:
        im = Image.open(f'{pages_dir}/p{n:02d}.jpg').convert('RGB')
        bg = im.resize((W, int(W * im.height / im.width))).crop((0, 0, W, H)) \
            if W * im.height / im.width >= H else im.resize((int(H * im.width / im.height), H))
        bg = bg.crop(((bg.width - W) // 2, 0, (bg.width - W) // 2 + W, H)).filter(ImageFilter.GaussianBlur(40))
        bg = Image.blend(bg, Image.new('RGB', (W, H), CREAM), 0.55)
        pages[n] = (im, bg)
    return pages[n]


def wrap(draw, text, font, maxw):
    words, lines, cur = text.split(), [], ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if draw.textlength(t, font=font) <= maxw:
            cur = t
        else:
            lines.append(cur); cur = w
    lines.append(cur)
    return lines


def frame(shot, t_local, t_global):
    im, bg = page(shot['page'])
    fr = bg.copy()
    # page box: full page scaled to width W, gentle zoom inside the box
    bw, bh = W, int(W * im.height / im.width)
    p = t_local / shot['dur']
    z = shot.get('z0', 1.0) + (shot.get('z1', 1.06) - shot.get('z0', 1.0)) * (0.5 - 0.5 * math.cos(math.pi * p))
    cx, cy = shot.get('cx', 0.5), shot.get('cy', 0.5)
    sw, sh = im.width / z, im.height / z
    x0 = min(max(cx * im.width - sw / 2, 0), im.width - sw)
    y0 = min(max(cy * im.height - sh / 2, 0), im.height - sh)
    crop = im.crop((int(x0), int(y0), int(x0 + sw), int(y0 + sh))).resize((bw, bh), Image.LANCZOS)
    fr.paste(crop, (0, BOX_Y))
    d = ImageDraw.Draw(fr)
    d.rectangle([0, BOX_Y - 6, W, BOX_Y], fill=GOLD)
    # text band
    card, sub = '', ''
    for c in shot['cards']:
        if t_global >= c['t']:
            card, sub = c.get('card', card) if c.get('card') is not None else card, c.get('sub', '')
    y = BAND_TOP + 22
    for ln in wrap(d, card, F_CARD, W - 140):
        d.text((W // 2, y), ln, font=F_CARD, fill=NAVY, anchor='ma'); y += 68
    y += 6
    for ln in wrap(d, sub, F_SUB, W - 160)[:2]:
        d.text((W // 2, y), ln, font=F_SUB, fill=(43, 43, 58), anchor='ma'); y += 44
    if shot.get('end'):
        d.text((W // 2, y + 4), spec['end'], font=F_END, fill=GOLD, anchor='ma')
    return fr


def music(path, dur):
    sr = 44100
    n = int(sr * dur)
    buf = [0.0] * n
    scale = [261.63, 293.66, 329.63, 392.0, 440.0, 523.25, 587.33, 659.25]
    random.seed(7)
    beat = 60 / 66
    pattern = [0, 2, 4, 5, 4, 2, 3, 1]
    t, k = 0.0, 0
    while t < dur - 1:
        f = scale[pattern[k % 8] + (3 if (k // 8) % 2 else 0)] if pattern[k % 8] + 3 < 8 else scale[pattern[k % 8]]
        s = int(t * sr)
        for i in range(int(sr * 2.4)):
            if s + i >= n: break
            e = math.exp(-i / sr * 2.2)
            buf[s + i] += 0.16 * e * (math.sin(2 * math.pi * f * i / sr) + 0.3 * math.sin(4 * math.pi * f * i / sr))
        t += beat; k += 1
    for i in range(n):  # soft pad + fades
        tt = i / sr
        buf[i] += 0.035 * (math.sin(2 * math.pi * 130.81 * tt) + math.sin(2 * math.pi * 196.0 * tt))
        g = min(1, tt / 1.0, (dur - tt) / 1.5)
        buf[i] *= max(g, 0)
    with wave.open(path, 'w') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b''.join(struct.pack('<h', int(max(-1, min(1, v)) * 30000)) for v in buf))


shots = spec['shots']
total = sum(s['dur'] for s in shots)
starts, acc = [], 0.0
for s in shots:
    starts.append(acc); acc += s['dur']
wav = out + '.wav'
music(wav, total)
ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                       '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-i', wav,
                       '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
                       '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', out],
                      stdin=subprocess.PIPE)
for fi in range(int(total * FPS)):
    t = fi / FPS
    i = max(j for j in range(len(shots)) if starts[j] <= t)
    img = frame(shots[i], t - starts[i], t)
    if i + 1 < len(shots) and starts[i + 1] - t < FADE:
        a = 1 - (starts[i + 1] - t) / FADE
        img = Image.blend(img, frame(shots[i + 1], 0, starts[i + 1]), a)
    ff.stdin.write(img.tobytes())
ff.stdin.close(); ff.wait()
print(out, round(total, 1), 's')
