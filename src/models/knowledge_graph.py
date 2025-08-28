from src.models.user import db
from datetime import datetime
import json

class Document(db.Model):
    __tablename__ = 'documents'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    content = db.Column(db.Text, nullable=False)
    source_type = db.Column(db.String(50), nullable=False)  # 'file' or 'url'
    source_path = db.Column(db.String(500), nullable=True)  # file path or URL
    file_size = db.Column(db.Integer, nullable=True)  # file size in bytes
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    processed = db.Column(db.Boolean, default=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'content': self.content[:500] + '...' if len(self.content) > 500 else self.content,
            'source_type': self.source_type,
            'source_path': self.source_path,
            'file_size': self.file_size,
            'created_at': self.created_at.isoformat(),
            'processed': self.processed
        }

class Entity(db.Model):
    __tablename__ = 'entities'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False, unique=True)
    entity_type = db.Column(db.String(100), nullable=False)  # PERSON, ORG, GPE, etc.
    frequency = db.Column(db.Integer, default=1)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'entity_type': self.entity_type,
            'frequency': self.frequency,
            'description': self.description
        }

class Relationship(db.Model):
    __tablename__ = 'relationships'
    
    id = db.Column(db.Integer, primary_key=True)
    source_entity_id = db.Column(db.Integer, db.ForeignKey('entities.id'), nullable=False)
    target_entity_id = db.Column(db.Integer, db.ForeignKey('entities.id'), nullable=False)
    relationship_type = db.Column(db.String(100), nullable=False)
    confidence = db.Column(db.Float, default=1.0)
    context = db.Column(db.Text, nullable=True)  # sentence or context where relationship was found
    document_id = db.Column(db.Integer, db.ForeignKey('documents.id'), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    source_entity = db.relationship('Entity', foreign_keys=[source_entity_id])
    target_entity = db.relationship('Entity', foreign_keys=[target_entity_id])
    document = db.relationship('Document')
    
    def to_dict(self):
        return {
            'id': self.id,
            'source_entity': self.source_entity.to_dict() if self.source_entity else None,
            'target_entity': self.target_entity.to_dict() if self.target_entity else None,
            'relationship_type': self.relationship_type,
            'confidence': self.confidence,
            'context': self.context,
            'document_id': self.document_id
        }

class GraphData(db.Model):
    __tablename__ = 'graph_data'
    
    id = db.Column(db.Integer, primary_key=True)
    graph_json = db.Column(db.Text, nullable=False)  # NetworkX graph serialized as JSON
    last_updated = db.Column(db.DateTime, default=datetime.utcnow)
    
    def get_graph_dict(self):
        return json.loads(self.graph_json)
    
    def set_graph_dict(self, graph_dict):
        self.graph_json = json.dumps(graph_dict)
        self.last_updated = datetime.utcnow()

