"""
fileio.py — 업로드된 파일을 'AI가 볼 수 있는 이미지'로 바꾼다.

왜 따로 뺐나?
    JPG/PNG는 그냥 이미지지만, PDF는 여러 쪽이 있고 쪽마다 그림으로 바꿔야 한다.
    이 변환을 여기 한 곳에 모아두면, 추출기(mock/ollama/claude)는
    "이미지 목록"만 받으면 되므로 전부 똑같은 입력을 쓸 수 있다.

PDF -> 이미지 변환에 PyMuPDF 를 쓰는 이유:
    많이 쓰이는 pdf2image 는 poppler 라는 외부 프로그램을 따로 설치해야 한다.
    PyMuPDF 는 pip 설치만으로 끝난다 -> Windows 초보자에게 훨씬 편하다.
"""

from __future__ import annotations

import base64
import io
import os
from dataclasses import dataclass

import pymupdf  # PDF -> 이미지 렌더링
from PIL import Image

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
PDF_EXTS = {".pdf"}
SUPPORTED_EXTS = IMAGE_EXTS | PDF_EXTS


@dataclass
class PageImage:
    """파일 1개의 1쪽을 나타낸다."""

    source_file: str      # 원본 파일 이름 (예: receipt_01.png)
    page: int             # 1부터 시작하는 쪽 번호
    image: Image.Image    # PIL 이미지

    def to_base64_png(self, max_side: int | None = None) -> str:
        """
        AI(Ollama/Claude)에 보낼 때는 이미지를 글자(base64)로 바꿔서 보낸다.
        max_side: 긴 변을 이 픽셀로 줄인다. 너무 크면 느리고 모델이 오히려 못 읽는다.
        """
        img = self.image
        if max_side:
            img = downscale(img, max_side)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii")


def downscale(img: Image.Image, max_side: int) -> Image.Image:
    """긴 변이 max_side 보다 크면 비율을 유지하며 줄인다."""
    w, h = img.size
    if max(w, h) <= max_side:
        return img
    scale = max_side / float(max(w, h))
    return img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)


def load_pages(name: str, data: bytes, pdf_dpi: int = 200,
               max_pages_per_pdf: int = 10) -> list[PageImage]:
    """
    파일 이름 + 바이트 내용 -> PageImage 목록.

    Streamlit의 업로드 결과는 '바이트'라서, 디스크에 저장하지 않고
    메모리에서 바로 처리한다. (임시파일 안 만듦 -> 더 안전하고 빠르다)
    """
    ext = os.path.splitext(name)[1].lower()

    if ext in IMAGE_EXTS:
        img = Image.open(io.BytesIO(data))
        img.load()
        return [PageImage(source_file=name, page=1, image=img)]

    if ext in PDF_EXTS:
        pages: list[PageImage] = []
        # zoom: 72dpi 가 기본이므로 원하는 dpi / 72 배율로 확대해서 렌더링
        zoom = pdf_dpi / 72.0
        matrix = pymupdf.Matrix(zoom, zoom)
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            for i, page in enumerate(doc, start=1):
                if i > max_pages_per_pdf:
                    break
                pix = page.get_pixmap(matrix=matrix)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                pages.append(PageImage(source_file=name, page=i, image=img))
        return pages

    raise ValueError(
        f"지원하지 않는 형식입니다: {ext or '(확장자 없음)'} "
        f"— 지원: {', '.join(sorted(SUPPORTED_EXTS))}"
    )


def load_pages_from_path(path: str, pdf_dpi: int = 200) -> list[PageImage]:
    """디스크의 파일에서 읽는다. 정확도 측정 도구(eval)에서 쓴다."""
    with open(path, "rb") as f:
        return load_pages(os.path.basename(path), f.read(), pdf_dpi=pdf_dpi)
