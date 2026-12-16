"""Exercise embeddings: pedagogical document, content hash and the Gemini provider."""

from collections.abc import Sequence
import hashlib
import math
import os
import re
from typing import Protocol

from google import genai
from google.genai import errors, types

from server.src.modules.adaptation.model import ExerciseMetadata
from server.src.modules.practice.model import Exercise

DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
DIMENSIONS = 256
TASK_TYPE = "SEMANTIC_SIMILARITY"
TIMEOUT_MS = 30_000


def embedding_model_id() -> str:
    return os.environ.get("GEMINI_EMBEDDING_MODEL", "").strip() or DEFAULT_EMBEDDING_MODEL


class EmbeddingError(RuntimeError):
    """Safe embedding failure without leaking raw SDK exceptions, keys or request text."""

    def __init__(self, code: str):
        super().__init__(f"Exercise embedding failed: {code}")
        self.code = code


class EmbeddingProvider(Protocol):
    def embed_texts(self, texts: Sequence[str], *, task_type: str) -> list[tuple[float, ...]]: ...


def extract_structural_features(equation_text: str) -> list[str]:
    features: list[str] = []
    if "/" in equation_text:
        features.append("phân số / phép chia")
    if "sqrt" in equation_text:
        features.append("căn thức")
    if "^" in equation_text:
        features.append("lũy thừa")
    if any(op in equation_text for op in ("<=", ">=", "<", ">")):
        features.append("bất đẳng thức")
    elif "=" in equation_text:
        features.append("quan hệ đẳng thức")
    if re.search(r"\b(and|or)\b", equation_text):
        features.append("hệ điều kiện")
    if "abs" in equation_text:
        features.append("giá trị tuyệt đối")
    if any(fn in equation_text for fn in ("sin", "cos", "tan")):
        features.append("hàm lượng giác")
    if any(fn in equation_text for fn in ("exp", "ln", "lg", "logbase")):
        features.append("mũ và logarit")
    if any(fn in equation_text for fn in ("binomial", "C(", "!")):
        features.append("tổ hợp / giai thừa")
    if any(fn in equation_text for fn in ("gcd", "lcm")):
        features.append("ước chung / bội chung")
    if "[" in equation_text:
        features.append("vectơ")
    if any(tok in equation_text for tok in ("{", "union", "intersection", "setdifference")):
        features.append("tập hợp")
    return features


def build_document(exercise: Exercise, metadata: ExerciseMetadata) -> str:
    """Concept-focused Vietnamese document; deliberately omits problem_kind (see Plan v6 §3.2)."""
    lines = []
    primary = metadata.primary_skill
    if primary is not None:
        lines.append(f"Kỹ năng chính: {primary.name_vi} ({primary.key})")
        secondary = [skill for skill in metadata.skills if skill.key != primary.key]
        if secondary:
            lines.append("Kỹ năng phụ: " + ", ".join(f"{skill.name_vi} ({skill.key})" for skill in secondary))
    if exercise.statement is not None and exercise.statement.strip():
        lines.append(f"Đề bài: {exercise.statement.strip()}")
    lines.append(f"Biểu thức toán học: {exercise.equation_text}")
    features = extract_structural_features(exercise.equation_text)
    if features:
        lines.append(f"Đặc trưng cấu trúc: {', '.join(features)}")
    if exercise.assume_pos:
        lines.append("Giả thiết: biến nhận giá trị dương")
    lines.append(f"Mã định danh: {exercise.exercise_key}")
    return "\n".join(lines)


def content_hash(document: str) -> str:
    return hashlib.sha256(document.encode("utf-8")).hexdigest()


def l2_normalize(vector: Sequence[float]) -> tuple[float, ...]:
    norm = math.sqrt(math.sumprod(vector, vector))
    return tuple(float(x / norm) if norm else 0.0 for x in vector)


class GeminiEmbeddingProvider:
    def __init__(self, *, model_id: str | None = None, dimensions: int = DIMENSIONS):
        self.model_id = model_id or embedding_model_id()
        self.dimensions = dimensions

    def embed_texts(self, texts: Sequence[str], *, task_type: str = TASK_TYPE) -> list[tuple[float, ...]]:
        key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not key or key == "change_me":
            raise EmbeddingError("configuration")
        try:
            with genai.Client(api_key=key, http_options=types.HttpOptions(timeout=TIMEOUT_MS)) as client:
                response = client.models.embed_content(
                    model=self.model_id,
                    contents=list(texts),
                    config=types.EmbedContentConfig(task_type=task_type, output_dimensionality=self.dimensions),
                )
        except errors.APIError as error:
            raise EmbeddingError("quota" if error.code == 429 else "provider_error") from None
        except Exception:
            raise EmbeddingError("provider_error") from None
        vectors = [l2_normalize(item.values or ()) for item in response.embeddings or ()]
        if len(vectors) != len(texts) or any(len(vector) != self.dimensions for vector in vectors):
            raise EmbeddingError("malformed")
        return vectors
