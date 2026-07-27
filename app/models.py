from app import db
from datetime import datetime

class User(db.Model): #db.Model - inheriting this tell SQLAlchemy "this class is a table"
    id = db.Column(db.Integer , primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256) , nullable=False)


class Document(db.Model):
    id = db.Column(db.Integer , primary_key=True) # primary key, auto-incremented
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False) # which user uploaded this document
    filename = db.Column(db.String(256), nullable=False) # name of the file
    filepath = db.Column(db.String(512), nullable=False) # actual path on disk with uuid prefix to avoid collisions
    status = db.Column(db.String(20), default='pending') # tracks processing state: 'pending' → 'processing' → 'done'
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow) # auto-set to current time when row is created
    extracted_text = db.Column(db.Text, nullable=True) # stores the extracted text content after processing

class Message(db.Model):
    __tablename__ = 'message'
    id          = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('document.id'), nullable=False)
    user_id     = db.Column(db.Integer, db.ForeignKey('user.id'),     nullable=False)
    role        = db.Column(db.String(20), nullable=False)   # 'user' | 'assistant'
    content     = db.Column(db.Text,      nullable=False)
    sources     = db.Column(db.JSON,      nullable=True)     # [{preview, page, chunk_index}]
    created_at  = db.Column(db.DateTime,  default=datetime.utcnow)