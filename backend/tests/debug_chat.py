"""
Lihat apa yang sebenarnya terjadi pada satu pertanyaan: rencana planner, dokumen yang terambil
(dengan skor kemiripan), dan awal konteks yang dikirim ke LLM penjawab.

    python tests/debug_chat.py "Apa dasar hukum pengangkatan PPPK paruh waktu?"
    python tests/debug_chat.py "..." --full      # cetak seluruh konteks
"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from rag import pipeline, retriever  # noqa: E402


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    q = args[0]
    p, _ = pipeline.plan(q, [])
    print("RENCANA PLANNER")
    print("  queries      :", p["queries"])
    print("  search       :", p["search"])
    print("  search_filter:", p["search_filter"])
    if not p["search"]:
        print("\n(planner tidak mengisi 'search' -> tidak ada pencarian dokumen sama sekali)")
        return
    k = pipeline.K_TEXT if (p["search_filter"] or {}).get("type") in pipeline.TEXT_TYPES else pipeline.K_DEFAULT
    docs = retriever.search(p["search"], k=k, filter=p["search_filter"])
    print(f"\nDOKUMEN TERAMBIL (k={k}, filter={p['search_filter']}): {len(docs)}")
    for d in docs:
        m = d["metadata"] or {}
        print(f"  {d['similarity']:.3f}  {d['key']}  [{m.get('type')}] {m.get('pasal', '')}")
    ctx = pipeline.build_context([], [], 0, docs)
    print("\nKONTEKS" + (" (penuh)" if "--full" in sys.argv else " (1200 karakter pertama)"))
    print(ctx if "--full" in sys.argv else ctx[:1200])


if __name__ == "__main__":
    main()
