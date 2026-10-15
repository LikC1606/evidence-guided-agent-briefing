#!/usr/bin/env python3
"""Serve cached Qwen3 embeddings to the unmodified MemUAQ OpenAI client."""

from __future__ import annotations

import argparse
import base64
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import struct


MODEL_ID = "Qwen3-Embedding-0.6B"
REVISION = "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
DEFAULT_PATH = (
    Path(__file__).resolve().parents[2]
    / ".cache/huggingface/hub/models--Qwen--Qwen3-Embedding-0.6B/snapshots"
    / REVISION
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-path", type=Path, default=DEFAULT_PATH)
    parser.add_argument("--port", type=int, default=18191)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--max-length", type=int, default=1024)
    args = parser.parse_args()
    if args.threads < 1 or args.max_length < 1:
        parser.error("threads and max-length must be positive")

    import torch
    from transformers import AutoModel, AutoTokenizer

    torch.set_num_threads(args.threads)
    tokenizer = AutoTokenizer.from_pretrained(
        args.model_path, local_files_only=True, padding_side="left"
    )
    model = AutoModel.from_pretrained(
        args.model_path, local_files_only=True, dtype=torch.float32
    ).eval()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *values: object) -> None:
            pass

        def reply(self, status: int, payload: dict) -> None:
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path != "/health":
                self.reply(404, {"error": {"message": "Unknown endpoint"}})
                return
            self.reply(200, {"model": MODEL_ID, "revision": REVISION, "device": "cpu"})

        def do_POST(self) -> None:
            if self.path != "/v1/embeddings":
                self.reply(404, {"error": {"message": "Unknown endpoint"}})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 1_000_000:
                    raise ValueError("Request body size must be between 1 and 1000000 bytes")
                payload = json.loads(self.rfile.read(size))
                if not isinstance(payload, dict):
                    raise ValueError("Request must be a JSON object")
                if payload.get("model") != MODEL_ID:
                    raise ValueError(f"Supported model: {MODEL_ID}")
                texts = payload.get("input")
                texts = [texts] if isinstance(texts, str) else texts
                if not isinstance(texts, list) or not 1 <= len(texts) <= 16:
                    raise ValueError("input must contain between 1 and 16 strings")
                if not all(isinstance(text, str) and text for text in texts):
                    raise ValueError("input values must be nonempty strings")
                encoding = payload.get("encoding_format", "float")
                if encoding not in {"float", "base64"}:
                    raise ValueError("Supported encodings: float, base64")
                batch = tokenizer(
                    texts, padding=True, truncation=True,
                    max_length=args.max_length, return_tensors="pt",
                )
                with torch.inference_mode():
                    vectors = torch.nn.functional.normalize(
                        model(**batch).last_hidden_state[:, -1, :], p=2, dim=1
                    )
                tokens = int(batch["attention_mask"].sum())
                encoded = vectors.tolist()
                if encoding == "base64":
                    encoded = [
                        base64.b64encode(struct.pack(f"<{len(vector)}f", *vector)).decode()
                        for vector in encoded
                    ]
                self.reply(200, {
                    "object": "list", "model": MODEL_ID,
                    "data": [
                        {"object": "embedding", "index": index, "embedding": vector}
                        for index, vector in enumerate(encoded)
                    ],
                    "usage": {"prompt_tokens": tokens, "total_tokens": tokens},
                })
            except (ValueError, TypeError) as exc:
                self.reply(400, {"error": {"message": str(exc)}})
            except Exception as exc:
                self.reply(500, {"error": {"message": type(exc).__name__}})

    server = HTTPServer(("127.0.0.1", args.port), Handler)
    print(json.dumps({
        "status": "ready", "base_url": f"http://127.0.0.1:{args.port}/v1",
        "model": MODEL_ID, "revision": REVISION,
        "pooling": "last_token_left_padding_l2", "max_length": args.max_length,
    }), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
