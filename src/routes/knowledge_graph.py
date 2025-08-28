from flask import Blueprint, request, jsonify, current_app
from werkzeug.utils import secure_filename
import os
import tempfile
from urllib.parse import urlparse

from src.models.knowledge_graph import db, Document, Entity, Relationship, GraphData
from src.services.knowledge_graph_service import KnowledgeGraphService

kg_bp = Blueprint('knowledge_graph', __name__)
kg_service = KnowledgeGraphService()

# Maximum file size (100MB)
MAX_FILE_SIZE = 100 * 1024 * 1024

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in {'txt'}

def check_total_size():
    """Check if total size of all documents is under 100MB"""
    total_size = db.session.query(db.func.sum(Document.file_size)).scalar() or 0
    return total_size

@kg_bp.route('/upload', methods=['POST'])
def upload_file():
    """Upload and process text files"""
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        if not allowed_file(file.filename):
            return jsonify({'error': 'Only .txt files are allowed'}), 400
        
        # Check file size
        file.seek(0, os.SEEK_END)
        file_size = file.tell()
        file.seek(0)
        
        if file_size > MAX_FILE_SIZE:
            return jsonify({'error': f'File size exceeds {MAX_FILE_SIZE // (1024*1024)}MB limit'}), 400
        
        # Check total size
        current_total = check_total_size()
        if current_total + file_size > MAX_FILE_SIZE:
            return jsonify({'error': 'Total document size would exceed 100MB limit'}), 400
        
        # Save file temporarily
        filename = secure_filename(file.filename)
        with tempfile.NamedTemporaryFile(mode='w+b', suffix='.txt', delete=False) as temp_file:
            file.save(temp_file.name)
            temp_path = temp_file.name
        
        try:
            # Process the file
            document = kg_service.process_text_file(temp_path, filename)
            
            # Extract entities and relationships
            entities_count, relationships_count = kg_service.extract_entities_and_relationships(document)
            
            # Rebuild graph
            graph_info = kg_service.build_graph()
            
            return jsonify({
                'message': 'File processed successfully',
                'document': document.to_dict(),
                'entities_extracted': entities_count,
                'relationships_extracted': relationships_count,
                'graph_info': graph_info
            }), 200
            
        finally:
            # Clean up temporary file
            if os.path.exists(temp_path):
                os.unlink(temp_path)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@kg_bp.route('/process-url', methods=['POST'])
def process_url():
    """Process content from URL"""
    try:
        data = request.get_json()
        if not data or 'url' not in data:
            return jsonify({'error': 'URL is required'}), 400
        
        url = data['url']
        
        # Validate URL
        try:
            parsed = urlparse(url)
            if not parsed.scheme or not parsed.netloc:
                return jsonify({'error': 'Invalid URL format'}), 400
        except Exception:
            return jsonify({'error': 'Invalid URL format'}), 400
        
        # Check if URL already processed
        existing_doc = Document.query.filter_by(source_path=url, source_type='url').first()
        if existing_doc:
            return jsonify({'error': 'URL already processed', 'document': existing_doc.to_dict()}), 400
        
        # Process the URL
        document = kg_service.process_url(url)
        
        # Check total size after processing
        current_total = check_total_size()
        if current_total > MAX_FILE_SIZE:
            # Remove the document if it exceeds limit
            db.session.delete(document)
            db.session.commit()
            return jsonify({'error': 'Document size would exceed 100MB limit'}), 400
        
        # Extract entities and relationships
        entities_count, relationships_count = kg_service.extract_entities_and_relationships(document)
        
        # Rebuild graph
        graph_info = kg_service.build_graph()
        
        return jsonify({
            'message': 'URL processed successfully',
            'document': document.to_dict(),
            'entities_extracted': entities_count,
            'relationships_extracted': relationships_count,
            'graph_info': graph_info
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@kg_bp.route('/graph', methods=['GET'])
def get_graph():
    """Get the current knowledge graph data"""
    try:
        graph_data = GraphData.query.first()
        if not graph_data:
            # Build graph if it doesn't exist
            graph_info = kg_service.build_graph()
            return jsonify(graph_info), 200
        
        return jsonify(graph_data.get_graph_dict()), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@kg_bp.route('/entities', methods=['GET'])
def get_entities():
    """Get all entities"""
    try:
        entities = Entity.query.order_by(Entity.frequency.desc()).all()
        return jsonify([entity.to_dict() for entity in entities]), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@kg_bp.route('/relationships', methods=['GET'])
def get_relationships():
    """Get all relationships"""
    try:
        relationships = Relationship.query.order_by(Relationship.confidence.desc()).all()
        return jsonify([rel.to_dict() for rel in relationships]), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@kg_bp.route('/documents', methods=['GET'])
def get_documents():
    """Get all documents"""
    try:
        documents = Document.query.order_by(Document.created_at.desc()).all()
        return jsonify([doc.to_dict() for doc in documents]), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@kg_bp.route('/query', methods=['POST'])
def query_graph():
    """Answer natural language questions about the graph"""
    try:
        data = request.get_json()
        if not data or 'question' not in data:
            return jsonify({'error': 'Question is required'}), 400
        
        question = data['question']
        if not question.strip():
            return jsonify({'error': 'Question cannot be empty'}), 400
        
        # Query the graph
        result = kg_service.query_graph(question)
        
        return jsonify(result), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@kg_bp.route('/statistics', methods=['GET'])
def get_statistics():
    """Get knowledge graph statistics"""
    try:
        stats = kg_service.get_graph_statistics()
        return jsonify(stats), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@kg_bp.route('/rebuild-graph', methods=['POST'])
def rebuild_graph():
    """Rebuild the knowledge graph from all processed documents"""
    try:
        # Process all unprocessed documents
        unprocessed_docs = Document.query.filter_by(processed=False).all()
        
        for doc in unprocessed_docs:
            try:
                kg_service.extract_entities_and_relationships(doc)
            except Exception as e:
                current_app.logger.error(f"Error processing document {doc.id}: {str(e)}")
        
        # Rebuild graph
        graph_info = kg_service.build_graph()
        
        return jsonify({
            'message': 'Graph rebuilt successfully',
            'graph_info': graph_info
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@kg_bp.route('/clear', methods=['DELETE'])
def clear_all_data():
    """Clear all data (documents, entities, relationships, graph)"""
    try:
        # Delete all data
        Relationship.query.delete()
        Entity.query.delete()
        Document.query.delete()
        GraphData.query.delete()
        
        db.session.commit()
        
        # Clear the service graph
        kg_service.graph.clear()
        
        return jsonify({'message': 'All data cleared successfully'}), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

