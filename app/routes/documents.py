import os
import uuid
import json
import re
from flask import Blueprint, request, jsonify, Response, stream_with_context, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity
from app import db, limiter
from app.models import Document, Message
from app.tasks import process_document
import requests

documents_bp = Blueprint('documents', __name__)

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'txt', 'md', 'pdf', 'png', 'jpg', 'jpeg', 'tiff', 'bmp', 'webp'}


def _allowed(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# ── Line query parser ──────────────────────────────────────────────────────

ORDINALS = {
    'first': 1, 'second': 2, 'third': 3, 'fourth': 4, 'fifth': 5,
    'sixth': 6, 'seventh': 7, 'eighth': 8, 'ninth': 9, 'tenth': 10,
    'eleventh': 11, 'twelfth': 12, 'thirteenth': 13, 'fourteenth': 14, 'fifteenth': 15,
}

def parse_line_query(query):
    q = query.lower()
    m = re.search(r'line\s+(\d+)\s+(?:of|on|in)\s+page\s+(\d+)', q)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.search(r'(\d+)(?:st|nd|rd|th)\s+line\s+(?:of|on|in)\s+page\s+(\d+)', q)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.search(r'page\s+(\d+)[,\s]+line\s+(\d+)', q)
    if m:
        return int(m.group(1)), int(m.group(2))
    ordinal_pat = '|'.join(ORDINALS.keys())
    m = re.search(rf'({ordinal_pat})\s+line\s+(?:of|on|in)\s+page\s+(\d+)', q)
    if m:
        return int(m.group(2)), ORDINALS[m.group(1)]
    return None


# ── Heuristic classifiers ──────────────────────────────────────────────────

KNOWLEDGE_TRIGGERS = {
    'resources', 'resource', 'tutorial', 'tutorials', 'course', 'courses',
    'book', 'books', 'learn', 'learning', 'recommend', 'recommendation',
    'recommendations', 'suggest', 'suggestion', 'suggestions', 'tips',
    'youtube', 'udemy', 'coursera', 'documentation', 'docs', 'practice',
    'project idea', 'project ideas', 'example', 'examples',
}

POSITIONAL_MAP = {
    'last': -1, 'final': -1, 'latest': -1,
    'first': 0,
}

ANAPHORIC_TRIGGERS = {
    'that', 'this', 'it', 'same', 'aforementioned', 'previous', 'recent',
}


def is_knowledge_query(query):
    q      = query.lower()
    tokens = set(re.findall(r"\b\w+\b", q))
    if tokens & KNOWLEDGE_TRIGGERS:
        return True
    return any(phrase in q for phrase in KNOWLEDGE_TRIGGERS if ' ' in phrase)


def get_positional_index(query):
    q      = query.lower()
    tokens = set(re.findall(r"\b\w+\b", q))
    for word, idx in POSITIONAL_MAP.items():
        if word in tokens:
            return idx
    for word, rank in ORDINALS.items():
        if word in tokens:
            return rank - 1
    return None


def is_anaphoric(query, history):
    q      = query.lower()
    tokens = set(re.findall(r"\b\w+\b", q))
    if not (tokens & ANAPHORIC_TRIGGERS):
        return False
    if history:
        last_assistant = next(
            (m.content for m in reversed(history) if m.role == 'assistant'), ''
        )
        if len(last_assistant.split()) > 8:
            return False
    return True


# ── Positional chunk retrieval ─────────────────────────────────────────────

def get_positional_chunks(positional_idx, doc_id, collection, n=6):
    try:
        all_data  = collection.get(where={"document_id": str(doc_id)})
        all_metas = all_data['metadatas']
        all_docs  = all_data['documents']
        if not all_docs:
            return [], []
        combined = sorted(
            zip(all_metas, all_docs),
            key=lambda x: (x[0].get('page', 0), x[0].get('line_start', 0))
        )
        sorted_metas = [c[0] for c in combined]
        sorted_docs  = [c[1] for c in combined]
        total        = len(sorted_docs)
        if positional_idx == -1:
            return sorted_docs[-n:], sorted_metas[-n:]
        elif positional_idx == 0:
            return sorted_docs[:n], sorted_metas[:n]
        else:
            segment_size = max(n, total // max(positional_idx + 2, 2))
            start        = min(positional_idx * segment_size, total - n)
            return sorted_docs[start:start + n], sorted_metas[start:start + n]
    except Exception:
        return [], []


# ── Context builder ────────────────────────────────────────────────────────

def build_context(chunks, metadatas):
    seen_parents, parent_texts = set(), []
    for meta in metadatas:
        pt = meta.get('parent_text', '')
        if pt and pt not in seen_parents:
            seen_parents.add(pt)
            parent_texts.append(pt)
    context = "\n\n---\n\n".join(parent_texts) if parent_texts else "\n\n".join(chunks)
    sources = []
    for i, (chunk, meta) in enumerate(zip(chunks, metadatas)):
        src = {'preview': chunk[:200].strip(), 'chunk_index': meta.get('chunk_index', i)}
        if meta.get('page'):
            src['page']       = meta['page']
            src['line_start'] = meta.get('line_start', 0)
            src['line_end']   = meta.get('line_end',   0)
        sources.append(src)
    return context, sources


# ── Routes ─────────────────────────────────────────────────────────────────

@documents_bp.route('/upload', methods=['POST'])
@jwt_required()
@limiter.limit("20/hour")
def upload_document():
    user_id = get_jwt_identity()
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    if not _allowed(file.filename):
        return jsonify({'error': f'File type not allowed. Accepted: {", ".join(ALLOWED_EXTENSIONS)}'}), 400
    unique_filename = f"{uuid.uuid4()}_{file.filename}"
    file_path       = os.path.join(UPLOAD_FOLDER, unique_filename)
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    file.save(file_path)
    doc = Document(
        user_id=user_id,
        filename=file.filename,
        filepath=file_path,
        status='pending'
    )
    db.session.add(doc)
    db.session.commit()
    process_document.delay(doc.id)
    return jsonify({'message': 'File uploaded successfully', 'document_id': doc.id}), 201


@documents_bp.route('/<int:doc_id>/messages', methods=['GET'])
@jwt_required()
def get_messages(doc_id):
    user_id = get_jwt_identity()
    doc     = Document.query.filter_by(id=doc_id, user_id=user_id).first_or_404()
    msgs = (Message.query
            .filter_by(document_id=doc_id, user_id=user_id)
            .order_by(Message.created_at.asc())
            .all())
    return jsonify({
        'document_name': doc.filename,
        'messages': [
            {
                'role':       m.role,
                'content':    m.content,
                'sources':    m.sources or [],
                'created_at': m.created_at.isoformat()
            }
            for m in msgs
        ]
    }), 200


@documents_bp.route('/<int:doc_id>/messages', methods=['DELETE'])
@jwt_required()
def clear_messages(doc_id):
    user_id = get_jwt_identity()
    Document.query.filter_by(id=doc_id, user_id=user_id).first_or_404()
    Message.query.filter_by(document_id=doc_id, user_id=user_id).delete()
    db.session.commit()
    return jsonify({'status': 'cleared'}), 200


@documents_bp.route('/<int:doc_id>/query', methods=['POST'])
@jwt_required()
@limiter.limit("60/hour")
def query_document(doc_id):
    import chromadb
    from app.tasks import model

    chroma_client = chromadb.PersistentClient(path="./chroma_db")
    collection    = chroma_client.get_or_create_collection(name="document")

    user_id = get_jwt_identity()
    doc     = Document.query.filter_by(id=doc_id, user_id=user_id).first()

    if not doc:
        return jsonify({'error': 'Document not found'}), 404
    if doc.status != 'ready':
        return jsonify({'error': f'Document is not ready. Current status: {doc.status}'}), 400

    data  = request.get_json()
    query = data.get('query', '').strip()
    if not query:
        return jsonify({'error': 'Query is required'}), 400

    groq_api_key = current_app.config['GROQ_API_KEY']
    groq_model   = current_app.config['GROQ_MODEL']

    history = (Message.query
               .filter_by(document_id=doc_id, user_id=user_id)
               .order_by(Message.created_at.asc())
               .limit(20).all())

    history_block = (
        "Previous conversation:\n" +
        "\n".join(
            f"{'User' if m.role == 'user' else 'Assistant'}: {m.content}"
            for m in history
        ) + "\n\n"
    ) if history else ""

    try:
        # ── Path A: explicit line reference ───────────────────────────────
        line_ref = parse_line_query(query)

        if line_ref:
            page_num, line_num = line_ref
            line_results = collection.get(
                where={
                    "$and": [
                        {"document_id": {"$eq": str(doc_id)}},
                        {"page":        {"$eq": page_num}},
                        {"line_start":  {"$lte": line_num}},
                        {"line_end":    {"$gte": line_num}},
                    ]
                }
            )
            if line_results['documents']:
                chunk_text  = line_results['documents'][0]
                chunk_meta  = line_results['metadatas'][0]
                parent_text = chunk_meta.get('parent_text', chunk_text)
                chunk_lines   = chunk_text.split('\n')
                target_idx    = line_num - chunk_meta['line_start']
                specific_line = (
                    chunk_lines[target_idx].strip()
                    if 0 <= target_idx < len(chunk_lines)
                    else None
                )
                sources = [{
                    'preview':     chunk_text[:200].strip(),
                    'page':        page_num,
                    'chunk_index': chunk_meta.get('chunk_index', 0),
                    'line_start':  chunk_meta['line_start'],
                    'line_end':    chunk_meta['line_end'],
                }]
                line_note = (
                    f'Line {line_num} of page {page_num} reads: "{specific_line}"\n\n'
                    if specific_line
                    else f"Line {line_num} could not be isolated precisely.\n\n"
                )
                prompt = (
                    f"You are a helpful assistant.\n\n"
                    f"{line_note}"
                    f"Full page context:\n{parent_text}\n\n"
                    f"{history_block}"
                    f"User: {query}\n"
                    f"Assistant:"
                )
            else:
                line_ref = None

        # ── Path B: semantic / positional retrieval ────────────────────────
        if not line_ref:
            existing = collection.get(where={"document_id": str(doc_id)})
            if not existing['ids']:
                return jsonify({'error': 'Document has no indexed content. Re-upload the file.'}), 400

            knowledge_query = is_knowledge_query(query)
            positional_idx  = get_positional_index(query)

            if positional_idx is not None:
                chunks, metadatas = get_positional_chunks(
                    positional_idx, doc_id, collection, n=6
                )
            else:
                if is_anaphoric(query, history):
                    last_user   = next((m.content for m in reversed(history) if m.role == 'user'), '')
                    last_assist = next((m.content for m in reversed(history) if m.role == 'assistant'), '')
                    anchor      = f"{last_user} {last_assist} {query}".strip()
                elif len(query.split()) <= 4 and history:
                    last_user = next((m.content for m in reversed(history) if m.role == 'user'), '')
                    anchor    = f"{last_user} {query}".strip()
                else:
                    anchor = query

                n       = min(4, len(existing['ids']))
                results = collection.query(
                    query_embeddings=model.encode([anchor]).tolist(),
                    n_results=n,
                    where={"document_id": str(doc_id)},
                )
                chunks    = results['documents'][0]
                metadatas = results['metadatas'][0]

            if not chunks:
                return jsonify({"error": "No relevant content found"}), 404

            context, sources = build_context(chunks, metadatas)

            page_refs = ", ".join(f"p.{s['page']}" for s in sources if s.get('page'))
            page_note = (
                f"Retrieved from: {page_refs}. Only cite these pages — do not infer others.\n\n"
                if page_refs else ""
            )

            if knowledge_query:
                prompt = (
                    f"You are a helpful assistant. The context below identifies the topic "
                    f"the user is asking about. Use it to understand the subject, then answer "
                    f"from your general knowledge.\n\n"
                    f"RULES:\n"
                    f"- Name only real, widely-known resources (official docs, major platforms, "
                    f"well-known books or tools).\n"
                    f"- Do NOT include any URLs — resource names only.\n"
                    f"- Do NOT invent resource titles or community names.\n\n"
                    f"Context (subject identification):\n{context}\n\n"
                    f"{history_block}"
                    f"User: {query}\n"
                    f"Assistant:"
                )
            else:
                prompt = (
                    f"You are a helpful assistant. Answer using ONLY the context below. "
                    f"Do not mention file formats or anything not in the context. "
                    f"If nothing relevant is found, say 'I don't know'.\n\n"
                    f"{page_note}"
                    f"Context:\n{context}\n\n"
                    f"{history_block}"
                    f"User: {query}\n"
                    f"Assistant:"
                )

        # ── Persist user message before streaming ──────────────────────────
        db.session.add(Message(
            document_id=doc_id, user_id=user_id, role='user', content=query
        ))
        db.session.commit()

        def generate():
            full_response = []
            try:
                resp = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {groq_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": groq_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": True,
                        "max_tokens": 2048,  # gpt-oss is a reasoning model; leave room for reasoning tokens
                    },
                    stream=True,
                    timeout=60,
                )
                resp.raise_for_status()

                for line in resp.iter_lines():
                    if not line:
                        continue
                    line = line.decode('utf-8') if isinstance(line, bytes) else line
                    if line.startswith('data: '):
                        line = line[6:]
                    if line.strip() == '[DONE]':
                        break
                    try:
                        chunk_data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    token = chunk_data.get('choices', [{}])[0].get('delta', {}).get('content', '')
                    if token:
                        full_response.append(token)
                        yield f"data: {json.dumps({'type': 'token', 'content': token})}\n\n"

            except Exception as e:
                yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
                return

            full_text = ''.join(full_response)
            if full_text:
                try:
                    db.session.add(Message(
                        document_id=doc_id, user_id=user_id,
                        role='assistant', content=full_text,
                        sources=sources,
                    ))
                    db.session.commit()
                except Exception as e:
                    db.session.rollback()
                    current_app.logger.error(f"Failed to save assistant message: {e}")

            yield f"data: {json.dumps({'type': 'done', 'sources': sources})}\n\n"

        return Response(
            stream_with_context(generate()),
            content_type='text/event-stream',
            headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'}
        )

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@documents_bp.route('/<int:doc_id>', methods=['DELETE'])
@jwt_required()
def delete_document(doc_id):
    from app.tasks import delete_document_chunks
    user_id = get_jwt_identity()
    doc     = Document.query.filter_by(id=doc_id, user_id=user_id).first_or_404()
    delete_document_chunks(doc_id)
    try:
        if doc.filepath and os.path.exists(doc.filepath):
            os.remove(doc.filepath)
    except OSError as e:
        current_app.logger.warning(f"Could not delete file {doc.filepath}: {e}")
    Message.query.filter_by(document_id=doc_id).delete()
    db.session.delete(doc)
    db.session.commit()
    return jsonify({'status': 'deleted'}), 200


@documents_bp.route('/<int:doc_id>/retry', methods=['POST'])
@jwt_required()
@limiter.limit("10/hour")
def retry_document(doc_id):
    from app.tasks import delete_document_chunks
    user_id = get_jwt_identity()
    doc     = Document.query.filter_by(id=doc_id, user_id=user_id).first_or_404()
    if doc.status != 'failed':
        return jsonify({'error': f'Only failed documents can be retried. Current status: {doc.status}'}), 400
    delete_document_chunks(doc_id)
    doc.status         = 'pending'
    doc.extracted_text = None
    db.session.commit()
    process_document.delay(doc_id)
    return jsonify({'status': 'queued'}), 202


@documents_bp.route('/', methods=['GET'])
@jwt_required()
def list_documents():
    user_id = get_jwt_identity()
    docs    = Document.query.filter_by(user_id=user_id).all()
    return jsonify({
        "documents": [
            {
                "id":          doc.id,
                "filename":    doc.filename,
                "status":      doc.status,
                "uploaded_at": doc.uploaded_at.isoformat()
            }
            for doc in docs
        ]
    }), 200