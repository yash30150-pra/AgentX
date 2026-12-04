import math
import unittest
import uuid
from unittest.mock import Mock

from app.services.knowledge_retrieval_service import search_owned_chunks
from app.core.config import Settings
from pydantic import ValidationError


class KnowledgeRetrievalTests(unittest.TestCase):
    def test_invalid_query_vectors_are_rejected_before_query(self):
        db = Mock()
        for vector in ([0.0]*768, [0.1]*767, [math.nan]*768, [True]*768):
            with self.subTest(length=len(vector)), self.assertRaises(ValueError):
                search_owned_chunks(db, uuid.uuid4(), vector, embedding_model="test-model")
        db.execute.assert_not_called()

    def test_invalid_bounds_are_rejected(self):
        for options in ({"top_k":0}, {"top_k":51}, {"max_distance":-0.1}, {"max_distance":math.nan}, {"dimensions":512}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                search_owned_chunks(Mock(), uuid.uuid4(), [0.1]*768, embedding_model="test-model", **options)

    def test_configured_retrieval_bounds_are_validated(self):
        for values in ({"knowledge_top_k":0},{"knowledge_top_k":51},{"knowledge_max_distance":-1},{"knowledge_max_distance":math.nan},{"knowledge_max_distance":2.1}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                Settings(_env_file=None,**values)
