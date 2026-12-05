r"""
samples/make_hard.py — 깨끗한 샘플을 '실제 폰으로 찍은 영수증'처럼 망가뜨린다.

왜 만들었나?
    qwen2.5vl:7b 가 깨끗한 합성 샘플 10건에서 100%를 받았다.
    100%는 모델이 완벽하다는 뜻이 아니라 '시험이 너무 쉽다'는 뜻이다.
    변별력이 없으면 모델을 비교할 수 없고, 실무 성능도 예측할 수 없다.

    그래서 정답은 그대로 둔 채 이미지만 실제 촬영 조건으로 망가뜨린다.
    -> 정답이 같으므로 easy/hard 점수 차이가 곧 '모델의 견고함(robustness)'이다.

적용하는 왜곡 (실제 영수증 사진에서 흔한 순서대로):
    1. 기울기      — 손으로 들고 찍으면 반드시 몇 도 틀어진다
    2. 원근 왜곡    — 비스듬히 내려다보며 찍는다
    3. 조명 그라데이션 — 한쪽에 그림자가 진다
    4. 초점 흐림    — 손떨림
    5. 센서 노이즈   — 어두운 실내
    6. JPEG 압축    — 폰은 PNG로 저장하지 않는다
    7. 해상도 저하   — 멀리서 찍는다

실행:
    .venv\Scripts\python samples\make_hard.py
결과:
    samples/hard/*.jpg + samples/hard/ground_truth.json  (정답은 원본과 동일)
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from fileio import load_pages_from_path  # noqa: E402

OUT = HERE / "hard"


def rotate(img: Image.Image, rng: random.Random) -> Image.Image:
    """손으로 들고 찍은 기울기. 배경은 책상처럼 옅은 회색으로."""
    deg = rng.uniform(-3.2, 3.2)
    return img.rotate(deg, resample=Image.BICUBIC, expand=True,
                      fillcolor=(228, 226, 222))


def perspective(img: Image.Image, rng: random.Random) -> Image.Image:
    """비스듬히 내려다본 원근. 네 모서리를 조금씩 안쪽으로 당긴다."""
    w, h = img.size
    m = rng.uniform(0.012, 0.035)
    # (좌상, 우상, 우하, 좌하) 를 목표 사각형으로
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    dst = [(w * m * rng.uniform(0.3, 1), h * m * rng.uniform(0.3, 1)),
           (w * (1 - m * rng.uniform(0.3, 1)), h * m * rng.uniform(0.3, 1)),
           (w * (1 - m * rng.uniform(0.3, 1)), h * (1 - m * rng.uniform(0.3, 1))),
           (w * m * rng.uniform(0.3, 1), h * (1 - m * rng.uniform(0.3, 1)))]
    coeffs = _perspective_coeffs(dst, src)
    return img.transform((w, h), Image.PERSPECTIVE, coeffs,
                         resample=Image.BICUBIC, fillcolor=(228, 226, 222))


def _perspective_coeffs(src, dst):
    """PIL이 요구하는 8개 변환 계수를 최소제곱으로 구한다."""
    A = []
    for (x, y), (u, v) in zip(src, dst):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    A = np.array(A, dtype=float)
    B = np.array(dst, dtype=float).reshape(8)
    return np.linalg.solve(A, B).tolist()


def shadow(img: Image.Image, rng: random.Random) -> Image.Image:
    """한쪽이 어두워지는 조명 그라데이션."""
    w, h = img.size
    gx = np.linspace(0, 1, w)[None, :]
    gy = np.linspace(0, 1, h)[:, None]
    if rng.random() < 0.5:
        grad = gx * rng.uniform(0.25, 0.45)
    else:
        grad = gy * rng.uniform(0.2, 0.38)
    if rng.random() < 0.5:
        grad = grad[:, ::-1] if grad.shape[1] == w else grad[::-1, :]
    mask = (1.0 - grad)
    arr = np.asarray(img, dtype=np.float32)
    arr = arr * mask[:, :, None] if mask.ndim == 2 else arr
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def blur(img: Image.Image, rng: random.Random) -> Image.Image:
    return img.filter(ImageFilter.GaussianBlur(rng.uniform(0.5, 1.3)))


def noise(img: Image.Image, rng: random.Random) -> Image.Image:
    arr = np.asarray(img, dtype=np.float32)
    sigma = rng.uniform(4.0, 11.0)
    g = np.random.default_rng(rng.randrange(1 << 30)).normal(0, sigma, arr.shape)
    return Image.fromarray(np.clip(arr + g, 0, 255).astype(np.uint8))


def downscale(img: Image.Image, rng: random.Random) -> Image.Image:
    f = rng.uniform(0.55, 0.78)
    w, h = img.size
    return img.resize((int(w * f), int(h * f)), Image.LANCZOS)


def degrade(img: Image.Image, seed: int) -> Image.Image:
    rng = random.Random(seed)          # 파일마다 고정 -> 매번 같은 왜곡 (재현 가능)
    img = img.convert("RGB")
    img = perspective(img, rng)
    img = rotate(img, rng)
    img = shadow(img, rng)
    img = downscale(img, rng)
    img = blur(img, rng)
    img = noise(img, rng)
    img = ImageEnhance.Contrast(img).enhance(rng.uniform(0.82, 0.97))
    return img


def main() -> None:
    with open(HERE / "ground_truth.json", encoding="utf-8") as f:
        truth = json.load(f)

    OUT.mkdir(exist_ok=True)
    hard_truth: dict[str, dict] = {}

    for i, (name, gt) in enumerate(truth.items()):
        src = HERE / name
        if not src.exists():
            print(f"  건너뜀(없음): {name}")
            continue

        page = load_pages_from_path(str(src))[0]      # PDF도 이미지로 펼쳐진다
        out_name = Path(name).stem + ".jpg"           # 폰 사진 = JPEG
        img = degrade(page.image, seed=1000 + i)
        img.save(OUT / out_name, "JPEG", quality=58)  # 압축 아티팩트까지
        hard_truth[out_name] = gt
        print(f"  생성: hard/{out_name}  {img.size}")

    with open(OUT / "ground_truth.json", "w", encoding="utf-8") as f:
        json.dump(hard_truth, f, ensure_ascii=False, indent=2)
    print(f"\n완료: 어려운 샘플 {len(hard_truth)}건 (정답은 원본과 동일)")


if __name__ == "__main__":
    main()
