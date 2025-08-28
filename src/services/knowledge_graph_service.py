import spacy
import networkx as nx
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse
import re
from collections import defaultdict, Counter
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np
import json

from src.models.knowledge_graph import db, Document, Entity, Relationship, GraphData

class KnowledgeGraphService:
    def __init__(self):
        self.nlp = spacy.load("en_core_web_sm")
        self.graph = nx.Graph()
        
    def process_text_file(self, file_path, title=None):
        """Process a text file and extract content"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            if not title:
                title = file_path.split('/')[-1]
                
            file_size = len(content.encode('utf-8'))
            
            # Create document record
            document = Document(
                title=title,
                content=content,
                source_type='file',
                source_path=file_path,
                file_size=file_size
            )
            db.session.add(document)
            db.session.commit()
            
            return document
        except Exception as e:
            raise Exception(f"Error processing text file: {str(e)}")
    
    def process_url(self, url):
        """Extract content from URL"""
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }
            response = requests.get(url, headers=headers, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            
            # Extract title
            title = soup.title.string if soup.title else urlparse(url).netloc
            
            # Extract main content
            content = soup.get_text()
            content = re.sub(r'\s+', ' ', content).strip()
            
            content_size = len(content.encode('utf-8'))
            
            # Create document record
            document = Document(
                title=title,
                content=content,
                source_type='url',
                source_path=url,
                file_size=content_size
            )
            db.session.add(document)
            db.session.commit()
            
            return document
        except Exception as e:
            raise Exception(f"Error processing URL: {str(e)}")
    
    def extract_entities_and_relationships(self, document):
        """Extract entities and relationships from document content"""
        try:
            doc = self.nlp(document.content)
            
            # Extract entities
            entities_found = {}
            for ent in doc.ents:
                if ent.label_ in ['PERSON', 'ORG', 'GPE', 'PRODUCT', 'EVENT', 'WORK_OF_ART']:
                    entity_name = ent.text.strip()
                    if len(entity_name) > 2:  # Filter out very short entities
                        if entity_name not in entities_found:
                            entities_found[entity_name] = {
                                'type': ent.label_,
                                'frequency': 1,
                                'contexts': [ent.sent.text]
                            }
                        else:
                            entities_found[entity_name]['frequency'] += 1
                            entities_found[entity_name]['contexts'].append(ent.sent.text)
            
            # Save entities to database
            entity_objects = {}
            for entity_name, entity_data in entities_found.items():
                existing_entity = Entity.query.filter_by(name=entity_name).first()
                if existing_entity:
                    existing_entity.frequency += entity_data['frequency']
                    entity_objects[entity_name] = existing_entity
                else:
                    new_entity = Entity(
                        name=entity_name,
                        entity_type=entity_data['type'],
                        frequency=entity_data['frequency'],
                        description=f"Found in {len(entity_data['contexts'])} contexts"
                    )
                    db.session.add(new_entity)
                    entity_objects[entity_name] = new_entity
            
            db.session.commit()
            
            # Extract relationships using dependency parsing
            relationships = []
            for sent in doc.sents:
                sent_entities = [(ent.text.strip(), ent.label_) for ent in sent.ents 
                               if ent.label_ in ['PERSON', 'ORG', 'GPE', 'PRODUCT', 'EVENT', 'WORK_OF_ART']]
                
                # Create relationships between entities in the same sentence
                for i, (ent1, type1) in enumerate(sent_entities):
                    for j, (ent2, type2) in enumerate(sent_entities):
                        if i != j and ent1 in entity_objects and ent2 in entity_objects:
                            rel_type = self._determine_relationship_type(ent1, ent2, sent.text, type1, type2)
                            if rel_type:
                                relationships.append({
                                    'source': ent1,
                                    'target': ent2,
                                    'type': rel_type,
                                    'context': sent.text,
                                    'confidence': 0.8
                                })
            
            # Save relationships to database
            for rel in relationships:
                source_entity = entity_objects.get(rel['source'])
                target_entity = entity_objects.get(rel['target'])
                
                if source_entity and target_entity:
                    # Check if relationship already exists
                    existing_rel = Relationship.query.filter_by(
                        source_entity_id=source_entity.id,
                        target_entity_id=target_entity.id,
                        relationship_type=rel['type']
                    ).first()
                    
                    if not existing_rel:
                        new_relationship = Relationship(
                            source_entity_id=source_entity.id,
                            target_entity_id=target_entity.id,
                            relationship_type=rel['type'],
                            confidence=rel['confidence'],
                            context=rel['context'],
                            document_id=document.id
                        )
                        db.session.add(new_relationship)
            
            db.session.commit()
            
            # Mark document as processed
            document.processed = True
            db.session.commit()
            
            return len(entities_found), len(relationships)
            
        except Exception as e:
            raise Exception(f"Error extracting entities and relationships: {str(e)}")
    
    def _determine_relationship_type(self, ent1, ent2, context, type1, type2):
        """Determine relationship type between two entities based on context"""
        context_lower = context.lower()
        
        # Simple rule-based relationship detection
        if type1 == 'PERSON' and type2 == 'ORG':
            if any(word in context_lower for word in ['work', 'employ', 'ceo', 'founder', 'director']):
                return 'WORKS_FOR'
            elif any(word in context_lower for word in ['own', 'found', 'establish']):
                return 'FOUNDED'
        elif type1 == 'PERSON' and type2 == 'PERSON':
            if any(word in context_lower for word in ['meet', 'talk', 'discuss', 'collaborate']):
                return 'INTERACTS_WITH'
        elif type1 == 'ORG' and type2 == 'GPE':
            if any(word in context_lower for word in ['based', 'located', 'headquarter']):
                return 'LOCATED_IN'
        elif any(word in context_lower for word in ['related', 'connect', 'associate']):
            return 'RELATED_TO'
        
        return 'MENTIONS'  # Default relationship
    
    def build_graph(self):
        """Build NetworkX graph from database entities and relationships"""
        try:
            self.graph.clear()
            
            # Add nodes (entities)
            entities = Entity.query.all()
            for entity in entities:
                self.graph.add_node(
                    entity.id,
                    name=entity.name,
                    type=entity.entity_type,
                    frequency=entity.frequency,
                    description=entity.description
                )
            
            # Add edges (relationships)
            relationships = Relationship.query.all()
            for rel in relationships:
                self.graph.add_edge(
                    rel.source_entity_id,
                    rel.target_entity_id,
                    relationship_type=rel.relationship_type,
                    confidence=rel.confidence,
                    context=rel.context
                )
            
            # Save graph to database
            graph_data = self._serialize_graph()
            existing_graph = GraphData.query.first()
            if existing_graph:
                existing_graph.set_graph_dict(graph_data)
            else:
                new_graph = GraphData()
                new_graph.set_graph_dict(graph_data)
                db.session.add(new_graph)
            
            db.session.commit()
            
            return {
                'nodes': len(self.graph.nodes()),
                'edges': len(self.graph.edges()),
                'graph_data': graph_data
            }
            
        except Exception as e:
            raise Exception(f"Error building graph: {str(e)}")
    
    def _serialize_graph(self):
        """Serialize NetworkX graph to JSON-compatible format"""
        nodes = []
        edges = []
        
        for node_id, data in self.graph.nodes(data=True):
            nodes.append({
                'id': node_id,
                'name': data.get('name', ''),
                'type': data.get('type', ''),
                'frequency': data.get('frequency', 1),
                'description': data.get('description', '')
            })
        
        for source, target, data in self.graph.edges(data=True):
            edges.append({
                'source': source,
                'target': target,
                'relationship_type': data.get('relationship_type', ''),
                'confidence': data.get('confidence', 1.0),
                'context': data.get('context', '')
            })
        
        return {
            'nodes': nodes,
            'edges': edges
        }
    
    def query_graph(self, question):
        """Answer natural language questions about the knowledge graph"""
        try:
            question_lower = question.lower()
            
            # Simple keyword-based querying
            entities = Entity.query.all()
            relationships = Relationship.query.all()
            
            # Find relevant entities mentioned in the question
            relevant_entities = []
            for entity in entities:
                if entity.name.lower() in question_lower:
                    relevant_entities.append(entity)
            
            if not relevant_entities:
                # Use fuzzy matching for entity names
                entity_names = [e.name.lower() for e in entities]
                question_words = question_lower.split()
                for word in question_words:
                    for i, name in enumerate(entity_names):
                        if word in name or name in word:
                            relevant_entities.append(entities[i])
                            break
            
            # Generate answer based on relevant entities and relationships
            if relevant_entities:
                answer_parts = []
                
                for entity in relevant_entities[:3]:  # Limit to top 3 entities
                    # Find relationships involving this entity
                    entity_relationships = Relationship.query.filter(
                        (Relationship.source_entity_id == entity.id) |
                        (Relationship.target_entity_id == entity.id)
                    ).limit(5).all()
                    
                    if entity_relationships:
                        answer_parts.append(f"{entity.name} ({entity.entity_type}):")
                        for rel in entity_relationships:
                            if rel.source_entity_id == entity.id:
                                answer_parts.append(f"  - {rel.relationship_type} {rel.target_entity.name}")
                            else:
                                answer_parts.append(f"  - {rel.source_entity.name} {rel.relationship_type} {entity.name}")
                
                if answer_parts:
                    return {
                        'answer': '\n'.join(answer_parts),
                        'entities': [e.to_dict() for e in relevant_entities],
                        'confidence': 0.8
                    }
            
            return {
                'answer': "I couldn't find specific information about that in the knowledge graph. Please try rephrasing your question or check if the relevant documents have been processed.",
                'entities': [],
                'confidence': 0.1
            }
            
        except Exception as e:
            raise Exception(f"Error querying graph: {str(e)}")
    
    def get_graph_statistics(self):
        """Get statistics about the knowledge graph"""
        try:
            entity_count = Entity.query.count()
            relationship_count = Relationship.query.count()
            document_count = Document.query.count()
            processed_documents = Document.query.filter_by(processed=True).count()
            
            # Entity type distribution
            entity_types = db.session.query(Entity.entity_type, db.func.count(Entity.id)).group_by(Entity.entity_type).all()
            
            return {
                'entities': entity_count,
                'relationships': relationship_count,
                'documents': document_count,
                'processed_documents': processed_documents,
                'entity_types': dict(entity_types)
            }
            
        except Exception as e:
            raise Exception(f"Error getting graph statistics: {str(e)}")

