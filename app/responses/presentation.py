def numeric_scale(texts: list[str]) -> bool:
    cleaned = [text.strip() for text in texts]
    return len(cleaned) >= 2 and cleaned == [str(number) for number in range(1, len(cleaned) + 1)]


def question_layout(question) -> dict:
    texts = [option.text.strip() for option in question.options]
    scale = numeric_scale(texts)
    prompt = question.text
    captions = None
    if scale and "\n" in question.text:
        first, second = question.text.split("\n", 1)
        parts = [part.strip() for part in second.split("—", 1)]
        if len(parts) == 2 and parts[0] and parts[1] and "\n" not in parts[1]:
            prompt = first.strip()
            captions = parts
    if scale:
        kind = "scale"
    elif not question.allow_custom and len(texts) > 4:
        kind = "select"
    else:
        kind = "choice"
    return {"kind": kind, "prompt": prompt, "captions": captions}
