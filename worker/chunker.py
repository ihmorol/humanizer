"""Group humanizable paragraphs into StealthWriter-sized chunks.

A chunk is a list of pieces (block index, text). A paragraph longer than the
limit is split at sentence ends into pieces that share its index, so assemble()
can join them again after fusion.
"""
from textparts import sentences, word_count


def _pieces(block, limit):
    if word_count(block["text"]) <= limit:
        return [(block["i"], block["text"])]
    out, cur = [], []
    for sent, _ in sentences(block["text"]):
        if cur and word_count(" ".join(cur + [sent])) > limit:
            out.append((block["i"], " ".join(cur)))
            cur = []
        cur.append(sent)
    if cur:
        out.append((block["i"], " ".join(cur)))
    return out


def _words(chunk):
    return sum(word_count(t) for _, t in chunk)


def make_chunks(blocks, target=900, limit=1000):
    chunks, cur = [], []
    for block in blocks:
        if block["kind"] != "para":
            continue
        for piece in _pieces(block, limit):
            size = _words(cur)
            if cur and (size >= target or size + word_count(piece[1]) > limit):
                chunks.append(cur)
                cur = []
            cur.append(piece)
    if cur:
        # A tiny last chunk humanizes badly: merge it back when it stays within the limit.
        if chunks and _words(cur) < 150 and _words(chunks[-1] + cur) <= limit:
            chunks[-1].extend(cur)
        else:
            chunks.append(cur)
    return chunks


def chunk_text(chunk):
    return "\n\n".join(t for _, t in chunk)


def assemble(chunks, fused):
    """Block index -> new text. fused[k] holds one paragraph per piece of chunks[k]."""
    out = {}
    for chunk, paras in zip(chunks, fused, strict=True):
        if len(paras) != len(chunk):
            raise ValueError(f"expected {len(chunk)} paragraphs, got {len(paras)}")
        for (i, _), text in zip(chunk, paras):
            out[i] = f"{out[i]} {text}" if i in out else text
    return out
