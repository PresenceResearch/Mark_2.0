"""
Tests for the vector store module.
"""

import numpy as np
import pytest

from mark2.core.vectorstore import VectorStore


class TestVectorStore:
    """Test suite for VectorStore class."""

    def test_init_creates_empty_store(self, temp_dir):
        """Test that initialization creates an empty store."""
        store = VectorStore(temp_dir)
        assert store.count == 0

    def test_upsert_adds_documents(self, temp_dir):
        """Test adding documents to the store."""
        store = VectorStore(temp_dir)

        ids = ["doc1", "doc2"]
        embeddings = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
        documents = ["First document", "Second document"]
        metadatas = [{"title": "Doc 1"}, {"title": "Doc 2"}]

        store.upsert(ids, embeddings, documents, metadatas)

        assert store.count == 2

    def test_query_returns_results(self, temp_dir):
        """Test querying the vector store."""
        store = VectorStore(temp_dir)

        # Add documents
        ids = ["doc1", "doc2"]
        embeddings = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
        documents = ["First document", "Second document"]
        metadatas = [{"title": "Doc 1"}, {"title": "Doc 2"}]
        store.upsert(ids, embeddings, documents, metadatas)

        # Query similar to doc1
        query = [0.9, 0.1, 0.0]
        results = store.query(query, n_results=1)

        assert len(results) == 1
        assert results[0]["document"] == "First document"
        assert results[0]["title"] == "Doc 1"
        assert "distance" in results[0]

    def test_query_returns_multiple_results(self, temp_dir):
        """Test querying for multiple results."""
        store = VectorStore(temp_dir)

        ids = ["doc1", "doc2"]
        embeddings = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
        documents = ["First document", "Second document"]
        metadatas = [{"title": "Doc 1"}, {"title": "Doc 2"}]
        store.upsert(ids, embeddings, documents, metadatas)

        query = [0.5, 0.5, 0.0]
        results = store.query(query, n_results=2)

        assert len(results) == 2

    def test_persistence(self, temp_dir):
        """Test that data persists across store instances."""
        # First instance
        store1 = VectorStore(temp_dir)
        ids = ["doc1"]
        embeddings = [[1.0, 0.0, 0.0]]
        documents = ["First document"]
        metadatas = [{"title": "Doc 1"}]
        store1.upsert(ids, embeddings, documents, metadatas)

        # Second instance - should load existing data
        store2 = VectorStore(temp_dir)
        assert store2.count == 1

        # Verify data is accessible
        results = store2.query([1.0, 0.0, 0.0], n_results=1)
        assert len(results) == 1
        assert results[0]["document"] == "First document"

    def test_query_returns_empty_for_empty_store(self, temp_dir):
        """Test that querying an empty store returns empty results."""
        store = VectorStore(temp_dir)
        results = store.query([1.0, 0.0, 0.0], n_results=5)
        assert results == []

    def test_upsert_updates_existing(self, temp_dir):
        """Test that upserting existing ID updates the document."""
        store = VectorStore(temp_dir)

        # Initial insert
        store.upsert(
            ["doc1"],
            [[1.0, 0.0, 0.0]],
            ["Original content"],
            [{"title": "Original", "source": "test"}]
        )

        # Update
        store.upsert(
            ["doc1"],
            [[0.0, 1.0, 0.0]],
            ["Updated content"],
            [{"title": "Updated", "source": "test"}]
        )

        assert store.count == 1
        
        # Query to verify update
        results = store.query([0.0, 1.0, 0.0], n_results=1)
        assert results[0]["document"] == "Updated content"
        assert results[0]["title"] == "Updated"


class TestVectorStoreEdgeCases:
    """Edge case tests for VectorStore."""

    def test_empty_upsert(self, temp_dir):
        """Test upserting empty lists."""
        store = VectorStore(temp_dir)
        store.upsert([], [], [], [])
        assert store.count == 0

    def test_query_more_than_available(self, temp_dir):
        """Test querying for more results than available."""
        store = VectorStore(temp_dir)
        store.upsert(
            ["doc1"],
            [[1.0, 0.0, 0.0]],
            ["Only document"],
            [{"title": "Doc 1"}]
        )

        results = store.query([1.0, 0.0, 0.0], n_results=10)
        assert len(results) == 1

    def test_cosine_similarity(self, temp_dir):
        """Test that cosine similarity is calculated correctly."""
        store = VectorStore(temp_dir)
        
        # Two identical vectors
        store.upsert(
            ["doc1", "doc2"],
            [[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]],
            ["Doc 1", "Doc 2"],
            [{"title": "Doc 1"}, {"title": "Doc 2"}]
        )

        # Query with same vector - both should have high similarity
        results = store.query([1.0, 0.0, 0.0], n_results=2)
        assert len(results) == 2
        # Both should have similar distances (cosine similarity)
        assert abs(results[0]["distance"] - results[1]["distance"]) < 0.001

    def test_upsert_multiple_updates_same_id(self, temp_dir):
        """Test updating the same ID multiple times."""
        store = VectorStore(temp_dir)
        
        # First version
        store.upsert(["doc1"], [[1.0, 0.0]], ["Version 1"], [{"title": "V1"}])
        assert store.count == 1
        
        # Second version
        store.upsert(["doc1"], [[0.0, 1.0]], ["Version 2"], [{"title": "V2"}])
        assert store.count == 1
        
        # Third version
        store.upsert(["doc1"], [[0.5, 0.5]], ["Version 3"], [{"title": "V3"}])
        assert store.count == 1
        
        # Verify final version
        results = store.query([0.5, 0.5], n_results=1)
        assert results[0]["document"] == "Version 3"
        assert results[0]["title"] == "V3"

    def test_query_with_zero_vector(self, temp_dir):
        """Test querying with a zero vector."""
        store = VectorStore(temp_dir)
        store.upsert(
            ["doc1"],
            [[1.0, 0.0, 0.0]],
            ["Document"],
            [{"title": "Doc"}]
        )
        
        # Zero vector should not crash
        results = store.query([0.0, 0.0, 0.0], n_results=1)
        # Should handle gracefully (norm check prevents division by zero)
        assert isinstance(results, list)
