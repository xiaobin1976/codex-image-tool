from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(slots=True)
class PromptOptimizationResult:
    raw_prompt: str
    optimized_prompt_zh: str
    optimized_prompt_en: str


QUALITY_SUFFIX_EN = (
    "high detail, clean composition, cinematic lighting, realistic materials, "
    "sharp focus, premium visual quality, no watermark"
)

QUALITY_SUFFIX_ZH = (
    "画面完整，构图清晰，光影自然，质感高级，细节丰富，成像锐利，无水印"
)


def _contains_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def _normalize_prompt(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).strip("，。,. ")


def _looks_like_poster(text: str) -> bool:
    keywords = ("海报", "poster", "宣传图", "banner", "封面")
    lowered = text.lower()
    return any(word in text or word in lowered for word in keywords)


def _looks_like_logo(text: str) -> bool:
    keywords = ("logo", "标志", "图标", "icon")
    lowered = text.lower()
    return any(word in text or word in lowered for word in keywords)


def optimize_prompt(raw_prompt: str) -> PromptOptimizationResult:
    normalized = _normalize_prompt(raw_prompt)
    if not normalized:
        raise ValueError("请输入你的出图需求。")

    prompt_type_note_zh = ""
    prompt_type_note_en = ""
    if _looks_like_poster(normalized):
        prompt_type_note_zh = "，适合做高端海报版式，保留明确的视觉主标题区域"
        prompt_type_note_en = ", designed as a premium poster layout with clear space for a strong headline"
    elif _looks_like_logo(normalized):
        prompt_type_note_zh = "，适合做品牌标志，图形简洁，识别性强"
        prompt_type_note_en = ", designed as a clean and recognizable brand mark"

    if _contains_cjk(normalized):
        optimized_zh = (
            f"{normalized}。整体风格明确，主体突出，场景完整，构图平衡，"
            f"{QUALITY_SUFFIX_ZH}{prompt_type_note_zh}。"
        )
        optimized_en = (
            f"{normalized}. Clear subject emphasis, complete scene, balanced composition, "
            f"{QUALITY_SUFFIX_EN}{prompt_type_note_en}."
        )
    else:
        optimized_en = (
            f"{normalized}. Clear subject emphasis, complete scene, balanced composition, "
            f"{QUALITY_SUFFIX_EN}{prompt_type_note_en}."
        )
        optimized_zh = (
            f"{normalized}。主体清晰，场景完整，构图平衡，"
            f"{QUALITY_SUFFIX_ZH}{prompt_type_note_zh}。"
        )

    return PromptOptimizationResult(
        raw_prompt=raw_prompt,
        optimized_prompt_zh=optimized_zh,
        optimized_prompt_en=optimized_en,
    )
