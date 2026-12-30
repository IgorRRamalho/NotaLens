"""Bounded local document rendering, deskew and word-level OCR."""

import io
import subprocess
from threading import Lock

import numpy as np
import pypdfium2 as pdf
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

from .domain import valid_cnpj
from .extract import parse

# PDFium must not be called concurrently, even for different documents.
reader_lock = Lock()


class InvalidDocument(ValueError):
    pass


def deskew(image):
    mono = ImageOps.grayscale(image)
    mono.thumbnail((620, 780))

    def score(angle):
        a = np.asarray(mono.rotate(float(angle), fillcolor=255))
        rows = (a < 120).sum(axis=1)
        return np.diff(rows).astype(float).var()

    best = max(np.arange(-8, 8.1, 0.5), key=score)
    if abs(best) < 0.5 or score(best) < 1.18 * score(0):
        return image
    return image.rotate(
        float(best), resample=Image.Resampling.BICUBIC, expand=True, fillcolor="white"
    )


def tesseract(image, page):
    b = io.BytesIO()
    ImageOps.autocontrast(image.convert("L"), cutoff=1).save(b, format="PNG")
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "por", "--psm", "6", "tsv"],
        input=b.getvalue(),
        capture_output=True,
        check=True,
        timeout=30,
    )
    groups = {}
    for row in result.stdout.decode("utf8", "replace").splitlines()[1:]:
        cols = row.split("\t", 11)
        if len(cols) != 12 or cols[0] != "5" or not cols[-1].strip():
            continue
        x, y, w, h = map(int, cols[6:10])
        line = groups.setdefault(
            tuple(cols[1:5]), dict(text="", page=page, top=1, bottom=0)
        )
        line["text"] = (line["text"] + " " + cols[-1]).strip()
        line["top"] = min(line["top"], round(y / image.height, 5))
        line["bottom"] = max(line["bottom"], round((y + h) / image.height, 5))
    return list(groups.values())


def quality(lines):
    receipt, _ = parse(lines)
    reconciles = (
        receipt.total
        and receipt.total
        == sum(i.amount for i in receipt.items) + receipt.fees - receipt.discount
    )
    return sum(
        [
            bool(receipt.vendor),
            valid_cnpj(receipt.cnpj),
            bool(receipt.issued),
            bool(receipt.total),
            bool(receipt.items),
            bool(reconciles),
        ]
    )


def recognize(image, page):
    mono = image.convert("L")
    first = tesseract(mono.point(lambda x: max(0, min(255, (x - 70) * 2))), page)
    if quality(first) == 6:
        return first
    # Uneven lighting: compare each pixel to a local background estimate.
    background = np.asarray(mono.filter(ImageFilter.BoxBlur(14)))
    binary = Image.fromarray(
        np.where(np.asarray(mono) < background * 0.72, 0, 255).astype("uint8")
    )
    second = tesseract(binary, page)
    return max((first, second), key=quality)


def render(source):
    if source.startswith(b"%PDF-"):
        with pdf.PdfDocument(source) as doc:
            if not 1 <= len(doc) <= 6:
                raise InvalidDocument("Envie um PDF de 1 a 6 páginas.")
            for page in doc:
                w, h = page.get_size()
                if min(w, h) <= 0 or max(w, h) > 18000:
                    raise InvalidDocument("Dimensões de página inválidas.")
                bitmap = page.render(scale=min(3.5, 2600 / max(w, h)))
                image = bitmap.to_pil().convert("RGB")
                text = page.get_textpage().get_text_bounded()
                yield image, text
        return
    with Image.open(io.BytesIO(source), formats=["PNG", "JPEG"]) as image:
        if image.width * image.height > 24_000_000:
            raise InvalidDocument("Imagem acima de 24 megapixels.")
        image = ImageOps.exif_transpose(image)
        image.thumbnail((2500, 3000))
        if "A" in image.getbands():
            canvas = Image.new("RGB", image.size, "white")
            canvas.paste(image, mask=image.getchannel("A"))
            image = canvas
        yield image.convert("RGB"), ""


def read(source):
    previews = []
    lines = []
    methods = set()
    with reader_lock:
        try:
            for n, (image, text) in enumerate(render(source)):
                if len(text.strip()) >= 40 and len(text.splitlines()) >= 3:
                    page_lines = [
                        dict(text=row.strip(), page=n)
                        for row in text.splitlines()
                        if row.strip()
                    ]
                    methods.add("PDF")
                else:
                    image = deskew(image)
                    page_lines = recognize(image, n)
                    methods.add("OCR")
                lines.extend(page_lines)
                if (
                    len(lines) > 1300
                    or sum(len(line["text"]) for line in lines) > 80000
                ):
                    raise InvalidDocument("Documento muito extenso.")
                image.thumbnail((1600, 2000))
                preview = io.BytesIO()
                image.save(preview, "JPEG", quality=88)
                previews.append(preview.getvalue())
        except InvalidDocument:
            raise
        except (
            UnidentifiedImageError,
            OSError,
            pdf.PdfiumError,
            Image.DecompressionBombError,
            ValueError,
            OverflowError,
        ) as e:
            raise InvalidDocument("Use um JPG, PNG ou PDF legível e sem senha.") from e
    return lines, previews, " + ".join(sorted(methods))
