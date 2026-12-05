#!/usr/bin/env python3
"""Animated (not slideshow) 1080x1920 Short from supplied scene art.

Each scene is split into two layers: the characters (rembg mask) and the
background (characters inpainted out). Layers move separately (parallax,
float, bounce, walk bob), with particle overlays, glows, drifting clouds,
zoom-through transitions, a dim-to-goodnight ending, and a synthesized
music-box + chimes track.
Usage: anim.py src_dir out.mp4
"""
import sys, math, subprocess, wave
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
PRE = 1.18                    # prescale over full-frame coverage
src, out = sys.argv[1], sys.argv[2]
rng = np.random.default_rng(3)
FONT = '/usr/share/fonts/opentype/inter/'
F_CAP = ImageFont.truetype(FONT + 'InterDisplay-Black.otf', 64)
F_END = ImageFont.truetype(FONT + 'InterDisplay-Black.otf', 84)
F_BR = ImageFont.truetype(FONT + 'Inter-Bold.otf', 38)

SCENES = [
    dict(img=1, dur=3.8, cap='Big feelings at bedtime?', mode='breathe'),
    dict(img=2, dur=8.0, mode='breath', caps=('Smell the flower...', 'Blow out the candle...')),
    dict(img=3, dur=8.0, mode='breath', caps=('Again! Smell the flower...', 'Blow... the worry gets smaller.')),
    dict(img=5, dur=4.6, cap='Now Leo shows Teddy how.', mode='breathe'),
    dict(img=6, dur=6.6, cap='Time to sleep...', mode='sleep', end=True),
]
B0, BIN, BHOLD, BOUT = 0.5, 3.2, 0.4, 3.6


def breath(t):
    """0..1 lung fullness and phase name for breath scenes."""
    if t < B0: return 0.0, None
    t -= B0
    if t < BIN: return ease(t / BIN), 'in'
    t -= BIN
    if t < BHOLD: return 1.0, 'in'
    t -= BHOLD
    if t < BOUT: return 1 - ease(t / BOUT), 'out'
    return 0.0, 'out'


XF = 0.6


def load(i):
    im = np.array(Image.open(f'{src}/s{i}.png').convert('RGB'))
    m = np.array(Image.open(f'{src}/m{i}.png').convert('L'))
    h, w = m.shape
    # background: inpaint a dilated mask at half res, paste back, soften
    dil = cv2.dilate((m > 40).astype(np.uint8) * 255, np.ones((31, 31), np.uint8))
    sm = cv2.resize(im, (w // 2, h // 2)); sd = cv2.resize(dil, (w // 2, h // 2))
    ip = cv2.inpaint(cv2.cvtColor(sm, cv2.COLOR_RGB2BGR), sd, 9, cv2.INPAINT_TELEA)
    ip = cv2.GaussianBlur(cv2.resize(cv2.cvtColor(ip, cv2.COLOR_BGR2RGB), (w, h)), (0, 0), 6)
    a = cv2.GaussianBlur(dil, (0, 0), 8)[..., None] / 255.0
    bg = (im * (1 - a) + ip * a).astype(np.uint8)
    # character layer: soft alpha
    alpha = cv2.GaussianBlur(m, (0, 0), 1.2)
    fg = np.dstack([im, alpha])
    ys, xs = np.nonzero(m > 128)
    cen = (xs.mean() / w, ys.mean() / h)
    sh = int(H * PRE); sw = int(sh * w / h)
    bgI = Image.fromarray(bg).resize((sw, sh), Image.LANCZOS)
    fgI = Image.fromarray(fg, 'RGBA').resize((sw, sh), Image.LANCZOS)
    return bgI, fgI, cen


def place(img, z, ax=None, ay=None, dx=0, dy=0, zbase=None):
    """bg: scale about frame centre by z. fg: same as bg at zbase, then
    extra zoom z/zbase about the character's on-screen centroid (ax, ay)."""
    kb = (zbase or z) * H / img.height
    S0x, S0y, Ox, Oy = img.width / 2, img.height / 2, W / 2, H / 2
    k, ox, oy = kb, Ox, Oy
    if zbase:
        r = z / zbase
        px = (ax * img.width - S0x) * kb + Ox; py = (ay * img.height - S0y) * kb + Oy
        k = kb * r; ox = px + (Ox - px) * r; oy = py + (Oy - py) * r
    ox += dx; oy += dy
    return img.transform((W, H), Image.AFFINE, (1 / k, 0, S0x - ox / k, 0, 1 / k, S0y - oy / k), Image.BILINEAR)


def ease(p):
    return 0.5 - 0.5 * math.cos(math.pi * min(max(p, 0), 1))


def glow_layer(cx, cy, r, inten):
    yy, xx = np.ogrid[:H, :W]
    g = np.exp(-(((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))) * inten
    return g[..., None] * np.array([255, 236, 190])[None, None, :]


STARS = rng.random((70, 4))  # x, y(top 45%), phase, size
SUGAR = rng.random((26, 4))
PUFF = rng.random((16, 3))
CLOUD = rng.random((4, 3))


def sparkle(d, x, y, s, a, col=(255, 250, 220)):
    c = col + (int(255 * a),)
    d.polygon([(x, y - s), (x + s * .22, y - s * .22), (x + s, y), (x + s * .22, y + s * .22),
               (x, y + s), (x - s * .22, y + s * .22), (x - s, y), (x - s * .22, y - s * .22)], fill=c)
    d.ellipse([x - s * .25, y - s * .25, x + s * .25, y + s * .25], fill=(255, 255, 255, int(255 * a)))


def caption(d, text, y, a, font=F_CAP, fill=(255, 255, 255)):
    words, lines, cur = text.split(), [], ''
    for w_ in words:
        t = (cur + ' ' + w_).strip()
        if d.textlength(t, font=font) <= W - 160: cur = t
        else: lines.append(cur); cur = w_
    lines.append(cur)
    for ln in lines:
        d.text((W // 2, y), ln, font=font, fill=fill + (int(255 * a),), anchor='ma',
               stroke_width=7, stroke_fill=(30, 40, 110, int(235 * a)))
        y += font.size + 14
    return y


def scene_frame(i, L, t):
    sc = SCENES[i]; bgI, fgI, (cx, cy) = L
    p = t / sc['dur']
    zb = 1.0 + 0.06 * ease(p)
    zf = 1.0 + 0.035 * ease(p)
    dx = dy = 0.0
    m = sc['mode']
    if m == 'float':
        dy = 14 * math.sin(t * 1.4); dx = 6 * math.sin(t * 0.9)
    elif m == 'lean':
        dy = 6 * math.sin(t * 1.2); dx = -10 * ease(p)
    elif m == 'bounce':
        dy = -46 * abs(math.sin(t * math.pi / 1.05))
    elif m == 'walk':
        dy = -9 * abs(math.sin(t * math.pi * 1.6)); dx = 26 * ease(p) - 13
    elif m == 'breathe':
        dy = 5 * math.sin(t * 1.6)
    elif m == 'sleep':
        dy = 4 * math.sin(t * 1.1)
    elif m == 'breath':
        bb, _ = breath(t); zf = 1.0 + 0.012 * ease(p) + 0.03 * bb; dy = -10 * bb
    fr = place(bgI, zb).convert('RGBA')
    # cotton-candy clouds drift behind characters
    if sc.get('clouds'):
        cl = Image.new('RGBA', (W, H), (0, 0, 0, 0)); cd = ImageDraw.Draw(cl)
        for k, (u, v, s) in enumerate(CLOUD):
            x = (u * W + t * (18 + 14 * s)) % (W + 400) - 200; y = 330 + v * 380; r = 70 + 50 * s
            for ox, oy, rr in [(-r, 10, .8), (0, -r * .35, 1), (r, 10, .8), (r * .5, r * .2, .7), (-r * .5, r * .2, .7)]:
                cd.ellipse([x + ox - r * rr, y + oy - r * rr * .7, x + ox + r * rr, y + oy + r * rr * .7],
                           fill=(255, 214, 236, 120))
        fr.alpha_composite(cl.filter(ImageFilter.GaussianBlur(10)))
    ch = place(fgI, zf * zb, cx, cy, dx, dy, zbase=zb)
    fr.alpha_composite(ch)
    arr = np.asarray(fr.convert('RGB')).astype(np.float32)
    if 'glow' in sc:
        gx, gy, gr = sc['glow']
        puls = 0.28 + 0.14 * math.sin(t * 3.0)
        sx = (gx - .5) * W * zb + W / 2; sy = (gy - .5) * H * zb + H / 2
        arr += glow_layer(sx, sy, gr, puls) * 0.6
    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    if sc.get('stars') or sc.get('end'):
        for (u, v, ph, s) in STARS:
            a = max(0, math.sin(t * (1.5 + s * 2) + ph * 6.28)) ** 3
            sparkle(d, u * W, 120 + v * H * 0.4, 6 + 12 * s, a * 0.9)
    if sc.get('sugar'):
        sx0, sy0 = sc['sugar']
        for (u, v, ph, s) in SUGAR:
            life = (t * (0.25 + 0.2 * s) + ph) % 1.0
            x = sx0 * W + (u - .5) * 520 + 40 * math.sin(life * 6 + ph * 9)
            y = sy0 * H + 120 - life * 700
            sparkle(d, x, y, 10 + 16 * s, math.sin(life * math.pi) * 0.95,
                    col=[(255, 236, 140), (255, 190, 230), (190, 230, 255)][int(v * 3)])
    if sc.get('puffs'):
        ph_ = (t % 1.05) / 1.05
        if ph_ < 0.4:
            for (u, v, s) in PUFF:
                r = ph_ / 0.4
                x = cx * W + (u - .5) * 520 * (0.3 + r); y = 1560 - v * 120 * r
                d.ellipse([x - 14 * s - 6, y - 14 * s - 6, x + 14 * s + 6, y + 14 * s + 6],
                          fill=(255, 245, 252, int(200 * (1 - r))))
    o = np.asarray(ov).astype(np.float32)
    arr = arr * (1 - o[..., 3:] / 255) + o[..., :3] * (o[..., 3:] / 255)
    if sc.get('end'):  # dim to warm night
        dim = ease((t - 2.0) / 2.6)
        yy, xx = np.ogrid[:H, :W]
        vig = np.clip(((xx - W / 2) ** 2 / (W * .75) ** 2 + (yy - H * .55) ** 2 / (H * .6) ** 2), 0, 1)[..., None]
        night = arr * np.array([0.55, 0.5, 0.75]) * (1 - 0.6 * vig)
        arr = arr * (1 - dim * 0.85) + night * (dim * 0.85)
        arr += glow_layer(W * .5, H * .62, 520, 0.16 * dim) * 0.5
    return np.clip(arr, 0, 255).astype(np.uint8), zb


def text_overlay(img, i, t):
    sc = SCENES[i]
    im = Image.fromarray(img).convert('RGBA'); ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    a = min(1, max(0, (t - 0.35) / 0.4), max(0, (sc['dur'] - XF - t) / 0.3) if not sc.get('end') else 1)
    if sc.get('caps'):
        bb, ph = breath(t)
        if ph:
            cap = sc['caps'][0 if ph == 'in' else 1]
            pa = min(a, 1.0)
            x0, x1, y0, y1 = W/2 - 240, W/2 + 240, 300, 360
            d.rounded_rectangle([x0, y0, x1, y1], 31, fill=(255, 255, 255, int(150 * pa)),
                                outline=(255, 255, 255, int(230 * pa)), width=4)
            if bb > 0.02:
                d.rounded_rectangle([x0 + 6, y0 + 6, x0 + 6 + (x1 - x0 - 12) * bb, y1 - 6], 25,
                                    fill=(255, 196, 90, int(230 * pa)))
            lab = 'breathe in' if ph == 'in' else 'breathe out'
            d.text((W // 2, (y0 + y1) / 2), lab, font=F_BR, anchor='mm', fill=(30, 40, 110, int(255 * pa)))
            caption(d, cap, 200, pa)
    elif not sc.get('end'):
        caption(d, sc['cap'], sc.get('cap_y', 250), a)
    else:
        a1 = min(1, max(0, (t - 0.3) / 0.4), max(0, (2.4 - t) / 0.3))
        caption(d, sc['cap'], 250, a1)
        a2 = min(1, max(0, (t - 3.0) / 0.7))
        y = caption(d, 'Good night, Leo.', 240, a2, F_END, (255, 236, 170))
        caption(d, 'Good night, Teddy.', y, min(1, max(0, (t - 3.6) / 0.7)), F_END, (255, 236, 170))
        a3 = min(1, max(0, (t - 4.6) / 0.6))
        d.text((W // 2, 1480), "Nada's Nest  ·  Leo & Teddy", font=F_BR, anchor='ma',
               fill=(255, 255, 255, int(230 * a3)), stroke_width=4, stroke_fill=(30, 40, 110, int(200 * a3)))
    im.alpha_composite(ov)
    if sc.get('end'):  # final fade to black
        f = max(0, (t - (sc['dur'] - 0.8)) / 0.8)
        if f > 0:
            im = Image.blend(im, Image.new('RGBA', (W, H), (8, 10, 30, 255)), min(f, 1))
    return np.asarray(im.convert('RGB'))


# ---------------- audio ----------------
def audio(path, total, starts):
    sr = 44100; n = int(sr * total); buf = np.zeros(n)
    tt = np.arange(int(sr * 3)) / sr

    def note(t0, f, amp, dec=2.0, harm=0.3):
        s = int(t0 * sr)
        if s >= n: return
        seg = amp * np.exp(-tt * dec) * (np.sin(2 * np.pi * f * tt) + harm * np.sin(4 * np.pi * f * tt)
                                         + 0.12 * np.sin(6 * np.pi * f * tt))
        e = min(n, s + len(seg)); buf[s:e] += seg[:e - s]
    C = [261.63, 293.66, 329.63, 392.0, 440.0, 523.25, 587.33, 659.25, 783.99, 880.0]
    mel = [5, 4, 2, 4, 5, 7, 5, 4, 2, 1, 2, 4, 2, 0, 1, 2]
    beat = 60 / 58; k = 0; t = 0.4
    while t < total - 2.5:
        note(t, C[mel[k % 16]] * 2, 0.11, 2.4)
        if k % 2 == 0: note(t, C[[0, 3, 4, 3][(k // 2) % 4]] / 2, 0.07, 1.4, 0.1)
        t += beat * (1 + 0.6 * max(0, (t - (total - 7)) / 7)); k += 1
    for s in starts:  # chime cluster at each scene
        for j, f in enumerate([1567.98, 2093.0, 2637.0, 3135.96]):
            note(s + 0.05 + j * 0.07, f, 0.05, 3.0, 0.05)
    noise = np.convolve(np.random.default_rng(1).standard_normal(n), np.ones(60) / 60, 'same')
    for si in (1, 2):  # breath swells + arpeggios
        s0 = starts[si] + B0
        for k, (dur, up) in enumerate([(BIN, True), (BOUT, False)]):
            t0 = s0 + (0 if up else BIN + BHOLD); i0 = int(t0 * sr); m_ = int(dur * sr)
            env = np.sin(np.linspace(0, np.pi, m_)) ** 1.5
            e = min(n, i0 + m_); buf[i0:e] += 0.18 * env[:e - i0] * noise[i0:e]
            notes = [C[0], C[2], C[4], C[5]] if up else [C[5], C[4], C[2], C[0]]
            for j, f in enumerate(notes):
                note(t0 + j * dur / 4, f * 2, 0.05, 1.6, 0.1)
    note(total - 2.8, C[0], 0.08, 0.8); note(total - 2.8, C[2], 0.07, 0.8); note(total - 2.8, C[4], 0.07, 0.8)
    ts = np.arange(n) / sr
    buf += 0.03 * (np.sin(2 * np.pi * 130.81 * ts) + np.sin(2 * np.pi * 196.0 * ts)) * (0.8 + 0.2 * np.sin(ts * .7))
    g = np.minimum(1, np.minimum(ts / 1.0, (total - ts) / 2.0)).clip(0)
    buf = np.tanh(buf * g * 1.4) * 0.8
    with wave.open(path, 'w') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((buf * 32000).astype('<i2').tobytes())


layers = [load(sc['img']) for sc in SCENES]
print('layers ready', flush=True)
starts, acc = [], 0.0
for s in SCENES:
    starts.append(acc); acc += s['dur'] - XF
total = starts[-1] + SCENES[-1]['dur']
wav = out + '.wav'; audio(wav, total, starts)
ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                       '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-i', wav,
                       '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
                       '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', out],
                      stdin=subprocess.PIPE)
only = int(sys.argv[3]) if len(sys.argv) > 3 else None
for fi in range(int(total * FPS)):
    t = fi / FPS
    if only is not None and fi % only: continue
    i = max(j for j in range(len(SCENES)) if starts[j] <= t)
    a, _ = scene_frame(i, layers[i], t - starts[i])
    a = text_overlay(a, i, t - starts[i])
    if i > 0 and t - starts[i] < XF:  # zoom-through crossfade from previous scene
        r = (t - starts[i]) / XF
        tp = t - starts[i - 1]
        b, _ = scene_frame(i - 1, layers[i - 1], tp)
        b = text_overlay(b, i - 1, tp)
        bz = Image.fromarray(b).resize((int(W * (1 + .12 * r)), int(H * (1 + .12 * r))), Image.BILINEAR)
        ox, oy = (bz.width - W) // 2, (bz.height - H) // 2
        b = np.asarray(bz.crop((ox, oy, ox + W, oy + H)))
        e = ease(r)
        a = (a.astype(np.float32) * e + b.astype(np.float32) * (1 - e)).astype(np.uint8)
    if only is not None:
        Image.fromarray(a).save(f'{out}_f{fi:04d}.jpg', quality=80); continue
    ff.stdin.write(a.tobytes())
ff.stdin.close(); ff.wait()
print(out, round(total, 1), 's')
