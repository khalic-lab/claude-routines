# /// script
# requires-python = "==3.13.*"
# dependencies = ["mlx-lm==0.31.*", "huggingface-hub"]
# ///
"""Stage 2 of the lane: text in, vectors out, exit. Runs in its own pinned environment.

    uv run --locked --script embed.py < texts.jsonl > vectors.jsonl
        in:  {"id": any, "text": "..."} per line
        out: {"id": same, "vec": base64 of 2560 little-endian float16, unit length} per line
    uv run --locked --script embed.py --selftest
        checks the vectors against golden values; exit 1 when they moved

The model reads English, German and French: Qwen3-Embedding-4B, 4-bit, at a fixed revision (2.2 GB).
It is downloaded once into the Hugging Face cache and then read offline.

It follows an instruction, and INSTRUCTION is part of what was measured: another wording gives other
vectors and needs another cut-off. The vector is the hidden state of the last token, which is the
end-of-text token the tokenizer adds itself. The self-test notices a library update that changes any of this.
"""
import base64
import json
import sys

REPO_ID = "mlx-community/Qwen3-Embedding-4B-4bit-DWQ"
REVISION = "b5d88f1fe49b50d2ac01b4692ca2d387f14f9c72"
INSTRUCTION = "Instruct: Retrieve news items that report the same event\nQuery: "
DIM = 2560
BATCH = 16
MAX_TOKENS = 512

# Cosines of three fixed texts, recorded on 2026-12-28 when this file's vectors were checked against
# the benchmark's (docs/PLAN-2026-12-28-local-first-phases.md, 4.6).
GOLDEN_TEXTS = ("Parliament rejects the budget by three votes",
                "Das Parlament lehnt den Haushalt mit drei Stimmen Unterschied ab",
                "Une nouvelle espèce de grenouille découverte en Équateur")
GOLDEN_COSINES = (0.8838, 0.2088, 0.2103)


def load():
    from huggingface_hub import snapshot_download
    from mlx_lm.utils import load as load_model
    want = dict(revision=REVISION, allow_patterns=["*.json", "*.safetensors", "*.txt", "*.jinja"])
    try:
        path = snapshot_download(REPO_ID, local_files_only=True, **want)
    except Exception:  # not in the cache yet: the one time this needs the network
        path = snapshot_download(REPO_ID, **want)
    model, tok = load_model(path)
    return model, getattr(tok, "_tokenizer", tok)


def embed(model, tok, texts):
    """Unit vectors as a float32 array, one row per text, in order."""
    import mlx.core as mx
    import numpy as np
    out = np.empty((len(texts), DIM), dtype=np.float32)
    tok.padding_side = "right"
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # similar lengths pad less
    for start in range(0, len(order), BATCH):
        rows = order[start:start + BATCH]
        b = tok([INSTRUCTION + texts[i] for i in rows], padding=True, truncation=True,
                max_length=MAX_TOKENS, return_tensors="np")
        hidden = model.model(mx.array(b["input_ids"]))
        if hidden.ndim != 3 or hidden.shape[-1] != DIM:
            raise SystemExit("unexpected hidden state shape %s" % (hidden.shape,))
        # Attention only looks back, so padding on the right does not touch the last real token.
        last = mx.array(b["attention_mask"].sum(axis=1) - 1)
        vec = hidden[mx.arange(len(rows)), last].astype(mx.float32)
        vecs = np.array(vec / mx.linalg.norm(vec, axis=1, keepdims=True))
        if not np.isfinite(vecs).all():
            raise SystemExit("the model returned a vector that is not finite")
        out[rows] = vecs
    return out


def selftest():
    v = embed(*load(), list(GOLDEN_TEXTS))
    got = [float(v[0] @ v[1]), float(v[0] @ v[2]), float(v[1] @ v[2])]
    print("cosines", [round(c, 4) for c in got], "golden", GOLDEN_COSINES)
    if any(abs(a - b) > 0.005 for a, b in zip(got, GOLDEN_COSINES)):
        print("MOVED: the library or the model no longer gives the vectors the cut-off was set on")
        return 1
    return 0


def main():
    if sys.argv[1:] == ["--selftest"]:
        return selftest()
    rows = [json.loads(line) for line in sys.stdin if line.strip()]
    if rows:
        vecs = embed(*load(), [r["text"] for r in rows])
        for r, v in zip(rows, vecs):
            print(json.dumps({"id": r["id"], "vec": base64.b64encode(v.astype("<f2").tobytes()).decode()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
