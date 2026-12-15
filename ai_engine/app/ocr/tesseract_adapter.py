import shutil

import pytesseract


class TesseractOCR:
    name = "tesseract"

    @property
    def available(self) -> bool:
        return shutil.which("tesseract") is not None

    def extract_text(self, image_path: str) -> tuple[str, float]:
        if not self.available:
            raise RuntimeError("Tesseract executable is not available")
        data = pytesseract.image_to_data(
            image_path,
            output_type=pytesseract.Output.DICT,
            config="--psm 6",
        )
        words = [word for word in data["text"] if word.strip()]
        confidences = [
            float(confidence)
            for confidence in data["conf"]
            if str(confidence).isdigit() and float(confidence) >= 0
        ]
        confidence = sum(confidences) / len(confidences) / 100 if confidences else 0.0
        return " ".join(words), confidence
