"""Korean keyword detector. No microphone, ROS, or API client is created here."""
from __future__ import annotations

import math
import os
import tempfile
from pathlib import Path

KEYWORD = "안녕하세요"
MODEL_DIR = Path.home() / ".cache/gateball/ko_kws_zipformer_tiny"
OLD_MODEL = Path.home() / "ws_cobot_pjt/ws_dsr/src/gateball_agent/gateball_agent/models/ko_kws_zipformer_tiny"
MODEL_URL = "https://huggingface.co/kairess/ko-kws-zipformer-tiny/resolve/main/"
FILES = ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt", "bpe.model")


def get_threshold() -> float:
    threshold = float(os.getenv("KOREAN_WAKE_THRESHOLD", "0.28"))
    if not math.isfinite(threshold) or not 0 < threshold < 1:
        raise ValueError("KOREAN_WAKE_THRESHOLD must be between 0 and 1")
    return threshold


def get_keywords_score() -> float:
    score = float(os.getenv("KOREAN_WAKE_SCORE", "1.4"))
    if not math.isfinite(score) or score <= 0:
        raise ValueError("KOREAN_WAKE_SCORE must be positive")
    return score


def complete(root: Path) -> bool:
    return all((root / f).is_file() and (root / f).stat().st_size > 0 for f in FILES)


def find_models() -> Path:
    for root in (MODEL_DIR, OLD_MODEL):
        if complete(root):
            return root
    raise FileNotFoundError("한국어 모델 미설치: korean_wake.py --prepare-only 실행 필요")


def prepare_models() -> Path:
    try:
        return find_models()
    except FileNotFoundError:
        pass
    import requests

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        dest = MODEL_DIR / name
        if dest.is_file() and dest.stat().st_size > 0:
            continue
        print("모델 다운로드:", name, flush=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(dir=MODEL_DIR, delete=False) as f:
                tmp = Path(f.name)
                with requests.get(MODEL_URL + name, stream=True, timeout=(10, 120)) as response:
                    response.raise_for_status()
                    for block in response.iter_content(65536):
                        f.write(block)
            if tmp.stat().st_size == 0:
                raise RuntimeError("빈 모델 파일: " + name)
            tmp.replace(dest)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
    return find_models()


def make_spotter(threshold: float, root: Path, keywords_score: float | None = None):
    import sentencepiece as spm
    import sherpa_onnx

    score = get_keywords_score() if keywords_score is None else float(keywords_score)
    if not math.isfinite(score) or score <= 0:
        raise ValueError("keywords_score must be positive")

    sp = spm.SentencePieceProcessor(model_file=str(root / "bpe.model"))
    pieces = sp.encode(KEYWORD, out_type=str)
    vocab = {
        line.rsplit(maxsplit=1)[0]
        for line in (root / "tokens.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    if not pieces or any(p == "<unk>" or p not in vocab for p in pieces):
        raise ValueError("지원되지 않는 호출어 토큰")
    with tempfile.TemporaryDirectory(prefix="gateball_kws_") as temp:
        keywords = Path(temp) / "keywords.txt"
        keywords.write_text(" ".join(pieces) + f" :{score:.2f} #{threshold:.3f} @{KEYWORD}\n", encoding="utf-8")
        return sherpa_onnx.KeywordSpotter(
            tokens=str(root / "tokens.txt"),
            encoder=str(root / "encoder.int8.onnx"),
            decoder=str(root / "decoder.int8.onnx"),
            joiner=str(root / "joiner.int8.onnx"),
            keywords_file=str(keywords),
            num_threads=2,
            max_active_paths=6,
            keywords_score=score,
            keywords_threshold=threshold,
            num_trailing_blanks=1,
            provider="cpu",
        )


class KoreanWakeDetector:
    def __init__(self, spotter=None) -> None:
        self.spotter = spotter if spotter is not None else make_spotter(get_threshold(), find_models())
        self.reset()

    def reset(self) -> None:
        self.stream = self.spotter.create_stream()

    def feed(self, pcm) -> bool:
        import numpy as np

        if pcm is None:
            self.reset()
            return False
        samples = np.asarray(pcm, dtype=np.int16).reshape(-1).astype(np.float32) / 32768.0
        if not samples.size:
            return False
        self.stream.accept_waveform(16000, samples)
        while self.spotter.is_ready(self.stream):
            self.spotter.decode_stream(self.stream)
            result = self.spotter.get_result(self.stream)
            if result:
                self.reset()
                return result.strip() == KEYWORD
        return False


if __name__ == "__main__":
    import argparse
    import numpy as np

    parser = argparse.ArgumentParser(description="Prepare Korean wake model without microphone")
    parser.add_argument("--prepare-only", action="store_true", required=True)
    parser.parse_args()
    root = prepare_models()
    detector = KoreanWakeDetector(make_spotter(get_threshold(), root))
    if detector.feed(np.zeros(16000, dtype=np.int16)):
        raise RuntimeError("무음에서 호출어 검출됨")
    print("한국어 호출어 모델 초기화 및 무음 입력 검사 완료:", KEYWORD)
