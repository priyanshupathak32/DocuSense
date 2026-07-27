from app import celery, db
from app.models import Document
from app.extraction import extract_text, extract_pdf_lines
from sentence_transformers import SentenceTransformer
import chromadb
import os

model         = SentenceTransformer('all-MiniLM-L6-v2')
chroma_client = chromadb.PersistentClient(path=os.path.join(os.path.dirname(os.path.dirname(__file__)), 'chroma_db'))
collection    = chroma_client.get_or_create_collection(name="document")

# PDF child chunks: line groups (preserves line_start/line_end for line queries)
LINE_CHUNK_SIZE = 15
LINE_OVERLAP    = 3

# Non-PDF: recursive hierarchical — parent is retrieved for LLM, child is embedded for retrieval
PARENT_SIZE    = 1500   # chars — full section sent to LLM
PARENT_OVERLAP = 150
CHILD_SIZE     = 300    # chars — small chunk embedded for precise vector match
CHILD_OVERLAP  = 30

CHROMA_BATCH_SIZE = 5000

def delete_document_chunks(doc_id):
    """Remove all ChromaDB chunks for a given document. Safe to call if none exist."""
    try:
        old = collection.get(where={"document_id": str(doc_id)})
        if old['ids']:
            collection.delete(ids=old['ids'])
    except Exception:
        pass

def recursive_split(text, chunk_size, overlap, separators=None):
    """
    Split text by trying separators in order; falls back to hard char split.
    Each separator is tried only if it actually exists in text and produces
    multiple chunks — otherwise the next separator in the list is tried.
    Overlap is added by prepending the tail of the previous chunk.
    """
    if separators is None:
        # order matters: prefer semantic boundaries before character boundaries
        separators = ['\n\n', '\n', '. ', '? ', '! ', ' ', '']

    text = text.strip()
    if not text or len(text) <= chunk_size:
        return [text] if text else []

    for sep in separators:
        if sep == '':
            # last resort: hard character split
            result, start = [], 0
            while start < len(text):
                result.append(text[start:start + chunk_size])
                start += chunk_size - overlap
            return [c for c in result if c.strip()]

        if sep not in text:
            continue   # separator not present; try next

        # greedily merge splits until chunk_size is exceeded
        parts, chunks, current = text.split(sep), [], ''
        for part in parts:
            trial = (current + sep + part) if current else part
            if len(trial) <= chunk_size:
                current = trial
            else:
                if current:
                    chunks.append(current.strip())
                current = part
        if current:
            chunks.append(current.strip())

        if len(chunks) <= 1:
            continue   # separator existed but didn't produce multiple chunks

        # add overlap: prepend tail of previous chunk to maintain context continuity
        if overlap and len(chunks) > 1:
            overlapped = [chunks[0]]
            for i in range(1, len(chunks)):
                overlapped.append((chunks[i - 1][-overlap:] + ' ' + chunks[i]).strip())
            chunks = overlapped

        return [c for c in chunks if c.strip()]

    return [text]


@celery.task(ignore_result=True)
def process_document(doc_id):
    from app import create_app
    app = create_app()

    with app.app_context():
        doc = Document.query.get(doc_id)
        if not doc:
            return

        doc.status = 'processing'
        db.session.commit()

        try:
            ext = doc.filename.rsplit('.', 1)[-1].lower() if '.' in doc.filename else ''

            all_chunks = []  # list of dicts: text (child) + parent_text + metadata

            if ext == 'pdf':
                raw_lines = extract_pdf_lines(doc.filepath)

                # group lines by page; each page becomes one parent
                pages = {}
                for page_num, line_num, line_text in raw_lines:
                    pages.setdefault(page_num, []).append((line_num, line_text))

                for page_num in sorted(pages):
                    lines     = pages[page_num]
                    page_text = "\n".join(t for _, t in lines)  # full page = parent context

                    # children = line groups; line_start/line_end preserved for line queries
                    start = 0
                    while start < len(lines):
                        chunk_lines = lines[start:start + LINE_CHUNK_SIZE]
                        chunk_text  = "\n".join(t for _, t in chunk_lines).strip()
                        if chunk_text:
                            all_chunks.append({
                                "text":        chunk_text,   # embedded; used for vector retrieval
                                "parent_text": page_text,   # full page; sent to LLM for context
                                "page":        page_num,
                                "line_start":  chunk_lines[0][0],
                                "line_end":    chunk_lines[-1][0],
                            })
                        start += LINE_CHUNK_SIZE - LINE_OVERLAP

            else:
                # non-PDF: recursive split into parents, then children within each parent
                text    = extract_text(doc.filepath, doc.filename)
                parents = recursive_split(text, PARENT_SIZE, PARENT_OVERLAP)

                for parent_text in parents:
                    # embed small children for precise retrieval; store parent for LLM context
                    children = recursive_split(parent_text, CHILD_SIZE, CHILD_OVERLAP)
                    for child_text in children:
                        all_chunks.append({
                            "text":        child_text,
                            "parent_text": parent_text,
                            "page":        0,
                            "line_start":  0,
                            "line_end":    0,
                        })

            if not all_chunks:
                raise ValueError("No text extracted.")

            # delete stale chunks before re-indexing (handles re-uploads cleanly)
            delete_document_chunks(doc_id)

            texts      = [c["text"] for c in all_chunks]
            embeddings = model.encode(texts).tolist()   # only child chunks are embedded

            CHROMA_BATCH_SIZE = 5000

            for batch_start in range(0, len(all_chunks), CHROMA_BATCH_SIZE):
                batch_end = batch_start + CHROMA_BATCH_SIZE
                collection.add(
                    documents=texts[batch_start:batch_end],
                    embeddings=embeddings[batch_start:batch_end],
                    metadatas=[
                        {
                            "document_id": str(doc_id),
                            "chunk_index": batch_start + i,
                            "page":        c["page"],
                            "line_start":  c["line_start"],
                            "line_end":    c["line_end"],
                            "parent_text": c["parent_text"],
                        }
                        for i, c in enumerate(all_chunks[batch_start:batch_end])
                    ],
                    ids=[f"{doc_id}-{batch_start + i}" for i in range(len(all_chunks[batch_start:batch_end]))],
                )

            doc.extracted_text = "\n".join(texts)
            doc.status = 'ready'

        except Exception as e:
            doc.status = 'failed'
            doc.extracted_text = str(e)  # surface real error for debugging

        finally:
            db.session.commit()