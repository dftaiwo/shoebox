"""How many vectors come back when you embed several texts at once?

uv run --env-file .env python scripts/embed_check.py
"""

import asyncio

from google.genai import types

from shoebox.extract import client

TEXTS = ["Kettle, 1.7L and delivery", "Two cappuccinos and a croissant"]
CONFIG = types.EmbedContentConfig(output_dimensionality=768)


def show(label, result):
    sizes = [len(e.values) for e in result.embeddings]
    print(f"{label:<38} {len(sizes)} embedding(s) of {sizes}")


async def main():
    aio = client().aio.models
    model = "gemini-embedding-2"
    show(
        "list of strings",
        await aio.embed_content(model=model, contents=TEXTS, config=CONFIG),
    )
    show(
        "list of strings, gemini-embedding-001",
        await aio.embed_content(
            model="gemini-embedding-001", contents=TEXTS, config=CONFIG
        ),
    )
    show(
        "one Content, two parts",
        await aio.embed_content(
            model=model,
            contents=types.Content(parts=[types.Part(text=t) for t in TEXTS]),
            config=CONFIG,
        ),
    )
    show(
        "one Content per text",
        await aio.embed_content(
            model=model,
            contents=[types.Content(parts=[types.Part(text=t)]) for t in TEXTS],
            config=CONFIG,
        ),
    )
    plain, typed = [
        (
            await aio.embed_content(
                model=model,
                contents=TEXTS[0],
                config=types.EmbedContentConfig(
                    output_dimensionality=768, task_type=task
                ),
            )
        )
        .embeddings[0]
        .values
        for task in (None, "RETRIEVAL_QUERY")
    ]
    same = sum(a * b for a, b in zip(plain, typed))
    print(f"task_type accepted; cosine with and without it: {same:.4f}")
    norm = sum(v * v for v in plain) ** 0.5
    print(f"length of a 768-number vector: {norm:.4f}")


asyncio.run(main())
