# /// script
# requires-python = "==3.13.*"
# dependencies = ["mlx-embeddings==0.1.0"]
# ///
"""Stage 2 of the lane: text in, vectors out, exit. Runs in its own pinned environment.

    uv run --locked --script embed.py < texts.jsonl > vectors.jsonl
        in:  {"id": any, "text": "..."} per line
        out: {"id": same, "vec": base64 of 768 little-endian float16, unit length} per line
    uv run --locked --script embed.py --selftest
        checks the vectors against golden values; exit 1 when they moved

The model is English: Alibaba-NLP/gte-modernbert-base at a fixed revision. It is downloaded once
into the Hugging Face cache and then read offline.

The vector is the CLS token's hidden state. mlx-embeddings pools ModernBERT models by the config's
`classifier_pooling`, which says "mean" here and is wrong for this model, so this file calls the
inner model and pools itself. The self-test is what notices a library update that changes this.
"""
import base64
import json
import sys

REPO_ID = "Alibaba-NLP/gte-modernbert-base"
REVISION = "e7f32e3c00f91d699e8c43b53106206bcc72bb22"
DIM = 768
BATCH = 32
MAX_TOKENS = 512

# Cosines of three fixed texts, recorded on 2026-12-28 when this file's vectors were checked against
# the benchmark's on all 1,312 texts (docs/PLAN-2026-12-28-local-first-phases.md, 4.2).
GOLDEN_TEXTS = ("Parliament rejects the budget by three votes",
                "Budget defeated in parliament, 101 to 98",
                "A new species of frog is found in Ecuador")
GOLDEN_COSINES = (0.8945, 0.4801, 0.5033)


def load():
    from huggingface_hub import snapshot_download
    from mlx_embeddings.utils import load as load_model
    want = dict(revision=REVISION, allow_patterns=["*.json", "*.safetensors"])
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
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # similar lengths pad less
    for start in range(0, len(order), BATCH):
        rows = order[start:start + BATCH]
        b = tok([texts[i] for i in rows], padding=True, truncation=True, max_length=MAX_TOKENS,
                return_tensors="np")
        got = model.model(mx.array(b["input_ids"]), attention_mask=mx.array(b["attention_mask"]))
        hidden = got["last_hidden_state"] if isinstance(got, dict) else got[0]
        if hidden.ndim != 3 or hidden.shape[-1] != DIM:
            raise SystemExit("unexpected hidden state shape %s" % (hidden.shape,))
        cls = hidden[:, 0, :].astype(mx.float32)
        vecs = np.array(cls / mx.linalg.norm(cls, axis=1, keepdims=True))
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
